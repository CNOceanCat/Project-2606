"""敌方体系（CSG / 防御圈 / 后勤 / AWACS 降级 / 核 / 殖民地）回归测试。"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smoke_test import load_module  # noqa: E402


def step(g, seconds, dt=1 / 60.0):
    for _ in range(int(seconds / dt)):
        g.update(dt)


def alive(g, kind):
    return [e for e in g.enemies if e.kind == kind and not e.dead]


def quiet(g):
    """关闭随机刷怪与定时事件，便于隔离测试单个系统。"""
    g.spawn_timer = 1e9
    g.next_boss_time = 1e9
    g.next_awacs_time = 1e9
    g.next_data_node_time = 1e9
    g.next_csg_time = 1e9
    g.next_factory_time = 1e9
    g.next_supply_time = 1e9
    g.perimeter["active"] = False
    g.perimeter["sortie_timer"] = 1e9
    g.csgs.clear()


def main():
    mod = load_module()
    g = mod.Game()
    g.start_new_game()
    g.dev.god_mode = True
    g.read_move_input = lambda: mod.Vector2(0, 0)

    # ---------- 1. 航母战斗群 ----------
    g.time = mod.CSG_CFG["first_time"] - 1.0
    step(g, 2.0)
    assert g.csgs, "CSG 未生成"
    assert alive(g, "carrier"), "航母缺失"
    assert alive(g, "frigate") and alive(g, "destroyer") and alive(g, "cruiser"), "护航舰缺失"
    carrier = alive(g, "carrier")[0]
    assert carrier.deck >= 0
    # 固定测试条件：情报质量拉满、航母进入 1500 距离内
    _orig_intel = g.intel_quality
    g.intel_quality = lambda: 1.0
    carrier.pos = g.player.pos + mod.Vector2(800, 0)
    carrier.anchor = carrier.pos.copy()
    n0 = len([e for e in g.enemies if e.is_aircraft])
    n1 = n0
    for _ in range(60):
        step(g, 1.0)
        n1 = len([e for e in g.enemies if e.is_aircraft])
        if n1 > n0:
            break
    assert n1 > n0, f"航母没有放飞舰载机 ({n0} -> {n1})"
    g.intel_quality = _orig_intel
    # 舰载机应能返航回收（不计击杀）
    kills_before = g.kills
    for e in list(g.enemies):
        if e.is_aircraft:
            e.fuel = 0.0
            e.air_state = "return"
    step(g, 8.0)
    assert not [e for e in g.enemies if e.is_aircraft and e.dead], "回收的舰载机不应留在列表"
    print("[csg] ok  aircraft {} -> {}  carrier_deck={}".format(n0, n1, carrier.deck))

    # ---------- 2. 防御圈 ----------
    g.enemies.clear(); g.fleets.clear(); g.csgs.clear()
    g.time = mod.PERIMETER_CFG["start_time"] - 1
    step(g, 2.0)
    assert g.perimeter["active"], "防御圈未建立"
    per = g.perimeter
    assert per["deploy_step"] >= 1
    step(g, 45.0)
    assert per["built"], "防御圈未完成部署"
    assert alive(g, "mobile_factory") and alive(g, "supply_center") and alive(g, "artillery")
    lv0 = per["level"]
    g.player.pos = per["center"] + mod.Vector2(1400, 0)
    step(g, 1.0)
    assert per["level"] > lv0, "接近防御圈时响应等级未提升"
    print("[perimeter] ok  level={} deployed={} enemies={}".format(
        per["level"], per["built"], len(g.enemies)))

    # ---------- 3. 后勤：弹药与补给 ----------
    g.enemies.clear()
    quiet(g)
    center = g.player.pos + mod.Vector2(650, 0)
    sc = g.spawn_unit("supply_center", center, 0, anchor=center)
    s300 = g.spawn_unit("s300", center + mod.Vector2(120, 0), 0, anchor=center)
    s300.has_player_info = True
    s300.ammo = 0
    stock0 = sc.supply_stock
    step(g, 3.0)
    assert s300.ammo > 0, "补给中心未能恢复弹药"
    assert sc.supply_stock < stock0, "补给中心库存未消耗"
    # 没有移动工厂 → 库存随战斗消耗
    print("[logistics] ok  ammo={:.1f} stock={:.1f}".format(s300.ammo, sc.supply_stock))
    # 弹药耗尽的单位不应开火（先移除补给中心，避免被补给）
    sc.dead = True
    g.cleanup()
    s300.ammo = 0
    g.enemy_missiles.clear()
    step(g, 6.0)
    assert not g.enemy_missiles, "弹药耗尽仍发射导弹"

    # ---------- 4. AWACS 击落 → 三阶段降级 ----------
    g.enemies.clear()
    aw = g.spawn_unit("awacs", g.player.pos + mod.Vector2(600, 0))
    g.awacs_down_timer = -1.0
    g.awacs_recover = 0.0
    step(g, 0.5)
    assert g.intel_quality() > 0.9, g.intel_quality()
    aw.dead = True
    g.cleanup()
    assert g.awacs_down_timer >= 0
    step(g, 1.0)
    assert g.intel_quality() == 0.0, "击落后 3 秒内应完全失明"
    step(g, 4.0)
    assert 0.4 < g.intel_quality() < 0.5, g.intel_quality()
    step(g, 12.0)
    assert g.intel_quality() <= 0.31, g.intel_quality()
    print("[awacs] ok  三阶段降级 -> {:.2f}".format(g.intel_quality()))

    # ---------- 5. 核武器 ----------
    g.enemies.clear(); g.blasts.clear(); g.radiation.clear()
    target = g.spawn_unit("phalanx", g.player.pos + mod.Vector2(300, 0))
    g.modules["nuke"] = True
    g.nuke_stock = {"tactical": 2}
    g.screen_to_world = lambda pos: target.pos.copy()
    g.try_arm_nuke()
    assert g.nuke_prep is not None
    # 准备 3s 后投送；飞行时间取决于距离，逐帧等到弹体出现
    for _ in range(240):
        step(g, 1 / 60.0)
        if g.incoming_nukes:
            break
    assert g.incoming_nukes, "核弹未投送"
    step(g, 3.0)                       # 飞行 + 冲击波
    assert g.nuke_stock["tactical"] == 1
    assert g.radiation, "未产生辐射区"
    assert target.dead, "核爆未能摧毁目标"
    print("[nuke] ok  radiation={} blasts={}".format(len(g.radiation), len(g.blasts)))

    # EMP
    g.enemies.clear(); g.radiation.clear(); g.blasts.clear()
    g.nuke_stock = {"emp": 1}
    g.nuke_prep = None
    g.screen_to_world = lambda pos: (g.player.pos + mod.Vector2(200, 0))
    g.try_arm_nuke()
    step(g, 6.0)
    step(g, 2.0)
    assert g.emp_timer > 0, "EMP 未生效"
    assert g.intel_quality() == 0.0
    print("[emp] ok  timer={:.1f}".format(g.emp_timer))

    # ---------- 6. 殖民地 2.0：勘探 → 建立 → 建设 → 人口 ----------
    p = g.player
    p.gold = 50000
    site = min(g.sites, key=lambda s: s.pos.distance_to(p.pos))
    p.pos = site.pos.copy()
    step(g, mod.COLONY_SITE_CFG["survey_time"] + 2.0)
    assert site.surveyed, "建设地址未完成勘探"
    assert g.found_colony(site), "勘探后无法建立殖民地"
    c = g.colonies[-1]
    c.hp = c.max_hp
    assert c.facilities["population"] >= 1, "居住设施未随初始人口自动建立"
    g.build_facility("station", c)
    g.finish_colony_construction()
    assert c.facilities["station"] == 1
    g.build_facility("farming", c)
    g.finish_colony_construction()
    assert c.facilities["farming"] == 1
    hp0 = p.max_hp
    inc0 = g.colony_income(c)
    g.build_facility("farming", c)
    g.finish_colony_construction()
    assert g.colony_income(c) > inc0, "农业升级未提升产出"
    inc1 = g.colony_income(c)
    g.build_facility("farming", c)
    g.finish_colony_construction()
    assert g.colony_income(c) >= inc1, "农业再升级产出异常"
    c.hp = c.max_hp        # 避免测试期间殖民地被流弹打穿
    dev0 = c.dev
    g.upgrade_colony(c)
    g.finish_colony_construction()
    assert c.dev == dev0 + 1
    assert p.max_hp >= hp0 + 50 - 1e-6, "殖民地开发增益未生效"
    print("[colony] ok  dev={} facilities={} pop={:.0f} maxhp={:.0f}".format(
        c.dev, c.built_count(), c.pop, p.max_hp))

    # ---------- 7. 存读档 ----------
    g.radiation.append(mod.RadiationZone(p.pos + mod.Vector2(100, 0), 200, 30, 5))
    g.save_game(silent=True)
    g2 = mod.Game()
    assert g2.load_game()
    assert g2.nuke_stock == g.nuke_stock
    assert g2.modules == g.modules
    assert g2.colony.dev == g.colony.dev
    assert len(g2.radiation) == len(g.radiation)
    step(g2, 2.0)
    print("[save] ok  colony_dev={} nukes={}".format(g2.colony.dev, g2.nuke_stock))


if __name__ == "__main__":
    main()
