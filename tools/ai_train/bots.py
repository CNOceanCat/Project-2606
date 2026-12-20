"""确定性玩家 bot：返回与 read_move_input 同协议的移动向量。"""
from __future__ import annotations

import math


def _bot_params(bot):
    return {
        "circle": {"orbit_r": 380.0, "avoid_r": 230.0, "speed": 0.55, "reverse_every": 7.0},
        "kite": {"standoff": 520.0, "avoid_r": 300.0, "tangent": 0.65, "radial_gain": 1.2},
        "brawler": {"press_r": 140.0, "break_hp": 0.35, "break_time": 1.6, "weave": 0.35},
        "strafe": {"standoff": 260.0, "tangent": 1.0, "radial_gain": 0.9},
    }.get(bot, {})


def _nearest_enemy(game):
    p = game.player
    best, bd = None, float("inf")
    for e in game.enemies:
        if getattr(e, "dead", False) or getattr(e, "hp", 0.0) <= 0:
            continue
        d2 = e.pos.distance_squared_to(p.pos)
        if d2 < bd:
            best, bd = e, d2
    return best, math.sqrt(bd) if best is not None else float("inf")


def _as_vector(mod, dx, dy):
    n = math.hypot(dx, dy)
    if n < 1e-6:
        return mod.Vector2(0.0, 0.0)
    return mod.Vector2(dx / n, dy / n)


def _circle(game, mod, t, cfg=None):
    cfg = cfg or _bot_params("circle")
    p = game.player.pos
    r = cfg["orbit_r"]
    n = math.hypot(p.x, p.y)
    if n < 1.0:
        rx, ry = 1.0, 0.0
    else:
        rx, ry = p.x / n, p.y / n
    # 切向 + 径向纠偏（只反向切向，避免反向时向外漂移）
    tan_x, tan_y = -ry, rx
    comp = max(-1.0, min(1.0, (n - r) / max(r, 1.0)))
    tx, ty = tan_x - rx * comp, tan_y - ry * comp
    if cfg["reverse_every"] > 0 and int(t / cfg["reverse_every"]) % 2 == 1:
        tx, ty = -tan_x - rx * comp, -tan_y - ry * comp
    e, d = _nearest_enemy(game)
    if e is not None and d < cfg["avoid_r"]:
        ax, ay = p.x - e.pos.x, p.y - e.pos.y
        an = math.hypot(ax, ay) or 1.0
        w = (cfg["avoid_r"] - d) / cfg["avoid_r"]
        tx += ax / an * (1.5 * w)
        ty += ay / an * (1.5 * w)
    return _unit(mod, tx, ty)


def _unit(mod, tx, ty):
    n = math.hypot(tx, ty)
    if n < 1e-6:
        return mod.Vector2(0.0, 0.0)
    return mod.Vector2(tx / n, ty / n)


def _radial_tangent(game, mod, t, cfg, radial_gain, tangent):
    p = game.player.pos
    e, d = _nearest_enemy(game)
    if e is None or d > 1400.0:
        return _circle(game, mod, t)
    rx, ry = p.x - e.pos.x, p.y - e.pos.y
    rn = math.hypot(rx, ry) or 1.0
    rx /= rn
    ry /= rn
    sign = 1.0 if int(t / 5.0) % 2 == 0 else -1.0
    tx = rx * (-(d - cfg["standoff"]) / max(cfg["standoff"], 1.0) * radial_gain) \
        + (-ry * sign) * tangent
    ty = ry * (-(d - cfg["standoff"]) / max(cfg["standoff"], 1.0) * radial_gain) \
        + (rx * sign) * tangent
    if d < cfg.get("avoid_r", 0.0):
        w = (cfg["avoid_r"] - d) / cfg["avoid_r"]
        tx += rx * 2.0 * w
        ty += ry * 2.0 * w
    return _unit(mod, tx, ty)


def _kite(game, mod, t, cfg=None):
    cfg = cfg or _bot_params("kite")
    return _radial_tangent(game, mod, t, cfg, cfg["radial_gain"], cfg["tangent"])


def _strafe(game, mod, t, cfg=None):
    cfg = cfg or _bot_params("strafe")
    return _radial_tangent(game, mod, t, cfg, cfg["radial_gain"], cfg["tangent"])


def _brawler(game, mod, t, cfg=None):
    cfg = cfg or _bot_params("brawler")
    p = game.player
    # 濒死脱离：记录一个简单的时间窗（用秒取模，确定性）
    if p.hp / max(p.max_hp, 1.0) < cfg["break_hp"] and int(t / cfg["break_time"]) % 2 == 0:
        return _kite(game, mod, t)
    e, d = _nearest_enemy(game)
    if e is None:
        return _circle(game, mod, t)
    dx, dy = e.pos.x - p.pos.x, e.pos.y - p.pos.y
    dn = math.hypot(dx, dy) or 1.0
    dx, dy = dx / dn, dy / dn
    px, py = -dy, dx
    weave = math.sin(t * 2.3) * cfg["weave"]
    tx, ty = dx + px * weave, dy + py * weave
    if d < cfg["press_r"]:
        # 贴身时保持绕行而不是贴脸
        tx, ty = px * 1.0 + dx * 0.2, py * 1.0 + dy * 0.2
    return _unit(mod, tx, ty)


BOTS = {
    "circle": _circle,
    "kite": _kite,
    "brawler": _brawler,
    "strafe": _strafe,
}
BOT_NAMES = tuple(BOTS.keys())


def make_move_input(mod, game, bot):
    """返回零参函数，可直接替换 game.read_move_input。"""
    fn = BOTS[bot]

    def read():
        try:
            return fn(game, mod, game.time)
        except Exception:
            return mod.Vector2(0.0, 0.0)

    return read
