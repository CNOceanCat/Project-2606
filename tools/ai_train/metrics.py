"""回合指标：全部从 telemetry samples 派生，口径固定，用于训练/验收。"""
from __future__ import annotations

from collections import Counter

from . import stats


def compute(samples, final=None, ended_state="playing", seconds=None):
    if not samples:
        return {}
    n = len(samples)
    duration = float(seconds if seconds is not None else samples[-1]["t"])
    dt_avg = duration / max(1, n - 1)

    # 承伤 = (hp+shield) 的正向下降总和（护盾回充是上升，不计入；0.1s 采样内多次命中合并）
    dmg = 0.0
    dmg_online = 0.0
    dmg_offline = 0.0
    late_dmg = 0.0
    late_start = duration * 0.7
    for prev, cur in zip(samples[:-1], samples[1:]):
        drop = max(0.0, (prev["hp"] + prev["shield"]) - (cur["hp"] + cur["shield"]))
        if drop <= 0:
            continue
        dmg += drop
        if prev.get("support"):
            dmg_online += drop
        else:
            dmg_offline += drop
        if cur["t"] >= late_start:
            late_dmg += drop

    hp_fracs = [s["hp"] / max(1.0, samples[0]["hp"]) for s in samples]
    kills = samples[-1]["kills"]
    peak_alive = max(s["alive"] for s in samples)
    peak_combat = max(s["combat"] for s in samples)

    # 小队状态/队形时间占比（按存活成员数加权）
    st_w, dr_w, sq_samples = Counter(), Counter(), 0
    st_switches = 0
    prev_meta = None
    for s in samples:
        for i, sq in enumerate(s["squads"]):
            state, drill, n_alive, _n0 = sq[:4]
            st_w[state] += n_alive
            dr_w[drill] += n_alive
            sq_samples += 1
        meta = [(sq[0], sq[1]) for sq in s["squads"]]
        if prev_meta is not None and len(meta) == len(prev_meta):
            st_switches += sum(1 for a, b in zip(meta, prev_meta) if a != b)
        prev_meta = meta
    sq_total = max(1, sum(st_w.values()))
    dr_total = max(1, sum(dr_w.values()))
    squad_minutes = max(1e-6, sq_samples * dt_avg / 60.0)

    flank = (dr_w.get("FLANK", 0) + dr_w.get("WEDGE", 0)) / dr_total
    close = st_w.get("CLOSE", 0) / sq_total
    hold = st_w.get("HOLD", 0) / sq_total
    screen = st_w.get("SCREEN", 0) / sq_total
    # 状态覆盖率：出现过的 (state,drill) 组合数 / 9，按 squad-sample 出现过即算
    seen = set()
    for s in samples:
        for sq in s["squads"]:
            seen.add((sq[0], sq[1]))
    state_coverage = len(seen) / float(len(stats.STATES) * len(stats.DRILLS))

    intels = [s["intel"] for s in samples]
    support_frac = sum(1 for s in samples if s["support"]) / n
    near_vals = [s["near"] for s in samples if s["combat"] > 0 and s["near"] < 9000]
    near_mean = sum(near_vals) / len(near_vals) if near_vals else 9999.0
    combat_frac = sum(1 for s in samples if s["combat"] > 0) / n

    # 各状态维度分布
    dims = {"intel": Counter(), "dist": Counter(), "bias": Counter(), "strength": Counter(),
            "ammo": Counter(), "phase": Counter(), "support": Counter()}
    dnames = ("intel", "dist", "bias", "strength", "ammo", "phase", "support")
    for s in samples:
        b = stats.decode_state(s["state_idx"])
        for k, v in zip(dnames, b):
            dims[k][v] += 1

    out = {
        "duration": round(duration, 1),
        "ended_state": ended_state,
        "survived": 1 if ended_state == "playing" else 0,
        "hp_end_frac": round(hp_fracs[-1], 3),
        "hp_min_frac": round(min(hp_fracs), 3),
        "hp_mean_frac": round(sum(hp_fracs) / n, 3),
        "dmg_taken": round(dmg, 1),
        "dmg_per_min": round(dmg / max(1e-6, duration / 60.0), 2),
        "late_dmg_per_min": round(late_dmg / max(1e-6, duration * 0.3 / 60.0), 2),
        "dmg_support_online": round(dmg_online, 1),
        "dmg_support_offline": round(dmg_offline, 1),
        "kills": int(kills),
        "kills_per_min": round(kills / max(1e-6, duration / 60.0), 2),
        "peak_alive": int(peak_alive),
        "peak_combat": int(peak_combat),
        "state_close_frac": round(close, 3),
        "state_screen_frac": round(screen, 3),
        "state_hold_frac": round(hold, 3),
        "drill_line_frac": round(dr_w.get("LINE", 0) / dr_total, 3),
        "flank_rate": round(flank, 3),
        "state_coverage": round(state_coverage, 3),
        "switch_per_squad_min": round(st_switches / squad_minutes, 2),
        "intel_mean": round(sum(intels) / n, 3),
        "support_frac": round(support_frac, 3),
        "near_mean": round(near_mean, 1),
        "combat_frac": round(combat_frac, 3),
        "total_squad_samples": int(sq_samples),
    }
    for k, c in dims.items():
        tot = max(1, sum(c.values()))
        out["dim_%s" % k] = {str(i): round(v / tot, 3) for i, v in sorted(c.items())}
    return out


def summarize(metric_list):
    """多次运行的均值（数值型字段）。"""
    if not metric_list:
        return {}
    keys = [k for k, v in metric_list[0].items() if isinstance(v, (int, float)) and not isinstance(v, bool)]
    out = {}
    for k in keys:
        out[k] = round(sum(m.get(k, 0.0) for m in metric_list) / len(metric_list), 4)
    for dim in ("intel", "dist", "bias", "strength", "ammo", "phase", "support"):
        k = "dim_" + dim
        acc = Counter()
        for m in metric_list:
            for i, v in m.get(k, {}).items():
                acc[i] += v
        tot = max(1e-9, sum(acc.values()))
        out[k] = {i: round(v / tot, 3) for i, v in sorted(acc.items())}
    return out
