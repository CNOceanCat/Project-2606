import os, sys, traceback
os.environ.setdefault("SDL_VIDEODRIVER","dummy"); os.environ.setdefault("SDL_AUDIODRIVER","dummy"); os.environ.setdefault("PROJECT2606_HEADLESS","1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smoke_test import load_module
mod = load_module()
g = mod.Game(); g.start_new_game(); g.dev.god_mode=True; g.player.gold=99999
steps = []
def run(name, fn):
    try:
        fn(); g.draw(mod.screen); steps.append((name, "ok"))
    except Exception:
        steps.append((name, "FAIL")); traceback.print_exc()

run("menu", lambda: setattr(g, "state", "menu"))
run("explorer", lambda: (g.open_database(), g.draw(mod.screen)))
run("explorer_tree", lambda: (g.explorer_navigate("LORE"), g.draw(mod.screen)))
def _explorer_preview():
    g.explorer_sel = 0
    item = g.explorer_selected_item()
    g.explorer_activate_item(item)
    prev = g.explorer_preview_data()
    assert prev["blocks"], "Markdown 预览不应为空"
    g.draw(mod.screen)
run("explorer_preview", _explorer_preview)
def _explorer_json():
    g.explorer_navigate("")
    idx = next(i for i, it in enumerate(g.explorer_items) if it["name"].endswith(".json"))
    g.explorer_sel = idx
    prev = g.explorer_preview_data()
    assert prev["blocks"], "JSON 预览不应为空"
    g.draw(mod.screen)
run("explorer_json", _explorer_json)
run("explorer_close", lambda: g.close_database())
run("shop", lambda: g.open_shop())
run("shop_tab", lambda: [g.handle_event(mod.pygame.event.Event(mod.pygame.KEYDOWN, {"key": mod.pygame.K_e})) for _ in range(3)])
run("shop_buy", lambda: g.buy_selected_shop_item())
run("shop_close", lambda: g.close_shop())
run("refit", lambda: g.open_refit())
run("refit_close", lambda: g.close_refit())
run("colony", lambda: (g.open_colony(), g.draw(mod.screen)))
run("colony_sel", lambda: g.handle_event(mod.pygame.event.Event(mod.pygame.KEYDOWN, {"key": mod.pygame.K_DOWN})))
run("colony_close", lambda: g.close_colony())
# 建立一座殖民地后检查列表 / 详情 / 右键菜单的绘制路径
def _colony_detail():
    s = g.sites[0]
    s.surveyed = True
    g.player.pos = s.pos.copy()
    g.found_colony(s)
    g.open_colony()
    g.draw(mod.screen)
    g._colony_open_detail(g.colonies[0])
    g.draw(mod.screen)
    g.ai_cores = {"alpha": 1}
    g.colony_sel = "mining"
    g.colony_menu = {"fid": "mining", "pos": (400, 300),
                     "items": g._colony_menu_entries(g.colonies[0], "mining")}
    g.draw(mod.screen)
run("colony_detail", _colony_detail)
run("inventory", lambda: g.open_inventory())
run("inv_tab", lambda: [g.handle_event(mod.pygame.event.Event(mod.pygame.KEYDOWN, {"key": mod.pygame.K_RIGHT})) for _ in range(2)])
run("inv_close", lambda: g.close_inventory())
run("options", lambda: setattr(g, "state", "options"))
for name, st in steps: print(name, st)
