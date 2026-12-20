"""Project 2606 无头训练环境。

要点：
- 以 dummy SDL 驱动加载主文件，不创建窗口、不读取真实输入；
- 把存档 / 档案 / UI 设置全部重定向到进程私有临时目录，绝不污染仓库根目录；
- 支持 live（正常整局）与确定性短场景（scout / siege / combined / late）；
- 支持给定 A 参数与 B Q 表（P1/P2 起生效；P0 阶段仅 A 中 SQUAD_CFG 字段已接线）。
"""
from __future__ import annotations

import copy
import importlib.util
import math
import os
import random
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GAME_FILE = os.path.join(ROOT, "Project 2606 ver.0.1.py")
PYLIBS = os.path.join(ROOT, ".pylibs")
if PYLIBS not in sys.path:
    sys.path.insert(0, PYLIBS)

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")

from . import stats  # noqa: E402
from .bots import make_move_input  # noqa: E402


# SQUAD_CFG 字段直接映射（主文件已接线）。其余参数写入 game.ai_params，P1 起主文件读取。
_SQUAD_KEYS = {
    "advance_rate", "max_advance", "retreat_rate", "overrun_speed", "cover_radius",
    "cover_reduction", "separation", "slot_reach", "rearm_amount", "rearm_time",
    "overrun_range",
}
_NON_COMBAT = {"base", "arsenal", "mobile_launcher", "supply_center", "mobile_factory",
               "command_center", "awacs", "data_node"}

_CACHE = {}


def load_module(workdir=None):
    """加载主文件并重定向所有落盘路径到 workdir（返回 (mod, workdir)）。"""
    if workdir is None:
        workdir = _CACHE.get("workdir") or tempfile.mkdtemp(prefix="p2606_")
        _CACHE["workdir"] = workdir
    key = ("mod", workdir)
    if key in _CACHE:
        return _CACHE[key], workdir
    os.makedirs(workdir, exist_ok=True)
    spec = importlib.util.spec_from_file_location("project2606", GAME_FILE)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["project2606"] = mod
    spec.loader.exec_module(mod)
    mod.SAVE_FILE = os.path.join(workdir, "savegame_v10.json")
    mod.UI_SETTINGS_FILE = "ui_settings.json"
    mod.Game.archive_path = lambda self: os.path.join(workdir, "archive.json")
    mod.Game.ui_settings_path = lambda self: os.path.join(workdir, "ui_settings.json")
    _CACHE[key] = mod
    return mod, workdir


def ensure_module():
    mod, _ = load_module()
    return mod


def _now_support(game, alive):
    for e in alive:
        if getattr(e, "kind", "") == "awacs":
            return 1
        if getattr(e, "formation_role", "") == "support":
            return 1
        if getattr(e, "squad_role", "") == "support":
            return 1
    return 0


def _combat_enemies(game, alive=None):
    if alive is None:
        alive = [e for e in game.enemies if not getattr(e, "dead", False) and getattr(e, "hp", 0.0) > 0]
    out = []
    for e in alive:
        if getattr(e, "is_aircraft", False):
            continue
        if getattr(e, "is_boss", False):
            continue
        if getattr(e, "kind", "") in _NON_COMBAT:
            continue
        out.append(e)
    return out


def state_mask(buckets):
    """由 7 元 bucket 推出可行性掩码（与运行时/训练定义一致）。"""
    intel, dist, bias, strength, ammo_ok, phase, support = buckets
    mask = 0
    if support:
        mask |= 1
    if ammo_ok:
        mask |= 2
    if strength > 0:
        mask |= 4
    return mask


