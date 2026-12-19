# -*- coding: utf-8 -*-
"""无头验证：精英职能（指挥/治疗）+ 持枪比例 + 小队对枪时仍守阵位。"""
import importlib.util
import math
import os
import random
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGET = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "Project 2606 ver.0.1.py")

spec = importlib.util.spec_from_file_location("main2606", TARGET)
mod = importlib.util.module_from_spec(spec)
sys.modules["main2606"] = mod
spec.loader.exec_module(mod)

random.seed(11)
g = mod.Game()
g.start_new_game()
g.dev.god_mode = True
g.spawn_timer = 1e9
g.next_boss_time = 1e9
g.next_awacs_time = 1e9
g.next_csg_time = 1e9
g.next_elite_time = 1e9
for attr in ("missile_damage_mult",):
    if not hasattr(g.player, attr):
        setattr(g.player, attr, 1.0)

# 1) 持枪比例
n = 1200
armed = sum(1 for _ in range(n) if g._roll_enemy_weapons(0.0))
print("armed ratio", round(armed / n, 3))
assert 0.40 < armed / n < 0.56, "weapon chance not applied"

# 2) 精英并入小队、占支援位
g.spawn_patrol_squad(5)
elites = {}
for _ in range(40):
    e = g.spawn_elite()
    et = e.elite_type
    if et not in elites:
        elites[et] = e
    if len(elites) == 4:
        break
for et, e in elites.items():
    g.update_squads(1.0 / 60.0)
    print(et, "squad", None if e.squad is None else e.squad.id,
          "role", e.squad_role, "ai_target", e.ai_target is not None)
    assert e.squad is not None, et + " not attached to squad"
    assert e.squad_role == "support", et + " not support role"
    assert e.ai_target is not None or e.combat_target is not None

# 3) 医疗兵治疗、装甲指挥官指挥光环
medic = elites.get("medic")
armored = elites.get("armored")
if medic is not None:
    ally = next((x for x in g.enemies if x is not medic and not x.dead
                 and x.kind != "elite"), None)
    assert ally is not None
    ally.hp = ally.max_hp * 0.4
    ally.pos = medic.pos + mod.Vector2(30, 0)
    hp0 = ally.hp
    for _ in range(120):
        g.update_elite(medic, 1.0 / 60.0)
    print("medic heal", round(ally.hp - hp0, 2), "of max", round(ally.max_hp, 1))
    assert ally.hp > hp0 + ally.max_hp * 0.04, "medic did not heal"

if armored is not None:
    ally = next((x for x in g.enemies if x is not armored and not x.dead
                 and x.kind != "elite"), None)
    assert ally is not None
    ally.pos = armored.pos + mod.Vector2(20, 0)
    g.update_elite(armored, 1.0 / 60.0)
    print("cmd_until", round(getattr(ally, "cmd_until", 0.0) - g.time, 2))
    assert getattr(ally, "cmd_until", 0.0) > g.time, "armored buff missing"

# 4) 精英不撞人：玩家贴脸，精英不造成接触伤害、不冲刺
test_elite = elites.get("medic") or next(iter(elites.values()))
for x in list(g.enemies):
    if x is not test_elite:
        x.dead = True
g.enemies[:] = [test_elite]
g.player.pos = test_elite.pos + mod.Vector2(12, 0)
g.player.hurt_cd = 0.0
test_elite.contact_cd = 0.0
test_elite.dashing = 0.0
hp0 = g.player.hp
for _ in range(60):
    g.update_enemies(1.0 / 60.0)
print("player hp delta from elite body", round(g.player.hp - hp0, 1))
assert abs(g.player.hp - hp0) < 0.01, "elite still deals contact damage"
assert test_elite.dashing <= 0.0, "elite dashed"

# 5) 小队有玩家情报时仍回槽位（而不是直线贴脸）
g.enemies[:] = []
g.squads[:] = []
g.spawn_patrol_squad(6)
sq = max(g.squads, key=lambda s: len(s.alive()))
for e in sq.alive():
    e.has_player_info = True
    e.last_known_pos = g.player.pos.copy()
g.player.pos = sq.anchor + mod.Vector2(700, 0)
start = min(e.pos.distance_to(g.player.pos) for e in sq.alive())
for _ in range(180):
    g.update(1.0 / 60.0)
end = min(e.pos.distance_to(g.player.pos) for e in sq.alive())
print("closest dist start/end", round(start, 1), round(end, 1))
assert end > 380.0, "squad still charges the player"

print("ELITE_SMOKE_OK")
