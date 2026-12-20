"""敌人 AI 状态 / 动作 / 参数 / 策略文件 schema（v2）。

训练侧的唯一事实来源。运行侧（主文件）不能 import tools/ai_train，
所以主文件内嵌同一套编码逻辑，由 tests/ai_policy_test.py 校验一致性。

v2 动作空间：全局 = 目标优先级(3) × 姿态(3) × 阵型(3) = 27；
          局部 = 小队级 ADVANCE / HOLD / REARM = 3（按 12 个局部状态分桶）。
"""
from __future__ import annotations

import json
import os

# ---------------------------------------------------------------- 动作空间
PRIORITIES = ("PLAYER_FIRST", "COLONY_FIRST", "SUPPORT_FIRST")
STATES = ("HOLD", "SCREEN", "CLOSE")
DRILLS = ("LINE", "FLANK", "WEDGE")
# idx = priority*9 + state*3 + drill
ACTIONS = [(p, s, d) for p in PRIORITIES for s in STATES for d in DRILLS]
N_ACTIONS = len(ACTIONS)
ACTION_NAMES = ["%s/%s/%s" % (p, s, d) for p, s, d in ACTIONS]
# PLAYER_FIRST 下 HOLD/LINE=0 SCREEN/LINE=4 CLOSE/LINE=6
IDX_HOLD_LINE = 0
IDX_SCREEN_LINE = 4
IDX_CLOSE_LINE = 6

# 小队级局部动作（v2）
LOCAL_ACTIONS = ("ADVANCE", "HOLD", "REARM")
LOCAL_STATE_SHAPE = (3, 2, 2)  # (强度 3, 弹药 ok 2, 贴近玩家 2) = 12
LOCAL_N_STATES = 12

# ---------------------------------------------------------------- 状态空间
# (intel 4, dist 4, bias 4, strength 3, ammo 2, phase 3, support 2) = 2304
STATE_SHAPE = (4, 4, 4, 3, 2, 3, 2)
N_STATES = 1
for _n in STATE_SHAPE:
    N_STATES *= _n
assert N_STATES == 2304

INTEL_NAMES = ("none", "stale", "partial", "full")
DIST_NAMES = ("<150", "150-350", "350-650", ">650")
BIAS_NAMES = ("kite", "brawler", "burst", "unsure")
STRENGTH_NAMES = ("0", "1-4", "5+")
AMMO_NAMES = ("low", "ok")
PHASE_NAMES = ("1", "2", "3+")
SUPPORT_NAMES = ("offline", "online")


def bucket_intel(q):
    if q <= 0.05:
        return 0
    if q < 0.4:
        return 1
    if q < 0.8:
        return 2
    return 3


def bucket_dist(d):
    if d < 150.0:
        return 0
    if d < 350.0:
        return 1
    if d < 650.0:
        return 2
    return 3


def bucket_bias(beliefs):
    """beliefs: dict(kite,brawler,burst) -> 0/1/2，不确定(极差<0.1)->3。"""
    ks = ("kite", "brawler", "burst")
    vals = [float(beliefs.get(k, 0.0)) for k in ks]
    lo, hi = min(vals), max(vals)
    if hi - lo < 0.1:
        return 3
    return vals.index(hi)


def bucket_strength(n):
    if n <= 0:
        return 0
    if n <= 4:
        return 1
    return 2


def bucket_phase(p):
    if p <= 1:
        return 0
    if p == 2:
        return 1
    return 2


def encode_state(intel, dist, bias, strength, ammo_ok, phase, support):
    """各分量已是 bucket 整数，返回 0..2303。"""
    idx = int(intel)
    for v, n in ((dist, 4), (bias, 4), (strength, 3), (ammo_ok, 2), (phase, 3), (support, 2)):
        idx = idx * n + int(v)
    return idx


def decode_state(idx):
    vals = [0] * 7
    for i in range(6, -1, -1):
        n = STATE_SHAPE[i]
        vals[i] = idx % n
        idx //= n
    return tuple(vals)


def feasible_mask(intel, dist, bias, strength, ammo_ok, phase, support):
    """可行性掩码（长度 27，每个优先级重复 9 个姿态掩码）。

    - HOLD 需要支援在线（预警机 / 支援单位），否则无法维持对峙。
    - CLOSE 在弹药告急(ammo_ok=0)时不可行。
    - FLANK/WEDGE 至少要有 1 个敌人才有意义。
    - 目标优先级本身总可行（无对应目标时运行侧回退默认优先级）。
    """
    mask = [True] * N_ACTIONS
    for i, (pri, st, dr) in enumerate(ACTIONS):
        if st == "HOLD" and not support:
            mask[i] = False
        if st == "CLOSE" and not ammo_ok:
            mask[i] = False
        if dr != "LINE" and strength <= 0:
            mask[i] = False
    return mask


