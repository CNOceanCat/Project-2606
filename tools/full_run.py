"""全系统联跑：开启 SA / 核模块，快进到防御圈阶段，循环打开各界面并绘制。"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smoke_test import load_module  # noqa: E402


def main():
    mod = load_module()
    g = mod.Game()
    g.start_new_game()
    g.dev.god_mode = True
    g.modules["nuke"] = True
    g.modules["sa"] = True
    g.nuke_stock = {"tactical": 2, "strategic": 1, "emp": 1}
    g.player.gold = 20000
    g.read_move_input = lambda: mod.Vector2(0, 0)
    # 建一座殖民地，覆盖殖民地界面 / 巡逻队 / 围剿链路
    _site = min(g.sites, key=lambda s: s.pos.distance_to(g.player.pos))
    _site.surveyed = True
    g.player.pos = _site.pos.copy()
    g.found_colony(_site)
    g.player.pos = mod.Vector2(0, 0)
    g.camera = mod.Vector2(0, 0)
    dt = 1 / 60.0
    g.time = 290.0          # 直接快进到 CSG 前后
    g.next_csg_time = 300.0
    g.next_factory_time = 305.0
    g.next_supply_time = 310.0
    g.perimeter["deploy_timer"] = 1.0
    frames = int(240 / dt)
    for i in range(frames):
        g.update(dt)
        if i % 20 == 0:
            g.draw(mod.screen)
        if i == 600:
            g.open_shop(); g.draw(mod.screen); g.close_shop()
        if i == 900:
            g.open_refit(); g.draw(mod.screen); g.close_refit()
        if i == 1200:
            g.open_colony(); g.draw(mod.screen); g.close_colony()
        if i == 1800:
            g.try_arm_nuke()
            g.screen_to_world = lambda pos: g.player.pos.copy()
        if i == 2400:
            g.paused = True; g.draw(mod.screen); g.paused = False
    print("[full] ok time={:.0f}s enemies={} csgs={} perimeter_lv={} colonies={} colony_dev={} "
          "tracks={} radiation={}".format(
              g.time, len(g.enemies), len(g.csgs), g.perimeter["level"],
              len(g.colonies), max((c.dev for c in g.colonies), default=0),
              len(g.tracks), len(g.radiation)))


if __name__ == "__main__":
    main()
