"""生成殖民地背包 / 殖民地详情 / 玩家资源页签的预览截图。

用法：python tools/colony_cargo_shot.py
输出到项目根目录：colony_cargo_preview.png 等。
"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smoke_test import load_module  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    mod = load_module()
    g = mod.Game()
    g.start_new_game()
    g.dev.god_mode = True
    g.player.gold = 999999
    g.ai_cores = {"alpha": 1, "gamma": 2}
    g.colony_items = ["mantle_bore", "catalyst_core"]

    def _found(site, dev, fids, pop):
        site.surveyed = True
        g.player.pos = site.pos.copy()
        g.found_colony(site)
        c = g.colonies[-1]
        c.dev = dev
        c.pop = pop
        g.colony_recompute_stats(c)
        c.hp = c.max_hp
        g.update_colony_population(c, 0.02)
        for f in fids:
            g.build_facility(f, c)
            g.finish_colony_construction()
        c.hp = c.max_hp
        c.shield = c.max_shield
        return c

    site_a = min(g.sites, key=lambda s: s.pos.distance_to(g.player.pos))
    ca = _found(site_a, 5, ("farming", "mining", "refining", "heavy_industry",
                            "light_industry", "fuel_production", "spaceport",
                            "patrol", "station"), 900)
    g.recompute_colony_links()
    g.enemies.clear()
    g.player.resource_cargo = {"food": 18, "fuel": 42, "ore": 7,
                               "rare": 3, "goods": 9, "drugs": 2}
    g.player.owned_weapons = {"railgun_light": 2, "hmg": 1}
    g.player.owned_hullmods = ["hm_heavy_armor"]

    g.open_colony()
    g._colony_open_detail(ca)
    g.colony_sel = "farming"
    g.draw(mod.screen)
    mod.pygame.image.save(mod.screen,
                          os.path.join(ROOT, "colony_detail_preview.png"))

    g.handle_event(mod.pygame.event.Event(mod.pygame.KEYDOWN,
                                          {"key": mod.pygame.K_b}))
    g.colony_cargo_sel = ("player", "resource:food")
    g.draw(mod.screen)
    mod.pygame.image.save(mod.screen,
                          os.path.join(ROOT, "colony_cargo_preview.png"))

    # 玩家背包的资源页签
    g.close_colony()
    g.open_inventory()
    g.inv_set_tab(5)
    g.draw(mod.screen)
    mod.pygame.image.save(mod.screen,
                          os.path.join(ROOT, "inventory_resource_preview.png"))
    g.close_inventory()
    print("[cargo shots] ok")


if __name__ == "__main__":
    main()
