"""敌人 AI 策略运行时回归测试（v2：27 全局动作 + 12×3 局部动作分层）。

覆盖：
  1. 运行时状态编码 / 规则先验与 tools.ai_train.stats 一致（全局 27 维 + 局部 12×3）；
  2. 参数注入（A 方案）写入 SQUAD_CFG 与 game.ai_params；
  3. Q 表命中时按 Q 选动作，未覆盖状态回退规则先验；
  4. 指挥预算门控、目标优先级切换成本与滞后（state_switch_margin）；
  5. PROJECT2606_AI_POLICY=0 / set_policy(None) 回退手写 learn_apply 规则；
  6. 真实 Game 上策略层可运行、目标优先级影响索敌、局部动作可路由。
"""
import json
import os
import sys
import tempfile
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS_DIR)
sys.path.insert(0, TOOLS_DIR)
sys.path.insert(0, ROOT)
from smoke_test import load_module  # noqa: E402


def _assert(cond, msg):
    if not cond:
        raise AssertionError(msg)


def _bucket_combos():
    for intel in range(4):
        for dist in range(4):
            for bias in range(4):
                for strength in range(3):
                    for ammo in range(2):
                        for phase in range(3):
                            for sup in range(2):
                                yield (intel, dist, bias, strength, ammo, phase, sup)


def test_stats_consistency(mod):
    from tools.ai_train import stats
    for buckets in _bucket_combos():
        intel, dist, bias, strength, ammo, phase, sup = buckets
        fmask = stats.feasible_mask(*buckets)

        def _bits(fm):
            m = 0
            if fm[0]:
                m |= 1
            if fm[6]:
                m |= 2
            if fm[4]:   # PLAYER_FIRST SCREEN/FLANK：只受 strength>0 约束
                m |= 4
            return m

        mask = _bits(fmask)
        idx = stats.encode_state(*buckets)
        _assert(0 <= idx < mod.AI_POLICY_N_STATES, "state idx out of range")
        r_prior = stats.rule_prior(*buckets)
        m_prior = mod.ai_policy_prior(buckets, mask)
        _assert(len(r_prior) == 27 and len(m_prior) == 27, "prior length")
        for i in range(27):
            _assert(abs(r_prior[i] - m_prior[i]) < 1e-6,
                    "prior mismatch idx=%d i=%d %r vs %r" % (idx, i, r_prior[i], m_prior[i]))
    # 局部 12 状态先验一致
    for i in range(12):
        s, a, n = stats.decode_local(i)
        _assert(mod.ai_local_state is not None, "missing ai_local_state")
        r_lp = stats.local_prior(s, a, n)
        m_lp = mod.ai_local_prior((s, a, n))
        for k in range(3):
            _assert(abs(r_lp[k] - m_lp[k]) < 1e-6,
                    "local prior mismatch i=%d k=%d %r vs %r" % (i, k, r_lp[k], m_lp[k]))
        enc = stats.encode_local(s, a, n)
        _assert(enc == i, "local encode mismatch %d" % i)
    _assert(mod.AI_POLICY_ACTION_NAMES == tuple(tuple(x.split("/")) for x in stats.ACTION_NAMES),
            "action names mismatch")
    _assert(mod.AI_POLICY_PRIORITIES == stats.PRIORITIES, "priorities mismatch")
    _assert(mod.AI_LOCAL_ACTIONS == stats.LOCAL_ACTIONS, "local actions mismatch")
    _assert(mod.AI_POLICY_DEFAULTS == {k: float(v) for k, v in stats.default_params().items()},
            "default params mismatch")


