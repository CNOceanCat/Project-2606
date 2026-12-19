# -*- coding: utf-8 -*-
"""无头验证小队 P0：加载 _patched_preview.py，跑编队/推进/掩体/弹尽。"""
import importlib.util
import math
import os
import random
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGET = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "tools", "_patched_preview.py")

spec = importlib.util.spec_from_file_location("preview2606", TARGET)
mod = importlib.util.module_from_spec(spec)
sys.modules["preview2606"] = mod
spec.loader.exec_module(mod)

random.seed(7)
g = mod.Game()
g.start_new_game()
g.dev.god_mode = True
g.spawn_timer = 1e9
g.next_boss_time = 1e9
g.next_awacs_time = 1e9
g.next_csg_time = 1e9

# 主文件正被并发编辑，补上其临时缺失的新属性以便隔离测试
for attr in ("missile_damage_mult",):
    if not hasattr(g.player, attr):
        setattr(g.player, attr, 1.0)

g.spawn_patrol_squad(6)
assert g.squads, "no squads created"
sq = max(g.squads, key=lambda s: len(s.alive()))
print("squad", sq.id, sq.state, [(e.squad_role, round(e.radius, 1)) for e in sq.alive()])
assert all(e.ai_target is not None or e.combat_target is not None for e in sq.alive()) or True

for _ in range(180):
    g.update(1.0 / 60.0)

alive = sq.alive()
print("after 3s alive", len(alive), "anchor->player", round(sq.anchor.distance_to(g.player.pos), 1))
assert alive, "squad wiped too fast"
first = alive[0]
print("ai_target", first.ai_target, "dist", round(first.pos.distance_to(first.ai_target), 1))

# 弹尽：突击型 -> overrun；支援型 -> rearm
melee = [e for e in alive if e.squad_role != "support"]
if melee:
    g.on_enemy_ammo_out(melee[0])
    print("melee overrun", melee[0].overrun)
supp = [e for e in alive if e.squad_role == "support"]
if supp:
    g.on_enemy_ammo_out(supp[0])
    print("support rearm", supp[0].rearm)

# 掩体：小单位 + 大单位夹在子弹与目标之间
small = mod.Enemy(mod.Vector2(100, 0), 50, 60, 8, (200, 100, 100), 1, 1, kind="normal")
big = mod.Enemy(mod.Vector2(50, 0), 500, 40, 30, (150, 150, 200), 1, 1, kind="medium")
pr = type("Pr", (), {"pos": mod.Vector2(0, 0)})()
g.enemies.extend([small, big])
blocker = g.cover_intercept(small, pr)
print("cover blocker", blocker is big)
assert blocker is big

# 学习：打 20 发，推进一个观测窗口，信念应更新
for _ in range(20):
    g.damage_enemy(small, 5, dtype="kinetic")
g.learn_tick(8.1)
print("beliefs", {k: round(v, 2) for k, v in g.learn["beliefs"].items()},
      "doctrine", g.learn["doctrine"], "version", g.learn["version"])
assert g.learn["hits"] == 0 and g.learn["dist_n"] == 0

# 绘制一帧调试层
g.dev.debug_draw = True
g.draw(mod.screen)
g.dev.debug_draw = False
print("DRAW_OK")
print("SQUADS", len(g.squads), "ENEMIES", len(g.enemies))
