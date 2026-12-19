"""难度探针：不用上帝模式，跑一个只会绕圈的新手 bot，看能活多久。"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smoke_test import load_module  # noqa: E402


def run(seed=2606, seconds=900):
    mod = load_module()
    import random
    random.seed(seed)
    g = mod.Game()
    g.option_index = 1            # 普通
    g.start_new_game()
    dt = 1 / 60.0

    def bot():
        t = g.time
        a = t * 0.5
        v = mod.Vector2(math.cos(a), math.sin(a))
        if int(t / 6) % 2:
            v = -v
        return v

    import math
    g.read_move_input = bot
    peak = 0
    min_hp = 1.0
    while g.state == "playing" and g.time < seconds:
        g.update(dt)
        peak = max(peak, len(g.enemies))
        min_hp = min(min_hp, g.player.hp / max(1.0, g.player.max_hp))
    return {
        "alive": g.state == "playing",
        "time": g.time,
        "kills": g.kills,
        "peak_enemies": peak,
        "hp": g.player.hp,
        "max_hp": g.player.max_hp,
        "min_hp": min_hp,
        "gold": g.player.gold,
    }


if __name__ == "__main__":
    r = run()
    print("[probe] alive={alive} time={time:.0f}s kills={kills} peak={peak_enemies} "
          "hp={hp:.0f}/{max_hp:.0f} min_hp={min_hp:.2f} gold={gold}".format(**r))