def test_policy_file_roundtrip(mod):
    tmp = tempfile.mkdtemp(prefix="ai_policy_")
    path = os.path.join(tmp, "ai_policy.json")
    row = [0.0] * 27
    row[26] = 5.0
    payload = {"params": {"standoff_SCREEN": 300.0, "advance_rate": 0.9,
                          "local_switch_margin": 0.2},
               "q": {"12": row},
               "local_q": {"11": [0.1, 0.2, 5.0]}}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f)
    old = mod.AI_POLICY_PATH
    mod.AI_POLICY_PATH = path
    try:
        mod.AIPOLICY.reload_from_file()
        _assert(abs(mod.AI_POLICY_PARAMS["standoff_SCREEN"] - 300.0) < 1e-9, "params not loaded")
        _assert(abs(mod.AI_POLICY_PARAMS["advance_rate"] - 0.9) < 1e-9, "advance_rate not loaded")
        _assert(abs(mod.AI_POLICY_PARAMS["local_switch_margin"] - 0.2) < 1e-9, "local margin not loaded")
        _assert(mod.AIPOLICY.q.get("12") and len(mod.AIPOLICY.q["12"]) == 27, "q not loaded")
        _assert(mod.AIPOLICY.local_q.get("11") == [0.1, 0.2, 5.0], "local_q not loaded")
        g = mod.Game()
        mod.AIPOLICY.apply_params(g)
        _assert(abs(mod.SQUAD_CFG["standoff"]["SCREEN"] - 300.0) < 1e-9, "standoff not applied")
        _assert(abs(mod.SQUAD_CFG["advance_rate"] - 0.9) < 1e-9, "advance_rate not applied")
        _assert(abs(g.ai_params["advance_rate"] - 0.9) < 1e-9, "game ai_params not applied")
        # 非法/多余字段应被忽略
        mod.AIPOLICY.load_dict({"params": {"not_a_param": 123}, "q": {"bad": [1, 2]},
                                "local_q": {"99": [1, 2, 3]}})
        _assert("not_a_param" not in mod.AI_POLICY_PARAMS, "unknown param accepted")
        _assert("99" not in mod.AIPOLICY.local_q, "invalid local_q accepted")
        mod.AIPOLICY.reset_params()
        _assert(abs(mod.AI_POLICY_PARAMS["standoff_SCREEN"] - 520.0) < 1e-9, "reset_params failed")
    finally:
        mod.AI_POLICY_PATH = old
        mod.AIPOLICY.reset_params()
        mod.AIPOLICY.q = {}
        mod.AIPOLICY.local_q = {}
        mod.AIPOLICY.force_action = None
        mod.AIPOLICY.force_local_action = None
        mod.AIPOLICY.enabled = mod.AI_POLICY_ON
        # 恢复训练环境可能残留的 SQUAD_CFG
        mod.SQUAD_CFG["standoff"] = {"SCREEN": 520.0, "CLOSE": 340.0, "HOLD": 700.0}
        mod.SQUAD_CFG["advance_rate"] = 0.55


def test_budget_and_hysteresis(mod):
    mod.AIPOLICY.enabled = True
    mod.AI_POLICY_ON = True
    g = mod.Game()
    g.start_new_game()
    g.read_move_input = lambda: mod.Vector2(0, 0)
    g.spawn_timer = 1e9
    for attr in ("next_boss_time", "next_awacs_time", "next_hunt_time",
                 "next_blockade_time", "next_interceptor_time", "next_elite_time",
                 "next_csg_time", "next_factory_time", "next_supply_time",
                 "next_data_node_time", "next_raid_time"):
        if hasattr(g, attr):
            setattr(g, attr, 1e9)
    g.learn["doctrine"] = ("PLAYER_FIRST", "SCREEN", "LINE")
    g.learn["last_switch"] = -999.0
    g.time = 100.0
    g.ai_budget = 0.0
    mod.AIPOLICY.force_action = ("CLOSE", "FLANK")
    before = g.learn["doctrine"]
    g.learn_apply()
    _assert(g.learn["doctrine"] == before, "budget gate failed: switched with 0 budget")
    g.ai_budget = 10.0
    g.learn_apply()
    _assert(g.learn["doctrine"] == ("PLAYER_FIRST", "CLOSE", "FLANK"),
            "expected switch to PLAYER_FIRST/CLOSE/FLANK, got %r" % (g.learn["doctrine"],))
    _assert(abs(g.ai_budget - 6.0) < 1e-6,
            "cost wrong: expected 4 (CLOSE/FLANK=3 + support offline 1), got %r" % (10.0 - g.ai_budget))
    # 冷却：刚切换过，再切会被 min_switch_interval 挡住
    g.learn["last_switch"] = g.time
    mod.AIPOLICY.force_action = ("HOLD", "LINE")
    g.learn_apply()
    _assert(g.learn["doctrine"] == ("PLAYER_FIRST", "CLOSE", "FLANK"), "switch interval not enforced")
    # v2 目标优先级切换成本：PLAYER_FIRST -> COLONY_FIRST 额外 +1
    g.learn["last_switch"] = -999.0
    g.ai_budget = 10.0
    mod.AIPOLICY.force_action = ("COLONY_FIRST", "HOLD", "LINE")
    g.learn_apply()
    _assert(g.learn["doctrine"] == ("COLONY_FIRST", "HOLD", "LINE"),
            "priority switch failed: %r" % (g.learn["doctrine"],))
    _assert(abs(g.ai_budget - 9.0) < 1e-6,
            "priority cost wrong: expected 1 (HOLD/LINE=0 + priority 1), got %r" % (10.0 - g.ai_budget))
    mod.AIPOLICY.force_action = None


