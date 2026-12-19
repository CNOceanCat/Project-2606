"""威胁等级 / 精英 / 技能 / 研究点 回归测试。"""
import json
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


def main():
    mod = load_module()
    for f in ("archive.json", "savegame_v10.json", "research.json"):
        try:
            os.remove(f)
        except OSError:
            pass

    g = mod.Game()
    g.start_new_game()
    g.dev.god_mode = True
    g.read_move_input = lambda: mod.Vector2(0, 0)

    # ---------- 威胁等级（只升不降）----------
    assert g.threat["level"] == 0
    g.time = 2100.0
    step(g, 0.2)
    assert g.threat["level"] >= 4, g.threat
    lv_before = g.threat["level"]
    # 击杀 AWACS → 威胁 -1（保留的"斩首"奖励）
    aw = g.spawn_unit("awacs", g.player.pos + mod.Vector2(500, 0))
    aw.dead = True
    g.cleanup()
    assert g.threat["level"] == max(0, lv_before - 1), (g.threat, lv_before)
    # 大量击杀不再导致被动降级（旧"30 杀降级"已移除）
    lv = g.threat["level"]
    g.kills += 30
    g.update_threat(0.01)
    assert g.threat["level"] >= lv, g.threat
    print("[threat] ok  level={} drop_mult={:.1f}".format(
        g.threat["level"], g.threat_mult("drop")))

    # ---------- 精英 ----------
    g.enemies.clear()
    g.time = mod.ELITE_CFG["first_time"]
    g.next_elite_time = g.time
    step(g, 0.2)
    elites = [e for e in g.enemies if e.kind == "elite"]
    assert elites, "精英未生成"
    kinds = {e.elite_type for e in elites}
    assert kinds <= set(mod.ELITE_CFG["types"]), kinds
    e = elites[0]
    hp0 = e.hp
    e.hp = hp0 * 0.5
    # 医疗兵治疗友军
    if e.elite_type == "medic":
        mate = g.spawn_unit("phalanx", e.pos + mod.Vector2(40, 0))
        mate.hp = mate.max_hp * 0.5
        hp_before = mate.hp
        g.update_elite(e, 1.0)
        assert mate.hp > hp_before
    print("[elite] ok  types={}".format(sorted(kinds)))

    # ---------- 技能 ----------
    g.player.shield = g.player.max_shield
    old_pos = g.player.pos.copy()
    g.player.facing = mod.Vector2(1, 0)
    assert g.activate_skill("dash")
    assert g.player.pos.x > old_pos.x
    assert not g.activate_skill("dash"), "冷却中不应再次触发"
    assert g.skills["dash"] > 0
    assert g.activate_skill("burst")
    assert g.player.shield == 0, "护盾爆发应消耗全部护盾"
    assert g.invuln > 0
    g.update_skills(9.0)
    assert g.skills["dash"] == 0
    print("[skill] ok  invuln={:.1f}s".format(g.invuln))

    # ---------- 档案库（替代研究点）----------
    g.spawn_unit("phalanx", g.player.pos + mod.Vector2(300, 0))
    assert "UNIT-phalanx" in g.archive["unlocked"]
    g.open_database(); g.db_tab = 0
    ents = g.db_cur_entries()
    idx = next(i for i, e in enumerate(ents) if e[0] == "UNIT-phalanx")
    g.db_sel = idx
    g.handle_event(mod.pygame.event.Event(mod.pygame.KEYDOWN, {"key": mod.pygame.K_RETURN}))
    assert g.db_detail_open and "UNIT-phalanx" in g.archive["read"]
    g2 = mod.Game()
    assert "UNIT-phalanx" in g2.archive["unlocked"]
    print("[archive] ok  entries={} unlocked={}".format(len(ents), len(g2.archive["unlocked"])))

    # ---------- 清档 ----------
    for f in ("archive.json", "savegame_v10.json", "research.json"):
        try:
            os.remove(f)
        except OSError:
            pass


if __name__ == "__main__":
    main()
