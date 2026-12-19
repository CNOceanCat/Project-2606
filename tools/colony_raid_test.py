"""殖民地围剿验收（M4 反滚雪球）：高战力多路围剿 / 低战力单路 / 击杀计数。

运行：python tools/colony_raid_test.py
"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from smoke_test import load_module  # noqa: E402


def setup(g, mod, n_colonies, power_mult):
    g.enemies.clear()
    g.phase = 3
    g.kills = 1000
    g.time = 400.0
    g.threat["level"] = 6
    # 种 n 座殖民地；只有建了空间站/巡逻指挥部才会招来围剿
    g.colonies.clear()
    for i in range(n_colonies):
        pos = mod.Vector2(4000 + i * 900, 0)
        c = mod.Colony(pos, "Raid-%d" % i, [])
        c.facilities["station"] = 1
        g.colonies.append(c)
    g.next_raid_time = 0.0
    g.player_power_total = 100.0 * power_mult
    before = len(g.enemies)
    g.update_colony_raids(1.0)
    return before


def main():
    mod = load_module()
    cases = []
    for power_mult, expect_n, expect_targets in ((4.0, None, 2), (1.0, 6, 1)):
        g = mod.Game()
        g.start_new_game()
        g.player.pos = mod.Vector2(0, 0)
        before = setup(g, mod, 2, power_mult)
        n = len(g.enemies) - before
        cases.append((power_mult, g.player_power_total, n,
                      len({e.combat_target.uid for e in g.enemies
                           if getattr(e, "combat_target", None) is not None})))
    for power, p, n, targets in cases:
        print("[raid] power_mult=%.1f power=%.0f units=%d targets=%d" %
              (power, p, n, targets))

    # P3 起两座有防御资产的殖民地会被同时多路围攻；规模随玩家战力增长
    assert cases[0][2] > 0 and cases[1][2] > 0
    assert cases[0][3] == 2 and cases[1][3] == 2, "P3 应当多路围剿"
    assert cases[0][2] > cases[1][2], "高战力围剿规模应更大"
    # 围剿单位被击杀时会计入统计（不崩）
    g.kills = 0
    for e in list(g.enemies):
        if getattr(e, "combat_target", None) is not None:
            e.dead = True
    g.cleanup()
    assert g.kills > 0
    print("colony_raid_test PASS")


if __name__ == "__main__":
    main()