def test_q_routing_and_fallback(mod):
    mod.AIPOLICY.enabled = True
    mod.AI_POLICY_ON = True
    g = mod.Game()
    g.start_new_game()
    g.ai_budget = 10.0
    buckets = (3, 0, 1, 2, 1, 0, 0)   # support=0, ammo=1, strength>0
    mask = 2 | 4
    # 让第 2 个动作（PLAYER_FIRST HOLD/WEDGE）足够合法：support=1
    buckets2 = (3, 0, 1, 2, 1, 0, 1)
    mask2 = 1 | 2 | 4
    idx2 = 17  # 任意状态索引，测试时伪造
    action_hold_wedge = (0 * 9 + mod.AI_POLICY_STATES.index("HOLD") * 3
                         + mod.AI_POLICY_DRILLS.index("WEDGE"))
    old_state = mod.ai_policy_state
    try:
        mod.ai_policy_state = lambda game: (idx2, buckets2, mask2)
        mod.AIPOLICY.q = {}
        cur = ("PLAYER_FIRST", "SCREEN", "LINE")
        # 无 Q 命中：回退先验，先验不选 HOLD/WEDGE（dist=0→CLOSE）
        a = mod.AIPOLICY.choose(g, cur)
        _assert(a != ("PLAYER_FIRST", "HOLD", "WEDGE"), "fallback chose unexpected action %r" % (a,))
        # Q 命中：给 HOLD/WEDGE 高分 → 应选它（gap 足够大越过滞后）
        row = [0.0] * 27
        row[action_hold_wedge] = 5.0
        mod.AIPOLICY.q = {str(idx2): row}
        a = mod.AIPOLICY.choose(g, cur)
        _assert(a == ("PLAYER_FIRST", "HOLD", "WEDGE"), "q row not used, got %r" % (a,))
        # 不可行动作（mask 不允许 HOLD）即使 Q 高也不应选
        mod.ai_policy_state = lambda game: (idx2, buckets2, 2 | 4)
        mod.AIPOLICY.q = {str(idx2): row}
        a = mod.AIPOLICY.choose(g, cur)
        _assert(a[1] != "HOLD", "infeasible HOLD chosen: %r" % (a,))
        # 滞后：Q 领先很小时保持当前动作
        mod.ai_policy_state = lambda game: (idx2, buckets2, mask2)
        row2 = [0.0] * 27
        cur_i = (0 * 9 + mod.AI_POLICY_STATES.index("SCREEN") * 3
                 + mod.AI_POLICY_DRILLS.index("LINE"))
        row2[cur_i] = 1.0
        row2[action_hold_wedge] = 1.02
        mod.AIPOLICY.q = {str(idx2): row2}
        a = mod.AIPOLICY.choose(g, ("PLAYER_FIRST", "SCREEN", "LINE"))
        _assert(a == ("PLAYER_FIRST", "SCREEN", "LINE"), "hysteresis failed: %r" % (a,))
        # 目标优先级 Q 路由：给 COLONY_FIRST/HOLD/WEDGE 高分 → 应选它
        col_action = (mod.AI_POLICY_PRIORITIES.index("COLONY_FIRST") * 9
                      + mod.AI_POLICY_STATES.index("HOLD") * 3
                      + mod.AI_POLICY_DRILLS.index("WEDGE"))
        row3 = [0.0] * 27
        row3[col_action] = 5.0
        mod.AIPOLICY.q = {str(idx2): row3}
        a = mod.AIPOLICY.choose(g, cur)
        _assert(a == ("COLONY_FIRST", "HOLD", "WEDGE"),
                "priority q row not used, got %r" % (a,))
    finally:
        mod.ai_policy_state = old_state
        mod.AIPOLICY.q = {}
        mod.AIPOLICY.force_action = None


