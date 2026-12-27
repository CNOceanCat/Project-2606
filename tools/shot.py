"""生成截图用于目视检查（dummy 驱动，pygame.image.save 输出 PNG）。"""
import os
import sys
import math

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smoke_test import load_module  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shots")


def main():
    os.makedirs(OUT, exist_ok=True)
    mod = load_module()
    g = mod.Game()
    g.start_new_game()
    g.dev.god_mode = True
    g.modules["nuke"] = True
    g.modules["sa"] = False
    g.nuke_stock = {"tactical": 2, "strategic": 1}
    g.player.gold = 9000
    g.read_move_input = lambda: mod.Vector2(0, 0)

    # 给玩家装一套装备
    p = g.player
    for kind in ("railgun_light", "hmg"):
        p.owned_weapons[kind] = 1
    p.mounts[0]["occupied"] = "railgun_light"
    p.mounts[1]["occupied"] = "hmg"
    p.cannon_pierce = 3
    p.recalc_op()
    p.rebuild_weapons_from_mounts()
    p.thrust_level = 0.8
    p.velocity = mod.Vector2(180, -60)
    p.facing = mod.Vector2(0.9, -0.3)

    # 一批敌人：CSG + 防御圈单位 + 常规
    center = p.pos + mod.Vector2(520, -260)
    fid = g.new_fleet("csg", center)
    carrier = g.spawn_unit("carrier", center, fid, anchor=center)
    g.spawn_unit("cruiser", center + mod.Vector2(-260, 200), fid, anchor=center)
    g.spawn_unit("destroyer", center + mod.Vector2(220, 180), fid, anchor=center)
    g.spawn_unit("frigate", center + mod.Vector2(-160, -140), fid, anchor=center)
    g.spawn_unit("fighter", center + mod.Vector2(120, -80), fid, anchor=center, home=carrier)
    g.spawn_unit("strike", center + mod.Vector2(-60, 60), fid, anchor=center, home=carrier)
    g.spawn_unit("artillery", p.pos + mod.Vector2(-420, 320))
    g.spawn_unit("supply_center", p.pos + mod.Vector2(360, 380))
    g.spawn_unit("mobile_factory", p.pos + mod.Vector2(-520, -420))
    g.spawn_unit("awacs", p.pos + mod.Vector2(300, -420))
    g.spawn_for_fight = None
    for e in g.enemies:
        e.has_player_info = True
    for i in range(6):
        ang = i * 1.05
        e = g.spawn_unit("s300" if i == 0 else "phalanx",
                         p.pos + mod.Vector2(math.cos(ang), math.sin(ang)) * 300)
        e.has_player_info = True
    # 几发子弹与粒子
    for i in range(6):
        g.projectiles.append(mod.Projectile(
            p.pos + mod.Vector2(i * 40, 20), mod.Vector2(700, -120), 10, 2,
            color=(255, 220, 120), radius=3, shape="line", bullet_size=(14, 4)))
    g.spawn_particles(p.pos + mod.Vector2(120, 0), (255, 180, 90), 20, speed=200)
    g.ruins = [{"pos": p.pos + mod.Vector2(260, 120), "t": 2.0, "type": "detector"}]
    g.shake = 0
    g.draw(mod.screen)
    mod.pygame.image.save(mod.screen, os.path.join(OUT, "01_combat.png"))

    # 近景：推进中的母舰（检查尾焰 / 舰体 / 护盾）
    p.melee_weapons = []
    g.player.camera_zoom = 2.4
    g.read_move_input = lambda: mod.Vector2(1.0, 0.15)
    for _ in range(90):
        g.update(1 / 60.0)
    g.draw(mod.screen)
    mod.pygame.image.save(mod.screen, os.path.join(OUT, "07_ship_zoom.png"))
    g.player.camera_zoom = 1.0
    g.read_move_input = lambda: mod.Vector2(0, 0)

    # 核爆
    g.detonate_nuke("tactical", p.pos + mod.Vector2(280, 0))
    for _ in range(12):
        g.update_nukes(1 / 60.0)
    g.draw(mod.screen)
    mod.pygame.image.save(mod.screen, os.path.join(OUT, "02_nuke.png"))

    # 装配界面
    p.owned_weapons = {"railgun_light": 2, "hmg": 1, "cannon": 1}
    p.owned_hullmods = ["hm_bulkhead", "hm_heavy_armor", "hm_autoloader"]
    p.hullmods = ["hm_heavy_armor"]
    p.recalc_op()
    p.recompute_stats()
    g.open_refit()
    g.refit_sel = 2
    g.draw(mod.screen)
    mod.pygame.image.save(mod.screen, os.path.join(OUT, "03_refit.png"))
    g.close_refit()

    # 殖民地 2.0：先建立两座殖民地，再截世界层 / 列表 / 详情 / 设施菜单
    g.radiation.clear(); g.blasts.clear(); g.incoming_nukes.clear()
    g.world_events.clear(); g.ruins.clear()
    g.player.gold = 999999
    g.ai_cores = {"alpha": 1, "gamma": 2}
    g.colony_items = ["mantle_bore", "catalyst_core", "fullerene_spool"]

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
    site_b = min(g.sites, key=lambda s: s.pos.distance_to(ca.pos))
    cb = _found(site_b, 3, ("farming", "mining", "refining", "spaceport",
                            "light_industry", "patrol"), 520)
    g.recompute_colony_links()
    g.enemies.clear()
    # 镜头对准人口较多的那座殖民地，便于看清产业外景；玩家挪远避免雷达环压住工地
    g.player.pos = ca.pos + mod.Vector2(0, -1500)
    g.player.camera_zoom = 1.0
    g.camera = ca.pos.copy()
    g.draw(mod.screen)
    mod.pygame.image.save(mod.screen, os.path.join(OUT, "04_colony_world.png"))

    g.open_colony()
    g.draw(mod.screen)
    mod.pygame.image.save(mod.screen, os.path.join(OUT, "04_colony_list.png"))

    g._colony_open_detail(ca)
    g.colony_sel = "farming"
    g.draw(mod.screen)
    mod.pygame.image.save(mod.screen, os.path.join(OUT, "04_colony.png"))

    g.colony_menu = {"fid": "farming", "pos": (700, 300),
                     "items": g._colony_menu_entries(ca, "farming")}
    g.draw(mod.screen)
    mod.pygame.image.save(mod.screen, os.path.join(OUT, "04_colony_menu.png"))
    g.colony_menu = None

    # 殖民地背包：资源从殖民地界面移出，与玩家背包双向互动
    g.player.resource_cargo = {"food": 18, "fuel": 42, "ore": 7,
                               "rare": 3, "goods": 9}
    g.handle_event(mod.pygame.event.Event(mod.pygame.KEYDOWN,
                                          {"key": mod.pygame.K_b}))
    g.colony_cargo_sel = ("player", "resource:food")
    g.draw(mod.screen)
    mod.pygame.image.save(mod.screen,
                          os.path.join(OUT, "04_colony_cargo.png"))
    g.handle_event(mod.pygame.event.Event(mod.pygame.KEYDOWN,
                                          {"key": mod.pygame.K_ESCAPE}))
    g.close_colony()
    g.player.camera_zoom = 1.0

    # 网格背包：总览 / 右键菜单 / 拖拽出售 / 核武页签
    g.open_inventory()
    g.draw(mod.screen)
    idx, entry = g.inv_entry_by_uid("weapon:railgun_light")
    if entry is not None:
        g.inv_sel = idx
        g.draw(mod.screen)
        mod.pygame.image.save(mod.screen, os.path.join(OUT, "10_inventory.png"))
        rect = next(r for _i, uid, r in g.inv_rects
                    if uid == "weapon:railgun_light")
        g.inv_menu = {"uid": entry["uid"], "pos": rect.center,
                      "items": g.inv_build_menu(entry), "sel": 0}
        g.draw(mod.screen)
        mod.pygame.image.save(mod.screen,
                              os.path.join(OUT, "10_inventory_menu.png"))
        g.inv_menu = None
        g.inv_drag = {"uid": entry["uid"], "start": rect.center,
                      "pos": g.inv_drop_rect.center, "active": True}
        g.draw(mod.screen)
        mod.pygame.image.save(mod.screen,
                              os.path.join(OUT, "10_inventory_drag.png"))
        g.inv_drag = None
    g.inv_set_tab(4)
    g.draw(mod.screen)
    mod.pygame.image.save(mod.screen, os.path.join(OUT, "10_inventory_nuke.png"))
    g.close_inventory()

    # 商店 - 改装页
    g.open_shop()
    g.shop_page = 6
    g.draw(mod.screen)
    mod.pygame.image.save(mod.screen, os.path.join(OUT, "05_shop_mods.png"))
    g.close_shop()

    # 设置页
    g.state = "menu"
    g.show_options = True
    g.draw(mod.screen)
    mod.pygame.image.save(mod.screen, os.path.join(OUT, "06_options.png"))

    # 主菜单
    g.show_options = False
    g.menu_t = 2.4
    g.draw(mod.screen)
    mod.pygame.image.save(mod.screen, os.path.join(OUT, "08_menu.png"))

    # 数据库（数据资源管理器）
    g.open_database()
    g.explorer_navigate("LORE")
    g.explorer_sel = 0
    g.explorer_activate_item()
    g.draw(mod.screen)
    mod.pygame.image.save(mod.screen, os.path.join(OUT, "09_database.png"))

    print("[shots] ok ->", OUT)


if __name__ == "__main__":
    # 截图流程会触发若干自动存档；结束后恢复玩家原存档
    _save_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                              "savegame_v10.json")
    _backup = None
    if os.path.exists(_save_path):
        with open(_save_path, "rb") as _f:
            _backup = _f.read()
    try:
        main()
    finally:
        if _backup is not None:
            with open(_save_path, "wb") as _f:
                _f.write(_backup)
        elif os.path.exists(_save_path):
            try:
                os.remove(_save_path)
            except OSError:
                pass
