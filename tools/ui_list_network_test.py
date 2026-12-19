"""殖民地列表 / 设施滚动 / 网络信息界面 / 右侧提示 / 商店价格 的回归测试。

用法: python tools/ui_list_network_test.py
"""
import atexit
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
    # 整轮测试都写临时存档，避免 close_colony/close_network 覆盖玩家真实存档
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    tpath = os.path.join(root, "_tmp_ui_network_test_save.json")
    orig_save = mod.SAVE_FILE
    mod.SAVE_FILE = tpath

    def cleanup():
        mod.SAVE_FILE = orig_save
        try:
            os.remove(tpath)
        except OSError:
            pass

    atexit.register(cleanup)
    g = mod.Game()
    g.start_new_game()
    g.dev.god_mode = True
    g.enemies.clear()

    # ---- 1. 生产物价提高（强化额外倍率）+ 近战整体移除 ----
    assert abs(mod.ECONOMY["buy"] - 1.60) < 1e-6, mod.ECONOMY
    assert abs(mod.ECONOMY["upgrade"] - 3.00) < 1e-6, mod.ECONOMY
    assert "近战" not in mod.SHOP_CFG["categories"]
    assert "近战" not in g.shop_categories()
    ids = {it["id"] for it in mod.SHOP_CFG["items"]}
    for mid in ("sword", "blade", "scythe", "melee_dmg", "melee_cd", "melee_range"):
        assert mid not in ids, mid
    assert not any(it.get("category") == "近战" for it in mod.SHOP_CFG["items"])
    assert "sword" not in mod.WEAPON_CFG and "sword" not in mod.WEAPON_SPEC
    assert not any(m.get("type") == "MELEE" for m in g.player.mounts)
    item = next(it for it in mod.SHOP_CFG["items"] if it["id"] == "railgun_light")
    expect = int(round(item["price"] * (item.get("growth", 1.0) ** 0)
                       * mod.ECONOMY["buy"]))
    assert g.item_price(item) == expect, (g.item_price(item), expect)
    up = next(it for it in mod.SHOP_CFG["items"] if it["id"] == "hp_up")
    expect_up = int(round(up["price"] * (up.get("growth", 1.0) ** 0)
                          * mod.ECONOMY["buy"] * mod.ECONOMY["upgrade"]))
    assert g.item_price(up) == expect_up
    assert g.item_price(up) >= int(round(up["price"] * 0.80 * 5)), \
        "装备 → 强化价格应大幅提高（至少旧价的 5 倍）"
    print("shop ok")

    # ---- 2. 殖民地单列列表 + 设施列表滚动 ----
    c = mod.Colony(mod.Vector2(2200.0, 1800.0), "TESTCOL", [])
    c.facilities.update({"population": 3, "station": 2})
    g.colony_recompute_stats(c)
    c.hp = c.max_hp
    g.colonies.append(c)
    g.open_colony()
    g.draw(mod.screen)
    assert len(g.colony_list_rects) == 1
    assert g.colony_list_rects[0][2].h == 88, g.colony_list_rects
    if g.colony_site_rects:
        assert g.colony_site_rects[0][2].h == 88
    g._colony_open_detail(c)
    g.draw(mod.screen)
    assert g.colony_fac_scroll_max > 0, g.colony_fac_scroll_max
    assert g.colony_fac_view_h > 0
    g.colony_sel = "dead_hand"
    g._colony_ensure_fac_visible()
    assert g.colony_fac_scroll > 0, g.colony_fac_scroll
    g.draw(mod.screen)
    # 滚轮向下滚动后，选中项仍可见
    g._handle_colony_event(pygame.event.Event(
        pygame.MOUSEWHEEL, x=0, y=-1,
        pos=pygame.mouse.get_pos() if hasattr(pygame.mouse, "get_pos") else (0, 0)))
    g.draw(mod.screen)
    g.close_colony()
    print("colony list/detail ok")

    # ---- 3. 网络信息界面：提示自动入分类 + 标签切换 ----
    g.state = "playing"
    g.net_events.clear()
    g.net_event_serial = 0
    g.net_unread = 0
    g.time = 100.0
    g.toast = "// 敌方核打击预警：拦截或规避"; g.toast_timer = 2.0
    g.toast = "// 已建立殖民地：TESTCOL"; g.toast_timer = 2.0
    g.toast = "// 购买成功：近防炮"; g.toast_timer = 2.0
    g.time = 120.0
    g.archive_toast = "档案解锁：最后手段"; g.archive_toast_timer = 2.0
    tags = [e["tag"] for e in g.net_events]
    assert tags == ["核战", "殖民地", "装备", "档案"], tags
    assert g.net_unread == 4, g.net_unread
    n = len(g.net_events)
    g.time = 120.2
    g.archive_toast = "档案解锁：最后手段"   # 1 秒内同文本去重
    assert len(g.net_events) == n
    # U 键打开
    g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_u))
    assert g.state == "network", g.state
    assert g.net_unread == 0
    g.draw(mod.screen)
    g._handle_network_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT))
    assert g.NET_TAB_ORDER[g.net_tab] == "核战", g.net_tab
    evs, tab = g.network_filtered()
    assert tab == "核战" and evs and all(e["tag"] == "核战" for e in evs)
    g.draw(mod.screen)
    g._handle_network_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert g.state == "playing", g.state
    print("network ok")

    # ---- 4. 右侧提示绘制路径 ----
    g.toast = "// 测试提示"; g.toast_timer = 1.5
    g.archive_toast = "档案解锁：测试"; g.archive_toast_timer = 1.5
    g.draw(mod.screen)
    g._draw_right_toast(mod.screen, "// 测试提示", 0.0, 600, (255, 255, 255), (255, 255, 255))
    print("toast ok")

    # ---- 5. 网络事件随存档往返 ----
    g.state = "playing"
    saved_n = len(g.net_events)
    assert g.save_game(silent=True)
    g.net_events.clear()
    g.net_event_serial = 0
    assert g.load_game()
    assert len(g.net_events) == saved_n, (len(g.net_events), saved_n)
    assert g.net_event_serial >= saved_n
    assert any(e["tag"] == "档案" for e in g.net_events)
    print("save/load ok")

    print("ALL OK")


if __name__ == "__main__":
    main()
