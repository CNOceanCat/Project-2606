"""P0 基线：锁定难度目标 profile 与耗时 benchmark。

用法（仓库根目录）：
    python -m tools.ai_train.baseline --mode target
    python -m tools.ai_train.baseline --mode benchmark
    python -m tools.ai_train.baseline --mode scenarios
    python -m tools.ai_train.baseline --mode all
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import sys
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.ai_train import metrics, stats  # noqa: E402
from tools.ai_train.env import GAME_FILE, HeadlessEnv, SCENARIO_SECONDS  # noqa: E402

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
TARGET_PATH = os.path.join(OUT_DIR, "target_profile.json")
BENCH_PATH = os.path.join(OUT_DIR, "benchmark.json")

TOLERANCE = {
    "dmg_per_min": 0.15,
    "kills_per_min": 0.25,
    "hp_mean_frac": 0.10,
    "hp_end_frac": 0.20,
    "duration": 0.10,
    "peak_alive": 0.20,
}


def game_sha256():
    h = hashlib.sha256()
    with open(GAME_FILE, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run_episode(env=None, seed=2606, scenario="live", difficulty=1, bot="circle",
                seconds=None, policy=None, use_policy=False):
    env = env or HeadlessEnv(seed=seed, difficulty=difficulty, bot=bot, policy=policy,
                             use_policy=use_policy)
    env.policy = stats.sanitize_policy(policy) if policy else stats.load_policy()
    env.use_policy = bool(use_policy)
    env.reset(scenario=scenario, seconds=seconds, seed=seed, bot=bot)
    tel = env.run(seconds=seconds)
    m = metrics.compute(tel["samples"], tel.get("final"),
                        tel.get("ended_state", "playing"), tel.get("seconds"))
    return {"metrics": m, "telemetry": tel}


def decimate_curve(samples, step=5.0):
    out = []
    next_t = 0.0
    hp0 = max(1.0, float(samples[0]["hp"])) if samples else 1.0
    for s in samples:
        if s["t"] >= next_t:
            out.append([round(s["t"], 1), round(s["hp"] / hp0, 3), int(s["alive"]), int(s["kills"])])
            next_t = s["t"] + step
    return out


def cmd_target(seeds=(2606, 2607, 2608), seconds=900.0, out=TARGET_PATH, save=True):
    runs = []
    t0 = time.time()
    for seed in seeds:
        ep0 = time.time()
        r = run_episode(seed=seed, scenario="live", difficulty=1, bot="circle",
                        seconds=seconds, use_policy=False)
        m = r["metrics"]
        runs.append({"seed": seed, "metrics": m,
                     "curve": decimate_curve(r["telemetry"]["samples"]),
                     "wall_seconds": round(time.time() - ep0, 1)})
        print("[target] seed=%s time=%.0fs survived=%s dmg/min=%s kills/min=%s hp_min=%s dt=%.1fs" % (
            seed, m.get("duration", 0), m.get("survived"), m.get("dmg_per_min"),
            m.get("kills_per_min"), m.get("hp_min_frac"), time.time() - ep0), flush=True)
    mean = metrics.summarize([r["metrics"] for r in runs])
    profile = {
        "meta": {
            "locked_at": _dt.datetime.now().isoformat(timespec="seconds"),
            "game_sha256": game_sha256(),
            "difficulty": 1,
            "bot": "circle",
            "scenario": "live",
            "seconds": seconds,
            "seeds": list(seeds),
            "note": "2026-12-19 难度下调后的探针基线；AI 变聪明后用 calibrate.py 把玩家体感拉回此带内",
            "wall_seconds": round(time.time() - t0, 1),
        },
        "tolerance": dict(TOLERANCE),
        "mean": mean,
        "runs": runs,
    }
    if save:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(profile, f, ensure_ascii=False, indent=1)
        print("[target] saved", out)
    return profile


def cmd_scenarios(seeds=(2606,), out_dir=OUT_DIR, seconds_scale=1.0, save=True):
    res = {}
    for scen in ("scout", "siege", "combined", "late"):
        secs = SCENARIO_SECONDS[scen] * seconds_scale
        ms = []
        for seed in seeds:
            ep0 = time.time()
            r = run_episode(seed=seed, scenario=scen, difficulty=1, bot="circle",
                            seconds=secs, use_policy=False)
            m = r["metrics"]
            ms.append(m)
            print("[scenario] %-8s seed=%s dmg/min=%s kills=%s hp_min=%s near=%s wall=%.1fs" % (
                scen, seed, m.get("dmg_per_min"), m.get("kills"), m.get("hp_min_frac"),
                m.get("near_mean"), time.time() - ep0), flush=True)
        res[scen] = {"mean": metrics.summarize(ms), "runs": ms}
    if save:
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, "scenarios_baseline.json"), "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1)
    return res


def cmd_benchmark(out=BENCH_PATH, save=True):
    env = HeadlessEnv(seed=2606, difficulty=1, bot="circle", use_policy=False)
    cases = [
        ("scout", "circle", 60.0),
        ("siege", "circle", 60.0),
        ("combined", "circle", 90.0),
        ("late", "circle", 90.0),
        ("live", "circle", 300.0),
        ("scout", "kite", 60.0),
        ("scout", "brawler", 60.0),
        ("scout", "strafe", 60.0),
    ]
    rows = []
    t0 = time.time()
    for scen, bot, secs in cases:
        ep0 = time.time()
        r = run_episode(env=env, seed=2606, scenario=scen, difficulty=1, bot=bot,
                        seconds=secs, use_policy=False)
        wall = time.time() - ep0
        rows.append({
            "scenario": scen, "bot": bot, "seconds": secs,
            "wall_seconds": round(wall, 2),
            "sim_seconds_per_wall_second": round(secs / max(wall, 1e-6), 1),
            "dmg_per_min": r["metrics"].get("dmg_per_min"),
            "kills": r["metrics"].get("kills"),
        })
        print("[bench] %-8s %-8s %.0fs sim -> %.1fs wall (%.1fx)" % (
            scen, bot, secs, wall, secs / max(wall, 1e-6)), flush=True)
    data = {
        "meta": {
            "measured_at": _dt.datetime.now().isoformat(timespec="seconds"),
            "game_sha256": game_sha256(),
            "cpu_count": os.cpu_count(),
        },
        "cases": rows,
        "total_wall_seconds": round(time.time() - t0, 1),
    }
    if save:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        print("[bench] saved", out)
    return data


def main(argv=None):
    ap = argparse.ArgumentParser(description="P0 基线工具")
    ap.add_argument("--mode", choices=("target", "benchmark", "scenarios", "all"), default="all")
    ap.add_argument("--seeds", default="2606,2607,2608")
    ap.add_argument("--seconds", type=float, default=900.0)
    ap.add_argument("--out-dir", default=OUT_DIR)
    ap.add_argument("--no-save", action="store_true")
    args = ap.parse_args(argv)
    seeds = tuple(int(s) for s in args.seeds.split(",") if s.strip())
    try:
        if args.mode in ("target", "all"):
            cmd_target(seeds=seeds, seconds=args.seconds,
                       out=os.path.join(args.out_dir, "target_profile.json"), save=not args.no_save)
        if args.mode in ("scenarios", "all"):
            cmd_scenarios(seeds=seeds[:1], out_dir=args.out_dir, save=not args.no_save)
        if args.mode in ("benchmark", "all"):
            cmd_benchmark(out=os.path.join(args.out_dir, "benchmark.json"), save=not args.no_save)
    except Exception:
        traceback.print_exc()
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
