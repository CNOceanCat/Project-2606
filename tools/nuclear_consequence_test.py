"""核战争后果层测试：辐射区封锁/惩罚 + 核冬天视觉。

用法: python tools/nuclear_consequence_test.py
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
    g.state = "playing"          # 不调用 start_new_game，避免测试覆盖根目录存档
    g.dev.god_mode = True
    V = mod.Vector2

    # ---- 1. 辐射区：殖民地生产 + 人口增长惩罚 ----
    c = mod.Colony(V(0.0, 0.0), "RADTEST", [])
    c.dev = 5
    c.pop = 800.0
    c.facilities.update({"population": 3, "farming": 2, "mining": 2,
                         "spaceport": 2, "patrol": 2, "heavy_industry": 2})
    g.colony_recompute_stats(c)
    g.colonies = [c]
    g.enemies = []
    g.player.gold = 999999
    base_eff = g.colony_industry_efficiency(c, "farming")
    base_growth, _ = g.colony_pop_growth(c)
    assert g.colony_radiation_strength(c) == 0.0
    g.radiation.append(mod.RadiationZone(c.pos, 400.0, 60.0, 7.0))
    assert g.colony_radiation_strength(c) > 0.5
    rad_eff = g.colony_industry_efficiency(c, "farming")
    rad_growth, factors = g.colony_pop_growth(c)
    assert rad_eff < base_eff, (base_eff, rad_eff)
    assert rad_growth < base_growth, (base_growth, rad_growth)
    assert factors.get("辐射", 0.0) < 0.0, factors
    print("radiation penalty ok: eff %.2f->%.2f growth %.2f->%.2f" % (
        base_eff, rad_eff, base_growth, rad_growth))

    # ---- 2. 辐射区：航线封锁 + 商船受损 ----
    g.radiation.clear()
    a = mod.Colony(V(0.0, 0.0), "RADA", [])
    b = mod.Colony(V(1200.0, 0.0), "RADB", [])
    for cc in (a, b):
        cc.dev = 5
        cc.facilities.update({"population": 2, "spaceport": 2, "heavy_industry": 1})
        g.colony_recompute_stats(cc)
        cc.hp = cc.max_hp
    g.colonies = [a, b]
    g.recompute_colony_links()
    g.enemies = []
    link = next(l for l in a.links if l["kind"] == "shipping")
    assert link["flow"] > 0.0
    g.update_blockades(1.0)
    assert abs(link["blocked"]) < 1e-9, link["blocked"]
    # 辐射区覆盖航线：进入封锁状态，有效流通度下降
    g.radiation.append(mod.RadiationZone(a.pos, 300.0, 60.0, 7.0))
    for _ in range(5):
        g.update_blockades(1.0)
    assert link["blocked"] > 0.35, link["blocked"]
    assert g.link_eff(link) < link["flow"] * 0.75
    # 覆盖整条航线后，商船在污染区内持续受损
    g.radiation[0].radius = 2000.0
    g.spawn_freighters()
    assert g.freighters
    f0 = g.freighters[0]
    hp0 = f0["hp"]
    g.update_freighters(0.25)
    assert f0["hp"] < hp0, (hp0, f0["hp"])
    print("radiation route/freighter ok: blocked=%.2f freighter %.0f->%.0f" % (
        link["blocked"], hp0, f0["hp"]))

    # ---- 3. 友方巡逻舰在辐射区受损 ----
    g.radiation.clear()
    ally = mod.Ally(V(500.0, 0.0), "frigate")
    hp_a = ally.hp
    g.allies = [ally]
    g.radiation.append(mod.RadiationZone(V(500.0, 0.0), 300.0, 30.0, 10.0))
    g.update_nukes(1.0)
    assert ally.hp < hp_a, (hp_a, ally.hp)
    print("ally radiation damage ok")

    # ---- 4. 核冬天视觉滤镜：soot 低时不变，高时压暗世界层 ----
    g.radiation.clear()
    g.allies = []
    g.nuclear["soot"] = 0.0
    surf = pygame.Surface((mod.WIDTH, mod.HEIGHT))
    surf.fill((0, 0, 0))
    g.draw_nuclear_winter(surf)
    assert surf.get_at((10, 10))[:3] == (0, 0, 0)
    g.nuclear["soot"] = 80.0
    g.nuclear_refresh_phase()
    surf.fill((0, 0, 0))
    g.draw_nuclear_winter(surf)
    assert surf.get_at((10, 10))[:3] != (0, 0, 0)
    g.draw(mod.screen)
    print("nuclear winter filter ok")

    print("ALL OK")


if __name__ == "__main__":
    main()
