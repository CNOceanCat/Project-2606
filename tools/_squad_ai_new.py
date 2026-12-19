# ============================================================
#  敌方小队战术（P0）—— 由 tools/_squad_ai_new.py 生成后并入主文件
# ============================================================
SQUAD_CFG = {
    # 槽位到达容差：进入该半径即“到岗”，不再挤
    "slot_reach": 32.0,
    # 同队单位之间的额外间距（在两者半径之和上再加）
    "separation": 22.0,
    # 交战距离：SCREEN 前压 / CLOSE 近战 / HOLD 驻守
    "standoff": {"SCREEN": 520.0, "CLOSE": 340.0, "HOLD": 700.0},
    # 锚点推进：每帧朝玩家推进 (距离-交战距离)*rate，上限 max
    "advance_rate": 0.55,
    "max_advance": 300.0,
    "retreat_rate": 90.0,
    # 掩体：小单位被大单位挡弹，减伤 30%
    "cover_radius": 85.0,
    "cover_reduction": 0.30,
    # 再武装：支援型弹尽后回槽位补弹
    "rearm_time": 8.0,
    "rearm_amount": 0.65,
    # 弹尽突击：直接突脸/自爆
    "overrun_range": 110.0,
    "overrun_speed": 1.30,
    # 单队人数上限（并入时超过则新建）
    "max_members": 10,
}

LEARN_CFG = {
    "interval": 8.0,       # 观测窗口（秒）
    "switch_cd": 18.0,     # 两次战术切换的最短间隔
    "close_dist": 140.0,   # 近战伤害判定距离
    "smooth": 0.6,         # 信念平滑系数（越大越保守）
}

# 回退开关：PROJECT2606_AI_TACTICAL=0 时恢复旧的直线行为（用于对照/排错）
AI_TACTICAL = __import__("os").environ.get("PROJECT2606_AI_TACTICAL", "1") != "0"


