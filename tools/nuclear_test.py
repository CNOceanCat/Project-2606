"""核战争系统 MVP 测试（核指挥面板 / 预警拦截 / 误报 / 核阶段 / 核冬天 / 殖民地核战化 / 敌核）。

用法: python tools/nuclear_test.py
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
    pygame = mod.pygame
    g = mod.Game()
    g.option_index = 1
    g.start_new_game()
    g.dev.god_mode = True
    g.modules["nuke"] = True
    V = mod.Vector2

    # ---- 1. 初始核状态 ----
    assert g.nuclear["phase"] == 0
    assert g.nuclear_alert_level() == 5
    assert g.nuclear["soot"] == 0.0
    assert not g.nuclear_enemy_active()
    print("init state ok")

    # ---- 2. 核指挥面板：资产列表 + 长按确认发射 ----
    g.nuke_stock = {"tactical": 1, "strategic": 1, "emp": 1}
    assets = g.nuclear_panel_assets()
    assert len(assets) == 3, assets
    assert all(a["source"] == "carrier" for a in assets)
    g.open_nuke_panel()
    assert g.state == "playing"
    assert g.nuke_menu
    g.nuke_panel_target = lambda: V(600.0, 0.0)
    g.nuke_panel_sel = 0
    assert g.nuclear_panel_fire() is True
    assert g.state == "playing"
    assert not g.nuke_menu, "发射后应恢复左侧武器列表"
    assert g.nuke_stock["tactical"] == 0
    assert g.incoming_nukes, "面板发射没有生成来袭核弹"
    assert g.incoming_nukes[-1]["kind"] == "tactical"
    g.detonate_nuke("tactical", V(600.0, 0.0), "player")
    # 首次使用：进入核战争轨道（无限制协议 / 阶段 N2 / 核警戒降 / 信誉降）
    assert g.nuclear["player_used"] and g.nuclear["unrestricted"]
    assert g.nuclear["phase"] >= 2
    assert g.nuclear_alert_level() <= 2
    assert g.nuclear["credibility"] < 1.0
    assert g.nuclear["soot"] > 0.0
    print("panel ok: soot=%.0f credibility=%.2f" % (
        g.nuclear["soot"], g.nuclear["credibility"]))
    g.incoming_nukes.clear()

    # ---- 3. 核心提示：长期后果倍率 ----
    g.nuclear["soot"] = 50.0
    assert g.nuclear_soot_tier() == 2
    assert abs(g.nuclear_farm_mult() - 0.75) < 1e-6
    assert abs(g.nuclear_growth_mult() - 0.65) < 1e-6
    g.nuclear["soot"] = 80.0
    g.nuclear_refresh_phase()
    assert g.nuclear["phase"] == 4
    g.nuclear["soot"] = 0.0
    g.nuclear["phase"] = 2
    print("soot multipliers ok")

    # ---- 4. 反导：战术弹可靠拦截 / 战略弹概率 ----
    old_random = mod.random.random
    try:
        n = g.spawn_incoming_nuke("strategic", V(0, 0), V(800, 0), "ally")
        g.nuclear["resolve"] = 0.0
        mod.random.random = lambda: 0.99  # 命中判定失败
        g.spawn_interceptor(V(0, 0), n, 999.0)
        mod.random.random = old_random
        assert g.interceptors and g.interceptors[-1]["hit"] is False
        for _ in range(180):
            g.update_interceptors(1.0 / 60.0)
        assert not n.get("dead"), "战略弹在概率失败时不应被击落"
        mod.random.random = lambda: 0.0  # 强制命中
        g.spawn_interceptor(V(0, 0), n, 999.0)
        mod.random.random = old_random
        for _ in range(180):
            g.update_interceptors(1.0 / 60.0)
        assert n.get("dead"), "战略弹命中判定成功时应被击落"
        # 战术弹保持旧行为：确定可拦
        t = g.spawn_incoming_nuke("tactical", V(0, 0), V(600, 0), "enemy")
        g.spawn_interceptor(V(0, 0), t, 999.0)
        for _ in range(180):
            g.update_interceptors(1.0 / 60.0)
        assert t.get("dead"), "战术弹应可被可靠拦截"
    finally:
        mod.random.random = old_random
    g.interceptors.clear()
    assert g.kill_nuke is not None
    print("intercept probability ok")

    # ---- 5. 误报 + H 核查 ----
    g.incoming_nukes.clear()
    ghost = g.nuclear_false_alarm()
    assert ghost.get("ghost") is True
    before = g.nuclear["false_alarms"]
    cleared = g.nuclear_verify()
    assert cleared >= 1 and ghost not in g.incoming_nukes
    assert g.nuclear["false_alarms"] == before
    assert g.nuclear["resolve"] > 0.0
    print("false alarm ok")

    # ---- 6. 殖民地核战化：新设施 / 掩体 / 发射井 ----
    c = mod.Colony(V(2400.0, 1600.0), "NUKETEST", [])
    c.dev = 4  # 解锁全部设施槽位
    c.pop = 800.0
    g.colonies.append(c)
    g.player.gold = 999999
    for fid in ("shelter", "reserve", "bunker_agri", "silo",
                "backup_cmd", "dead_hand", "nuclear_factory"):
        assert fid in mod.COLONY_CFG["facilities"], fid
        assert fid in mod.COLONY_FACILITY_ORDER, fid
        g.build_facility(fid, c)
        g.finish_colony_construction()
        assert c.facilities.get(fid, 0) >= 1, "设施建造失败: %s" % fid
    assert c.facilities["silo"] == 1 and c.silo_ammo >= 1
    pop0 = c.pop
    g.nuclear_colony_impact(c, mod.NUKE_CFG["tactical"])
    assert c.pop < pop0 and c.stability < 1.0
    # 掩体等级越高损失越小
    c2 = mod.Colony(V(3000.0, 1600.0), "NUKESHELTER", [])
    c2.dev = 4
    c2.pop = 800.0
    c2.facilities["shelter"] = 3
    g.colonies.append(c2)
    c.pop = c2.pop = 800.0
    g.nuclear_colony_impact(c, mod.NUKE_CFG["tactical"])
    g.nuclear_colony_impact(c2, mod.NUKE_CFG["tactical"])
    assert c2.pop > c.pop, "民防掩体没有降低人口损失"
    # 战略储备库缓解饥荒增长惩罚
    c3 = mod.Colony(V(3600.0, 1600.0), "NUKEFOOD", [])
    c3.pop = 500.0
    g.colonies.append(c3)
    c3.famine = True
    g_no, _ = g.colony_pop_growth(c3)
    c3.facilities["reserve"] = 3
    g_yes, _ = g.colony_pop_growth(c3)
    assert g_yes > g_no, "战略储备库没有缓解饥荒"
    c3.famine = False
    print("colony nuclear facilities ok")

    # ---- 7. 发射井发射 ----
    g.incoming_nukes.clear()
    g.nuclear["soot"] = 0.0
    g.nuclear["player_used"] = False
    g.nuclear["resolve"] = 0.0
    g.nuclear_alert_level()  # 仅确保接口存在
    sn = g.launch_silo(c, V(3200.0, 1600.0))
    assert sn is not None and sn["total"] >= 45.0
    assert c.silo_ammo == 0
    print("silo launch ok")

    # ---- 8. 敌方核战术：核破障 / 核自爆 ----
    g.enemies.clear()
    g.incoming_nukes.clear()
    g.nuclear["enemy_budget"] = 4.0
    g.nuclear["enemy_cd"] = 0.0
    e = g.spawn_unit("frigate", c.pos + V(320.0, 80.0))
    assert e is not None
    assert g.nuclear_enemy_attack("breach")
    shells = [x for x in g.incoming_nukes if x.get("kind") == "tac_shell"]
    assert shells, "核破障没有发射核炮弹"
    assert all(x.get("owner") == "enemy" for x in shells)
    assert g.nuclear_enemy_attack("suicide")
    marked = [en for en in g.enemies if getattr(en, "nuke_suicide", False)]
    assert marked, "核自爆没有标记单位"
    en = marked[0]
    en.pos = g.player.pos + V(60.0, 0.0)
    soot0 = g.nuclear["soot"]
    for _ in range(150):
        g.update_nuclear_suicide(1.0 / 60.0)
    assert en.dead and g.nuclear["soot"] > soot0, "核自爆没有引爆"
    print("enemy drills ok")

    # ---- 9. 死手延迟报复 ----
    g.enemies.clear()
    g.incoming_nukes.clear()
    e = g.spawn_unit("frigate", c.pos + V(200.0, 0.0))
    assert e is not None
    g.nuclear["player_used"] = True
    g.nuclear["soot"] = 0.0
    g.nuclear["alert"] = 2
    g.nuclear["enemy_cd"] = 1e9
    g.nuclear["dead_hand_queue"] = []
    g.nuclear_on_colony_lost(c)
    assert len(g.nuclear["dead_hand_queue"]) == 1
    for _ in range(6):
        g.update_nuclear_state(1.6)
    dh = [x for x in g.incoming_nukes
          if x.get("owner") == "player" and x["kind"] == "strategic"]
    assert dh, "死手没有自动发射报复弹头"
    assert abs(dh[0]["total"] - 20.0) < 1e-6
    print("dead hand ok")

    # ---- 10. 核阶段自动刷新 / 核警戒 / N1 危机触发 ----
    g.nuclear["dead_hand_queue"] = []
    g.nuclear["phase"] = 0
    g.nuclear["soot"] = 0.0
    g.nuclear["player_used"] = False
    g.nuclear["enemy_used"] = False
    g.nuclear["strategic_used"] = False
    g.nuclear["unrestricted"] = False
    g.nuclear["alert"] = 5
    g.nuclear_refresh_phase()
    assert g.nuclear["phase"] == 0
    g.update_nuclear_state(0.05)
    assert g.nuclear["alert"] == 4 and g.nuclear["phase"] >= 1, "建成核资产应触发 N1 危机"
    print("phase trigger ok")

    # ---- 11. 控制台扩展（nuke status / give / alert） ----
    g.console.run_text("nuke alert 3")
    assert g.nuclear["alert"] == 3
    g.console.run_text("nuke soot 0")
    assert g.nuclear["soot"] == 0.0
    g.nuke_stock["tactical"] = 0
    g.console.run_text("nuke give tactical")
    assert g.nuke_stock["tactical"] == 1
    g.console.run_text("nuke verify")
    print("console ok")

    # ---- 12. 存档往返：核状态 + 殖民地核字段 ----
    g.state = "playing"
    tpath = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "nuclear_test_save_tmp.json")
    orig_save = mod.SAVE_FILE
    mod.SAVE_FILE = tpath
    try:
        g.nuclear["soot"] = 33.0
        g.nuclear["dead_hand_queue"] = [[111.0, 222.0, 5.0]]
        c.silo_ammo = 2
        c.stability = 0.77
        g.save_game(silent=True)
        g.nuclear["soot"] = 0.0
        g.nuclear["dead_hand_queue"] = []
        g.incoming_nukes.clear()
        assert g.load_game()
        assert abs(g.nuclear["soot"] - 33.0) < 1e-6
        assert g.nuclear["dead_hand_queue"] == [[111.0, 222.0, 5.0]]
        nc = next(x for x in g.colonies if x.name == "NUKETEST")
        assert nc.silo_ammo == 2
        assert abs(nc.stability - 0.77) < 1e-6
    finally:
        mod.SAVE_FILE = orig_save
        try:
            os.remove(tpath)
        except OSError:
            pass
    print("save/load ok")

    # ---- 13. G 键打开/关闭核弹文字选项（不暂停、替换左侧武器列表）+ 绘制路径覆盖 ----
    g.state = "playing"
    g.nuke_prep = None
    g.nuke_menu = False
    g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=mod.NUKE_CFG["hotkey"]))
    assert g.state == "playing", g.state
    assert g.nuke_menu, "G 应打开核弹文字选项"
    g.draw(mod.screen)
    # 数字键选择资产，滚轮切换
    if len(g.nuclear_panel_assets()) >= 2:
        g.nuke_panel_sel = 0
        g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=mod.pygame.K_2))
        assert g.nuke_panel_sel == 1, g.nuke_panel_sel
    g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=mod.NUKE_CFG["hotkey"]))
    assert g.state == "playing", g.state
    assert not g.nuke_menu, "再按 G 应恢复武器列表"
    g.open_nuke_panel()
    assert g.nuke_menu and g.state == "playing"
    g.nuke_panel_sel = 0
    g.draw(mod.screen)
    g.close_nuke_panel()
    g.draw(mod.screen)
    print("ui draw ok")

    # ---- 14. 音效分配：核爆三选一随机 / 近井短警报 / 发射井序列 / 敌方预警 ----
    calls = []
    orig_play = g.sound.play
    orig_pick = g.sound.play_pick
    g.sound.play = lambda rel, volume=1.0, throttle=0.07: calls.append(("play", rel))
    g.sound.play_pick = lambda folder, names, volume=0.9, throttle=0.06: calls.append(
        ("pick", folder, tuple(names)))
    try:
        g.detonate_nuke("tactical", g.player.pos + V(300.0, 0.0), "player")
        picks = [c for c in calls if c[0] == "pick"]
        assert picks and picks[-1][1] == "impacts", picks
        assert picks[-1][2] == ("nuclear-explosion-1.ogg", "nuclear-explosion-2.ogg",
                                "nuclear-explosion-3.ogg"), picks[-1]
        calls.clear()
        # 敌方来袭预警使用雷达侦测音，不是 silo-alarm-short
        g.spawn_incoming_nuke("tactical", g.player.pos + V(400.0, 0.0),
                              g.player.pos, "enemy", warn=10.0)
        played = [c[1] for c in calls if c[0] == "play"]
        assert not any("silo-alarm-short" in p for p in played), played
        # 发射井序列开头是长警报 silo-alarm.ogg
        g._sound_queue = []
        g.play_silo_sequence()
        rels = [it[1] for it in g._sound_queue]
        assert rels[0] == "silo-alarm.ogg" and "silo-rocket.ogg" in rels, rels
        assert "silo-alarm-short.ogg" not in rels, rels
        g._sound_queue = []
        calls.clear()
        # 靠近己方有发射井的殖民地：短警报；远离则不响
        rc = next((c for c in g.colonies
                   if c.hp > 0 and not getattr(c, "lost", False)), None)
        assert rc is not None
        rc.facilities["silo"] = max(1, int(rc.facilities.get("silo", 0)))
        g.player.pos = rc.pos + V(100.0, 0.0)
        g.update_silo_proximity_alarm()
        assert any(c[1] == "silo-alarm-short.ogg" for c in calls), calls
        calls.clear()
        g.player.pos = rc.pos + V(5000.0, 0.0)
        g.update_silo_proximity_alarm()
        assert not any(c[1] == "silo-alarm-short.ogg" for c in calls), calls
    finally:
        g.sound.play = orig_play
        g.sound.play_pick = orig_pick
    print("sound assignment ok")

    print("ALL OK")


if __name__ == "__main__":
    main()
