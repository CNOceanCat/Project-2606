"""M6–M10 工程 / 频谱 / 防空压制 / 无人集群 / 抢修 无头回归测试。

用法: python tools/brigade_warfare_test.py
"""
import os
import sys
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smoke_test import load_module  # noqa: E402

MOD = load_module()


def close(a, b, eps=1e-6):
    assert abs(a - b) <= eps, (a, b)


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
    game.antirad_drones = []
    game.wrecks = []
    game.spawn_enemy_bases(1)
    base = game.enemy_bases[0]
    for fid in list(base.base_fac):
        base.base_fac[fid] = 1
    game.brigade_lost = {}
    game.brigade_collapse = {}
    game.brigade_regroup = {}
    game._brigade_cache = None
    game._warfare_spectrum_t = -999.0
    game.time = 0.0
    game.player.pos = base.pos + MOD.Vector2(5000.0, 0.0)
    game.toast = ""
    flush(game)
    return game, base


def nodes(game):
    return {e.kind: e for e in game.enemies if not e.dead}


def test_engineering():
    game, base = fresh()
    by = nodes(game)
    assert all(k in by for k in (
        "engineer_squad", "repair_squad", "spectrum_station", "mobile_command",
        "ew_command", "air_defense_radar", "swarm_control", "repair_drone"))
    eng = by["engineer_squad"]
    game.enemy_engineering = {"obstacle_t": 0.0,
                              "command": {"phase": "idle", "timer": 0.0}}
    game.update_engineering(0.05)
    mines = game._warfare_units("minefield")
    assert mines, "工程兵应布置雷区"
    assert 0.0 < game.enemy_engineering_full() <= 1.0
    # 工程兵全灭：障碍超编，旧雷区应衰减。
    eng.dead = True
    game.brigade_lost["engineer_squad"] = 1
    flush(game)
    close(game.enemy_engineering_full(), 0.0)
    hp0 = mines[0].hp
    game.update_engineering(1.0)
    assert mines[0].hp < hp0
    # 低于转移阈值后机动指挥车启动一次转移。
    for b in game.enemy_bases:
        for fid in ("radar", "comms"):
            b.base_fac[fid] = 0
    flush(game)
    game.update_mobile_command(0.01)
    st = (game.enemy_engineering.get("command") or {})
    assert st.get("phase") == "moving", st


def test_spectrum():
    game, base = fresh()
    game.update_spectrum(0.01)
    spec = game.spectrum_info
    close(float(spec["enemy_power"]), 3.5)
    close(float(spec["advantage"]), 1.0)
    close(float(spec["enemy_link_mult"]), 1.35)
    close(float(spec["player_recon_mult"]), 0.60)

    # 扫掉频谱站与 EW 指挥车后，敌方频谱优势反转。
    game.enemies = [e for e in game.enemies
                    if e.kind not in ("spectrum_station", "ew_command")]
    game._warfare_spectrum_t = -999.0
    game.update_spectrum(0.01)
    spec = game.spectrum_info
    assert float(spec["advantage"]) < 0.0
    assert float(spec["enemy_link_mult"]) < 1.0

    # 频谱系数确实接入玩家雷达锁定距离。
    game.player.radar_range = 1000.0
    game.spectrum_info["player_recon_mult"] = 0.50
    reach = game._radar_scan_reach(game.player, MOD.EQUIP_CFG["radar"])
    close(reach, 500.0)


def test_air_defense():
    game, base = fresh()
    by = nodes(game)
    radar = by["air_defense_radar"]
    radar.radar_switch_t = 100.0
    radar.radar_on = True
    game.spectrum_info = {"advantage": -0.5}
    game.update_air_defense(0.01)
    assert not radar.radar_on, "频谱劣势且无近距威胁时应关机隐蔽"

    dummy = SimpleNamespace(pos=radar.pos + MOD.Vector2(120.0, 0.0), hp=100.0,
                            dead=False, role="strike")
    game.fighters = [dummy]
    game.spectrum_info = {"advantage": 0.5}
    radar.radar_switch_t = 100.0
    radar.radar_on = False
    game.player_harm_cd = 0.0
    game.emission = 0.0
    game.antirad_drones = []
    game.update_air_defense(0.01)
    assert radar.radar_on, "频谱优势且存在近距目标时应开机"
    assert any(d.side == "player" and d.target is radar for d in game.antirad_drones)

    # 雷达关机后，玩家反辐射无人机丢失制导并自毁。
    drone = next(d for d in game.antirad_drones if d.side == "player")
    radar.radar_on = False
    drone.update(2.0, game)
    assert drone.dead

    # 防空雷达被反辐射无人机打掉后，独立的防空营完整度下降。
    before = game.enemy_brigade("air_defense")
    radar.dead = True
    game.brigade_lost["air_defense_radar"] = int(
        game.brigade_lost.get("air_defense_radar", 0)) + 1
    flush(game)
    assert game.enemy_brigade("air_defense") < before


