"""殖民地系统验收：地址勘探 / 建立殖民地 / 人口 / 生产链 / 交通网络 / 殖民地 UI。

注：这是 2026-12-13 重建版（原文件被一次误覆盖写入丢失，仓库无 git）。
覆盖范围按 README「地址勘探 / 人口 / 生产链 / 交通网络 / 殖民地 UI」对齐。
"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from smoke_test import load_module  # noqa: E402


def main():
    mod = load_module()
    g = mod.Game()
    g.start_new_game()
    g.dev.god_mode = True
    g.read_move_input = lambda: mod.Vector2(0, 0)

    def step(dt, n=1):
        for _ in range(n):
            g.update(dt)

    # ---------- 地址勘探 ----------
    g.sites.clear()
    g.spawn_colony_sites()
    assert g.sites, "没有生成建设地址"
    site = g.sites[0]
    g.player.pos = site.pos.copy()
    guard = 0
    while not site.surveyed and guard < 4000:
        g.update_sites(0.05)
        guard += 1
    assert site.surveyed, "停在地址附近 200 秒仍未勘探完成"
    print("[site] ok  勘探完成 %s traits=%d" % (site.name, len(site.traits)))

    # ---------- 建立殖民地 ----------
    g.player.gold = 100000
    assert g.found_colony(site), "建立殖民地失败"
    assert g.colonies, "殖民地列表为空"
    c1 = g.colonies[-1]
    assert c1.hp > 0 and c1.max_hp > 0
    assert c1.dev >= 1
    assert abs(c1.pop - float(mod.COLONY_CFG["pop_start"])) < 1e-6
    assert all(c1.stock.get(r, 0) >= 0 for r in mod.COLONY_RES_ORDER)
    assert site not in g.sites, "建好后地址应从可建设列表移除"
    print("[found] ok  dev=%d pop=%.0f maxhp=%.0f" % (c1.dev, c1.pop, c1.max_hp))

    # ---------- 人口：增长与上限 ----------
    g.enemies.clear()
    g.player.pos = c1.pos.copy()
    pop0 = c1.pop
    for _ in range(600):
        g.update_colony_population(c1, 0.1)
    assert c1.pop >= pop0, "人口不应下降（无饥荒/警报时）"
    cap = g.colony_pop_cap(c1)
    assert 0 < c1.pop <= cap + 1e-6, (c1.pop, cap)
    assert c1.facilities.get("population", 0) >= 1
    print("[pop] ok  %.0f -> %.0f  cap=%.0f factors=%d" % (
        pop0, c1.pop, cap, len(c1.pop_factors)))

    # ---------- 生产链：缺料停产 → 有料恢复 ----------
    c1.facilities["refining"] = 2
    c1.stock["ore"] = 0.0
    c1.stock["rare"] = 0.0          # 冶炼厂两组配方：矿石 / 稀有矿石，任一即可
    c1.stock["metal"] = 0.0
    c1.stock["raremetals"] = 0.0
    g.colony_production_tick(c1)
    assert c1.production["refining"]["ratio"] == 0.0, c1.production
    assert c1.stock["metal"] == 0.0
    c1.stock["ore"] = 4800.0
    g.colony_production_tick(c1)
    assert c1.production["refining"]["ratio"] >= 0.99, c1.production
    assert c1.stock["metal"] > 0.0, "有原料时冶炼厂应该产金属"
    # 缺粮/缺工业品会进入饥荒/动荡
    c1.stock["food"] = 0.0
    c1.stock["goods"] = 0.0
    g.colony_production_tick(c1)
    assert c1.famine and c1.unrest
    print("[prod] ok  metal=%.1f famine=%s unrest=%s" % (
        c1.stock["metal"], c1.famine, c1.unrest))

    # ---------- 维护费 / 欠费停摆（M3）----------
    fee = mod.COLONY_CFG["maintain_per_facility"] * c1.built_count()
    assert fee > 0, "已建产业应当产生维护费"
    g.player.gold = 1000
    gold_before = g.player.gold
    g.colony_production_tick(c1)
    assert abs(g.player.gold - (gold_before - fee + c1.last_income)) <= 1, (
        gold_before, g.player.gold, fee, c1.last_income)
    assert not c1.offline
    g.player.gold = 0
    real_income = g.colony_income
    g.colony_income = lambda c: 0     # 排除产出收入干扰
    for _ in range(mod.COLONY_CFG["maintain_grace"]):
        g.colony_production_tick(c1)
    g.colony_income = real_income
    assert c1.offline and c1.unpaid >= mod.COLONY_CFG["maintain_grace"]
    g.player.gold = 1000
    g.colony_production_tick(c1)
    assert not c1.offline and c1.unpaid == 0, "补缴后应恢复运转"
    print("[maint] ok  fee=%.1f 欠费停摆/补缴恢复正常" % fee)

    # ---------- 失守代价（M3）----------
    dev_before = c1.dev
    c1.hp = 0.0
    g.update_colony(0.1)
    assert c1.lost and c1.offline, "hp 归零应标记失守"
    assert c1.dev == max(1, dev_before - mod.COLONY_CFG["lost_dev_penalty"])
    g.colony_production_tick(c1)
    assert c1.last_income == 0.0, "失守殖民地不应产出"
    g.player.gold = 99999
    g.rebuild_colony(c1)
    assert c1.hp > 0 and not c1.lost and not c1.offline
    print("[lost] ok  dev %d -> %d，重建后恢复" % (dev_before, c1.dev))

    # ---------- 供给槽位：新建设施受开发等级限制 ----------
    c3 = mod.Colony(c1.pos + mod.Vector2(5000, 0), "Slot", [])
    g.colonies.append(c3)
    c3.facilities["mining"] = 1
    c3.facilities["farming"] = 1
    cap1 = c3.facility_cap()
    assert cap1 == mod.COLONY_CFG["levels"][0]["facilities"] == 2
    g.player.gold = 99999
    g.build_facility("refining", c3)
    assert c3.facilities["refining"] == 0, "槽位满时应拒绝新建设施"
    assert not c3.construction, "槽位已满时不应排入施工队列"
    c3.dev = 2
    assert c3.facility_cap() > cap1
    g.build_facility("refining", c3)
    assert c3.facilities["refining"] == 0, "设施应先进入施工队列"
    g.finish_colony_construction()
    assert c3.facilities["refining"] == 1, "升级开发等级后应能新建"
    print("[slot] ok  dev=1 cap=%d 拒绝建造；dev=2 cap=%d 放行" % (
        cap1, c3.facility_cap()))

    # ---------- 交通网络：链路生成 + 进口 ----------
    g.spawn_colony_sites()
    site2 = g.sites[-1]
    site2.pos = c1.pos + mod.Vector2(mod.COLONY_LINK_CFG["road_range"] * 0.5, 0)
    site2.surveyed = True
    g.player.pos = site2.pos.copy()
    assert g.found_colony(site2), "第二座殖民地建立失败"
    c2 = g.colonies[-1]
    g.recompute_colony_links()
    assert c1.links or c2.links, "两座近距离殖民地之间应生成链路"
    kind = c1.links[0]["kind"] if c1.links else c2.links[0]["kind"]
    # 有货的伙伴可以给缺货的一方补货
    c2.stock["ore"] = 40000.0
    c1.stock["ore"] = 0.0
    moved = g.colony_import(c1, "ore", 50.0)
    assert moved > 0.0, "邻接殖民地之间应能进口原料"
    print("[logi] ok  link=%s moved=%.1f flow=%.2f" % (
        kind, moved, (c1.links[0]["flow"] if c1.links else 0.0)))

    # ---------- 殖民地 UI ----------
    g.open_colony()
    assert g.state == "colony"
    g.draw(mod.screen)
    g._colony_open_detail(c1)
    g.draw(mod.screen)
    g.close_colony()
    assert g.state == "playing"
    print("[ui] ok  list/detail 均可绘制")


if __name__ == "__main__":
    main()