def current_state(game):
    """把当前游戏状态编码为 (7 元 bucket 元组, 索引)，直接复用主文件运行时编码。"""
    mod = game.__class__.__module__
    modobj = sys.modules.get(mod)
    if modobj is not None and hasattr(modobj, "ai_policy_state"):
        idx, buckets, _mask = modobj.ai_policy_state(game)
        return buckets, idx
    # 兜底：主文件未提供编码时按训练侧定义计算（一般不会走到）
    p = game.player
    alive = [e for e in game.enemies if not getattr(e, "dead", False) and getattr(e, "hp", 0.0) > 0]
    combat = _combat_enemies(game, alive)
    q = float(game.intel_quality())
    intel = stats.bucket_intel(q)
    near = float("inf")
    for e in combat:
        d = e.pos.distance_to(p.pos)
        if d < near:
            near = d
    if near == float("inf"):
        near = 2000.0
    dist = stats.bucket_dist(near)
    learn = getattr(game, "learn", None) or {}
    beliefs = learn.get("beliefs", {}) if isinstance(learn, dict) else {}
    bias = stats.bucket_bias(beliefs) if beliefs else 3
    strength = stats.bucket_strength(len(combat))
    ammo_ok = 1
    for e in combat:
        if getattr(e, "ammo_out", False) or getattr(e, "rearm", False):
            ammo_ok = 0
            break
    phase = stats.bucket_phase(getattr(game, "phase", 1))
    support = _now_support(game, alive)
    return (intel, dist, bias, strength, ammo_ok, phase, support), \
        stats.encode_state(intel, dist, bias, strength, ammo_ok, phase, support)


def apply_params(mod, game, params):
    """把 A 参数同时写入 SQUAD_CFG、运行时全局与 game.ai_params。"""
    p = stats.clamp_params(params)
    for k in _SQUAD_KEYS:
        mod.SQUAD_CFG[k] = p[k]
    standoff = mod.SQUAD_CFG.setdefault("standoff", {})
    standoff["SCREEN"] = p["standoff_SCREEN"]
    standoff["CLOSE"] = p["standoff_CLOSE"]
    standoff["HOLD"] = p["standoff_HOLD"]
    mod.AI_POLICY_PARAMS.update({k: float(v) for k, v in p.items()})
    game.ai_params = dict(p)
    game.ai_budget = float(p.get("budget_start", 2.0))


TUNING_KEYS = ("enemy_dmg", "spawn_rate", "director", "spawn", "enemy_hp", "growth")


def apply_tuning(mod, difficulty, tuning):
    """数值标定旋钮（全部是乘法因子，1.0=保持当前下调后数值）。

    enemy_dmg / spawn_rate / enemy_hp → DIFFICULTY[difficulty] 对应字段；
    director → DIRECTOR 的 allow_base / allow_per_sec（指挥预算松紧）；
    spawn    → SPAWN 的 base_interval / min_interval（刷新间隔倍率，越大越慢）；
    growth   → BALANCE 的三条时间成长系数（血量/伤害/装甲）。
    """
    cfg = _CACHE.get("DEFAULT_TUNING_CFG")
    if cfg is None:
        return
    t = tuning or {}
    base_diff = cfg["DIFFICULTY"].get(difficulty) or cfg["DIFFICULTY"][1]
    d = dict(base_diff)
    d["enemy_dmg"] = base_diff["enemy_dmg"] * float(t.get("enemy_dmg", 1.0))
    d["enemy_hp"] = base_diff["enemy_hp"] * float(t.get("enemy_hp", 1.0))
    d["spawn_rate"] = base_diff["spawn_rate"] * float(t.get("spawn_rate", 1.0))
    mod.DIFFICULTY[difficulty] = d

    direc = copy.deepcopy(cfg["DIRECTOR"])
    dm = float(t.get("director", 1.0))
    for k in ("allow_base", "allow_per_sec"):
        direc[k] = direc[k] * dm
    mod.DIRECTOR.clear()
    mod.DIRECTOR.update(direc)

    sp = copy.deepcopy(cfg["SPAWN"])
    sm = float(t.get("spawn", 1.0))
    sp["base_interval"] = sp["base_interval"] * sm
    sp["min_interval"] = sp["min_interval"] * sm
    mod.SPAWN.clear()
    mod.SPAWN.update(sp)

    bal = copy.deepcopy(cfg["BALANCE"])
    gm = float(t.get("growth", 1.0))
    for k in ("enemy_scale_per_sec", "enemy_damage_scale_per_sec", "armor_scale_per_sec"):
        bal[k] = bal[k] * gm
    mod.BALANCE.clear()
    mod.BALANCE.update(bal)


def reset_auto_spawns(game, far=1e9):
    game.spawn_timer = far
    for name in ("next_boss_time", "next_awacs_time", "next_data_node_time", "next_hunt_time",
                 "next_blockade_time", "next_interceptor_time", "next_elite_time",
                 "next_csg_time", "next_factory_time", "next_supply_time", "next_raid_time"):
        if hasattr(game, name):
            setattr(game, name, far)
    game.director_allowance = 0.0


