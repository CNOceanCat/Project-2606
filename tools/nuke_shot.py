"""武库舰 / 地面防御系统 / 核弹抛物线 的目视检查截图。"""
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
    g.enemies.clear()

    c = mod.Colony(mod.Vector2(2200.0, 1800.0), "NUKETEST", [])
    c.facilities.update({"population": 3, "station": 2, "patrol": 3,
                         "heavy_industry": 3, "ground_defense": 3,
                         "farming": 2, "mining": 2, "refining": 1,
                         "spaceport": 2})
    g.colony_recompute_stats(c)
    c.hp = c.max_hp
    g.colonies.append(c)

    # 武库舰 + 巡逻队
    g.allies.clear()
    ars = mod.Ally(c.pos + mod.Vector2(-260, 420), "arsenal")
    ars.home = c.pos.copy(); ars.home_colony = c; ars.home_colony_uid = c.uid
    ars.fleet_id = 99; ars.fleet_kind = "large"
    ars.nuke_prep = 1.1
    g.allies.append(ars)
    for i, k in enumerate(("carrier", "cruiser", "destroyer", "frigate", "frigate")):
        a = mod.Ally(c.pos + mod.Vector2(120 + i * 90, 260 + (i % 2) * 70), k)
        a.home = c.pos.copy(); a.home_colony = c; a.home_colony_uid = c.uid
        a.fleet_id = 99; a.leader = ars
        g.allies.append(a)

    # 敌方核弹：一发中段、一发接近落点；友方核弹一发
    n1 = g.spawn_incoming_nuke("strategic", c.pos + mod.Vector2(-1250, -780),
                               c.pos + mod.Vector2(-120, 40), "enemy")
    n1["t"] = n1["total"] * 0.5
    n2 = g.spawn_incoming_nuke("tactical", c.pos + mod.Vector2(900, -900),
                               c.pos + mod.Vector2(180, -60), "enemy")
    n2["t"] = n2["total"] * 0.72
    n3 = g.spawn_incoming_nuke("tactical", ars.pos, c.pos + mod.Vector2(420, 260),
                               "ally")
    n3["t"] = n3["total"] * 0.35
    # 补出弹头拖尾（截图不跑完整 update，直接沿弹道采样）
    for n in (n1, n2, n3):
        prog = g.nuke_progress(n)
        n["trail"] = [g._nuke_curve_pt(n, max(0.0, prog - 0.012 * k))
                      for k in range(16, 0, -1)]

    # 空中单位：航母战斗群进入地面防御系统射程
    car = g.spawn_unit("carrier", c.pos + mod.Vector2(520, 180))
    cr = g.spawn_unit("cruiser", c.pos + mod.Vector2(600, 320))
    for e in (car, cr):
        if e is not None:
            e.has_player_info = True

    g.player.pos = c.pos + mod.Vector2(0, -1050)
    g.camera = c.pos.copy()
    g.player.camera_zoom = 0.85
    # 让地面防御系统打出拦截弹与防空弹
    for _ in range(4):
        g.update_colony(1.0 / 60.0)
    g.update_interceptors(1.0 / 60.0)
    g.draw(mod.screen)
    mod.pygame.image.save(mod.screen, os.path.join(OUT, "10_arsenal_nuke.png"))

    # 殖民地设施详情页（地面防御系统）
    g.player.camera_zoom = 1.0
    g.open_colony()
    g._colony_open_detail(c)
    g.colony_sel = "ground_defense"
    g.draw(mod.screen)
    mod.pygame.image.save(mod.screen, os.path.join(OUT, "10_colony_defense.png"))
    print("[nuke shots] ok ->", OUT)


if __name__ == "__main__":
    main()
