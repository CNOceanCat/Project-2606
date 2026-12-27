"""威胁等级 / 精英 / 研究点 回归测试（技能系统已移除）。"""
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

    # ---------- 技能系统已移除 ----------
    assert not hasattr(mod, "SKILL_CFG"), "SKILL_CFG 应已移除"
    for name in ("activate_skill", "try_board", "set_summon_target",
                 "update_summon", "update_board", "update_skills",
                 "summon_support", "draw_ability_fx"):
        assert not hasattr(g, name), name
    assert not hasattr(g, "skills"), "玩家技能冷却表应已移除"
    assert not hasattr(g, "summon_target"), "集火目标应已移除"
    print("[skill] removed ok")

    # ---------- 档案解锁 + 数据资源管理器 ----------
    g.spawn_unit("phalanx", g.player.pos + mod.Vector2(300, 0))
    assert "UNIT-phalanx" in g.archive["unlocked"]
    g.open_database()
    assert g.explorer_cwd == ""
    g.explorer_navigate("LORE")
    assert g.explorer_items, "resource/data/LORE 下应有文件"
    g.explorer_sel = 0
    g.explorer_activate_item()
    assert g.explorer_focus == "preview"
    prev = g.explorer_preview_data()
    assert prev["blocks"], "Markdown 预览不应为空"
    g.explorer_go_up()
    assert g.explorer_cwd == ""
    assert any(it["name"] == "LOGS" for it in g.explorer_items)
    g.close_database()
    g2 = mod.Game()
    assert "UNIT-phalanx" in g2.archive["unlocked"]
    print("[explorer] ok  md_blocks={} unlocked={}".format(
        len(prev["blocks"]), len(g2.archive["unlocked"])))

    # ---------- 清档 ----------
    for f in ("archive.json", "savegame_v10.json", "research.json"):
        try:
            os.remove(f)
        except OSError:
            pass


if __name__ == "__main__":
    main()