class Squad:
    """一个战术小队：共享锚点、槽位阵型、协同完整度与损耗预算。

    单位只认自己的槽位（ai_target），由 Squad.update 统一分配；
    移动由 update_enemies 的 squad 分支执行（会尊重 arrival / dash / 分离）。
    """

    def __init__(self, sid, anchor, role="patrol", fleet_id=0):
        self.id = sid
        self.anchor = Vector2(anchor)
        self.home = Vector2(anchor)
        self.role = role
        self.fleet_id = fleet_id
        self.members = []
        self.state = "ADVANCE"
        self.drill = "LINE"
        self.cohesion = 1.0
        self.n0 = 0
        self.attrition_budget = 0.65
        self.reserve_used = 0
        self.last_reserve_t = -999.0
        self.flank_side = 1
        self.leader = None

    # ---------- 成员 ----------
    def add(self, e):
        if e is None or getattr(e, "dead", False):
            return
        prev = getattr(e, "squad", None)
        if prev is not None and prev is not self:
            try:
                prev.members.remove(e)
            except ValueError:
                pass
        if e not in self.members:
            self.members.append(e)
        e.squad = self
        e.squad_id = self.id
        e.squad_role = self._role_for(e)
        e.ai_target = None
        e.ai_sep = Vector2()
        e.ai_speed_mult = 1.0
        e.overrun = False
        e.rearm = False
        e.rearm_t = 0.0
        e.ammo_out = False
        if self.leader is None:
            self.leader = e
        if self.n0 <= 0:
            self.n0 = len(self.members)

    @staticmethod
    def _role_for(e):
        kind = getattr(e, "kind", "")
        if kind in ("artillery", "s300", "spg", "medical", "colony_medic", "juggernaut"):
            return "support"
        if getattr(e, "radius", 8) <= 13 or kind in ("small",):
            return "skirmish"
        return "line"

    def alive(self):
        self.members = [e for e in self.members if not getattr(e, "dead", False)]
        return self.members

    # ---------- 阵型 ----------
    def layout(self, ppos):
        """返回 [(enemy, slot)]；槽位相对锚点，朝向玩家。

        线列在锚点前 60（约 460 距玩家），散兵前出 150、横向 ±240，
        支援退后 240（约 760），重舰居中。这样玩家看到的是“一条会推进的线”。
        """
        fwd = ppos - self.anchor
        if fwd.length_squared() < 1.0:
            fwd = Vector2(1.0, 0.0)
        else:
            fwd = fwd.normalize()
        side = Vector2(-fwd.y, fwd.x)
        groups = {"support": [], "skirmish": [], "line": []}
        for e in self.alive():
            roles = getattr(e, "squad_role", None) or self._role_for(e)
            groups.setdefault(roles, []).append(e)
        out = []
        for role, lst in groups.items():
            n = len(lst)
            for i, e in enumerate(lst):
                if role == "support":
                    back = -240.0 - (i % 2) * 70.0
                    lat = (i // 2 - 0.5) * 150.0
                    off = fwd * back + side * lat
                elif role == "skirmish":
                    lat = (i - (n - 1) * 0.5) * 95.0
                    off = fwd * 150.0 + side * lat
                    if self.drill == "FLANK":
                        off = fwd * 90.0 + side * (260.0 * self.flank_side + lat)
                else:
                    lat = (i - (n - 1) * 0.5) * (60.0 if self.drill == "WEDGE" else 85.0)
                    off = fwd * (110.0 if self.drill == "WEDGE" else 60.0) + side * lat
                out.append((e, self.anchor + off))
        return out

    # ---------- 每帧 ----------
    def update(self, game, dt):
        ppos = game.player.pos
        alive = self.alive()
        if not alive:
            return
        standoff = SQUAD_CFG["standoff"].get(self.state, 520.0)
        dvec = ppos - self.anchor
        dist = dvec.length()
        # 未接敌时：近处（1500 内）的波次照常压上；远处巡逻队留在锚点游弋，
        # 避免"全图敌人无条件知道玩家在哪"。
        informed = (self.anchor.distance_to(ppos) < 1500.0
                    or any(getattr(e, "has_player_info", False)
                           or getattr(e, "combat_target", None) is not None
                           for e in alive))
        if informed and self.state != "HOLD" and dist > 1.0:
            direction = dvec.normalize()
            if dist > standoff + 90.0:
                advance = min(SQUAD_CFG["max_advance"], (dist - standoff) * SQUAD_CFG["advance_rate"])
                self.anchor += direction * advance * dt
            elif dist < standoff - 120.0:
                self.anchor -= direction * SQUAD_CFG["retreat_rate"] * dt
        elif not informed and self.anchor.distance_to(self.home) > 40.0:
            self.anchor += (self.home - self.anchor).normalize() * 60.0 * dt
        # 分离力：同队之间轻推，避免叠成一坨
        for e in alive:
            e.ai_sep = Vector2()
        for i in range(len(alive)):
            a = alive[i]
            for j in range(i + 1, len(alive)):
                b = alive[j]
                dv = a.pos - b.pos
                dd = dv.length()
                r = getattr(a, "radius", 8) + getattr(b, "radius", 8) + SQUAD_CFG["separation"]
                if 0.01 < dd < r:
                    push = dv * ((r - dd) / r * 0.5)
                    a.ai_sep += push
                    b.ai_sep -= push
        # 每人槽位 + 弹尽/再武装
        for e, slot in self.layout(ppos):
            if getattr(e, "combat_target", None) is not None:
                # 正在打殖民地/巡逻舰的单位不抢槽位，保留原交战逻辑
                e.ai_target = None
                continue
            e.ai_target = slot
            e.ai_speed_mult = 1.0
            if getattr(e, "overrun", False):
                e.ai_target = Vector2(ppos)
                e.ai_speed_mult = SQUAD_CFG["overrun_speed"]
                if e.pos.distance_to(ppos) < SQUAD_CFG["overrun_range"]:
                    if getattr(e, "self_destruct_timer", -1) < 0:
                        e.self_destruct_timer = 0.35
            elif getattr(e, "rearm", False):
                e.ai_speed_mult = 0.7
                if e.pos.distance_to(slot) < 60.0 and getattr(e, "flash", 0) <= 0:
                    e.rearm_t += dt
                    if e.rearm_t >= SQUAD_CFG["rearm_time"]:
                        e.ammo = e.max_ammo * SQUAD_CFG["rearm_amount"]
                        e.rearm = False
                        e.ammo_out = False
                        e.rearm_t = 0.0
                else:
                    e.rearm_t = max(0.0, e.rearm_t - dt * 0.5)
        self.cohesion = len(alive) / float(max(1, self.n0))


# ============================================================
#  Game 上的小队方法（并入 Game 类）
# ============================================================

def attach_squad(self, e, anchor=None, fleet_id=0):
    """把单位编入小队：同舰队且锚点相近则并入，否则新建。"""
    if not AI_TACTICAL:
        return None
    if e is None or getattr(e, "dead", False):
        return None
    if getattr(e, "is_boss", False):
        return None
    if getattr(e, "is_aircraft", False):
        return None
    if getattr(e, "kind", "") in getattr(self, "STATION_KINDS", ()):
        return None
    if getattr(e, "kind", "") in ("elite", "awacs", "data_node"):
        return None
    if not hasattr(self, "squads"):
        self.squads = []
    if anchor is None:
        anchor = e.pos.copy()
    for sq in self.squads:
        if sq.fleet_id != fleet_id:
            continue
        if sq.anchor.distance_to(anchor) > 900.0:
            continue
        if len(sq.alive()) >= SQUAD_CFG["max_members"]:
            continue
        sq.add(e)
        return sq
    self._squad_seq = getattr(self, "_squad_seq", 0) + 1
    sq = Squad(self._squad_seq, anchor, "patrol", fleet_id)
    sq.add(e)
    # 新队沿用当前战术（学习结果），而不是永远从 SCREEN/LINE 起手
    if getattr(self, "learn", None):
        doc = self.learn.get("doctrine", ("SCREEN", "LINE"))
        sq.state = doc[0]
        sq.drill = doc[1]
    self.squads.append(sq)
    # 清理被并空的小队，避免列表里留下空壳
    self.squads = [s for s in self.squads if s.members]
    return sq


def update_squads(self, dt):
    """每帧推进所有小队；补上无队单位的再武装计时。"""
    if not AI_TACTICAL:
        return
    for sq in list(getattr(self, "squads", [])):
        sq.update(self, dt)
    self.squads = [sq for sq in getattr(self, "squads", []) if sq.alive()]
    for e in self.enemies:
        if getattr(e, "rearm", False) and getattr(e, "squad", None) is None:
            if getattr(e, "flash", 0) <= 0:
                e.rearm_t = getattr(e, "rearm_t", 0.0) + dt
                if e.rearm_t >= SQUAD_CFG["rearm_time"]:
                    e.ammo = e.max_ammo * SQUAD_CFG["rearm_amount"]
                    e.rearm = False
                    e.ammo_out = False
                    e.rearm_t = 0.0
            else:
                e.rearm_t = 0.0
    self.learn_tick(dt)


def cover_intercept(self, e, pr):
    """小单位被大单位挡弹：返回弹道上更靠近子弹的大单位。"""
    if getattr(e, "radius", 0) >= 18:
        return None
    best = None
    best_d = 1e18
    de = e.pos.distance_to(pr.pos)
    for a in self.enemies:
        if a is e or getattr(a, "dead", False):
            continue
        if getattr(a, "radius", 0) < 20:
            continue
        da = a.pos.distance_to(pr.pos)
        if da >= de:
            continue
        if a.pos.distance_to(e.pos) > SQUAD_CFG["cover_radius"]:
            continue
        if da < best_d:
            best = a
            best_d = da
    return best


def on_enemy_ammo_out(self, e):
    """弹尽：支援型回槽再武装，突击型直接过载突脸/自爆。"""
    if getattr(e, "ammo_out", False):
        return
    e.ammo_out = True
    role = getattr(e, "squad_role", "") or Squad._role_for(e)
    if role == "support":
        e.rearm = True
        e.rearm_t = 0.0
    else:
        e.overrun = True


def draw_squad_debug(self, surf, cam, zoom):
    """F8 调试层：画小队锚点、槽位连线与状态。"""
    if not AI_TACTICAL:
        return
    if not getattr(getattr(self, "dev", None), "debug_draw", False):
        return
    L = getattr(self, "learn", None)
    if L:
        b = L["beliefs"]
        draw_text(surf, f"AI kite={b['kite']:.2f} brawl={b['brawler']:.2f} "
                        f"burst={b['burst']:.2f} doc={L['doctrine']}",
                  FONT_S, (0, 220, 255), 20, 112)
    for sq in getattr(self, "squads", []):
        ax, ay = self.world_to_screen(sq.anchor, cam, zoom)
        pygame.draw.circle(surf, (0, 220, 255), (int(ax), int(ay)), 6, 1)
        draw_text(surf, f"S{sq.id}:{sq.state}/{sq.drill}", FONT_S, (0, 220, 255),
                  int(ax) + 8, int(ay) - 8)
        for e in sq.alive():
            ex, ey = self.world_to_screen(e.pos, cam, zoom)
            tgt = getattr(e, "ai_target", None)
            if tgt is not None:
                tx, ty = self.world_to_screen(tgt, cam, zoom)
                pygame.draw.line(surf, (0, 140, 200), (int(ex), int(ey)), (int(tx), int(ty)), 1)
                pygame.draw.circle(surf, (0, 220, 255), (int(tx), int(ty)), 2)
            role = getattr(e, "squad_role", "")
            col = (0, 255, 120) if role == "line" else ((255, 210, 90) if role == "skirmish" else (180, 140, 255))
            pygame.draw.circle(surf, col, (int(ex), int(ey)), max(2, int(getattr(e, "radius", 6) * zoom * 0.5)), 1)


def learn_observe(self, e, dmg, dtype):
    """观测层：记录玩家造成的伤害类型、距离与击杀。"""
    L = getattr(self, "learn", None)
    if L is None or dmg <= 0:
        return
    L["dmg"][dtype] = L["dmg"].get(dtype, 0.0) + dmg
    L["hits"] += 1
    d = e.pos.distance_to(self.player.pos)
    L["dist_sum"] += d
    L["dist_n"] += 1
    if d < LEARN_CFG["close_dist"]:
        L["close_dmg"] = L.get("close_dmg", 0.0) + dmg
    if getattr(e, "dead", False):
        L["kills"] += 1


def learn_tick(self, dt):
    """每 8 秒把观测折成信念，并尝试切换战术（带冷却）。"""
    L = getattr(self, "learn", None)
    if L is None:
        return
    L["t"] += dt
    if L["t"] < LEARN_CFG["interval"]:
        return
    L["t"] = 0.0
    total = sum(L["dmg"].values())
    b = L["beliefs"]
    if total > 0:
        close = L.get("close_dmg", 0.0) / total
        avg_d = L["dist_sum"] / max(1, L["dist_n"])
        kite_target = max(0.0, min(1.0, (avg_d - 260.0) / 500.0))
        b["kite"] = b["kite"] * LEARN_CFG["smooth"] + kite_target * (1.0 - LEARN_CFG["smooth"])
        b["brawler"] = b["brawler"] * LEARN_CFG["smooth"] + close * (1.0 - LEARN_CFG["smooth"])
        b["burst"] = b["burst"] * 0.7 + min(1.0, L["hits"] / 60.0) * 0.3
    L["dmg"].clear()
    L["dist_sum"] = 0.0
    L["dist_n"] = 0
    L["hits"] = 0
    L["close_dmg"] = 0.0
    self.learn_apply()


def learn_apply(self):
    """把信念映射成战术：风筝→压近/包抄，贴脸→拉开/楔形，爆发→分散。"""
    L = getattr(self, "learn", None)
    if L is None:
        return
    b = L["beliefs"]
    state, drill = "SCREEN", "LINE"
    if b["kite"] > 0.60:
        state = "CLOSE"
    if b["kite"] > 0.55 and b["brawler"] < 0.35:
        drill = "FLANK"
    elif b["brawler"] > 0.65:
        drill = "WEDGE"
    if b["burst"] > 0.65 and drill == "LINE":
        drill = "WEDGE"
    cur = L.get("doctrine", ("SCREEN", "LINE"))
    if (state, drill) == cur:
        return
    if self.time - L.get("last_switch", -999.0) < LEARN_CFG["switch_cd"]:
        return
    L["doctrine"] = (state, drill)
    L["last_switch"] = self.time
    L["version"] = L.get("version", 0) + 1
    for sq in getattr(self, "squads", []):
        if getattr(sq, "role", "") != "patrol":
            continue
        sq.state = state
        if sq.drill != drill:
            sq.drill = drill
            sq.flank_side = random.choice((-1, 1))
    try:
        self.log.add("AI", f"doctrine {state}/{drill} kite={b['kite']:.2f} brawl={b['brawler']:.2f}")
    except Exception:
        pass