def rule_prior(intel, dist, bias, strength, ammo_ok, phase, support):
    """手写规则先验，returns 概率分布（已掩码，和为 1）。v2 返回 27 维。"""
    if dist <= 1:
        base = 2  # CLOSE
    elif dist == 2:
        base = 1  # SCREEN
    else:
        base = 0 if support else 1
    if ammo_ok == 0 and base == 2:
        base = 1
    drill = 0
    if bias == 1 and strength >= 2 and base != 0:
        drill = 2  # brawler 多 -> WEDGE
    elif bias == 0 and base != 0:
        drill = 1  # kite -> FLANK
    sd = base * 3 + drill
    mask = feasible_mask(intel, dist, bias, strength, ammo_ok, phase, support)
    if not mask[sd]:
        # 选同 state 其它 drill，其次 SCREEN/LINE
        for cand in (base * 3 + d for d in (0, 1, 2)):
            if mask[cand]:
                sd = cand
                break
        else:
            sd = IDX_SCREEN_LINE
    # 目标优先级先验：只有完全没有玩家情报时才改打支援/殖民地，否则优先玩家
    if intel == 0:
        pri = 2 if support else 1
    else:
        pri = 0
    best = pri * 9 + sd
    best_s, best_d = sd // 3, sd % 3
    scores = []
    for i, (p, st, dr) in enumerate(ACTIONS):
        s = 0.01
        if i == best:
            s = 0.70
        elif (st, dr) == (best_s, best_d):
            s = 0.06  # 同姿态不同优先级
        elif p == pri and st == best_s:
            s = 0.06
        elif p == pri and dr == best_d:
            s = 0.04
        scores.append(s if mask[i] else 0.0)
    tot = sum(scores)
    if tot <= 0:
        return [1.0 if i == IDX_SCREEN_LINE else 0.0 for i in range(N_ACTIONS)]
    return [s / tot for s in scores]


# ---------------------------------------------------------------- 局部动作 (v2)
def encode_local(strength, ammo_ok, near):
    """局部状态索引 0..11：strength(3) * 2 * 2 + ammo_ok(2) * 2 + near(2)。"""
    return (int(strength) * 2 + int(ammo_ok)) * 2 + int(near)


def decode_local(idx):
    near = idx % 2
    idx //= 2
    ammo_ok = idx % 2
    strength = idx // 2
    return strength, ammo_ok, near


def local_feasible(strength, ammo_ok, near):
    """局部动作可行性：ADVANCE 恒可行；HOLD 仅受损且接敌时可行；REARM 仅弹药告急时可行。"""
    return [True, bool(strength >= 1 and near and ammo_ok), bool(ammo_ok == 0)]


def local_prior(strength, ammo_ok, near):
    """局部动作先验：弹药告急 -> REARM；受损且接敌 -> HOLD；否则 ADVANCE。"""
    feas = local_feasible(strength, ammo_ok, near)
    if ammo_ok == 0:
        best = 2
    elif strength >= 1 and near:
        best = 1
    else:
        best = 0
    if not feas[best]:
        best = 0
    scores = [0.15, 0.15, 0.15]
    scores[best] = 0.70
    # 与主文件实现一致：不可行动作概率置 0，不重新归一化（测试按逐项 1e-6 比较）
    return [s if feas[i] else 0.0 for i, s in enumerate(scores)]


def default_local_q():
    out = []
    for i in range(LOCAL_N_STATES):
        s, a, n = decode_local(i)
        out.append(list(local_prior(s, a, n)))
    return out