def test_local_routing(mod):
    mod.AIPOLICY.enabled = True
    mod.AI_POLICY_ON = True
    g = mod.Game()
    g.start_new_game()
    sq = SimpleNamespace(anchor=g.player.pos.copy(), members=[], n0=2,
                         local_q={}, local_action="ADVANCE")
    # 无全局局部 Q 时回退局部先验：strength=2(空/残), ammo=1, near=1 → HOLD
    mod.AIPOLICY.local_q = {}
    mod.AIPOLICY.force_local_action = None
    la = mod.AIPOLICY.choose_local(g, sq)
    _assert(la == "HOLD", "expected HOLD at damaged+near state, got %r" % (la,))
    # 弹药告急状态：strength=2, ammo=0, near=1 → encode=(2*2+0)*2+1=9
    low_ammo = SimpleNamespace(dead=False, ammo_out=True, rearm=False, max_ammo=10, ammo=0)
    sq2 = SimpleNamespace(anchor=g.player.pos.copy(), members=[low_ammo], n0=4,
                          local_q={}, local_action="ADVANCE")
    la0 = mod.AIPOLICY.choose_local(g, sq2)
    _assert(la0 == "REARM", "expected REARM when ammo low, got %r" % (la0,))
    # 全局 local_q 给状态 9 选 REARM → 命中
    mod.AIPOLICY.local_q = {"9": [0.0, 0.0, 5.0]}
    sq2b = SimpleNamespace(anchor=g.player.pos.copy(), members=[low_ammo], n0=4,
                           local_q={}, local_action="ADVANCE")
    la2 = mod.AIPOLICY.choose_local(g, sq2b)
    _assert(la2 == "REARM", "local q not routed: %r" % (la2,))
    # force_local_action 生效
    mod.AIPOLICY.force_local_action = "HOLD"
    la3 = mod.AIPOLICY.choose_local(g, sq2b)
    _assert(la3 == "HOLD", "force_local_action failed: %r" % (la3,))
    mod.AIPOLICY.force_local_action = None
    mod.AIPOLICY.local_q = {}


def test_rule_fallback(mod):
    mod.AIPOLICY.enabled = True
    mod.AI_POLICY_ON = False
    g = mod.Game()
    g.start_new_game()
    g.learn["beliefs"].update({"kite": 0.9, "brawler": 0.1, "burst": 0.0})
    g.learn["doctrine"] = ("PLAYER_FIRST", "SCREEN", "LINE")
    g.learn["last_switch"] = -999.0
    g.time = 100.0
    g.learn_apply()
    _assert(g.learn["doctrine"] == ("PLAYER_FIRST", "CLOSE", "FLANK"),
            "rule fallback expected PLAYER_FIRST/CLOSE/FLANK, got %r" % (g.learn["doctrine"],))
    mod.AI_POLICY_ON = True
    # set_policy(None) 同样回退
    mod.AIPOLICY.set_policy(None)
    g.learn["doctrine"] = ("PLAYER_FIRST", "SCREEN", "LINE")
    g.learn["last_switch"] = -999.0
    g.learn_apply()
    _assert(g.learn["doctrine"] == ("PLAYER_FIRST", "CLOSE", "FLANK"), "set_policy(None) fallback failed")
    mod.AIPOLICY.enabled = mod.AI_POLICY_ON


