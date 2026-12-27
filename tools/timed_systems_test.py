"""生产队列 / 雷达接触刷新 / 殖民地施工计时 / 控制台指令回归测试。

用法: python tools/timed_systems_test.py
"""
import atexit
import math
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smoke_test import load_module  # noqa: E402


def main():
    mod = load_module()
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    tpath = os.path.join(root, "_tmp_timed_systems_test_save.json")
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
    g.option_index = 1
    g.start_new_game()
    g.dev.god_mode = True
    g.enemies.clear()
    p = g.player
    p.gold = 10 ** 7

    # ---- 1. 装备 / 强化价格大幅提高 ----
    rail = next(it for it in mod.SHOP_CFG["items"] if it["id"] == "railgun_light")
    hp_up = next(it for it in mod.SHOP_CFG["items"] if it["id"] == "hp_up")
    old_rail = int(round(rail["price"] * 0.80))
    old_hp = int(round(hp_up["price"] * 0.80))
    assert g.item_price(rail) >= old_rail * 2
    assert g.item_price(hp_up) >= old_hp * 5
    print("[price] ok  railgun %d -> %d, 强化 %d -> %d" % (
        old_rail, g.item_price(rail), old_hp, g.item_price(hp_up)))

    # ---- 2. 生产队列：下单扣资源、先不生效、逐条计时 ----
    rail_idx = mod.SHOP_CFG["items"].index(rail)
    assert g.buy_item(rail_idx)
    assert not p.owned_weapons.get("railgun_light")
    assert len(g.production_queue) == 1
    first_total = g.production_queue[0]["total"]
    assert g.buy_item(rail_idx)
    assert p.owned_weapons.get("railgun_light", 0) == 0
    g.update_production(first_total - 0.01)
    assert not p.owned_weapons.get("railgun_light"), "未到时间不应完成"
    g.update_production(0.02)
    assert p.owned_weapons.get("railgun_light") == 1
    assert len(g.production_queue) == 1, "第二条订单应仍在队列中"
    g.finish_production()
    assert p.owned_weapons["railgun_light"] == 2

    hm = next(it for it in mod.SHOP_CFG["items"] if it["id"] == "hm_bulkhead")
    assert g.buy_item(mod.SHOP_CFG["items"].index(hm))
    assert g.item_maxed(hm), "排队中的船插应占住单次上限"
    assert not g.buy_item(mod.SHOP_CFG["items"].index(hm))
    g.finish_production()
    assert "hm_bulkhead" in p.owned_hullmods
    print("[queue] ok  sequential timing / pending max")

    # ---- 3. 雷达接触缓存：不实时跟随，按扫描周期更新 ----
    V = mod.Vector2
    radar = mod.EQUIP_CFG["radar"]
    p.radar_contacts.clear()
    p.radar_scan_timer = 0.0
    p.radar_angle = 0.0
    p.radar_phased = 0.0
    e = mod.Enemy(p.pos + V(300.0, 0.0), 30.0, 0.0, 12.0, (255, 0, 0), 0.0, 0.0,
                  kind="frigate")
    g.enemies.append(e)
    g.update_radar(0.05)
    assert e.id in p.radar_contacts
    seen0 = p.radar_contacts[e.id]["pos"].copy()
    e.pos += V(0.0, 100.0)
    g.update_radar(0.01)
    assert (p.radar_contacts[e.id]["pos"] - seen0).length() < 1e-6, \
        "扫描线未扫到时不应实时刷新位置"
    g.radar_force_refresh()
    assert (p.radar_contacts[e.id]["pos"] - e.pos).length() < 1e-6

    period = g.radar_refresh_period()
    expect = math.tau / (radar["sweep_speed"] * p.radar_sweep_mult)
    assert abs(period - expect) < 1e-6
    p.bump("radar_sweep_mult", mul=2.0)
    assert g.radar_refresh_period() < period, "转速提高应缩短刷新周期"
    p.bump("radar_sweep_mult", mul=0.5)
    p.radar_phased = 1.0
    assert g.radar_refresh_period() < period, "相控阵周期应更快"
    p.radar_phased = 0.0
    print("[radar] ok  stale contacts / scan period tied to sweep speed")

    # ---- 4. 殖民地施工：设施 / 开发升级都先排队，完成才生效 ----
    c = g.console._ensure_colony()
    c.hp = c.max_hp
    p.gold = 10 ** 7
    assert g.build_facility("mining", c)
    assert c.facilities["mining"] == 0, "下单后不应立即建成"
    secs = g.facility_construction_time("mining", c)
    g.update_colony_construction(secs * 0.5)
    assert c.facilities["mining"] == 0
    g.update_colony_construction(secs)
    assert c.facilities["mining"] == 1
    old_dev = c.dev
    assert g.upgrade_colony(c)
    assert c.dev == old_dev, "开发升级结算前不应立即生效"
    g.update_colony_construction(g.colony_development_time(c) + 0.01)
    assert c.dev == old_dev + 1
    print("[construct] ok  facility / development timed")

    # ---- 5. 控制台：生产 / 施工 / 雷达 / finish ----
    g.console.run_text("production add railgun_light 2")
    assert len(g.production_queue) >= 2
    g.console.run_text("finish production")
    assert not g.production_queue
    g.console.run_text("construct farming 1")
    assert c.facilities.get("farming", 0) == 0
    g.console.run_text("finish construction")
    assert c.facilities["farming"] == 1
    g.console.run_text("radar refresh")
    g.console.run_text("radar speed 2")
    assert abs(p.radar_sweep_mult - 2.0) < 1e-6
    print("[console] ok  production / construct / radar / finish")

    # ---- 6. 界面绘制与存读档 ----
    g.open_shop()
    g.draw(mod.screen)
    g.close_shop()
    g.open_colony()
    g._colony_open_detail(c)
    g.draw(mod.screen)
    g.close_colony()

    assert g.buy_item(rail_idx)
    assert g.build_facility("farming", c)
    q_rem = g.production_queue[0]["remaining"]
    j_rem = c.construction[0]["remaining"]
    g.state = "playing"
    assert g.save_game(silent=True)
    g2 = mod.Game()
    assert g2.load_game()
    assert abs(g2.production_queue[0]["remaining"] - q_rem) < 1e-6
    assert abs(g2.colonies[0].construction[0]["remaining"] - j_rem) < 1e-6
    print("[save] ok  queues restored")

    # ---- 7. 主菜单未开局/未读档时关窗口不能覆盖旧存档（敌人强度“刷新”根因）----
    import pygame  # noqa: E402
    g.time = 4321.0
    g.threat["level"] = 4
    g.learn["version"] = 77
    g._run_live = True
    g.state = "playing"
    assert g.save_game(silent=True)
    menu = mod.Game()                       # 全新菜单世界（time=0、threat=0）
    assert menu.state == "menu" and menu.time == 0.0
    assert not menu.save_game(silent=True), "未开局世界不应允许存档"
    assert not menu.handle_event(pygame.event.Event(pygame.QUIT))
    g3 = mod.Game()
    assert g3.load_game()
    assert abs(g3.time - 4321.0) < 1e-6, "主菜单关窗口把旧存档覆盖了"
    assert g3.threat["level"] == 4 and g3.learn["version"] == 77
    print("[save] ok  menu quit keeps existing save")
    print("ALL OK")


if __name__ == "__main__":
    main()
