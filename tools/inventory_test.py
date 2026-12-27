"""网格背包回归测试（无头）。

用法：python tools/inventory_test.py
"""
import os
import sys
import traceback

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smoke_test import load_module

mod = load_module()
pygame = mod.pygame
g = mod.Game()
g.start_new_game()
g.player.gold = 10000
g.player.owned_weapons = {"railgun_light": 3, "hmg": 2}
g.player.owned_hullmods = ["hm_heavy_armor", "hm_aux_thruster"]
g.player.hullmods = ["hm_heavy_armor"]
g.ai_cores = {"alpha": 1, "gamma": 2}
g.colony_items = ["mantle_bore"]
g.nuke_stock = {"tactical": 2, "strategic": 1}
g.dev.god_mode = True

failures = []

def check(name, cond, detail=""):
    if not cond:
        failures.append("%s %s" % (name, detail))
        print("FAIL", name, detail)
    else:
        print("ok  ", name)

def key(k):
    g.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": k}))

def draw():
    g.draw(mod.screen)

def cell_center(uid, entries=None):
    idx, entry = g.inv_entry_by_uid(uid, g.inv_entries() if entries is None else entries)
    if entries is None:
        g.draw(mod.screen)
    for i, ruid, rect in g.inv_rects:
        if ruid == uid:
            return rect.center
    raise AssertionError("cell not visible: " + uid)

def main():
    g.open_inventory()
    check("open", g.state == "inventory")
    draw()
    entries = g.inv_entries()
    check("all tab stacks", len(entries) == 7, "got %d" % len(entries))
    check("hullmods not treated as items",
          all(e["kind"] != "hullmod" for e in entries) and
          all("hullmod" != tab for tab, _ in g.INV_TABS))
    check("six tabs", len(g.INV_TABS) == 6)
    check("resource tab last", g.INV_TABS[-1][0] == "resource")
    check("no capacity limit", all("cap" not in e for e in entries))
    check("grid cols", g.INV_GRID_COLS == 10)

    # 页签切换
    key(pygame.K_2)
    check("weapon tab", g.INV_TABS[g.inv_tab][0] == "weapon")
    key(pygame.K_5)
    check("nuke tab", g.INV_TABS[g.inv_tab][0] == "nuke")
    g.inv_set_tab(0)
    draw()

    # 右键菜单 -> 出售 1
    rail_uid = "weapon:railgun_light"
    pos = cell_center(rail_uid)
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                                      {"button": 3, "pos": pos}))
    check("context menu open", bool(g.inv_menu), str(g.inv_menu))
    draw()
    gold0 = g.player.gold
    g.inv_menu_execute("sell1")
    check("sell refunds gold", g.player.gold > gold0,
          "%d -> %d" % (gold0, g.player.gold))
    check("sell count decremented", g.player.owned_weapons.get("railgun_light") == 2)

    # 船插不是物品：不出现在背包，也不受背包操作影响
    hm_before = list(g.player.owned_hullmods)
    check("hullmods hidden from inventory",
          not any(e["uid"].startswith("hullmod:") for e in g.inv_entries()))
    g.draw(mod.screen)
    check("hullmods untouched",
          g.player.owned_hullmods == hm_before and
          g.player.hullmods == ["hm_heavy_armor"])

    # 拖拽到出售区
    g.inv_menu = None
    g.draw(mod.screen)
    pos = cell_center(rail_uid)
    gold0 = g.player.gold
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                                      {"button": 1, "pos": pos}))
    g.handle_event(pygame.event.Event(pygame.MOUSEMOTION,
                                      {"pos": (g.inv_drop_rect.centerx,
                                               g.inv_drop_rect.centery - 30),
                                       "rel": (10, 10), "buttons": (1, 0, 0)}))
    draw()
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP,
                                      {"button": 1, "pos": g.inv_drop_rect.center}))
    check("drag sell asks confirm for stack", bool(g.inv_confirm), str(g.inv_confirm))
    g.inv_do_confirm()
    check("drag sell refunds gold", g.player.gold > gold0,
          "%d -> %d" % (gold0, g.player.gold))
    check("drag sell cleared stack", rail_uid not in
          [e["uid"] for e in g.inv_entries()])

    # 排序
    g.inv_set_sort("name")
    g.draw(mod.screen)
    g.inv_set_sort("count")
    draw()
    g.inv_set_sort("value")
    draw()
    g.inv_set_sort("category")

    # 大量物品滚动
    g.player.owned_weapons = {k: 1 for k in
                              list(mod.WEAPON_SPEC.keys()) + list(mod.LPC_SPEC.keys())}
    g.inv_set_tab(0)
    g.draw(mod.screen)
    check("overflow has scrollbar", g.inv_scroll_thumb_rect.height > 0)
    g.inv_scroll = 0
    g.draw(mod.screen)
    first = g.inv_rects[0][1]
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                                      {"button": 1, "pos": g.inv_grid_rect.center}))
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP,
                                      {"button": 1, "pos": g.inv_grid_rect.center}))
    key(pygame.K_PAGEDOWN)
    draw()
    check("pagedown scrolls", g.inv_scroll > 0)
    check("viewport rows", len(g.inv_rects) <= 60)
    g.inv_scroll = 0

    # 核武页签
    g.inv_set_tab(4)
    draw()
    check("nuke entries", len(g.inv_entries()) == 2, str(len(g.inv_entries())))

    # 菜单 / 排序菜单 / 确认条绘制
    g.inv_set_tab(0)
    g.inv_set_sort("name")
    g.inv_sort_menu = True
    draw()
    g.inv_sort_menu = False
    tgt = g.inv_entries()[0]
    g.inv_request_discard(tgt, 99) if tgt["count"] > 1 else None
    draw()
    g.inv_confirm = None
    draw()

    # 关闭
    key(pygame.K_ESCAPE)
    check("close", g.state == "playing")
    print("inventory_test:", "OK" if not failures else "%d FAILED" % len(failures))

if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        failures.append("exception")
    sys.exit(1 if failures else 0)
