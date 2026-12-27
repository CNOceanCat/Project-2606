"""打捞点（原“遗迹”）回归测试（无头）。

用法：python tools/salvage_test.py
"""
import os
import random
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smoke_test import load_module

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
mod = load_module()
pygame = mod.pygame
mod.SAVE_FILE = os.path.join(ROOT, "_tmp_salvage_test_save.json")
g = mod.Game()
g.start_new_game()
g.dev.god_mode = True
g.player.resource_cargo = {"heavymachinery": 0}
g.ai_cores = {}
g.colony_items = []
g.player.owned_weapons = {}
g.logs = []

failures = []


def check(name, cond, detail=""):
    if not cond:
        failures.append("%s %s" % (name, detail))
        print("FAIL", name, detail)
    else:
        print("ok  ", name)


def main():
    sites = mod.SALVAGE_CFG["sites"]
    expect = {"detector", "survey_ship", "survey_mothership", "supply_small",
              "supply_large", "weapon_small", "weapon_large", "equip_small",
              "equip_large", "habitat", "mining_station", "research_station"}
    check("12 site types configured", set(sites) == expect, str(sorted(sites)))
    names = {s["name"] for s in sites.values()}
    check("site names present", "人之领-探测器" in names and "研究站" in names)

    # 随机类型权重
    random.seed(7)
    picked = {g._salvage_pick_type() for _ in range(200)}
    check("random type pick returns valid ids", picked <= expect and len(picked) >= 6,
          str(sorted(picked)))

    # 每个站点掷出一次以上战利品：所有条目都能解析为可展示条目
    random.seed(11)
    for tid, scfg in sites.items():
        for _ in range(40):
            entries = g._salvage_roll(tid)
            core_total = sum(e["count"] for e in entries if e["kind"] == "core")
            def reward_ok(e):
                if e["kind"] == "intel":
                    return e["reward"] is None
                rw = e["reward"]
                if rw is None:
                    return False
                if e["kind"] == "res":
                    return rw["kind"] == "resource" and rw["id"] == e["id"]
                return rw["kind"] == e["kind"] and rw["id"] == e["id"]
            check("%s roll valid" % tid,
                  all(e["count"] > 0 for e in entries)
                  and (scfg.get("core_max", 0) <= 0 or core_total <= scfg["core_max"])
                  and all(reward_ok(e) for e in entries),
                  str([(e["kind"], e["id"], e["count"]) for e in entries]))
            for e in entries:
                if e["reward"] is not None:
                    g.inv_icon(e["reward"], 30)
                    g.inv_detail(e["reward"])
                    g.inv_desc(e["reward"])

    # 重型机械加成
    g.player.resource_cargo = {"heavymachinery": 0}
    check("no heavy machinery -> 0 bonus", g._salvage_heavy_bonus() == 0.0)
    g.player.resource_cargo = {"heavymachinery": 25}
    check("25 heavy machinery -> +50%", abs(g._salvage_heavy_bonus() - 0.5) < 1e-6)
    g.player.resource_cargo = {"heavymachinery": 100}
    check("100 heavy machinery -> capped +150%", abs(g._salvage_heavy_bonus() - 1.5) < 1e-6)
    g.player.resource_cargo = {"heavymachinery": 999}
    check("bonus capped at 1.5", abs(g._salvage_heavy_bonus() - 1.5) < 1e-6)
    g.player.resource_cargo = {"heavymachinery": 0}

    # 打捞界面：选择、take selected、全部拿走
    g.player.resource_cargo = {}
    ruins_before = len(g.ruins)
    r = {"pos": g.player.pos.copy(), "t": 6.0, "type": "detector"}
    g.ruins.append(r)
    check("ruin added", len(g.ruins) == ruins_before + 1)
    g.open_salvage(r, [{"kind": "res", "id": "supplies", "name": "补给",
                        "count": 100, "reward": g._inv_resource_entry("supplies", 100)},
                       {"kind": "res", "id": "fuel", "name": "燃料",
                        "count": 50, "reward": g._inv_resource_entry("fuel", 50)}])
    check("salvage state opened", g.state == "salvage" and g.salvage is not None)
    g.draw(mod.screen)
    check("row rects drawn", len(g._salvage_row_rects) == 2, str(g._salvage_row_rects))
    rect = g._salvage_row_rects[0]
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1,
                                                               "pos": rect.center}))
    check("click selects row", g.salvage["selected"] == {0}, str(g.salvage["selected"]))
    panel, inner, list_rect, btns = g._salvage_layout()
    take_rect = [b[1] for b in btns if b[0] == "take"][0]
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1,
                                                               "pos": take_rect.center}))
    check("take selected grants resource",
          g.player.resource_cargo.get("supplies") == 100 and
          len(g.salvage["entries"]) == 1,
          str(g.player.resource_cargo))
    g._salvage_take_all()
    check("take all closes salvage", g.salvage is None and g.state == "playing")
    check("ruin looted removed", r.get("looted") and r not in g.ruins)
    check("all resources granted", g.player.resource_cargo.get("fuel") == 50,
          str(g.player.resource_cargo))

    # 关闭（不带走）仍会移除打捞点；勘探舰情报写入网络“档案”
    g.net_events.clear()
    g.ruins.clear()
    r = {"pos": g.player.pos.copy(), "t": 6.0, "type": "survey_ship"}
    g.ruins.append(r)
    g.open_salvage(r, [{"kind": "intel", "id": "intel", "name": "人之领-勘探母舰情报",
                        "count": 1, "reward": None},
                       {"kind": "res", "id": "supplies", "name": "补给",
                        "count": 10, "reward": g._inv_resource_entry("supplies", 10)}])
    g.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))
    check("esc closes salvage", g.state == "playing" and r.get("looted"))
    check("intel written to fleet log",
          any("人之领-勘探母舰" in e["text"] and e["tag"] == "档案"
              for e in g.net_events), str(g.net_events))
    check("intel text kept in logs",
          any("人之领-勘探母舰" in x for x in g.logs))

    # 蓝图带走后直接解锁科研，之后不再出现
    g.research_done.discard("bp_ballistics")
    g.open_salvage({"pos": g.player.pos.copy(), "t": 6.0, "type": "weapon_small"},
                   [{"kind": "blueprint", "id": "bp_ballistics", "name": "实弹武器蓝图",
                     "count": 1, "reward": g._salvage_entry("blueprint", "bp_ballistics", 1)}])
    g.draw(mod.screen)
    g._salvage_take_all()
    check("blueprint unlocks research", "bp_ballistics" in g.research_done)
    random.seed(3)
    seen = False
    for _ in range(300):
        for e in g._salvage_roll("research_station"):
            if e["kind"] == "blueprint" and e["id"] == "bp_ballistics":
                seen = True
    check("completed blueprint not rolled again", not seen)

    # AI 核心与殖民地物品发放到 Game 字段
    g.open_salvage({"pos": g.player.pos.copy(), "t": 6.0, "type": "equip_small"},
                   [{"kind": "core", "id": "gamma", "name": "伽马核心", "count": 2,
                     "reward": g._salvage_entry("core", "gamma", 2)},
                    {"kind": "item", "id": "mantle_bore", "name": "地幔钻机", "count": 1,
                     "reward": g._salvage_entry("item", "mantle_bore", 1)}])
    g._salvage_take_all()
    check("core & item granted", g.ai_cores.get("gamma") == 2 and
          "mantle_bore" in g.colony_items, "%s %s" % (g.ai_cores, g.colony_items))

    # 刷新与接近触发
    g.ruins.clear()
    g.ruin_timer = 0.0
    g.salvage = None
    g.state = "playing"
    g.update_ruins(0.01)
    check("site spawns with type", len(g.ruins) == 1 and
          g.ruins[0].get("type") in sites, str(g.ruins))
    st = g.ruins[0]["type"]
    g.ruins = [{"pos": g.player.pos.copy(), "t": 5.9, "type": st}]
    g.update_ruins(0.2)
    check("proximity opens salvage", g.state == "salvage" and g.salvage is not None,
          g.state)
    g.draw(mod.screen)
    g.ruins.clear()
    g.salvage = None
    g.state = "playing"

    # 世界层绘制所有站点类型
    g.ruins = [{"pos": g.player.pos + mod.Vector2(200 + 60 * i, 120),
                "t": 2.0, "type": tid}
               for i, tid in enumerate(sorted(sites))]
    g.draw_ruins(mod.screen, g.camera, 1.0, g.player)
    check("draw all site types", True)

    try:
        os.remove(mod.SAVE_FILE)
    except OSError:
        pass
    if failures:
        print("FAILED: %d" % len(failures))
        for f in failures:
            print(" -", f)
        return 1
    print("ALL SALVAGE CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
