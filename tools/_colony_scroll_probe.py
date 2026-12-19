"""Probe keyboard auto-scroll for crowded colony lists."""
import copy
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smoke_test import load_module

mod = load_module()
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shots")

g = mod.Game()
g.start_new_game()
g.dev.god_mode = True
g.spawn_timer = 1e9
g.enemies.clear()
site = g.sites[0]
site.surveyed = True
g.player.pos = site.pos.copy()
g.player.gold = 999999
g.found_colony(site)
base = g.colonies[0]
for i in range(7):
    c = copy.deepcopy(base)
    c.uid = 900 + i
    c.name = f"测试殖民地{i + 1}"
    g.colonies.append(c)

g.open_colony()
g.draw(mod.screen)
assert len(g.colonies) == 8
g.colony_index = 7
g._colony_ensure_visible()
assert g.colony_list_scroll > 0, g.colony_list_scroll
g.draw(mod.screen)
mod.pygame.image.save(mod.screen, os.path.join(out, "_case_scroll_colony.png"))

g.colony_index = len(g.colonies) + len(g.sites) - 1
g._colony_ensure_visible()
assert g.colony_site_scroll > 0, g.colony_site_scroll
g.draw(mod.screen)
mod.pygame.image.save(mod.screen, os.path.join(out, "_case_scroll_site.png"))
print("scroll ok", g.colony_list_scroll, g.colony_site_scroll)
