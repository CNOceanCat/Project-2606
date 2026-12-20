"""AI 策略训练脚本（P1 方案A CMA-ES + P2 方案B 表格Q学习 + 交替训练）。

用法（在仓库根目录执行，建议设 PYTHONDONTWRITEBYTECODE=1）：
  python -m tools.ai_train.train --mode a --gens 20 --popsize 12 --workers 12
  python -m tools.ai_train.train --mode b --batches 15 --episodes 24 --workers 12
  python -m tools.ai_train.train --mode ab --rounds 3 --workers 12
  python -m tools.ai_train.train --mode eval --out-dir tools/ai_train/out

产物默认写到 resource/data/ai_policy.json；中间结果写到 tools/ai_train/out/。
训练目标：在固定玩家 bot 与确定性场景下提高 AI 战术有效性（对玩家造成伤害速度、
压低血线、避免无谓送兵），之后由 tools/ai_train/calibrate.py 用数值旋钮把玩家体验
标定回 tools/ai_train/out/target_profile.json 的难度曲线。
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import math
import os
import random
import sys
import time

from . import env as env_mod
from . import metrics as metrics_mod
from . import stats

# ---------------------------------------------------------------- 训练场景
# (scenario, seed, seconds, bot)。seed 2608 留作验收 held-out，训练用 2606/2607/2609。
A_SUITE = [
    ("live", 2606, 120.0, "circle"),
    ("scout", 2606, 60.0, "circle"),
    ("siege", 2606, 60.0, "circle"),
    ("combined", 2606, 90.0, "circle"),
    ("late", 2606, 90.0, "circle"),
    ("scout", 2607, 60.0, "kite"),
    ("combined", 2607, 90.0, "brawler"),
    ("late", 2609, 90.0, "strafe"),
]
B_EPISODE_KINDS = [
    ("live", 240.0, "circle"),
    ("combined", 90.0, "circle"),
    ("late", 90.0, "circle"),
    ("scout", 60.0, "kite"),
    ("siege", 60.0, "circle"),
]

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
DEFAULT_POLICY_PATH = stats.POLICY_PATH
GAMMA = 0.9
ALPHA = 0.15

_WORKER = {}


# ---------------------------------------------------------------- 奖励
def episode_reward(m):
    """单局对 AI 的奖励：伤害速度为主，损失（玩家击杀）做惩罚，击杀玩家强加分。"""
    if not m:
        return -1.0
    r = float(m.get("dmg_per_min", 0.0)) / 80.0
    r -= 0.20 * float(m.get("kills_per_min", 0.0)) / 18.0
    r += 0.15 * (1.0 - float(m.get("hp_end_frac", 1.0)))
    if not m.get("survived", 1):
        r += 1.5
    return r


def deepcopy_params(params):
    p = stats.default_params()
    if params:
        for k, v in params.items():
            if k in p:
                try:
                    p[k] = float(v)
                except (TypeError, ValueError):
                    pass
    return stats.clamp_params(p)


def normalize_x(x):
    lo = [stats.PARAM_BOUNDS[n][0] for n in stats.PARAM_NAMES]
    hi = [stats.PARAM_BOUNDS[n][1] for n in stats.PARAM_NAMES]
    return lo, hi


def params_to_x(params):
    lo, hi = normalize_x(None)
    p = deepcopy_params(params)
    return [max(0.0, min(1.0, (p[n] - lo[i]) / (hi[i] - lo[i]))) for i, n in enumerate(stats.PARAM_NAMES)]


def x_to_params(x):
    lo, hi = normalize_x(None)
    out = {}
    for i, n in enumerate(stats.PARAM_NAMES):
        v = max(0.0, min(1.0, float(x[i])))
        out[n] = lo[i] + v * (hi[i] - lo[i])
    return stats.clamp_params(out)


# ---------------------------------------------------------------- worker 侧
def _init_worker():
    _WORKER["env"] = env_mod.HeadlessEnv(use_policy=True)


def _get_env():
    if "env" not in _WORKER:
        _init_worker()
    return _WORKER["env"]


def _run_one(env, scenario, seed, seconds, bot, params, q=None, local_q=None):
    env.policy = {"params": stats.clamp_params(params or {}), "q": q or {},
                  "local_q": local_q or {}}
    env.use_policy = True
    env.reset(scenario=scenario, seed=seed, seconds=seconds, bot=bot)
    return env.run()


def _worker_eval_x(args):
    """一个 CMA 候选：跑完整 A_SUITE（带已训练的 B/L 表），返回 (x, reward, 明细)。"""
    x, suite, q, local_q = args
    params = x_to_params(x)
    env = _get_env()
    total = 0.0
    details = []
    for scenario, seed, seconds, bot in suite:
        tel = _run_one(env, scenario, seed, seconds, bot, params, q, local_q)
        m = metrics_mod.compute(tel["samples"], tel.get("final"), tel.get("ended_state", "playing"),
                                tel.get("seconds"))
        r = episode_reward(m)
        total += r
        details.append({"scenario": scenario, "seed": seed, "bot": bot, "reward": round(r, 4),
                        "dmg_per_min": m.get("dmg_per_min"), "kills_per_min": m.get("kills_per_min"),
                        "survived": m.get("survived"), "hp_min_frac": m.get("hp_min_frac"),
                        "duration": m.get("duration")})
    return list(x), total / max(1, len(suite)), details


# ---- B 训练：controller 覆盖 AIPOLICY.choose / choose_local，记录决策供导入 Q 学习
def _b_episode_worker(args):
    (params, q_sparse, local_q_sparse, epsilon, scenario, seed, seconds, bot,
     decision_seed) = args
    env = _get_env()
    mod = env.mod
    rng = random.Random(decision_seed)
    rng_local = random.Random(decision_seed + 7919)
    decisions = []
    local_decisions = []

    env.policy = {"params": stats.clamp_params(params or {}), "q": {}, "local_q": {}}
    env.use_policy = True
    # 先 reset（会启用 AIPOLICY 与参数），再覆盖 choose / choose_local 并注入探索用 Q
    env.reset(scenario=scenario, seed=seed, seconds=seconds, bot=bot)

    def _train_choose(game, cur):
        idx, buckets, mask = mod.ai_policy_state(game)
        prior = mod.ai_policy_prior(buckets, mask)
        feasible = [i for i in range(mod.AI_POLICY_N_ACTIONS)
                    if mod._ai_action_feasible(i, mask)] or [4]
        qrow = q_sparse.get(str(idx))
        scores = (list(qrow) if (qrow is not None and len(qrow) == mod.AI_POLICY_N_ACTIONS)
                  else prior)
        # B 数据收集不受指挥预算约束（预算在推理期扣，训练期放开以覆盖全部动作）
        game.ai_budget = 1e9
        if rng.random() < epsilon:
            a = rng.choice(feasible)
        else:
            a = max(feasible, key=lambda i: (scores[i], prior[i], -i))
        decisions.append([round(float(game.time), 3), int(idx), int(a), list(buckets)])
        return mod.AI_POLICY_ACTION_NAMES[a]

    def _train_choose_local(game, sq):
        ls, lb = mod.ai_local_state(game, sq)
        prior = mod.ai_local_prior(lb)
        lrow = local_q_sparse.get(str(ls))
        scores = list(lrow) if (lrow is not None and len(lrow) == len(mod.AI_LOCAL_ACTIONS)) \
            else prior
        feas = mod.ai_local_feasible(lb)
        feasible = [i for i in range(len(mod.AI_LOCAL_ACTIONS)) if feas[i]] or [0]
        if rng_local.random() < epsilon:
            a = rng_local.choice(feasible)
        else:
            a = max(feasible, key=lambda i: (scores[i], prior[i], -i))
        local_decisions.append([round(float(game.time), 3), int(ls), int(a), list(lb)])
        return mod.AI_LOCAL_ACTIONS[a]

    mod.AIPOLICY.choose = _train_choose
    mod.AIPOLICY.choose_local = _train_choose_local
    tel = env.run()
    # 还原控制方法，避免影响同进程后续任务
    for _m in ("choose", "choose_local"):
        try:
            delattr(mod.AIPOLICY, _m)
        except Exception:
            pass
    return {"telemetry": tel, "decisions": decisions, "local_decisions": local_decisions}


# ---------------------------------------------------------------- 评价与转换
def summarize_episodes(results):
    """把 [{scenario, seed, bot, reward, ...}] 聚合成均值字典。"""
    out = {}
    if not results:
        return out
    keys = [k for k in results[0] if isinstance(results[0][k], (int, float)) and k not in ("seed",)]
    for k in keys:
        out[k] = round(sum(float(r.get(k, 0.0)) for r in results) / len(results), 4)
    out["n"] = len(results)
    return out


def compute_transitions(decisions, telemetry, gamma=GAMMA):
    """把一局里的决策点 + 采样遥测转成 (s, a, r, s_next, terminal, buckets) 列表。"""
    samples = telemetry.get("samples", [])
    if not decisions or len(samples) < 2:
        return []
    dec_times = [d[0] for d in decisions]
    ended = telemetry.get("ended_state", "playing")
    terminal = ended != "playing"
    n = len(decisions)
    dmg_win = [0.0] * n
    kills_win = [0.0] * n
    for prev, cur in zip(samples[:-1], samples[1:]):
        t = cur["t"]
        # 找最后一个 dec_time <= t 的窗口
        w = -1
        for k in range(n - 1, -1, -1):
            if dec_times[k] <= t + 1e-9:
                w = k
                break
        if w < 0:
            continue
        drop = max(0.0, (prev["hp"] + prev["shield"]) - (cur["hp"] + cur["shield"]))
        dmg_win[w] += drop
        dk = cur.get("kills", 0) - prev.get("kills", 0)
        if dk > 0:
            kills_win[w] += dk
    out = []
    for k, (t, s, a, buckets) in enumerate(decisions):
        t_next = dec_times[k + 1] if k + 1 < n else float(telemetry.get("seconds", samples[-1]["t"]))
        s_next = decisions[k + 1][1] if k + 1 < n else int(samples[-1].get("state_idx", s))
        r = dmg_win[k] / 80.0 - 0.20 * kills_win[k]
        is_last = (k == n - 1)
        term = bool(is_last and terminal)
        if term:
            r += 1.5
        out.append({"s": int(s), "a": int(a), "r": round(r, 4), "s_next": int(s_next),
                    "terminal": term, "t": t, "t_next": t_next, "buckets": list(buckets)})
    return out


def q_update(q, transitions, prior_lookup, alpha=ALPHA, gamma=GAMMA):
    """批量表格 Q 学习更新；prior_lookup(s) 给未访问状态一个先验 Q 行。"""
    updated = 0
    for tr in transitions:
        s, a, r, s_next, term = tr["s"], tr["a"], tr["r"], tr["s_next"], tr["terminal"]
        row_s = q.get(s)
        if row_s is None:
            row_s = prior_lookup(s)
            q[s] = row_s
        if term:
            target = r
        else:
            row_next = q.get(s_next)
            if row_next is None:
                row_next = prior_lookup(s_next)
            target = r + gamma * max(row_next)
        row_s[a] = row_s[a] + alpha * (target - row_s[a])
        updated += 1
    return updated


def make_prior_lookup(mod, q):
    cache = {}

    def lookup(s):
        if s in cache:
            return list(cache[s])
        try:
            b = stats.decode_state(int(s))
            buckets = b
        except Exception:
            buckets = (3, 3, 3, 1, 1, 0, 1)
        mask = env_mod.state_mask(buckets)
        prior = mod.ai_policy_prior(buckets, mask)
        cache[s] = prior
        return list(prior)

    return lookup


def make_local_prior_lookup(mod):
    cache = {}

    def lookup(s):
        if s in cache:
            return list(cache[s])
        try:
            lb = stats.decode_local(int(s))
        except Exception:
            lb = (1, 1, 0)
        prior = mod.ai_local_prior(lb)
        cache[s] = prior
        return list(prior)

    return lookup


# ---------------------------------------------------------------- 流程
def load_existing(path):
    try:
        if path and os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return stats.sanitize_policy(data)
    except Exception:
        pass
    return {"params": stats.default_params(), "q": {}, "local_q": {}}


def save_policy_file(path, params, q, meta, local_q=None):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    stats.save_policy(path, stats.clamp_params(params), q, meta, local_q=local_q)


def q_sparse_to_int(q_sparse):
    out = {}
    for k, v in (q_sparse or {}).items():
        try:
            out[int(k)] = [float(x) for x in v]
        except (TypeError, ValueError):
            continue
    return out


def q_int_to_sparse(q):
    return {str(int(k)): [float(x) for x in v] for k, v in q.items()}


def run_a(args, policy):
    """CMA-ES 优化 A 参数；返回 (best_params, best_reward)。"""
    import cma
    params0 = deepcopy_params(policy.get("params"))
    x0 = params_to_x(params0)
    popsize = int(getattr(args, "popsize", 12))
    es = cma.CMAEvolutionStrategy(
        x0, 0.20,
        {"bounds": [[0.0] * len(x0), [1.0] * len(x0)], "popsize": popsize,
         "seed": int(getattr(args, "seed", 2606)), "verbose": -9,
         "maxiter": int(getattr(args, "gens", 15))})
    best_x, best_score = list(x0), -1e9
    best_rel = None
    # 先评估起点，作为对照
    q_sparse = policy.get("q", {}) or {}
    local_q_sparse = policy.get("local_q", {}) or {}
    with cf.ProcessPoolExecutor(max_workers=int(args.workers), initializer=_init_worker) as pool:
        def evaluate(xs):
            tasks = [(list(x), A_SUITE, q_sparse, local_q_sparse) for x in xs]
            return list(pool.map(_worker_eval_x, tasks))
        res = evaluate([x0])
        start_score = res[0][1]
        print("[A] start(prior/default) mean reward=%.4f" % start_score, flush=True)
        best_score = start_score
        best_rel = res[0][2]
        gens = int(getattr(args, "gens", 15))
        for gen in range(gens):
            t0 = time.time()
            solutions = es.ask()
            results = evaluate(solutions)
            fits = [r[1] for r in results]
            es.tell(solutions, [-f for f in fits])
            bi = max(range(len(fits)), key=lambda i: fits[i])
            if fits[bi] > best_score + 1e-9:
                best_score = fits[bi]
                best_x = list(solutions[bi])
                best_rel = results[bi][2]
            es.disp()
            print("[A] gen %d/%d best=%.4f (gen best=%.4f) start=%.4f wall=%.1fs"
                  % (gen + 1, gens, best_score, fits[bi], start_score, time.time() - t0), flush=True)
            meta = {"stage": "A", "gen": gen + 1, "best_reward": round(best_score, 4),
                    "start_reward": round(start_score, 4), "episodes": best_rel,
                    "training_seeds": [s[1] for s in A_SUITE],
                    "held_out": {"seed": 2608, "note": "验收用，不参与训练"}}
            save_policy_file(args.out, x_to_params(best_x), policy.get("q", {}), meta,
                             local_q=policy.get("local_q", {}))
    return x_to_params(best_x), best_score, best_rel


def run_b(args, policy, q_int=None, local_q_int=None):
    """表格 Q 学习收集数据并更新 B 的 Q 表（全局 27 动作 + 局部 3 动作分层）。

    返回 (q_sparse, local_q_sparse, summary)。
    """
    params = deepcopy_params(policy.get("params"))
    q = q_int if q_int is not None else q_sparse_to_int(policy.get("q"))
    local_q = (local_q_int if local_q_int is not None
               else q_sparse_to_int(policy.get("local_q")))
    batches = int(getattr(args, "batches", 10))
    eps_per_batch = int(getattr(args, "episodes", 24))
    workers = int(args.workers)
    decision_seed0 = int(getattr(args, "seed", 2606))
    all_returns = []
    # 先取 module 引用给 prior lookup（在父进程加载一次主文件）
    mod, _ = env_mod.load_module()
    with cf.ProcessPoolExecutor(max_workers=workers, initializer=_init_worker) as pool:
        for batch in range(batches):
            t0 = time.time()
            epsilon = max(0.05, 0.40 * (1.0 - batch / max(1, batches)))
            tasks = []
            for i in range(eps_per_batch):
                scenario, seconds, bot = B_EPISODE_KINDS[(batch * eps_per_batch + i) % len(B_EPISODE_KINDS)]
                seed = 2606 + ((batch * 7 + i) % 10)
                tasks.append((params, q_int_to_sparse(q), q_int_to_sparse(local_q),
                              epsilon, scenario, seed, seconds, bot,
                              decision_seed0 + batch * 100 + i))
            res = list(pool.map(_b_episode_worker, tasks))
            transitions = []
            local_transitions = []
            returns = []
            for r in res:
                transitions.extend(compute_transitions(r["decisions"], r["telemetry"]))
                local_transitions.extend(compute_transitions(
                    r.get("local_decisions", []), r["telemetry"]))
                m = metrics_mod.compute(r["telemetry"]["samples"], r["telemetry"].get("final"),
                                        r["telemetry"].get("ended_state", "playing"),
                                        r["telemetry"].get("seconds"))
                returns.append(episode_reward(m))
            rv = sum(returns) / max(1, len(returns))
            all_returns.append(rv)
            lookup = make_prior_lookup(mod, q)
            n_upd = q_update(q, transitions, lookup)
            llookup = make_local_prior_lookup(mod)
            ln_upd = q_update(local_q, local_transitions, llookup)
            meta = {"stage": "B", "batch": batch + 1, "epsilon": round(epsilon, 3),
                    "transitions": len(transitions), "updated": n_upd,
                    "local_transitions": len(local_transitions), "local_updated": ln_upd,
                    "reward_mean": round(rv, 4),
                    "q_states": len(q), "local_q_states": len(local_q),
                    "episodes": eps_per_batch,
                    "returns": [round(x, 4) for x in returns]}
            save_policy_file(args.out, params, q_int_to_sparse(q), meta,
                             local_q=q_int_to_sparse(local_q))
            print("[B] batch %d/%d eps=%.2f trans=%d upd=%d local_trans=%d local_upd=%d "
                  "reward=%.4f q_states=%d local_q_states=%d wall=%.1fs"
                  % (batch + 1, batches, epsilon, len(transitions), n_upd,
                     len(local_transitions), ln_upd, rv, len(q), len(local_q),
                     time.time() - t0), flush=True)
    summary = {"batches": batches, "episodes": batches * eps_per_batch,
               "q_states": len(q), "local_q_states": len(local_q),
               "mean_reward": round(sum(all_returns) / max(1, len(all_returns)), 4)}
    return q_int_to_sparse(q), q_int_to_sparse(local_q), summary


def _eval_one(arg):
    spec, params, q, local_q = arg
    e = env_mod.HeadlessEnv(use_policy=True)
    scenario, seed, seconds, bot = spec
    tel = _run_one(e, scenario, seed, seconds, bot, params, q, local_q)
    m = metrics_mod.compute(tel["samples"], tel.get("final"), tel.get("ended_state", "playing"),
                            tel.get("seconds"))
    return {"scenario": scenario, "seed": seed, "bot": bot, "metrics": m,
            "reward": round(episode_reward(m), 4)}


def eval_policy(args, policy):
    """在 held-out 组合上评估当前策略（A+B+L 全开）。"""
    params = deepcopy_params(policy.get("params"))
    q = policy.get("q", {})
    local_q = policy.get("local_q", {})
    mod, _ = env_mod.load_module()
    suite = [
        ("live", 2606, 900.0, "circle"),
        ("live", 2608, 900.0, "circle"),
        ("live", 2607, 900.0, "circle"),
        ("scout", 2606, 60.0, "circle"),
        ("siege", 2606, 60.0, "circle"),
        ("combined", 2606, 90.0, "circle"),
        ("late", 2606, 90.0, "circle"),
        ("scout", 2607, 60.0, "kite"),
        ("combined", 2607, 60.0, "brawler"),
        ("late", 2609, 60.0, "strafe"),
    ]
    with cf.ProcessPoolExecutor(max_workers=int(args.workers)) as pool:
        rows = list(pool.map(_eval_one, [(s, params, q, local_q) for s in suite]))
    print("[eval] policy params+q_states=%d local_q_states=%d" % (len(q), len(local_q)),
          flush=True)
    for row in rows:
        m = row["metrics"]
        print("  %-8s seed=%s dmg/min=%-7s kills/min=%-6s hp_min=%-5s survived=%s dur=%-6s reward=%.3f"
              % (row["scenario"], row["seed"], m.get("dmg_per_min"), m.get("kills_per_min"),
                 m.get("hp_min_frac"), m.get("survived"), m.get("duration"), row["reward"]),
              flush=True)
    os.makedirs(OUT_DIR, exist_ok=True)
    outp = os.path.join(OUT_DIR, "eval_policy.json")
    with open(outp, "w", encoding="utf-8") as f:
        json.dump({"rows": rows}, f, ensure_ascii=False, indent=1)
    print("[eval] saved", outp, flush=True)
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description="Project 2606 AI policy training")
    ap.add_argument("--mode", choices=("a", "b", "ab", "eval"), default="a")
    ap.add_argument("--out", default=DEFAULT_POLICY_PATH)
    ap.add_argument("--workers", type=int, default=min(12, os.cpu_count() or 4))
    ap.add_argument("--seed", type=int, default=2606)
    ap.add_argument("--gens", type=int, default=15)
    ap.add_argument("--popsize", type=int, default=12)
    ap.add_argument("--batches", type=int, default=10)
    ap.add_argument("--episodes", type=int, default=24)
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--fresh", action="store_true", help="忽略已有策略文件，从默认参数/空Q开始")
    args = ap.parse_args(argv)
    os.makedirs(OUT_DIR, exist_ok=True)
    if args.mode == "eval":
        policy = load_existing(args.out)
        if args.fresh:
            policy = {"params": stats.default_params(), "q": {}, "local_q": {}}
        eval_policy(args, policy)
        return 0
    policy = ({"params": stats.default_params(), "q": {}, "local_q": {}}
              if args.fresh else load_existing(args.out))
    if args.mode == "a":
        params, score, rel = run_a(args, policy)
        print("[A] done best=%.4f params=%s" % (score, json.dumps(params, ensure_ascii=False)),
              flush=True)
        return 0
    if args.mode == "b":
        q, local_q, summary = run_b(args, policy)
        print("[B] done %s" % json.dumps(summary, ensure_ascii=False), flush=True)
        return 0
    # ab 交替
    for rnd in range(int(args.rounds)):
        print("=== round %d/%d ===" % (rnd + 1, args.rounds), flush=True)
        args.out_round_a = args.out
        params, score, rel = run_a(args, policy)
        policy["params"] = params
        q, local_q, summary = run_b(args, policy)
        policy["q"] = q
        policy["local_q"] = local_q
        policy["params"] = params
        meta = {"stage": "AB", "round": rnd + 1, "a_reward": round(score, 4),
                "b_summary": summary}
        save_policy_file(args.out, params, q, meta, local_q=local_q)
        print("[AB] round %d done a_reward=%.4f b_reward=%.4f q_states=%d local_q_states=%d"
              % (rnd + 1, score, summary.get("mean_reward", 0.0),
                 summary.get("q_states", 0), summary.get("local_q_states", 0)),
              flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