# ---------------------------------------------------------------- 参数表 (A)
# (name, default, low, high, group, desc)
PARAMS = [
    # --- SQUAD_CFG ---
    ("standoff_SCREEN", 520.0, 400.0, 650.0, "squad", "SCREEN 站距"),
    ("standoff_CLOSE", 340.0, 250.0, 450.0, "squad", "CLOSE 站距"),
    ("standoff_HOLD", 700.0, 600.0, 800.0, "squad", "HOLD 站距"),
    ("advance_rate", 0.55, 0.35, 0.80, "squad", "推进速率"),
    ("max_advance", 300.0, 150.0, 400.0, "squad", "最大推进距离"),
    ("retreat_rate", 90.0, 60.0, 130.0, "squad", "脱离/后撤速率"),
    ("overrun_speed", 1.30, 1.10, 1.50, "squad", "弹药耗尽冲刺倍率"),
    ("cover_radius", 85.0, 55.0, 110.0, "squad", "掩体减速半径"),
    ("cover_reduction", 0.30, 0.15, 0.45, "squad", "掩体减伤"),
    ("separation", 22.0, 16.0, 32.0, "squad", "单位间分离距离"),
    ("slot_reach", 32.0, 24.0, 42.0, "squad", "槽位到达判定"),
    ("rearm_amount", 0.65, 0.40, 0.85, "squad", "再装填比例"),
    ("rearm_time", 8.0, 5.0, 12.0, "squad", "再装填时间"),
    ("overrun_range", 110.0, 80.0, 140.0, "squad", "冲刺触发距离"),
    # --- 队形缩放 ---
    ("screen_fwd", 1.0, 0.8, 1.2, "layout", "SCREEN 前向槽位缩放"),
    ("screen_lat", 1.0, 0.8, 1.2, "layout", "SCREEN 横向槽位缩放"),
    ("close_fwd", 1.0, 0.8, 1.2, "layout", "CLOSE 前向槽位缩放"),
    ("close_lat", 1.0, 0.8, 1.2, "layout", "CLOSE 横向槽位缩放"),
    ("hold_fwd", 1.0, 0.8, 1.2, "layout", "HOLD 前向槽位缩放"),
    ("hold_lat", 1.0, 0.8, 1.2, "layout", "HOLD 横向槽位缩放"),
    ("wedge_fwd", 1.0, 0.85, 1.3, "layout", "WEDGE 前向槽位缩放"),
    ("wedge_lat", 1.0, 0.85, 1.3, "layout", "WEDGE 横向槽位缩放"),
    ("skirmish_fwd", 1.0, 0.85, 1.25, "layout", "散兵线前向槽位缩放"),
    ("skirmish_lat", 1.0, 0.85, 1.25, "layout", "散兵线横向缩放"),
    ("support_back", 1.0, 0.8, 1.2, "layout", "支援单位后撤缩放"),
    ("support_lat", 1.0, 0.8, 1.2, "layout", "支援单位横向缩放"),
    # --- FLANK ---
    ("flank_fwd", 1.0, 0.85, 1.25, "flank", "FLANK 前向缩放"),
    ("flank_side", 1.0, 0.8, 1.3, "flank", "FLANK 侧向偏离缩放"),
    ("flank_lat", 1.0, 0.85, 1.25, "flank", "FLANK 横向缩放"),
    ("support_gap", 70.0, 40.0, 120.0, "flank", "支援纵列间距"),
    # --- 战术 ---
    ("adv_player_bonus", 1.0, 0.8, 1.25, "tactical", "掌握玩家位置时的推进加成"),
    ("retreat_cohesion", 0.40, 0.25, 0.70, "tactical", "触发全队后撤的凝聚力阈值"),
    ("overrun_cohesion", 0.25, 0.10, 0.50, "tactical", "允许冲刺的凝聚力下限"),
    # --- 护栏 / 指挥预算 / 迟滞 ---
    ("guard_intel_grace", 0.40, 0.20, 0.80, "guard", "公平护栏：情报丢失后的宽限秒数"),
    ("budget_rate", 1.0, 0.5, 2.0, "budget", "指挥预算恢复速率"),
    ("budget_start", 2.0, 1.0, 5.0, "budget", "开场指挥预算"),
    ("budget_cap", 4.0, 2.0, 8.0, "budget", "指挥预算上限"),
    ("state_switch_margin", 0.12, 0.0, 0.30, "hysteresis", "换姿态 Q 值优势阈值"),
    ("min_switch_interval", 4.0, 2.0, 8.0, "hysteresis", "最短切换间隔(秒)"),
    ("local_switch_margin", 0.10, 0.0, 0.30, "hysteresis", "局部动作 Q 值优势阈值"),
]
PARAM_NAMES = [p[0] for p in PARAMS]
PARAM_DEFAULT = {p[0]: p[1] for p in PARAMS}
PARAM_BOUNDS = {p[0]: (p[2], p[3]) for p in PARAMS}
assert len(PARAMS) == 40


