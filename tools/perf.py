import os, sys, time
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smoke_test import load_module

mod = load_module()
g = mod.Game(); g.start_new_game(); g.dev.god_mode = True
g.read_move_input = lambda: mod.Vector2(0, 0)
for _ in range(600):
    g.update(1 / 60)

# 压力场景：200 个体系单位
kinds = ["fighter", "strike", "frigate", "destroyer", "artillery", "phalanx", "s300"]
for i in range(200):
    k = kinds[i % len(kinds)]
    g.spawn_unit(k, g.player.pos + mod.Vector2((i % 20) * 90 - 900, (i // 20) * 70 - 350))
    g.enemies[-1].has_player_info = True

n = 200
t0 = time.perf_counter()
for _ in range(n):
    g.draw(mod.screen)
dt = (time.perf_counter() - t0) / n
print("draw avg %.2f ms  (enemies=%d, crt=%s)" % (dt * 1000, len(g.enemies), g.crt))
g.crt = False
t0 = time.perf_counter()
for _ in range(n):
    g.draw(mod.screen)
dt2 = (time.perf_counter() - t0) / n
print("draw avg %.2f ms without CRT" % (dt2 * 1000))
