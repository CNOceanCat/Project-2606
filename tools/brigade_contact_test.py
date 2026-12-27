"""M11 接触—报告—响应链无头回归测试。

用法: python tools/brigade_contact_test.py
"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smoke_test import load_module  # noqa: E402

MOD = load_module()


def flush(game):
    game._brigade_cache = None


def fresh():
    game = MOD.Game()
    game.option_index = 1
    game.start_new_game()
    game.dev.god_mode = True
    game.enemies = []
    game.enemy_bases = []
    game.fighters = []
    game.spawn_enemy_bases(1)
    base = game.enemy_bases[0]
    game.enemies = [base]
    for fid in list(base.base_fac):
        base.base_fac[fid] = 1
    game.brigade_lost = {}
    game.brigade_collapse = {}
    game.brigade_regroup = {}
    game._brigade_cache = None
    game.toast = ""
    game.time = 0.0
    game.player.pos = base.pos + MOD.Vector2(420, 0)
    game.player.facing = MOD.Vector2(-1, 0)
    game.player.hp = max(game.player.hp, 100000.0)
    flush(game)
    artillery = game.spawn_unit("artillery", base.pos + MOD.Vector2(180, 0))
    assert artillery is not None
    artillery.has_player_info = True
    artillery.last_known_pos = game.player.pos.copy()
    artillery.ammo = 10
    artillery.fire_cd = 0.0
    game.refresh_enemy_links()
    game.m11_active = True
    return game, base, artillery


def add_sensor(game, base, kind="ground_recon", offset=(260, 0)):
    e = game.spawn_unit(kind, base.pos + MOD.Vector2(*offset))
    assert e is not None, kind
    e.has_player_info = True
    e.last_known_pos = game.player.pos.copy()
    e.link_state = "online"
    return e


def tick(game, seconds, dt=0.1):
    for _ in range(max(1, int(round(seconds / dt)))):
        game.time = float(game.time) + dt
        game.update_m11_contacts(dt)


def report_until_done(game, sensor, limit=5.0):
    t = 0.0
    while t < limit:
        tick(game, 0.1)
        t += 0.1
        if game.m11_report_count > 0:
            return
    raise AssertionError("传感器未完成报告: state=%r link=%r" %
                         (getattr(sensor, "m11_state", ""),
                          getattr(sensor, "link_state", "")))


def test_report_chain_and_authorization():
    game, base, artillery = fresh()
    sensor = add_sensor(game, base)
    game.refresh_enemy_links()

    # 报告前：传感器不接敌；响应端无授权不接敌/不开火。
    assert game.enemy_pick_target(sensor) is None
    assert not game.m11_is_authorized(artillery)
    assert game.enemy_pick_target(artillery) is None
    assert not game.m11_can_engage(artillery, None)

    tick(game, 0.5)
    assert sensor.m11_state == "REPORTING", sensor.m11_state
    report_until_done(game, sensor)
    intel = game.m11_intel["ground"]
    assert intel is not None
    assert intel["grade"] >= 1
    assert game.m11_report_count >= 1
    assert game.m11_is_authorized(artillery)
    assert game.enemy_pick_target(artillery) is game.player
    assert game.m11_reserve_alert_until > game.time
    assert game.m11_joint_alert_until > game.time
    if intel["grade"] >= 3:
        assert game.m11_nuclear_alert_until > game.time

    # 打掉地面指挥节点后，已有情报仍在，但战斗型不再获得报告授权。
    tank = game.spawn_trooper(base.pos + MOD.Vector2(290, 50), "normal")
    assert tank is not None
    tank.has_player_info = True
    tank.link_state = "online"
    assert game.m11_is_authorized(tank)
    base.base_fac["radar"] = 0
    base.base_fac["comms"] = 0
    flush(game)
    assert not game.m11_is_authorized(tank)
    assert game.enemy_pick_target(tank) is None


def test_ew_link_loss_forces_physical_return():
    game, base, _ = fresh()
    sensor = add_sensor(game, base)
    game.refresh_enemy_links()
    tick(game, 0.5)
    assert sensor.m11_state == "REPORTING"
    before = game.m11_report_count
    sensor.link_state = "lost"
    tick(game, 0.1)
    assert sensor.m11_state == "RETURNING", sensor.m11_state
    for _ in range(160):
        tick(game, 0.1)
        if sensor.m11_state == "REPORTED":
            break
    assert sensor.m11_state == "REPORTED", sensor.m11_state
    assert game.m11_report_count > before
    assert game.m11_last_report["physical"] is True
    assert game.m11_intel["ground"] is not None


def test_kill_during_reporting_breaks_report():
    game, base, _ = fresh()
    sensor = add_sensor(game, base)
    game.refresh_enemy_links()
    tick(game, 0.5)
    assert sensor.m11_state == "REPORTING"
    before = game.m11_report_count
    sensor.dead = True
    tick(game, 4.0)
    assert game.m11_report_count == before
    assert game.m11_intel["ground"] is None


def test_sensor_no_fire_and_combat_self_defense():
    game, base, _ = fresh()
    sensor = add_sensor(game, base)
    strike = game.spawn_unit("strike", base.pos + MOD.Vector2(260, 40))
    assert strike is not None
    strike.has_player_info = True
    game.refresh_enemy_links()
    game.m11_active = True

    assert game.enemy_pick_target(sensor) is None
    assert not game.m11_can_engage(sensor, None)
    # 战斗型未获授权时不主动交战。
    assert game.enemy_pick_target(strike) is None
    # 被攻击后的自卫窗口允许还击。
    strike.m11_self_defense_until = game.time + 10.0
    assert game.enemy_pick_target(strike) is game.player


def test_response_fires_only_after_report():
    game, base, artillery = fresh()
    sensor = add_sensor(game, base)
    game.refresh_enemy_links()
    game.update_artillery(artillery, 0.5)
    assert len(game.arty_shells) == 0

    report_until_done(game, sensor)
    assert game.m11_is_authorized(artillery)
    game.update_artillery(artillery, 0.5)
    assert len(game.arty_shells) >= 1


def test_autonomous_precision_penalty_and_recovery():
    game, base, _ = fresh()
    sensor = add_sensor(game, base)
    game.refresh_enemy_links()
    report_until_done(game, sensor)

    tank = game.spawn_trooper(base.pos + MOD.Vector2(300, 80), "normal")
    assert tank is not None
    tank.has_player_info = True
    tank.link_state = "online"
    tank.link_spread_mult = 1.0
    tank.joint_fire_mult = 1.0
    tick(game, 0.1)
    assert game.m11_is_authorized(tank)

    tank.link_state = "lost"
    tick(game, 0.1)
    assert tank.m11_state == "AUTONOMOUS", tank.m11_state
    assert abs(game.enemy_spread_factor(tank) - 1.35) < 1e-6

    tank.link_state = "online"
    tick(game, 0.1)
    assert tank.m11_state == "IDLE", tank.m11_state


def test_air_report_triggers_radar_alert():
    game, base, _ = fresh()
    recon = add_sensor(game, base, kind="recon", offset=(0, 300))
    game.refresh_enemy_links()
    report_until_done(game, recon)
    assert game.m11_last_report["line"] == "air"
    assert game.m11_report_count >= 1
    assert game.m11_radar_alert_until > game.time


def test_full_report_triggers_early_collapse():
    game, base, artillery = fresh()
    game.brigade_lost["normal"] = 10
    flush(game)
    assert game.enemy_brigade("armor_battalion") < 0.52
    sensor = add_sensor(game, base)
    game.refresh_enemy_links()
    report_until_done(game, sensor)
    assert game.m11_intel["ground"]["grade"] >= 3
    assert game.m11_early_collapse["armor"] > game.time


def main():
    tests = [
        test_report_chain_and_authorization,
        test_ew_link_loss_forces_physical_return,
        test_kill_during_reporting_breaks_report,
        test_sensor_no_fire_and_combat_self_defense,
        test_response_fires_only_after_report,
        test_autonomous_precision_penalty_and_recovery,
        test_air_report_triggers_radar_alert,
        test_full_report_triggers_early_collapse,
    ]
    for fn in tests:
        fn()
        print("[M11] %s OK" % fn.__name__)
    print("[M11] ALL OK")


if __name__ == "__main__":
    main()