def clamp_params(params):
    out = {}
    for name, default, lo, hi, _g, _d in PARAMS:
        try:
            v = float(params.get(name, default))
        except Exception:
            v = default
        if v != v:  # NaN
            v = default
        out[name] = max(lo, min(hi, v))
    return out


def default_params():
    return dict(PARAM_DEFAULT)


def default_q():
    """用规则先验初始化整张 Q 表（返回 [[...]*27]*2304）。"""
    q = []
    for idx in range(N_STATES):
        s = decode_state(idx)
        q.append(rule_prior(*s))
    return q


# ---------------------------------------------------------------- 策略文件
POLICY_VERSION = 2
POLICY_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "resource", "data", "ai_policy.json")


def sanitize_policy(data):
    """容错读取：任何字段缺失/损坏都回退到默认值，绝不抛异常。"""
    if not isinstance(data, dict):
        data = {}
    params = clamp_params(data.get("params", {}) if isinstance(data.get("params"), dict) else {})
    q_raw = data.get("q", {})
    q = {}
    if isinstance(q_raw, dict):
        for k, v in q_raw.items():
            try:
                idx = int(k)
                if 0 <= idx < N_STATES and isinstance(v, (list, tuple)) and len(v) == N_ACTIONS:
                    q[str(idx)] = [float(x) for x in v]
            except Exception:
                continue
    lq_raw = data.get("local_q", {})
    local_q = {}
    if isinstance(lq_raw, dict):
        for k, v in lq_raw.items():
            try:
                idx = int(k)
                if 0 <= idx < LOCAL_N_STATES and isinstance(v, (list, tuple)) \
                        and len(v) == len(LOCAL_ACTIONS):
                    local_q[str(idx)] = [float(x) for x in v]
            except Exception:
                continue
    return {
        "version": POLICY_VERSION,
        "params": params,
        "q": q,
        "local_q": local_q,
        "meta": data.get("meta", {}) if isinstance(data.get("meta"), dict) else {},
    }


def dense_q_to_sparse(q, prior_threshold=0.01):
    """Q 表(2304x27) -> 仅保留偏离先验超过阈值的行，压缩 JSON。"""
    out = {}
    for idx in range(N_STATES):
        prior = rule_prior(*decode_state(idx))
        row = q[idx]
        if any(abs(row[a] - prior[a]) > prior_threshold for a in range(N_ACTIONS)):
            out[str(idx)] = [round(float(x), 4) for x in row]
    return out


def dense_local_q_to_sparse(q, prior_threshold=0.01):
    """局部 Q 表(12x3) -> 仅保留偏离先验超过阈值的行。"""
    out = {}
    for idx in range(LOCAL_N_STATES):
        prior = local_prior(*decode_local(idx))
        row = q[idx]
        if any(abs(row[a] - prior[a]) > prior_threshold for a in range(len(LOCAL_ACTIONS))):
            out[str(idx)] = [round(float(x), 4) for x in row]
    return out


def q_from_policy(policy):
    """读取策略 -> 完整 2304x27 表（缺失行用规则先验）。"""
    q = default_q()
    for k, row in policy.get("q", {}).items():
        try:
            idx = int(k)
            if 0 <= idx < N_STATES and len(row) == N_ACTIONS:
                q[idx] = [float(x) for x in row]
        except Exception:
            continue
    return q


def local_q_from_policy(policy):
    """读取策略 -> 完整 12x3 局部表（缺失行用局部先验）。"""
    q = default_local_q()
    raw = policy.get("local_q", {}) if isinstance(policy, dict) else {}
    if isinstance(raw, dict):
        for k, row in raw.items():
            try:
                idx = int(k)
                if 0 <= idx < LOCAL_N_STATES and len(row) == len(LOCAL_ACTIONS):
                    q[idx] = [float(x) for x in row]
            except Exception:
                continue
    return q


def save_policy(path, params, q, meta=None, local_q=None):
    policy = {
        "version": POLICY_VERSION,
        "params": clamp_params(params),
        "q": dense_q_to_sparse(q) if isinstance(q, list) else dict(q),
        "meta": meta or {},
    }
    if local_q is not None:
        policy["local_q"] = (dense_local_q_to_sparse(local_q)
                             if isinstance(local_q, list) else dict(local_q))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(policy, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    return policy


def load_policy(path=None):
    path = path or POLICY_PATH
    try:
        with open(path, "r", encoding="utf-8") as f:
            return sanitize_policy(json.load(f))
    except Exception:
        return sanitize_policy({})