def test_swarm():
    game, base = fresh()
    by = nodes(game)
    ctrl = by["swarm_control"]
    ctrl.swarm_cd = 0.0
    ctrl.micro_cd = 0.0
    game.update_swarm(0.01)
    swarms = game._warfare_units("suicide_drone")
    micros = game._warfare_units("micro_recon")
    assert swarms and micros, "控制车应补充蜂群与微型侦察机"
    assert all(e.swarm_control_id == ctrl.id for e in swarms + micros)

    ctrl.dead = True
    game.update_swarm(0.01)
    assert all(e.link_state == "lost" or e.swarm_lost_t > 0.0
               for e in swarms + micros)
    game.refresh_enemy_links()
    assert all(e.link_state == "lost" for e in swarms + micros)
    game.time += 15.0
    game.update_swarm(0.01)
    assert all(e.dead for e in swarms + micros), "控制车被毁后蜂群应失联溃散"


def test_repair_and_wrecks():
    game, base = fresh()
    by = nodes(game)
    rep = by["repair_squad"]
    target = game.spawn_unit("spg", rep.pos + MOD.Vector2(80.0, 0.0))
    target.hp = target.max_hp * 0.30
    target.last_damage_t = -10.0
    hp0 = target.hp
    game.update_repair(1.0)
    assert target.hp > hp0, "抢修分队应恢复受损单位"
    assert target.hp <= target.max_hp * MOD.ENEMY_WARFARE_CFG["repair"]["max_ratio"] + 1e-3

    # 抢修力量全灭后，受损单位不再恢复。
    for e in game.enemies:
        if e.kind in ("repair_squad", "repair_drone"):
            e.dead = True
    hp1 = target.hp
    game.update_repair(1.0)
    close(target.hp, hp1)

    # 玩家靠近残骸可回收。
    game.player.pos = base.pos + MOD.Vector2(900.0, 0.0)
    game.gold = 0.0
    game.wrecks = []
    game._add_wreck(SimpleNamespace(pos=game.player.pos.copy(), kind="spg",
                                    is_base=False, recovered=False, dead=True))
    game.update_wrecks(0.1)
    close(game.gold, MOD.ENEMY_WARFARE_CFG["repair"]["player_wreck_gold"])
    assert not game.wrecks

    # 敌方抢修单位可回收残骸，并把战损账本回拨。
    game.wrecks = []
    game.brigade_lost = {"spg": 1}
    game._add_wreck(SimpleNamespace(pos=rep.pos.copy(), kind="spg",
                                    is_base=False, recovered=False, dead=True))
    game.wrecks[0]["age"] = 10.0
    game.player.pos = base.pos + MOD.Vector2(5000.0, 0.0)
    # 让刚被打死的抢修单位暂时复活，模拟基地旁仍有回收力量。
    rep.dead = False
    game.update_wrecks(0.1)
    assert game.brigade_lost.get("spg", 0) == 0
    assert not game.wrecks


def main():
    test_engineering()
    print("[brigade_warfare] engineering ok")
    test_spectrum()
    print("[brigade_warfare] spectrum ok")
    test_air_defense()
    print("[brigade_warfare] air defense ok")
    test_swarm()
    print("[brigade_warfare] swarm ok")
    test_repair_and_wrecks()
    print("[brigade_warfare] repair/wrecks ok")
    print("[brigade_warfare] all ok")


if __name__ == "__main__":
    main()
