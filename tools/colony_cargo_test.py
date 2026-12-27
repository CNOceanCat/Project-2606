"""殖民地背包与玩家背包互通回归测试（无头）。

用法：python tools/colony_cargo_test.py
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
g.player.gold = 100000
g.dev.god_mode = True
g.player.resource_cargo = {"food": 30, "goods": 4, "fuel": 5}
g.player.owned_weapons = {"railgun_light": 1}
g.ai_cores = {"alpha": 1}
g.colony_items = ["mantle_bore"]
g.nuke_stock = {"tactical": 1}

failures = []


def check(name, cond, detail=""):
    if not cond:
        failures.append("%s %s" % (name, detail))
        print("FAIL", name, detail)
    else:
        print("ok  ", name)


def make_colony():
    site = min(g.sites, key=lambda s: s.pos.distance_to(g.player.pos))
    site.surveyed = True
    g.player.pos = site.pos.copy()
    g.found_colony(site)
    c = g.colonies[-1]
    c.stock["food"] = 120.0
    c.stock["goods"] = 40.0
    c.stock["fuel"] = 8.0
    return c


def main():
    c = make_colony()
    g.open_colony()
    g._colony_open_detail(c)
    g.draw(mod.screen)
    check("detail has cargo button", g.colony_cargo_btn_rect.width > 0)
    g.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_b}))
    check("B opens cargo", g.colony_view == "cargo")
    g.draw(mod.screen)
    ce = g.colony_cargo_entries("colony", c)
    pe = g.colony_cargo_entries("player", c)
    check("colony entries are resources", len(ce) >= 3 and
          all(e["kind"] == "resource" for e in ce), str([e["name"] for e in ce]))
    check("initial stocks exposed in colony backpack",
          {"food", "goods", "fuel"}.issubset({e["id"] for e in ce}))
    check("player entries include resources/weapon/core/item/nuke",
          any(e["kind"] == "resource" for e in pe) and
          any(e["kind"] == "weapon" for e in pe) and
          any(e["kind"] == "core" for e in pe) and
          any(e["kind"] == "item" for e in pe) and
          any(e["kind"] == "nuke" for e in pe))
    check("grids rendered", bool(g.colony_cargo_rects) and
          bool(g.colony_cargo_grids))
    g.colony_cargo_sel = ("player", "resource:food")
    g.draw(mod.screen)
    check("detail actions rendered for resource",
          bool(g.colony_cargo_action_rects))

    # 存入 1 与全部存入
    g.colony_cargo_sel = ("player", "resource:food")
    g._colony_cargo_run_action("deposit1", c)
    check("deposit 1", int(c.stock["food"]) == 121 and
          g.player.resource_cargo.get("food") == 29,
          "%s %s" % (c.stock["food"], g.player.resource_cargo.get("food")))
    g.colony_cargo_sel = ("player", "resource:fuel")
    g._colony_cargo_run_action("deposit_all", c)
    check("deposit all", int(c.stock["fuel"]) == 13 and
          "fuel" not in g.player.resource_cargo,
          "%s %s" % (c.stock["fuel"], g.player.resource_cargo))
    check("source stack emptied -> selection moved to colony",
          g.colony_cargo_sel == ("colony", "resource:fuel"),
          str(g.colony_cargo_sel))

    # 取出 1 与全部取出
    g.colony_cargo_sel = ("colony", "resource:goods")
    g._colony_cargo_run_action("withdraw1", c)
    check("withdraw 1", int(c.stock["goods"]) == 39 and
          g.player.resource_cargo.get("goods") == 5)
    g._colony_cargo_run_action("withdraw_all", c)
    check("withdraw all", int(c.stock["goods"]) == 0 and
          g.player.resource_cargo.get("goods") == 44)
    check("empty colony stack removed",
          "resource:goods" not in [e["uid"] for e in
                                    g.colony_cargo_entries("colony", c)])

    # 容量上限
    c.stock["food"] = float(mod.COLONY_CFG["stock_cap"] - 2)
    g.player.resource_cargo["food"] = 9
    moved = g.colony_cargo_transfer("player", "food", None, c)
    check("deposit respects stock cap", moved == 2 and
          g.player.resource_cargo.get("food") == 7 and
          abs(c.stock["food"] - mod.COLONY_CFG["stock_cap"]) < 1e-6,
          "%s %s" % (moved, c.stock["food"]))
    check("non-resource rejected", g.colony_cargo_transfer("player", "tactical", 1, c) == 0)

    # 页签与排序
    g._colony_cargo_set_tab(1)
    g.draw(mod.screen)
    check("resource tab", all(e["kind"] == "resource" for e in
                              g.colony_cargo_entries("player", c) +
                              g.colony_cargo_entries("colony", c)))
    g._colony_cargo_set_tab(2)
    g.draw(mod.screen)
    check("weapon tab colony empty", g.colony_cargo_entries("colony", c) == [])
    check("weapon tab player has weapons", any(
        e["kind"] == "weapon" for e in g.colony_cargo_entries("player", c)))
    g._colony_cargo_set_tab(3)
    g.draw(mod.screen)
    check("other tab player has item/core/nuke", any(
        e["kind"] in ("core", "item", "nuke") for e in
        g.colony_cargo_entries("player", c)))
    old = g.colony_cargo["sort"]
    g._colony_cargo_cycle_sort()
    g.draw(mod.screen)
    check("sort cycles", g.colony_cargo["sort"] != old)

    # 返回与关闭
    g.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))
    check("ESC returns to detail", g.colony_view == "detail")
    g.close_colony()
    check("colony closed", g.state == "playing")

    # 腾出食物库存空间，后续测试"全部存入"
    c.stock["food"] = 10.0

    # 玩家背包打开殖民地背包
    g.open_inventory()
    g.draw(mod.screen)
    check("inventory has resource tab", any(t == "resource" for t, _ in g.INV_TABS))
    player_res = [e for e in g.inv_entries() if e["kind"] == "resource"]
    check("inventory resource entries", any(e["id"] == "food" for e in player_res))
    check("resources not sellable", all(not e["sellable"] for e in player_res))
    g.close_inventory()
    ok = g.open_colony_cargo(focus_rid="food")
    check("open cargo from inventory", ok and g.state == "colony" and
          g.colony_view == "cargo" and g.colony_cargo["tab"] == "resource")
    g.draw(mod.screen)
    check("focused resource selected", g.colony_cargo_sel is not None and
          g.colony_cargo_sel[1] == "resource:food", str(g.colony_cargo_sel))

    # 玩家资源随存档保存
    d = g.player.to_dict()
    p2 = mod.Player((0, 0))
    p2.from_dict(d)
    check("resource cargo saved", p2.resource_cargo.get("food") ==
          g.player.resource_cargo.get("food"))

    # 右键菜单"全部存入最近殖民地"
    g.open_inventory()
    g.draw(mod.screen)
    g.inv_set_tab(5)
    g.draw(mod.screen)
    entries = g.inv_entries()
    check("resource tab lists player resources", len(entries) > 0)
    food = next(e for e in entries if e["id"] == "food")
    menu = g.inv_build_menu(food)
    check("resource menu has deposit all", any(
        m["key"] == "deposit_all" for m in menu))
    before = g.player.resource_cargo.get("food", 0)
    g._inv_deposit_resource_all("food")
    check("deposit all from inventory", g.player.resource_cargo.get("food", 0) < before)

    print("colony_cargo_test:", "OK" if not failures else "%d FAILED" % len(failures))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        failures.append("exception")
    sys.exit(1 if failures else 0)
