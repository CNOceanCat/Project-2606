"""Project 2606 无头回归测试。

用法：
    python tools/smoke_test.py [--seconds 600] [--no-draw]

以 dummy 视频驱动加载游戏模块，创建 Game 并以固定步长推进模拟，
周期性绘制一帧以覆盖绘制路径。任何异常都会以非零码退出。
"""
import argparse
import importlib.util
import math
import os
import random
import sys
import traceback

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME_FILE = os.path.join(ROOT, "Project 2606 ver.0.1.py")


def load_module():
    spec = importlib.util.spec_from_file_location("project2606", GAME_FILE)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["project2606"] = mod
    spec.loader.exec_module(mod)
    return mod


def run(seconds=600, draw=True, seed=2606):
    random.seed(seed)
    mod = load_module()
    game = mod.Game()
    game.start_new_game()
    game.dev.god_mode = True          # 长时仿真不被击杀打断

    dt = 1.0 / 60.0
    frames = int(seconds / dt)
    phase = 0.0

    def fake_input():
        # 绕圈机动 + 间歇冲刺，覆盖加速/转向/漂移逻辑
        t = game.time
        a = t * 0.55
        v = mod.Vector2(math.cos(a), math.sin(a))
        if int(t / 7) % 2 == 1:
            v = -v
        return v

    game.read_move_input = fake_input

    stats = {"max_enemies": 0, "max_projectiles": 0, "criticals": []}
    for i in range(frames):
        game.update(dt)
        stats["max_enemies"] = max(stats["max_enemies"], len(game.enemies))
        stats["max_projectiles"] = max(stats["max_projectiles"], len(game.projectiles))
        phase += dt
        if draw and i % 30 == 0:
            game.draw(mod.screen)
        if i % 600 == 0:
            # 周期性打开/关闭商店，覆盖 UI 状态机
            if game.state == "playing":
                game.open_shop()
            elif game.state == "shop":
                game.close_shop()

    print("[smoke] ok  frames={}  time={:.1f}s  enemies_max={}  proj_max={}  kills={}  gold={}".format(
        frames, game.time, stats["max_enemies"], stats["max_projectiles"],
        game.kills, game.player.gold))
    return game


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=600.0)
    ap.add_argument("--no-draw", action="store_true")
    args = ap.parse_args()
    try:
        run(args.seconds, draw=not args.no_draw)
    except Exception:
        traceback.print_exc()
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
