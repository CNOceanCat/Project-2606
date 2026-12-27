"""核战争第二阶段测试：NC3/AUTONOMOUS、移动发射车、敌基地网络/姿态、
玩家殖民地 C5–C1 姿态与结算页核战统计。

用法: python tools/nuclear_doctrine_test.py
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
    g.state = "playing"
    g._run_live = True       # 该测试手工搭建世界，需模拟“已开局”的真实存档语义
    g.dev.god_mode = True
    V = mod.Vector2
    g.enemies = []
    g.enemy_bases = []
    g.colonies = []
    g.radiation = []
    g.mobile_launchers = []
    g.nuclear = g.default_nuclear_state()
    g.player.gold = 999999

    def make_colony(pos, name, facilities, pop=400.0, dev=5):
        c = mod.Colony(V(pos), name, [])
        c.dev = dev
        c.pop = pop
        c.facilities.update(facilities)
        g.colonies.append(c)
        g.colony_recompute_stats(c)
        c.hp = c.max_hp
        return c

    # ---- 1. 玩家殖民地姿态 C5–C1 ----
    c = make_colony((0.0, 0.0), "核心", {
        "population": 3, "farming": 2, "mining": 2, "spaceport": 2,
        "patrol": 2, "heavy_industry": 2, "ground_defense": 2,
        "backup_cmd": 1, "silo": 1, "launcher_garage": 1, "dead_hand": 1,
    })
    c.silo_ammo = 1
    assert g.colony_posture_id(c) == "C5"
    g.nuclear["phase"] = 1
    g.nuclear["alert"] = 4
    assert g.colony_posture_id(c) == "C4"
    g.nuclear["phase"] = 2
    g.nuclear["alert"] = 2
    g.nuclear["player_used"] = True
    g.nuclear["unrestricted"] = True
    assert g.colony_posture_id(c) == "C3"
    g.nuclear["phase"] = 3
    g.nuclear["strategic_used"] = True
    assert g.colony_posture_id(c) == "C2"
    g.nuclear["soot"] = 80.0
    g.nuclear_refresh_phase()
    assert g.colony_posture_id(c) == "C1"
    # 自动恢复 C5 后，手动切到 C1 会压低工业与收入
    g.nuclear = g.default_nuclear_state()
    c.nuke_hit_t = -9999.0
    g.radiation.clear()
    g._go_cache = None
    assert g.colony_posture_id(c) == "C5"
    eff5 = g.colony_industry_efficiency(c, "farming")
    inc5 = g.colony_income(c)
    c.posture_override = "C1"
    assert g.colony_posture_id(c) == "C1"
    assert g.colony_industry_efficiency(c, "farming") < eff5
    assert g.colony_income(c) < inc5
    g.cycle_colony_posture(c)
    assert c.posture_override is None
    assert g.colony_posture_id(c) == "C5"
    print("colony posture ok")

    # ---- 2. NC3 节点 + AUTONOMOUS ----
    # 先确认完整节点
    nodes = g.nc3_nodes()
    assert nodes["command"] and nodes["backup"] and nodes["comms"]
    assert nodes["early_warning"] and nodes["silo"] and nodes["dead_hand"]
    assert g.nc3_command_available() and g.nc3_comms_available()
    assert g.nc3_early_warning()
    assert abs(g.nuclear_enemy_warn(10.0, 10.0) - 10.0) < 1e-6
    # 拆除指挥 / 通信 / 预警节点（保留发射井）
    for fid in ("patrol", "backup_cmd", "spaceport", "ground_defense"):
        c.facilities[fid] = 0
    g.colonies = [c]
    g.mobile_launchers = []
    nodes = g.nc3_nodes()
    assert not nodes["command"] and not nodes["backup"]
    assert not nodes["comms"] and not nodes["early_warning"]
    assert abs(g.nuclear_enemy_warn(10.0, 10.0) - 10.0 * mod.NC3_CFG["no_early_warning_mult"]) < 1e-6

    g.enemies = []
    g.enemy_bases = []
    g.spawn_enemy_bases(count=1)
    g.nuclear = g.default_nuclear_state()
    g.nuclear["phase"] = 2
    g.nuclear["player_used"] = True
    g.nuclear["unrestricted"] = True
    g.nuclear["auto_exchange_cd"] = 0.0
    g.incoming_nukes = []
    c.silo_ammo = 1
    g.update_nuclear_auto_exchange(0.1)
    assert len(g.nuclear["autonomous_queue"]) == 1
    assert not any(n["owner"] == "player" for n in g.incoming_nukes)
    delay = float(g.nuclear["autonomous_queue"][0]["t"])
    g.update_nuclear_state(delay + 0.2)
    assert g.nuclear["autonomous_launches"] == 1
    assert c.silo_ammo == 0
    assert any(n["owner"] == "player" for n in g.incoming_nukes)
    print("NC3 autonomous ok")

    # 恢复指挥：自动反击不再排队，直接发射
    c.facilities["backup_cmd"] = 1
    assert g.nc3_command_available()
    g.incoming_nukes = []
    g.nuclear["autonomous_queue"] = []
    g.nuclear["auto_exchange_cd"] = 0.0
    c.silo_ammo = 1
    g.update_nuclear_auto_exchange(0.1)
    assert not g.nuclear["autonomous_queue"]
    assert any(n["owner"] == "player" for n in g.incoming_nukes)
    c.facilities["spaceport"] = 1
    c.facilities["ground_defense"] = 1
    assert g.nc3_comms_available() and g.nc3_early_warning()
    assert abs(g.nuclear_enemy_warn(10.0, 10.0) - 10.0) < 1e-6
    print("NC3 restore ok")

    # ---- 3. 移动发射车（玩家 + 敌方） ----
    g.incoming_nukes = []
    g.nuclear = g.default_nuclear_state()
    g.mobile_launchers = []
    c.facilities["launcher_garage"] = 1
    g.ensure_mobile_launchers()
    per_garage = mod.MOBILE_LAUNCHER_CFG["per_garage"]
    assert len(g.mobile_launchers) == per_garage, len(g.mobile_launchers)
    g.draw(mod.screen)       # 覆盖移动发射车世界绘制与 HUD 姿态/NC3 状态
    launcher = g.mobile_launchers[0]
    assert int(launcher["ammo"]) == 1
    assets = g.nuclear_assets()
    l_asset = next(a for a in assets if a.get("source") == "launcher")
    panel_assets = g.nuclear_panel_assets()
    l_panel = next(a for a in panel_assets if a.get("source") == "launcher")
    assert l_panel["label"].startswith("移动发射车")
    assert l_asset["launcher"] is launcher
    n = g.launch_mobile_launcher(launcher, V(1000.0, 0.0))
    assert n is not None and int(launcher["ammo"]) == 0
    assert any(x["owner"] == "player" for x in g.incoming_nukes)
    g.player.gold = 1000
    g.update_mobile_launchers(mod.MOBILE_LAUNCHER_CFG["reload"] + 0.1)
    assert int(launcher["ammo"]) == 1
    assert g.player.gold == 1000 - mod.MOBILE_LAUNCHER_CFG["reload_cost"]
    print("player mobile launcher ok")

    # 敌方基地网络：L0/L1/L2 与移动发射车
    g.enemies = []
    g.enemy_bases = []
    g.spawn_enemy_bases(count=3)
    bases = sorted(g.enemy_bases, key=lambda b: int(getattr(b, "net_level", 0)))
    assert [int(b.net_level) for b in bases] == [0, 1, 2]
    assert all(g.enemy_network_state(b) == "linked" for b in bases)
    mobs = [e for e in g.enemies if e.kind == "mobile_launcher"]
    assert mobs, "敌方移动发射车未生成"
    mob = mobs[0]
    c3 = make_colony(mob.anchor + V(-400.0, 0.0), "靶场", {"population": 1})
    g.nuclear = g.default_nuclear_state()
    g.nuclear["phase"] = 2
    g.nuclear["player_used"] = True
    g.nuclear["unrestricted"] = True
    g.incoming_nukes = []
    mob.pos = mob.anchor.copy()
    mob.base_arsenal_cd = 0.0
    mob.arsenal_prep = 0.0
    g.update_enemy_mobile_launcher(mob, 0.05)
    assert mob.arsenal_prep > 0.0, "敌方移动发射车未开始装订"
    g.update_enemy_mobile_launcher(mob, mob.arsenal_prep + 0.05)
    assert any(n["owner"] == "enemy" for n in g.incoming_nukes), "敌方移动发射车未发射"
    g.colonies.remove(c3)
    print("enemy mobile launcher ok")

    # ---- 4. 敌方姿态 P5–P1 ----
    g.nuclear = g.default_nuclear_state()
    for fid in ("silo", "dead_hand", "nuclear_factory", "backup_cmd", "launcher_garage"):
        c.facilities[fid] = 0
    g.nuclear["phase"] = 0
    g.nuclear["alert"] = 5
    assert g.enemy_nuclear_posture() == "P5"
    c.facilities["silo"] = 1
    assert g.enemy_nuclear_posture() == "P4"
    g.nuclear["phase"] = 1
    g.nuclear["alert"] = 3
    assert g.enemy_nuclear_posture() == "P3"
    g.nuclear["phase"] = 2
    g.nuclear["player_used"] = True
    g.nuclear["unrestricted"] = True
    assert g.enemy_nuclear_posture() == "P2"
    g.nuclear["phase"] = 3
    g.nuclear["strategic_used"] = True
    assert g.enemy_nuclear_posture() == "P1"
    assert "strategic" in mod.ENEMY_POSTURE_CFG["P1"]["allow"]
    print("enemy posture ok")

    # ---- 5. 敌方基地网络连锁：L0 毁 → L1 自主 / L2 失授权 + 死手 ----
    g.nuclear = g.default_nuclear_state()
    g.modules["nuke"] = True
    l0, l1, l2 = bases
    l0.dead = True
    assert g.enemy_network_state(l1) == "autonomous"
    assert g.enemy_network_state(l2) == "silent"
    assert abs(g.enemy_network_budget_mult() - 0.75) < 1e-6
    g.enemy_base_network_destroyed(l0)
    assert len(g.nuclear["enemy_dead_hand_queue"]) == 1
    g.incoming_nukes = []
    g.nuclear["enemy_dead_hand_queue"][0]["t"] = 0.1
    g.update_nuclear_state(0.2)
    assert any(n["owner"] == "enemy" for n in g.incoming_nukes), "敌方核心基地被毁未触发死手"
    g.incoming_nukes = []
    l2.base_nuke_cd = 0.0
    g.nuclear["phase"] = 2
    g.update_enemy_base(l2, 0.1)
    assert not any(n["owner"] == "enemy" for n in g.incoming_nukes), "L2 失授权后仍能投核"
    print("enemy network chain ok")

    # ---- 6. 结算页核战统计 ----
    g.nuclear["player_detonations"] = 2
    g.nuclear["enemy_detonations"] = 3
    g.nuclear["soot"] = 66.0
    g._go_cache = None
    m = g._gameover_model()
    assert "核爆 我2/敌3" in m["nuclear_stat"], m["nuclear_stat"]
    assert "SOOT 66" in m["nuclear_stat"], m["nuclear_stat"]
    assert m["nuclear_active"] is True
    g.draw_gameover(mod.screen)
    print("gameover nuclear stats ok")

    # ---- 7. 保存 / 读取：姿态覆盖、移动发射车、AUTONOMOUS 队列、网络层级 ----
    # 模拟正常 cleanup：已摧毁的 L0 不再留在存档敌人列表里
    g.enemies = [e for e in g.enemies if not e.dead]
    g.enemy_bases = [b for b in g.enemy_bases if not b.dead and b.hp > 0]
    c.posture_override = "C4"
    c.facilities["launcher_garage"] = 1
    g.mobile_launchers = []
    g.ensure_mobile_launchers()
    g.nuclear["autonomous_queue"] = [{"colony_uid": c.uid, "target": [0.0, 0.0],
                                      "t": 12.0, "total": 12.0}]
    old_save = mod.SAVE_FILE
    save_path = os.path.join(os.getcwd(), "nuclear_doctrine_save.json")
    mod.SAVE_FILE = save_path
    try:
        assert g.save_game(silent=True)
        g2 = mod.Game()
        assert g2.load_game()
        c2 = next(x for x in g2.colonies if x.name == "核心")
        assert c2.posture_override == "C4"
        assert len(g2.mobile_launchers) == per_garage
        assert all(int(l["ammo"]) == 1 for l in g2.mobile_launchers)
        assert len(g2.nuclear.get("autonomous_queue", [])) == 1
        assert sorted(int(b.net_level) for b in g2.enemy_bases) == [1, 2]
    finally:
        mod.SAVE_FILE = old_save
        try:
            os.remove(save_path)
        except OSError:
            pass
    print("save/load ok")

    print("ALL OK")


if __name__ == "__main__":
    main()
