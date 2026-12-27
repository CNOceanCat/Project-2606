"""M1–M5 敌方数据链 / 预备队 / 溃散 / 联合火力 / 核授权 无头回归测试。

用法: python tools/brigade_net_test.py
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
    flush(game)
    return game, base


def test_link_and_joint_fire():
    game, base = fresh()
    unit = game.spawn_unit("spg", base.pos + MOD.Vector2(200, 0))
    strike = game.spawn_unit("strike", base.pos + MOD.Vector2(240, 40))
    assert unit is not None and strike is not None

    close(game.enemy_link_quality(unit), 1.0)
    close(game.enemy_link_quality(strike), 1.0)
    game.refresh_enemy_links()
    assert unit.link_state == "online" and strike.link_state == "online"
    assert unit.collapse_state == ""

    # 打掉通信站：地面指挥下降，装甲单位链路降级；空天指挥也下降但仍在
    # 在线阈值之下，需要继续打掉雷达/空天节点才会失联。
    base.base_fac["comms"] = 0
    flush(game)
    close(game.enemy_link_quality(unit), 0.65)
    base.base_fac["radar"] = 0
    base.base_fac["air_node"] = 0
    flush(game)
    close(game.enemy_link_quality(unit), 0.0)
    game.refresh_enemy_links()
    assert unit.link_state == "lost"
    assert strike.link_state == "lost"

    # 电子战支援机 900m 内干扰链路（复用既有 900m / 0.62 系数）
    game.brigade_lost = {}
    for fid in base.base_fac:
        base.base_fac[fid] = 1
    flush(game)
    close(game.enemy_link_quality(unit), 1.0)
    sup = MOD.PlayerFighter(unit.pos, game.player, "lpc_greek_sword")
    game.fighters = [sup]
    close(game.enemy_link_quality(unit), 0.62)
    game.fighters = []
    unit.stun_timer = 1.0
    close(game.enemy_link_quality(unit), 0.62)
    unit.stun_timer = 0.0

    # 联合火力目标池：完整时全员有槽位；空天指挥被打掉后跨线共享关闭
    game.refresh_enemy_links()
    assert game.joint_fire_info["online"] is True
    assert game.joint_fire_info["capacity"] == game.joint_fire_info["total"]
    assert unit.joint_fire_slot and strike.joint_fire_slot
    close(unit.joint_fire_mult, 1.0)

    base.base_fac["radar"] = 0
    base.base_fac["comms"] = 0
    base.base_fac["air_node"] = 0
    flush(game)
    game._joint_next_at = -1.0
    game.refresh_enemy_links()
    assert game.joint_fire_info["online"] is False
    assert game.joint_fire_info["capacity"] == 0
    assert not unit.joint_fire_slot and not strike.joint_fire_slot
    assert unit.joint_fire_mult > 1.0
    print("[brigade_net] link + joint fire ok")


def test_nuclear_authorization():
    game, base = fresh()
    close(game.brigade_nuclear_auth(), 1.0)
    base.base_fac["radar"] = 0
    base.base_fac["comms"] = 0
    flush(game)
    close(game.brigade_nuclear_auth(), 0.35)
    assert game.brigade_nuclear_launch_mult() > 1.0
    assert game.brigade_nuclear_spread_mult() > 1.0

    # N1 门槛：指挥完整时保持既有“建成核资产即进入 N1”；授权不足时推迟。
    colony = MOD.Colony(MOD.Vector2(2400.0, 1600.0), "NUKETEST", [])
    colony.facilities["silo"] = 1
    game.colonies = [colony]
    game.modules["nuke"] = True
    st = game.nuclear
    st.update({"phase": 0, "alert": 5, "player_used": False, "enemy_used": False,
               "strategic_used": False, "soot": 0.0, "n1_gate_t": 0.0})
    game.update_nuclear_state(0.05)
    assert int(st["phase"]) == 0, "指挥链受损时 N1 危机不应立即触发"
    for fid in base.base_fac:
        base.base_fac[fid] = 1
    flush(game)
    game.update_nuclear_state(0.05)
    assert int(st["alert"]) == 4 and int(st["phase"]) >= 1
    print("[brigade_net] nuclear authorization + N1 gate ok")


def test_collapse_and_regroup():
    game, base = fresh()
    unit = game.spawn_unit("spg", base.pos + MOD.Vector2(160, 0))
    game.brigade_lost["spg"] = 2      # 1 存活 / 2 战损 => 装甲营完整度约 0.33
    flush(game)
    assert game.enemy_brigade("armor_battalion") < 0.40
    game.update_brigade_collapse(0.0)
    assert game.brigade_collapse["armor"] == "routed"
    game.refresh_enemy_links()
    assert unit.collapse_state == "routed"

    # 保障完整度达标后，持续整编可补回一个单位
    before = int(game.brigade_lost.get("spg", 0))
    game.update_brigade_collapse(55.0)
    after = int(game.brigade_lost.get("spg", 0))
    assert after < before, (before, after)
    print("[brigade_net] collapse + regroup ok")


def test_reserve_delay():
    game, base = fresh()
    unit = game.spawn_unit("spg", base.pos + MOD.Vector2(120, 0))
    game.brigade_lost["spg"] = 2
    flush(game)
    assert game.enemy_brigade("armor_battalion") < 0.65

    game.brigade_reserve = {"pool": 50.0, "pending": [], "spawned": 0}
    game.update_brigade_reserve(0.0)
    assert game.brigade_reserve["pending"], "预备队应被触发"
    fast_delay = float(game.brigade_reserve["pending"][0]["delay"])
    assert abs(fast_delay - 18.0) < 1e-6, fast_delay

    game.brigade_reserve = {"pool": 50.0, "pending": [], "spawned": 0}
    for fid in ("fuel", "power", "depot"):
        base.base_fac[fid] = 0
    flush(game)
    game.update_brigade_reserve(0.0)
    slow_delay = float(game.brigade_reserve["pending"][0]["delay"])
    assert slow_delay > fast_delay + 50.0, (fast_delay, slow_delay)

    # 延迟结束后投入战斗
    game.update_brigade_reserve(slow_delay + 1.0)
    assert game.brigade_reserve["spawned"] == 1
    assert not game.brigade_reserve["pending"]
    assert unit is not None
    print("[brigade_net] reserve delay ok (fast={:.0f}s slow={:.0f}s)".format(
        fast_delay, slow_delay))


if __name__ == "__main__":
    test_link_and_joint_fire()
    test_nuclear_authorization()
    test_collapse_and_regroup()
    test_reserve_delay()
    print("[brigade_net] all ok")
