"""战区导演测试：阶段推进 / 预算闸门 / 存档兼容。

用法: python tools/director_test.py
"""
import os
import sys
import math

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smoke_test import load_module  # noqa: E402


def make_bot(g, mod):
    def bot():
        a = g.time * 0.5
        v = mod.Vector2(math.cos(a), math.sin(a))
        if int(g.time / 6) % 2:
            v = -v
        return v
    return bot


def main():
    mod = load_module()
    g = mod.Game()
    g.option_index = 1
    g.start_new_game()
    g.read_move_input = make_bot(g, mod)
    dt = 1 / 60.0
    dt_probe = 1.0
    samples = []
    over = 0
    samples_n = 0
    last_probe = 0.0
    seen_phases = []
    while g.state == "playing" and g.time < 720:
        g.update(dt)
        if g.phase not in seen_phases:
            seen_phases.append(g.phase)
        if g.time - last_probe >= dt_probe:
            last_probe = g.time
            fp = g.field_power()
            al = g.director_allowance
            ratio = fp / max(1.0, al)
            samples_n += 1
            # 允许短暂超过（已生成的敌人 + 猎杀队），统计长期超预算比例
            if ratio > 1.5:
                over += 1
            if samples_n % 60 == 0:
                samples.append((round(g.time), g.phase, round(fp), round(al),
                                len(g.enemies), round(g.player.hp)))
    print("[dir] phases seen:", seen_phases)
    print("[dir] samples (t, phase, field, allow, enemies, hp):")
    for s in samples[-8:]:
        print("   ", s)
    print("[dir] over-budget ratio: %.1f%% of %d probes"
          % (100.0 * over / max(1, samples_n), samples_n))
    print("[dir] phase at probes:", g.phase, "alive:", g.state == "playing",
          "time:", round(g.time))

    # 阶段推进：直接快进时间验证 P3/P4（不依赖 bot 存活）
    g.state = "playing"
    g.time = mod.PHASES[3]["t"] + 20.0
    g.update_director(1 / 60.0)
    assert g.phase >= 3, "P3 未推进: %s" % g.phase
    g.time = mod.PHASES[4]["t"] + 20.0
    g.update_director(1 / 60.0)
    assert g.phase >= 4, "P4 未推进: %s" % g.phase
    print("[dir] phase advance ok ->", g.phase, g.phase_info()["id"])

    # 存档兼容：phase 应被保存并读回
    g.save_game(silent=True)
    g2 = mod.Game()
    ok = g2.load_game()
    print("[dir] save/load:", ok, "phase:", g2.phase)
    assert ok and g2.phase == g.phase, "phase 未正确存档/读档"

    # 猎杀队扩容：P2 4 人；P3 +精英；P4 再 +S300 +密集阵
    # 注意：巡逻队本身随机带单位，所以只断言"多带了谁"，不断言"没带谁"。
    for ph, must in ((2, ()), (3, ("elite",)), (4, ("elite", "s300", "phalanx"))):
        g.enemies.clear()
        g.phase = ph
        mark = len(g.enemies)
        g.spawn_hunt_squad()
        kinds = [e.kind for e in g.enemies[mark:]]
        assert len(kinds) >= 2 + (ph >= 2), (ph, kinds)
        for k in must:
            assert k in kinds, (ph, k, kinds)
        assert all(e.has_player_info for e in g.enemies[mark:]), kinds
    print("[dir] hunt squad ok (P2 2人 / P3 +精英 / P4 +S300+密集阵)")

    # 封锁带：P2 起在玩家→殖民地航路上撒火线，到期自动消失
    g.enemies.clear()
    g.phase = 2
    g.spawn_blockade()
    block = [e for e in g.enemies if getattr(e, "blockade_t", 0.0) > 0]
    assert len(block) >= 3, [e.kind for e in g.enemies]
    assert all(e.has_player_info for e in block), "封锁带应自带玩家位置"
    assert all(abs(e.detection_range - mod.BLOCKADE_CFG["detect"]) < 1e-6 for e in block)
    t_end = max(e.blockade_t for e in block)
    g.time = t_end + 1.0
    g.update_director(1 / 60.0)
    assert all(e.dead for e in block), "封锁带到期未撤走"
    print("[dir] blockade ok (%d 台，%.0fs 后撤离)" % (len(block), mod.BLOCKADE_CFG["duration"]))

    # 截击无人机群：巢穴 + 绕玩家盘旋的 UAV
    g.enemies.clear()
    g.phase = 3
    g.spawn_interceptor_flight()
    hives = [e for e in g.enemies if getattr(e, "is_drone_hive", False)]
    uavs = [e for e in g.enemies if e.is_aircraft]
    assert len(hives) == 1, [e.kind for e in g.enemies]
    assert len(uavs) == mod.INTERCEPTOR_CFG["count"], [e.kind for e in g.enemies]
    assert all(u.home is hives[0] and u.air_state == "patrol" for u in uavs)
    assert hives[0].hp > mod.UNIT_CFG[mod.INTERCEPTOR_CFG["base_kind"]]["hp"]
    print("[dir] interceptor ok (1 巢 + %d UAV)" % len(uavs))

    # Boss 可拆模块：模块存活时减伤，拆光后恢复
    g.enemies.clear()
    g.phase = 3
    boss = g.spawn_enemy(boss=True)
    mods = [e for e in g.enemies if e.boss_module is boss]
    assert len(mods) == 2, [e.kind for e in g.enemies]
    boss.shield = 0; boss.armor = 0
    for m in mods:
        m.shield = 0
    hp0 = boss.hp
    g.damage_enemy(boss, 100.0, by_player=False)
    dr_hit = hp0 - boss.hp
    for m in mods:
        m.dead = True
    hp1 = boss.hp
    g.damage_enemy(boss, 100.0, by_player=False)
    raw_hit = hp1 - boss.hp
    assert dr_hit < raw_hit * 0.9, (dr_hit, raw_hit)
    print("[dir] boss modules ok (2 模块 %d%% 减伤 -> 拆光恢复)"
          % int(mod.BOSS_MODULE_CFG["dr_per_module"] * 200))

    print("[dir] PASS")


if __name__ == "__main__":
    main()