SCENARIO_SECONDS = {
    "live": 180.0,
    "scout": 60.0,
    "siege": 60.0,
    "combined": 90.0,
    "late": 90.0,
}


class HeadlessEnv:
    def __init__(self, seed=2606, difficulty=1, bot="circle", policy=None,
                 use_policy=True, tuning=None, workdir=None):
        if workdir is None:
            mod, wd = load_module()
        else:
            mod, wd = load_module(workdir)
        self.mod = mod
        self.workdir = wd
        self.seed = int(seed)
        self.difficulty = int(difficulty)
        self.bot = bot
        self.policy = stats.sanitize_policy(policy) if policy else stats.load_policy()
        self.use_policy = bool(use_policy)
        self.tuning = dict(tuning or {})
        self.game = None
        self.scenario = "live"
        self.seconds = SCENARIO_SECONDS["live"]
        self.telemetry = None

    # ------------------------------------------------------------ 生命周期
    def reset(self, scenario="live", seconds=None, seed=None, bot=None):
        mod = self.mod
        self.scenario = scenario
        self.seconds = float(seconds if seconds is not None else SCENARIO_SECONDS.get(scenario, 60.0))
        if seed is not None:
            self.seed = int(seed)
        if bot is not None:
            self.bot = bot
        random.seed(self.seed)
        # 还原可能被上一回合改过的 SQUAD_CFG（含 standoff 嵌套，深拷贝）
        if "DEFAULT_SQUAD_CFG" not in _CACHE:
            _CACHE["DEFAULT_SQUAD_CFG"] = copy.deepcopy(mod.SQUAD_CFG)
        mod.SQUAD_CFG.clear()
        mod.SQUAD_CFG.update(copy.deepcopy(_CACHE["DEFAULT_SQUAD_CFG"]))
        if "DEFAULT_TUNING_CFG" not in _CACHE:
            _CACHE["DEFAULT_TUNING_CFG"] = {
                "DIFFICULTY": copy.deepcopy(mod.DIFFICULTY),
                "DIRECTOR": copy.deepcopy(mod.DIRECTOR),
                "SPAWN": copy.deepcopy(mod.SPAWN),
                "BALANCE": copy.deepcopy(mod.BALANCE),
            }
        apply_tuning(mod, self.difficulty, self.tuning)
        # 把本回合要用的策略注入运行时（use_policy=False 时禁用并回退手写规则）
        if self.use_policy:
            pol = self.policy or {}
            mod.AIPOLICY.set_policy({"params": stats.clamp_params(pol.get("params", {})),
                                     "q": pol.get("q", {}),
                                     "local_q": pol.get("local_q", {})})
        else:
            mod.AIPOLICY.set_policy(None)
        game = mod.Game()
        game.option_index = self.difficulty
        game.start_new_game()
        if self.use_policy:
            apply_params(mod, game, self.policy["params"])
        game.read_move_input = make_move_input(mod, game, self.bot)
        self.game = game
        self.telemetry = {
            "seed": self.seed, "difficulty": self.difficulty, "bot": self.bot,
            "scenario": scenario, "policy": self.use_policy, "samples": [],
        }
        if scenario != "live":
            reset_auto_spawns(game)
            self._spawn_scenario(scenario)
        self._sample(force=True)
        return game

    def _spawn_scenario(self, scenario):
        mod, game = self.mod, self.game
        p = game.player.pos
        V = mod.Vector2

        def group(center, units, facing=(1.0, 0.0), drill="LINE", state="SCREEN"):
            center = V(center[0], center[1])
            f = V(facing[0], facing[1])
            if f.length_squared() < 1e-6:
                f = V(1.0, 0.0)
            f.normalize_ip()
            side = V(-f.y, f.x)
            fid = game.new_fleet("patrol", center, state="patrol")
            sq = None
            for i, kind in enumerate(units):
                back = 90.0 if kind in ("artillery", "s300", "phalanx") else 0.0
                lateral = (i - (len(units) - 1) / 2.0) * 70.0
                pos = center - f * back + side * lateral
                if kind in ("normal", "small", "medium"):
                    e = game.spawn_trooper(pos, kind)
                else:
                    e = game.spawn_enemy_unit(kind, pos)
                if e is None:
                    continue
                e.fleet_id = fid
                e.anchor = center.copy()
                e.formation_role = "support" if kind in ("artillery", "s300", "phalanx") else "line"
                sq = game.attach_squad(e, center, fid) or sq
            # spawn_trooper 内部会先建一个临时队，重新编队后清掉空壳
            game.squads = [s for s in game.squads if s.alive()]
            if sq is not None:
                sq.state = state
                sq.drill = drill
            return sq

        def awacs(pos):
            e = game.spawn_unit("awacs", V(pos[0], pos[1]))
            if e is not None:
                e.has_player_info = True
                e.last_known_pos = p.copy()
            return e

        if scenario == "scout":
            group((p.x + 600, p.y), ["normal", "normal", "small", "medium"], facing=(-1, 0))
        elif scenario == "siege":
            group((p.x + 620, p.y), ["normal", "normal", "artillery", "phalanx"], facing=(-1, 0))
        elif scenario == "combined":
            group((p.x + 600, p.y), ["normal", "normal", "small"], facing=(-1, 0))
            group((p.x, p.y + 600), ["normal", "normal", "medium"], facing=(0, -1))
            awacs((p.x + 900, p.y))
        elif scenario == "late":
            group((p.x + 600, p.y), ["normal", "normal", "small", "medium", "small"], facing=(-1, 0))
            group((p.x, p.y - 600), ["normal", "normal", "medium"], facing=(0, 1))
            group((p.x - 500, p.y + 300), ["normal", "artillery", "s300", "phalanx"], facing=(1, 0))
            awacs((p.x - 800, p.y))
        else:
            raise ValueError("unknown scenario: %r" % (scenario,))

    # ------------------------------------------------------------ 推进
    def step(self, dt):
        self.game.update(dt)

    def _sample(self, force=False):
        game = self.game
        p = game.player
        alive = [e for e in game.enemies if not getattr(e, "dead", False) and getattr(e, "hp", 0.0) > 0]
        combat = _combat_enemies(game, alive)
        near = float("inf")
        for e in combat:
            d = e.pos.distance_to(p.pos)
            if d < near:
                near = d
        if near == float("inf"):
            near = 9999.0
        buckets, idx = current_state(game)
        squads = []
        for sq in getattr(game, "squads", []):
            n_alive = len(sq.alive())
            if n_alive <= 0:
                continue
            squads.append([sq.state, sq.drill, n_alive, int(getattr(sq, "n0", n_alive)),
                           getattr(sq, "target_priority", "PLAYER_FIRST"),
                           getattr(sq, "local_action", "ADVANCE")])
        learn = getattr(game, "learn", None) or {}
        beliefs = learn.get("beliefs", {}) if isinstance(learn, dict) else {}
        self.telemetry["samples"].append({
            "t": round(game.time, 2),
            "hp": round(p.hp, 1),
            "shield": round(p.shield, 1),
            "kills": int(game.kills),
            "alive": len(alive),
            "combat": len(combat),
            "near": round(near, 1),
            "intel": round(float(game.intel_quality()), 3),
            "support": buckets[6],
            "state_idx": idx,
            "phase": int(getattr(game, "phase", 1)),
            "squads": squads,
            "beliefs": {k: round(float(beliefs.get(k, 0.0)), 3) for k in ("kite", "brawler", "burst")},
            "gold": int(getattr(p, "gold", 0)),
        })

    def run(self, seconds=None, sample_dt=0.1, stop_on_death=True):
        game = self.game
        total = self.seconds if seconds is None else float(seconds)
        if game is None:
            self.reset()
            game = self.game
            total = self.seconds if seconds is None else float(seconds)
        dt = 1.0 / 60.0
        frames = max(1, int(round(total / dt)))
        next_sample = 0.0
        try:
            self._sample(force=True)
        except Exception:
            pass
        for i in range(frames):
            self.step(dt)
            if game.time >= next_sample:
                self._sample()
                next_sample = game.time + sample_dt
            if stop_on_death and getattr(game, "state", "playing") != "playing":
                break
        self.telemetry["seconds"] = round(game.time, 2)
        self.telemetry["ended_state"] = getattr(game, "state", "unknown")
        self.telemetry["final"] = {
            "hp": round(game.player.hp, 1),
            "kills": int(game.kills),
            "alive": len([e for e in game.enemies if not getattr(e, "dead", False)]),
            "gold": int(getattr(game.player, "gold", 0)),
        }
        return self.telemetry