def test_priority_targeting(mod):
    """v2 目标优先级：COLONY_FIRST 应无视玩家情报去打最近殖民地。"""
    mod.AIPOLICY.enabled = True
    mod.AI_POLICY_ON = True
    g = mod.Game()
    g.start_new_game()
    e = g.spawn_trooper(g.player.pos + mod.Vector2(400, 0))
    _assert(e is not None, "spawn_trooper failed")
    e.has_player_info = True
    e.last_known_pos = g.player.pos.copy()
    if getattr(e, "squad", None) is not None:
        e.squad.target_priority = "PLAYER_FIRST"
    _assert(g.enemy_pick_target(e) is g.player, "PLAYER_FIRST should pick player")
    cols = [c for c in g.colonies if getattr(c, "hp", 0) > 0]
    fake = None
    if not cols:
        # 开局未建殖民地：放一个只用于索敌的替身殖民地
        fake = SimpleNamespace(hp=100.0, pos=g.player.pos + mod.Vector2(260, 0),
                               radius=lambda: 100.0)
        g.colonies.append(fake)
        cols = [fake]
    if getattr(e, "squad", None) is None:
        e.target_priority = "COLONY_FIRST"
    else:
        e.squad.target_priority = "COLONY_FIRST"
    # col 目标只看 e.squad.target_priority
    tgt = g.enemy_pick_target(e)
    _assert(tgt in cols, "COLONY_FIRST did not pick a colony: %r" % (tgt,))
    if getattr(e, "squad", None) is not None:
        e.squad.target_priority = "PLAYER_FIRST"
    if fake is not None and fake in g.colonies:
        g.colonies.remove(fake)


def test_real_game_runs(mod):
    mod.AIPOLICY.set_policy({"params": mod.AI_POLICY_DEFAULTS, "q": {}, "local_q": {}})
    g = mod.Game()
    g.start_new_game()
    g.dev.god_mode = True
    g.read_move_input = lambda: mod.Vector2(1, 0)
    for _ in range(180):
        g.update(1 / 60.0)
    idx, buckets, mask = mod.ai_policy_state(g)
    _assert(0 <= idx < mod.AI_POLICY_N_STATES, "bad idx")
    _assert(len(buckets) == 7 and isinstance(mask, int), "bad state tuple")
    action = mod.AIPOLICY.choose(g, g.learn["doctrine"])
    _assert(len(action) == 3 and action[0] in mod.AI_POLICY_PRIORITIES
            and action[1] in mod.AI_POLICY_STATES and action[2] in mod.AI_POLICY_DRILLS,
            "bad action %r" % (action,))
    _assert(g.ai_budget >= 0.0, "negative budget")
    print("[ai_policy_test] policy action=%s/%s/%s budget=%.2f"
          % (action[0], action[1], action[2], g.ai_budget))


def main():
    mod = load_module()
    test_stats_consistency(mod)
    print("[ai_policy_test] stats consistency ok")
    test_policy_file_roundtrip(mod)
    print("[ai_policy_test] policy file roundtrip ok")
    test_budget_and_hysteresis(mod)
    print("[ai_policy_test] budget/hysteresis ok")
    test_q_routing_and_fallback(mod)
    print("[ai_policy_test] q routing/fallback ok")
    test_local_routing(mod)
    print("[ai_policy_test] local routing ok")
    test_rule_fallback(mod)
    print("[ai_policy_test] rule fallback ok")
    test_priority_targeting(mod)
    print("[ai_policy_test] priority targeting ok")
    test_real_game_runs(mod)
    print("[ai_policy_test] ALL OK")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(1)
