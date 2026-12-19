"""Headless interaction probe for the rebuilt colony UI."""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smoke_test import load_module

mod = load_module()
g = mod.Game()
g.start_new_game()
g.dev.god_mode = True
g.player.gold = 999999
g.spawn_timer = 1e9
g.next_boss_time = 1e9
g.next_awacs_time = 1e9
g.next_csg_time = 1e9
g.next_factory_time = 1e9
g.enemies.clear()

seed_site = g.sites[0]
seed_site.surveyed = True
g.player.pos = seed_site.pos.copy()
assert g.found_colony(seed_site), "seed colony failed"


def click(pos, button=1):
    g.handle_event(mod.pygame.event.Event(mod.pygame.MOUSEBUTTONDOWN,
                                          {"pos": pos, "button": button}))


def wheel(y):
    g.handle_event(mod.pygame.event.Event(mod.pygame.MOUSEWHEEL, {"y": y, "x": 0}))


g.open_colony()
g.draw(mod.screen)
assert g.colony_view == "list"
assert g.colony_list_rects, "no colony cards drawn"
kind, uid, rect = g.colony_list_rects[0]
click(rect.center)
g.draw(mod.screen)
assert g.colony_view == "detail", g.colony_view
print("[click] list -> detail ok  {}".format(uid))

fid, frect = g.colony_rects[0]
click(frect.center)
g.draw(mod.screen)
assert g.colony_sel == fid, (g.colony_sel, fid)
print("[click] facility row ok  {}".format(fid))

click(g.colony_manage_rect.center)
g.draw(mod.screen)
assert g.colony_menu, "manage menu not opened"
g.handle_event(mod.pygame.event.Event(mod.pygame.KEYDOWN, {"key": mod.pygame.K_ESCAPE}))
g.draw(mod.screen)
assert not g.colony_menu
print("[click] manage menu open/close ok")

click(g.colony_back_rect.center)
g.draw(mod.screen)
assert g.colony_view == "list"
print("[click] detail -> list ok")

# select a surveyed site, then click its build button
site = g.sites[0]
site.surveyed = True
g.player.pos = site.pos.copy()
g.draw(mod.screen)
site_rect = next(r for k, u, r in g.colony_site_rects if u == site.uid)
click(site_rect.center)
g.draw(mod.screen)
assert g.colony_index == next(i for i, e in enumerate(g.colony_list_entries())
                              if e == ("site", site.uid))
assert g.colony_found_rect.width, "build button missing on selected surveyed site"
before = len(g.colonies)
click(g.colony_found_rect.center)
g.draw(mod.screen)
assert len(g.colonies) == before + 1, "site build click failed"
print("[click] site select + build ok  colonies={}".format(len(g.colonies)))

# wheel scroll on both columns (no crash, values clamped)
wheel(-3)
wheel(3)
g.draw(mod.screen)
print("[wheel] list scroll ok  {} / {}".format(g.colony_list_scroll,
                                               g.colony_site_scroll))
print("all interaction probes ok")
