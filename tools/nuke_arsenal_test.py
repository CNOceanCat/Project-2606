"""核弹/武库舰/地面防御系统测试。

用法: python tools/nuke_arsenal_test.py
"""
import os
import sys
import math

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smoke_test import load_module  # noqa: E402


def step(g, seconds, dt=1.0 / 60.0):
    for _ in range(int(seconds / dt)):
        g.update(dt)


def main():
    mod = load_module()
    g = mod.Game()
    g.option_index = 1
    g.start_new_game()
    g.dev.god_mode = True

    c = mod.Colony(mod.Vector2(1800.0, 1200.0), "NUKETEST", [])
    c.facilities["patrol"] = 3
    c.facilities["heavy_industry"] = 3
    c.facilities["ground_defense"] = 3
    g.colony_recompute_stats(c)
    c.hp = c.max_hp
    g.colonies.append(c)

    # ---- 1. 武库舰编入巡逻队 ----
    arsenal = None
    for _ in range(40):
        g.allies.clear()
        g.spawn_patrol_fleet(c)
        arsenal = next((a for a in g.allies if a.kind == "arsenal"), None)
        if arsenal is not None:
            break
    assert arsenal is not None, "武库舰未能编入巡逻队"
    print("arsenal ok: hp=%.0f range=%.0f" % (arsenal.max_hp, arsenal.range))
    assert arsenal.max_hp > 1000.0

    # ---- 2a. 非核战争（N0/N1）武库舰只待命，不发射核弹 ----
    for i in range(4):
        e = g.spawn_unit("frigate", c.pos + mod.Vector2(300 + i * 40, 120))
        if e is not None:
            e.hp *= 5000   # 打不死的靶子，避免防空提前清场导致武库舰无目标
    for _ in range(60 * 35):
        g.update(1.0 / 60.0)
    assert g.nuclear["phase"] < 2, g.nuclear["phase"]
    assert arsenal.salvo_count == 0, "非核战争时武库舰不应发射核弹"
    assert not any(n.get("owner") == "ally" for n in g.incoming_nukes), \
        "非核战争时不应出现武库舰核弹"
    print("pre-war standby ok")

    # ---- 2b. 进入核战争（N2）后武库舰向威胁齐射核弹 ----
    g.nuclear["phase"] = 2
    launches = 0
    ally_nukes = 0
    for _ in range(60 * 150):
        g.update(1.0 / 60.0)
        ally_nukes = max(ally_nukes, sum(1 for n in g.incoming_nukes
                                        if n.get("owner") == "ally"))
        launches = max(launches, arsenal.salvo_count)
        if launches >= 2:
            break
    assert arsenal.salvo_count >= 1, "核战争开始后武库舰没有发射核弹"
    print("salvo ok: launches=%d max_ally_nukes=%d" % (arsenal.salvo_count, ally_nukes))

    # ---- 3. 抛物线弹道 ----
    n = g.spawn_incoming_nuke("strategic", mod.Vector2(0, 0),
                              mod.Vector2(800, 0), "ally")
    g.update_nukes(0.0)
    mid = g.nuke_progress(n)
    assert 0.0 <= mid <= 1.0
    n["t"] = n["total"] * 0.5
    p = g.nuke_pos(n)
    assert abs(p.y - (-n["arc"])) < 1.0, "抛物线中点没有抬升: %s" % (p,)
    print("ballistic ok: apex=%.0f mid_y=%.1f" % (n["arc"], p.y))
    g.incoming_nukes.remove(n)

    # ---- 3b. 弧高随射程放大 + 弹头拖尾 ----
    far = g.spawn_incoming_nuke("tactical", mod.Vector2(0, 0),
                               mod.Vector2(4000, 0), "ally")
    near = g.spawn_incoming_nuke("tactical", mod.Vector2(0, 0),
                                mod.Vector2(600, 0), "ally")
    assert far["arc"] > near["arc"] * 1.5, "远距离弹道弧高没有放大"
    for _ in range(5):
        g.update_nukes(1.0 / 60.0)
    assert len(far["trail"]) >= 3, "弹头没有拖尾点"
    assert far["trail"][-1].distance_to(near["trail"][-1]) > 1.0
    g.incoming_nukes.remove(far)
    g.incoming_nukes.remove(near)
    print("arc scaling ok: far=%.0f near=%.0f" % (far["arc"], near["arc"]))

    # ---- 4. 地面防御系统拦截敌方核弹 ----
    # 隔离测试：清掉前面核战模拟留下的敌人/核弹/辐射，并恢复殖民地，
    # 避免辐射区封锁或殖民地失守导致地面防御系统无法工作。
    g.enemies.clear()
    g.incoming_nukes.clear()
    g.radiation.clear()
    g.blasts.clear()
    g.allies.clear()
    c.lost = False
    c.offline = False
    c.hp = c.max_hp
    c.facilities["ground_defense"] = 3
    c.gd_int_cd = 0.0
    n = g.spawn_incoming_nuke("tactical", c.pos + mod.Vector2(0, -900),
                              c.pos.copy(), "enemy")
    g.incoming_nukes.append(n) if n not in g.incoming_nukes else None
    assert n in g.incoming_nukes
    intercepted = False
    for _ in range(60 * 12):
        g.update_nukes(1.0 / 60.0)
        g.update_colony(1.0 / 60.0)
        g.update_interceptors(1.0 / 60.0)
        if n.get("dead"):
            intercepted = True
            break
    assert intercepted, "地面防御系统没有拦截核弹"
    print("intercept ok")

    # ---- 5. 地面防御系统射击空中单位（含航母打击群）----
    g.allies.clear()
    carrier = g.spawn_unit("carrier", c.pos + mod.Vector2(220, 220))
    assert carrier is not None
    hp0 = carrier.hp
    shots = 0
    for _ in range(60 * 6):
        before = len(g.projectiles)
        g.update_colony(1.0 / 60.0)
        shots += max(0, len(g.projectiles) - before)
    carrier.hp = hp0  # 只验证开火
    assert shots > 0, "地面防御系统没有对航母开火"
    print("air defense ok: shots=%d" % shots)

    # ---- 6. 建筑可建造 / 面板文本 ----
    assert "ground_defense" in mod.COLONY_CFG["facilities"]
    assert "ground_defense" in mod.COLONY_FACILITY_ORDER
    lines = g.colony_facility_lines(c, "ground_defense", 3)
    assert any("反导" in s for s in lines), lines
    txt = g._facility_summary(c, "ground_defense", 2)
    assert txt and txt[0]
    # 绘制一次（覆盖设施立绘/核弹轨迹绘制路径）
    g.draw(mod.screen)
    print("ui ok")

    # ---- 7. 五级地面防御：T1-T3 用 ground_defenses，T4-T5 用 heavy_batteries ----
    assert mod.COLONY_CFG["facilities"]["ground_defense"]["max"] == 5
    arts = [g.industry_art("ground_defense", lv) for lv in range(1, 6)]
    assert arts[:3] == ["ground_defenses.png"] * 3, arts
    assert arts[3:] == ["heavy_batteries.png"] * 2, arts
    c.facilities["ground_defense"] = 5
    n5 = g.spawn_incoming_nuke("strategic", c.pos + mod.Vector2(1000, 0),
                               c.pos.copy(), "enemy")
    c.gd_int_cd = 0.0
    g.spawn_interceptor = lambda *a, **k: None  # 只数发射次数
    g.update_ground_defense(c, 1.0 / 60.0)
    assert c.gd_int_cd == mod.GROUND_DEFENSE_CFG["reload"][4]
    lines5 = g.colony_facility_lines(c, "ground_defense", 5)
    assert any("1180" in s for s in lines5), lines5
    print("five-tier ok:", arts)

    print("ALL OK")


if __name__ == "__main__":
    main()
