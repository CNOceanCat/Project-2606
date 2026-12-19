"""Render colony UI edge cases for visual review."""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smoke_test import load_module

mod = load_module()
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shots")


def quiet(g):
    g.spawn_timer = 1e9
    g.next_boss_time = 1e9
    g.next_awacs_time = 1e9
    g.next_csg_time = 1e9
    g.next_factory_time = 1e9
    g.enemies.clear()


def save(g, name):
    g.draw(mod.screen)
    mod.pygame.image.save(mod.screen, os.path.join(out, name))
    print("saved", name)


# 1. empty list
g = mod.Game()
g.start_new_game()
g.dev.god_mode = True
quiet(g)
g.open_colony()
save(g, "_case_empty.png")

# 2. selected surveyed site with active build button
site = g.sites[0]
site.surveyed = True
g.player.pos = site.pos.copy()
g.open_colony()
g.draw(mod.screen)
entries = g.colony_list_entries()
g.colony_index = next(i for i, e in enumerate(entries) if e == ("site", site.uid))
save(g, "_case_site_selected.png")

# 3. detail with an unbuilt facility
g2 = mod.Game()
g2.start_new_game()
g2.dev.god_mode = True
g2.player.gold = 99999
quiet(g2)
s = g2.sites[0]
s.surveyed = True
g2.player.pos = s.pos.copy()
g2.found_colony(s)
g2.open_colony()
g2.draw(mod.screen)
g2._colony_open_detail(g2.colonies[0])
g2.colony_sel = "mining"
save(g2, "_case_detail_lv0.png")
