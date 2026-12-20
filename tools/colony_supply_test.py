"""殖民地后勤验收：无限候选地 / 流通度随距离 / 各殖民地独立巡逻 /
商队护航 / 开采舰与领空自动回收。

用法：python tools/colony_supply_test.py（SDL dummy，无窗口）
"""
import os
import random
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from smoke_test import load_module  # noqa: E402


def _new_colony(mod, pos, name="测试殖民地", traits=None):
    c = mod.Colony(mod.Vector2(pos), name, traits or [])
    c.hp = c.max_hp = 600.0
    for rid, amt in mod.COLONY_CFG["start_stock"].items():
        c.stock[rid] = float(amt)
    return c


def main(seed=2606):
    random.seed(seed)
    mod = load_module()
    g = mod.Game()
    g.start_new_game()
    g.dev.god_mode = True
    g.read_move_input = lambda: mod.Vector2(0, 0)
    g.enemies.clear()
    g.allies.clear()

    cfg = mod.COLONY_SITE_CFG

    # ================= ① 候选地无限生成 =================
    g.sites.clear()
    g.spawn_colony_sites()
    assert len(g.sites) == cfg["count"], len(g.sites)
    g.player.gold = 10 ** 7
    site = g.sites[0]
    site.surveyed = True
    g.player.pos = site.pos.copy()
    assert g.found_colony(site), "建立殖民地失败"
    c0 = g.colonies[-1]
    want = min(cfg["keep_max"], cfg["keep"] + cfg["per_colony"] * len(g.colonies))
    g.update_sites(0.1)
    assert len(g.sites) >= want, (len(g.sites), want)
    # 清空候选地后仍能持续补回（无限供应），且名字超过一轮会加编号
    g.sites.clear()
    for _ in range(20):
        g.update_sites(cfg["refill_interval"] + 0.05)
    assert len(g.sites) >= want, (len(g.sites), want)
    g._site_name_seq = len(cfg["names"])
    assert g._spawn_one_site(), "第二轮候选地生成失败"
    assert "-2" in g.sites[-1].name, g.sites[-1].name
    spread = cfg["dist_growth"] * len(g.colonies)
    lo = cfg["spawn_dist"][0] + spread
    hi = cfg["spawn_dist"][1] + spread
    for _site in g.sites:
        _d = _site.pos.distance_to(c0.pos)
        assert lo - 1.0 <= _d <= hi + 1.0, (_d, lo, hi)
    print("[sites] ok  常驻 %d 处，清空后可无限补充，第二轮命名=%s，单殖民地前沿 %.0f–%.0f"
          % (len(g.sites), g.sites[-1].name, lo, hi))

    # ================= ② 流通度与距离挂钩 =================
    g.colonies.clear()
    g.sites.clear()
    g.allies.clear()
    a = _new_colony(mod, (-800, 0), "近星")
    b = _new_colony(mod, (800, 0), "中星")
    far = _new_colony(mod, (5200, 0), "远星")
    g.colonies.extend([a, b, far])
    for c in g.colonies:
        c.facilities["spaceport"] = 1
    g.recompute_colony_links()
    near_flow = mod.Game._link_flow(a, b, 1600.0, "shipping")
    far_flow = mod.Game._link_flow(a, far, 6000.0, "shipping")
    assert far_flow < near_flow, (near_flow, far_flow)
    # 链路流通值本身也随距离递减
    link_ab = next(l for l in a.links if l["to"] == b.uid)
    link_af = next(l for l in a.links if l["to"] == far.uid)
    assert link_af["flow"] < link_ab["flow"], (link_af["flow"], link_ab["flow"])
    # 封锁会把有效流通与殖民地流通度一起拉低
    g._update_colony_access(a)
    acc0 = a.accessibility
    link_ab["blocked"] = 1.0
    g._update_colony_access(a)
    acc1 = a.accessibility
    assert acc1 < acc0, (acc0, acc1)
    link_ab["blocked"] = 0.0
    g._update_colony_access(a)
    print("[flow] ok  近 %.2f > 远 %.2f；封锁后流通 %.2f -> %.2f"
          % (link_ab["flow"], link_af["flow"], acc0, acc1))

    # ================= ③ 每座殖民地的巡逻队总部都刷舰队 =================
    g.allies.clear()
    for c in (a, b):
        c.facilities["patrol"] = 1
        c.patrol_timer = None
    for _ in range(8):
        g.update_allies(0.2)
    na = len([x for x in g.allies if x.home_colony is a])
    nb = len([x for x in g.allies if x.home_colony is b])
    assert na > 0 and nb > 0, (na, nb)
    assert all(x.home_colony_uid in (a.uid, b.uid) for x in g.allies)
    print("[patrol] ok  两座总部各有驻军 a=%d b=%d（全场 %d）"
          % (na, nb, len(g.allies)))

    # ================= ④ 商队存在 + 舰队护航 =================
    g.update_freighters(0.1)
    assert g.freighters, "太空港已建成但没有商船"
    f = next(x for x in g.freighters
             if a.uid in (x["a"], x["b"]) and x["hp"] > 0)
    # 商船在殖民地护航圈外、但仍在护航半径内；拦截者在殖民地防御圈外，
    # 这样能验证舰队是"出港护航"而不是"守家转向"
    f["pos"] = a.pos + mod.Vector2(780, 0)
    g.freighters = [f]                        # 只留一艘，护航目标唯一
    g.enemies.clear()
    e = g.spawn_unit("frigate", f["pos"] + mod.Vector2(110, 0))
    e.damage = 0.0
    esc = g.colony_escort_target(a)
    assert esc is not None and esc["enemies"], "商船遇袭却没有触发护航请求"
    assert esc["ship"] is f
    lead = next((x for x in g.allies if getattr(x, "is_leader", False)
                 and x.home_colony is a), None)
    assert lead is not None
    d0 = lead.pos.distance_to(a.pos)
    df0 = lead.pos.distance_to(f["pos"])
    for _ in range(320):
        g.update_allies(0.1)
    df1 = lead.pos.distance_to(f["pos"])
    d1 = lead.pos.distance_to(a.pos)
    assert df0 - df1 > 250.0 or df1 < 150.0, ("旗舰没有朝商船出港", df0, df1)
    assert df1 < 150.0, ("旗舰没有抵达商船位置", df1)
    # 敌人在商船附近时，巡逻舰把它纳入交战目标（可被射击）
    assert e in g.colony_escort_target(a)["enemies"]
    print("[escort] ok  商船遇袭触发护航，旗舰离港 %.0f -> %.0f" % (d0, d1))

    # ================= ⑤⑥ 开采舰 + 自动回收 =================
    g.enemies.clear()
    g.gems.clear()
    a.facilities["mining"] = 1
    g.update_colony_miners(a, 0.1)
    cap = g.colony_miner_cap(a)
    assert cap == 8 and len(a.miners) == cap, (cap, len(a.miners))
    a.facilities["mining"] = 5
    assert g.colony_miner_cap(a) == 20
    a.facilities["mining"] = 1
    # 领空内掉落：牵引光束直接回收
    gem_close = mod.Gem(a.pos + mod.Vector2(260, 0), 90)
    g.gems.append(gem_close)
    s0 = a.salvage_total
    for _ in range(12):
        g.update_colony_miners(a, cfg_stat := 0.1)
    assert gem_close.dead, "领空内的掉落没有被自动回收"
    assert a.salvage_total >= s0 + 89, a.salvage_total
    # 领空外的掉落：开采舰飞出去捡回
    gem_far = mod.Gem(a.pos + mod.Vector2(820, 0), 130)
    g.gems.append(gem_far)
    for _ in range(400):
        g.update_colony_miners(a, 0.1)
        if gem_far.dead and a.salvage_total >= s0 + 89 + 129:
            break
    assert gem_far.dead, "开采舰没能飞到远处的掉落点"
    assert a.salvage_total >= s0 + 89 + 129, a.salvage_total
    assert gem_far not in [x for x in g.gems if not x.dead]
    print("[miner] ok  开采舰 %d 艘；领空回收 +90，远距回收 +130，累计 %.0f G"
          % (cap, a.salvage_total))

    # ================= 整局 update 冒烟（含交通/巡逻/殖民地） =================
    g.update_freighters(0.1)
    for _ in range(120):
        g.update(1.0 / 60.0)
    assert g.freighters, "整局推进后商船消失"
    print("[loop] ok  120 帧整局推进，商船 %d 艘" % len(g.freighters))

    print("colony_supply_test PASS seed=%d" % seed)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 2606)
