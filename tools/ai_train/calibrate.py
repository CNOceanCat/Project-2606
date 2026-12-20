"""数值标定：AI 变聪明后，用数值旋钮把玩家体验拉回 target_profile 目标带。

旋钮顺序（逐级，越靠前优先使用）：
  enemy_dmg → spawn_rate → DIRECTOR(预算) → SPAWN(刷新间隔) → enemy_hp → 时间成长
每个旋钮都是一个乘法因子（1.0 = 保持 2026-12-19 下调后的现数值），
标定只做“下调”（降温）：enemy_dmg/spawn_rate/director/enemy_hp/growth ≤ 1，
spawn（刷新间隔）≥ 1。

用法：
  python -m tools.ai_train.calibrate --policy resource/data/ai_policy.json
  python -m tools.ai_train.calibrate --policy resource/data/ai_policy.json --apply
--apply 会把标定得到的数值写回主文件常量（并用正则替换，失败则不写并报错）。

注意：本脚本不修改 resource/data/ai_policy.json 的 params/q，只产出 calibration.json；
若传 --policy-meta，则把 tuning 记进 ai_policy.json 的 meta.calibration 便于追溯。
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import re
import sys

from . import env as env_mod
from . import metrics as metrics_mod
from . import stats

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
TARGET_PATH = os.path.join(OUT_DIR, "target_profile.json")

# (knob, 方向)  方向 -1: 因子越小越弱；+1: 因子越大（刷新间隔越长）越弱
KNOB_ORDER = [
    ("enemy_dmg", -1),
    ("spawn_rate", -1),
    ("director", -1),
    ("spawn", +1),
    ("enemy_hp", -1),
    ("growth", -1),
]
KNOB_RANGES = {
    "enemy_dmg": (0.40, 1.00),
    "spawn_rate": (0.40, 1.00),
    "director": (0.40, 1.00),
    "spawn": (1.00, 2.40),
    "enemy_hp": (0.40, 1.00),
    "growth": (0.40, 1.00),
}


def _eval_worker(args):
    policy, tuning, seeds, seconds, difficulty, bot = args
    env = env_mod.HeadlessEnv(use_policy=True, policy=policy, tuning=tuning,
                              difficulty=difficulty, bot=bot)
    rows = []
    for seed in seeds:
        env.tuning = dict(tuning)
        env.reset(scenario="live", seed=seed, seconds=seconds, bot=bot)
        tel = env.run()
        m = metrics_mod.compute(tel["samples"], tel.get("final"),
                                tel.get("ended_state", "playing"), tel.get("seconds"))
        rows.append({"seed": seed, "metrics": m})
    return rows


def _eval_tuning(policy, tuning, seeds, seconds, difficulty, bot, workers):
    tasks = [(policy, tuning, [s], seconds, difficulty, bot) for s in seeds]
    with cf.ProcessPoolExecutor(max_workers=min(workers, max(1, len(seeds)))) as pool:
        out = list(pool.map(_eval_worker, tasks))
    rows = [r[0] for r in out]
    keys = sorted({k for r in rows for k, v in r["metrics"].items()
                   if isinstance(v, (int, float))})
    mean = {}
    for k in keys:
        vals = [float(r["metrics"].get(k, 0.0)) for r in rows]
        mean[k] = round(sum(vals) / len(vals), 4)
    return rows, mean


def deviation(mean, target_mean, tolerance):
    details = {}
    for k, tol in tolerance.items():
        t = float(target_mean.get(k, 0.0))
        c = float(mean.get(k, 0.0))
        if tol <= 0:
            continue
        if abs(t) < 0.5 and not k.endswith("per_min"):
            # 分数型指标（hp_end_frac 等）接近 0 时相对容差会失真，按绝对带比较
            details[k] = round(abs(c - t) / tol, 3)
        elif abs(t) < 1e-9:
            continue
        else:
            details[k] = round(abs(c - t) / (abs(t) * tol), 3)
    if not details:
        return 0.0, details
    return round(max(details.values()), 3), details


def pressure_ratio(mean, target_mean):
    """相对目标的“压力比”：1.0=一致，>1=AI 偏强。"""
    def ratio(k, invert=False):
        t = float(target_mean.get(k, 0.0))
        c = float(mean.get(k, 0.0))
        if invert:
            t, c = 1.0 - t, 1.0 - c
        return c / t if abs(t) > 1e-6 else 1.0
    return round(0.5 * ratio("dmg_per_min") + 0.25 * ratio("kills_per_min")
                 + 0.25 * ratio("hp_end_frac", invert=True), 4)


def calibrate(args):
    with open(args.target, "r", encoding="utf-8") as f:
        target = json.load(f)
    target_mean = target.get("mean", {})
    tolerance = target.get("tolerance", {})
    seeds = args.seeds or target.get("meta", {}).get("seeds", [2606, 2607, 2608])
    seconds = float(args.seconds or target.get("meta", {}).get("seconds", 900.0))
    difficulty = int(target.get("meta", {}).get("difficulty", 1))
    bot = target.get("meta", {}).get("bot", "circle")
    policy = stats.sanitize_policy(stats.load_policy(args.policy)) if args.policy else stats.load_policy()
    tuning = {k: 1.0 for k, _ in KNOB_ORDER}
    history = []

    def evaluate(tun, tag):
        rows, mean = _eval_tuning(policy, tun, seeds, seconds, difficulty, bot, args.workers)
        dev, dev_details = deviation(mean, target_mean, tolerance)
        pr = pressure_ratio(mean, target_mean)
        rec = {"tag": tag, "tuning": dict(tun), "mean": mean, "deviation": dev,
               "deviation_details": dev_details, "pressure_ratio": pr,
               "rows": [{"seed": r["seed"], "metrics": r["metrics"]} for r in rows]}
        history.append(rec)
        print("[cal] %-26s dev=%.3f max_detail=%s pressure=%.3f dmg/min=%.1f kills/min=%.1f "
              "hp_end=%.3f dur=%.0f"
              % (tag, dev, dev_details, pr, mean.get("dmg_per_min", 0.0),
                 mean.get("kills_per_min", 0.0), mean.get("hp_end_frac", 0.0),
                 mean.get("duration", 0.0)), flush=True)
        return rec

    base = evaluate(tuning, "baseline(policy)")
    best = base
    if best["deviation"] <= args.good_dev:
        tuning = dict(best["tuning"])
        return {"tuning": tuning, "history": history, "final": best}
    if best["pressure_ratio"] <= 1.0:
        print("[cal] pressure_ratio=%.3f <= 1.0: AI 不比目标更强，无需下调数值"
              % best["pressure_ratio"], flush=True)
        return {"tuning": dict(best["tuning"]), "history": history, "final": best}

    for knob, direction in KNOB_ORDER:
        if best["deviation"] <= args.good_dev:
            break
        lo, hi = KNOB_RANGES[knob]
        # 只下调数值：压力仍偏强时才往“减弱”方向走
        if best["pressure_ratio"] <= 1.0:
            print("[cal] pressure<=1 at knob %s, skip" % knob, flush=True)
            continue
        # 二分：目标 pressure_ratio ≈ 1
        m_weak = lo if direction < 0 else hi
        m_strong = hi if direction < 0 else lo
        a, b = m_weak, m_strong   # a=最弱端, b=最强端(当前 1.0)
        cur_best = best
        for it in range(int(args.iters)):
            if cur_best["deviation"] <= args.good_dev:
                break
            mid = round((a + b) / 2.0, 4)
            trial = dict(best["tuning"])
            trial[knob] = mid
            rec = evaluate(trial, "%s=%.3f" % (knob, mid))
            if rec["deviation"] < cur_best["deviation"]:
                cur_best = rec
                best = rec
            pr = rec["pressure_ratio"]
            if pr > 1.02:
                # 还是偏强 → 需要更弱，把当前 mid 当作新的最强端
                b = mid
            else:
                # 偏弱或命中 → 向更强端收
                a = mid
            if abs(pr - 1.0) <= 0.06:
                # 压力已对齐，继续尝试微调一次再停
                if rec["deviation"] <= args.good_dev:
                    break
                b = mid
        # 保留本旋钮的最优记录
        best = min([r for r in history], key=lambda r: r["deviation"])
        print("[cal] knob %s picked best dev=%.3f tuning=%s"
              % (knob, best["deviation"], {k: round(v, 4) for k, v in best["tuning"].items()}),
              flush=True)
    final = min(history, key=lambda r: r["deviation"])
    return {"tuning": final["tuning"], "history": history, "final": final}


def compute_values(tuning):
    """把标定因子换算成主文件常量建议值（以当前源码数值为基准）。"""
    mod, _ = env_mod.load_module()
    cfg = env_mod._CACHE.get("DEFAULT_TUNING_CFG")
    if cfg is None:
        # 触发一次 reset 以缓存默认配置
        e = env_mod.HeadlessEnv(use_policy=False)
        e.mod = mod
        e.reset(scenario="live", seed=2606, seconds=1.0, bot="circle")
        cfg = env_mod._CACHE["DEFAULT_TUNING_CFG"]
    base = cfg["DIFFICULTY"][1]
    out = {
        "DIFFICULTY[1].enemy_dmg": round(base["enemy_dmg"] * tuning.get("enemy_dmg", 1.0), 4),
        "DIFFICULTY[1].spawn_rate": round(base["spawn_rate"] * tuning.get("spawn_rate", 1.0), 4),
        "DIFFICULTY[1].enemy_hp": round(base["enemy_hp"] * tuning.get("enemy_hp", 1.0), 4),
        "DIRECTOR.allow_base": round(cfg["DIRECTOR"]["allow_base"] * tuning.get("director", 1.0), 4),
        "DIRECTOR.allow_per_sec": round(cfg["DIRECTOR"]["allow_per_sec"] * tuning.get("director", 1.0), 4),
        "SPAWN.base_interval": round(cfg["SPAWN"]["base_interval"] * tuning.get("spawn", 1.0), 4),
        "SPAWN.min_interval": round(cfg["SPAWN"]["min_interval"] * tuning.get("spawn", 1.0), 4),
        "BALANCE.enemy_scale_per_sec": round(cfg["BALANCE"]["enemy_scale_per_sec"] * tuning.get("growth", 1.0), 8),
        "BALANCE.enemy_damage_scale_per_sec": round(cfg["BALANCE"]["enemy_damage_scale_per_sec"] * tuning.get("growth", 1.0), 8),
        "BALANCE.armor_scale_per_sec": round(cfg["BALANCE"]["armor_scale_per_sec"] * tuning.get("growth", 1.0), 8),
    }
    return out


def apply_to_main(path, tuning):
    """把标定数值写回主文件常量（精确正则替换）。"""
    values = compute_values(tuning)
    with open(path, "r", encoding="utf-8") as f:
        src = f.read()
    orig = src

    def sub_line(pattern, repl):
        nonlocal src
        new, n = re.subn(pattern, repl, src, count=1, flags=re.M)
        if n != 1:
            raise RuntimeError("pattern not found or ambiguous: %r" % pattern)
        src = new

    v = values
    # DIFFICULTY[1] 行
    m = re.search(r'^\s*1:\s*\{[^\n]*\},\s*$', src, flags=re.M)
    if not m:
        raise RuntimeError("DIFFICULTY[1] line not found")
    line = m.group(0)
    line = re.sub(r'"enemy_hp":\s*[0-9.]+', '"enemy_hp": %s' % v["DIFFICULTY[1].enemy_hp"], line)
    line = re.sub(r'"enemy_dmg":\s*[0-9.]+', '"enemy_dmg": %s' % v["DIFFICULTY[1].enemy_dmg"], line)
    line = re.sub(r'"spawn_rate":\s*[0-9.]+', '"spawn_rate": %s' % v["DIFFICULTY[1].spawn_rate"], line)
    src = src[:m.start()] + line + src[m.end():]
    sub_line(r'("allow_base":\s*)[0-9.]+', r'\g<1>%s' % v["DIRECTOR.allow_base"])
    sub_line(r'("allow_per_sec":\s*)[0-9.]+', r'\g<1>%s' % v["DIRECTOR.allow_per_sec"])
    sub_line(r'("base_interval":\s*)[0-9.]+', r'\g<1>%s' % v["SPAWN.base_interval"])
    sub_line(r'("min_interval":\s*)[0-9.]+', r'\g<1>%s' % v["SPAWN.min_interval"])
    sub_line(r'("enemy_scale_per_sec":\s*)[0-9.]+(?:\s*/\s*[0-9.]+)?', r'\g<1>%s' % v["BALANCE.enemy_scale_per_sec"])
    sub_line(r'("enemy_damage_scale_per_sec":\s*)[0-9.]+(?:\s*/\s*[0-9.]+)?',
             r'\g<1>%s' % v["BALANCE.enemy_damage_scale_per_sec"])
    sub_line(r'("armor_scale_per_sec":\s*)[0-9.]+(?:\s*/\s*[0-9.]+)?',
             r'\g<1>%s' % v["BALANCE.armor_scale_per_sec"])
    if src == orig:
        raise RuntimeError("nothing changed")
    with open(path, "w", encoding="utf-8") as f:
        f.write(src)
    return values


def main(argv=None):
    ap = argparse.ArgumentParser(description="Project 2606 difficulty calibration")
    ap.add_argument("--policy", default=stats.POLICY_PATH)
    ap.add_argument("--target", default=TARGET_PATH)
    ap.add_argument("--seeds", type=int, nargs="*", default=None)
    ap.add_argument("--seconds", type=float, default=None)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--iters", type=int, default=3)
    ap.add_argument("--good-dev", type=float, default=0.85,
                    help="最大归一化偏差低于此值即认为落回目标带")
    ap.add_argument("--apply", action="store_true", help="把标定数值写回主文件常量")
    ap.add_argument("--main-file", default=env_mod.GAME_FILE)
    ap.add_argument("--out", default=os.path.join(OUT_DIR, "calibration.json"))
    args = ap.parse_args(argv)
    os.makedirs(OUT_DIR, exist_ok=True)
    res = calibrate(args)
    final = res["final"]
    values = compute_values(res["tuning"])
    payload = {
        "tuning": res["tuning"],
        "recommended_values": values,
        "final_deviation": final["deviation"],
        "final_mean": final["mean"],
        "pressure_ratio": final["pressure_ratio"],
        "history": [{"tag": h["tag"], "tuning": h["tuning"], "deviation": h["deviation"],
                     "deviation_details": h["deviation_details"],
                     "pressure_ratio": h["pressure_ratio"]} for h in res["history"]],
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    print("[cal] saved %s  final dev=%.3f tuning=%s"
          % (args.out, final["deviation"], res["tuning"]), flush=True)
    print("[cal] recommended values:", json.dumps(values, ensure_ascii=False), flush=True)
    if args.apply:
        try:
            applied = apply_to_main(args.main_file, res["tuning"])
            print("[cal] applied to %s: %s" % (args.main_file, json.dumps(applied, ensure_ascii=False)),
                  flush=True)
        except RuntimeError as exc:
            if "nothing changed" in str(exc):
                print("[cal] no numeric change needed; %s already matches baseline" % args.main_file,
                      flush=True)
            else:
                raise
    return 0 if final["deviation"] <= 1.0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
