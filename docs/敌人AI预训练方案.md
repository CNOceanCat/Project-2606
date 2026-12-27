# 敌人 AI 离线预训练方案（A+B 融合版）

> 日期：2026-12-20
> 适用：`Project 2606 ver.0.1.py`（单文件 pygame），当前难度已按 2026-12-19 方案大幅下调。
> 定位：**设计+落地方案**，回答四件事：
> 1. 方案 A（离线黑盒优化可解释参数）和方案 B（小型 Q 表/策略表）为什么能一起用、怎么拼；
> 2. 允许引入哪些新库，怎么用；
> 3. 用"下调数值"对冲"AI 变聪明"的具体闭环；
> 4. 分阶段实施、产物、验收和风险。

---

## 0. 一句话结论

**A+B 不是二选一，而是上下两层：B 决定"打什么姿态"，A 决定"这个姿态怎么打"。**

- **B（离散层）**：一个 7 维状态 → 9 个"状态×阵型"姿态的小 Q 表（约 2304×9，83 KB），每 1 秒选一次，替代目前 `learn_apply` 里写死的 4 条 "if 阈值"规则。
- **A（连续层）**：CMA-ES 离线优化 `SQUAD_CFG`/`layout`/阈值等约 50 个可解释参数，决定选定姿态下的站位距离、推进/后撤速率、槽位偏移、切换迟滞等。
- **训练**：交替冻结训练（B 冻结 → 用 CMA-ES 训 A；A 冻结 → 用表格 Q-learning 训 B），用同一套无头仿真与指标；B 的 Q 表用现有手写规则初始化，冷启动不退化。
- **难度对冲**：优化器**不许碰敌人数值**；AI 变强后由独立的 `calibrate.py` 用二分/坐标搜索下调 `DIFFICULTY`/`DIRECTOR`/`SPAWN` 里少数几个"压力旋钮"，把难度探针曲线拉回当前目标；再加一个"指挥预算"机制（v2）让聪明打法本身也消耗资源，做到真正的"机制换数值"。
- **新库**：训练侧 `numpy + cma`（可选 `tqdm`/`optuna`）；**运行侧仍是纯 stdlib + pygame**，只多读一个 JSON。

---

## 1. 为什么 A+B 可以一起用

| | 方案 A：离线黑盒优化参数 | 方案 B：小型 Q 表 / 策略表 |
|---|---|---|
| 优化对象 | 连续参数（距离、速率、偏移、阈值、迟滞） | 离散映射（状态桶 → 姿态） |
| 强项 | 精细、可解释、单参数可回退、样本需求低（CMA-ES 几十代） | 能学"什么局势做什么姿态"，覆盖现有 4 条规则覆盖不到的组合 |
| 弱项 | 不能自动发现"新姿态"，只能在给定规则结构内调 | 需要大量仿真样本；纯端到端容易学出抖动/作弊 |
| 两者关系 | **执行层**：给定 (state, drill) 怎么动 | **决策层**：在 (intel, 距离, 玩家倾向, 兵力, ...) 下选哪个 (state, drill) |

### 1.1 决策链（运行侧）

```
玩家信息（只取合法可见量：intel_quality、beliefs、has_player_info、last_known_pos、距离、弹药、兵力、威胁等级）
        │
        ▼
B：每 1.0s 编码 7 维状态 → 查 Q 表 → 选 1 个姿态 a = (state, drill) ∈ 9 种
        │  （带可行性掩码：情报过低禁用 FLANK/WEDGE；冷却/最小切换时间；难度温度）
        ▼
A：用优化后的连续参数执行 a
   - Squad.update：standoff / advance_rate / max_advance / retreat_rate
   - Squad.layout：line/skirmish/support/flank/wedge 槽位偏移
   - 弹尽：overrun_range/speed、rearm_time/amount
        │
        ▼
单兵 60fps steering（现有 update_enemies 分支，不改）
```

- `learn_tick`/`learn_observe` 继续按 8s 更新 beliefs，作为 B 的状态输入之一。
- **回退链**：状态不在 Q 表 / Q 表不可用 → 现有 `learn_apply` 手写规则 → `AI_TACTICAL=0` 直线行为。任何一层失效都不影响游戏可运行。
- 与现有"全局 doctrine"保持一致：B 的动作作用于所有 `role=="patrol"` 的小队（`Project 2606 ver.0.1.py:17264-17270`）。每小队独立决策放到 v2（见 §4.4）。

---

## 2. 运行侧设计

### 2.1 B 的状态编码（只许用 AI 合法可见的信息）

| 维度 | 数据来源 | 分桶 |
|---|---|---|
| `intel` 情报质量 | `Game.intel_quality()`（`Project 2606 ver.0.1.py:8437`） | 0:<0.30 / 1:<0.60 / 2:<0.85 / 3:≥0.85 |
| `dist` 距离带 | 存活巡逻小队锚点到玩家的距离（取中位数） | 0:<300 / 1:<600 / 2:<1000 / 3:≥1000 |
| `style` 玩家倾向 | `learn.beliefs` 的 `kite/brawler/burst` 最大项 | 0:kite / 1:brawler / 2:burst / 3:mixed（最大项 < 0.45 或前二差 < margin） |
| `force` 兵力 | 巡逻小队 alive/n0 均值 | 0:<0.40 / 1:<0.75 / 2:≥0.75 |
| `ammo` 弹药 | 成员 `ammo_out` / 低弹比例 | 0:<0.25 / 1:≥0.25 |
| `phase` 阶段 | 威胁等级（`THREAT_CFG`，上限已裁到 5） | 0:0–1 / 1:2–3 / 2:4–5 |
| `support` 支援在线 | 是否存在存活且未被切断的 support 角色单位 | 0/1 |

状态总数：`4×4×4×3×2×3×2 = 2304`。

**公平性硬约束（写进 `encode_state`，训练和运行共用同一函数）**：
- 只读上述字段与 `has_player_info`/`last_known_pos` 派生的距离，**不读**玩家当前按键、实时速度、未展示的装备。
- 决策最小间隔 1.0s、最小切换 3.0s，天然满足"延迟 ≥0.25s、不读指令"。

### 2.2 B 的动作集（9 个，全部复用现有机制，不需要新写战斗逻辑）

`state ∈ {HOLD, SCREEN, CLOSE}` × `drill ∈ {LINE, FLANK, WEDGE}`：

| # | state | drill | 语义 |
|---|---|---|---|
| 0 | HOLD | LINE | 驻守待机、收缩正面 |
| 1 | HOLD | FLANK | 驻守+两翼掩护 |
| 2 | HOLD | WEDGE | 驻守+收紧（防突脸） |
| 3 | SCREEN | LINE | 常规展开（现状默认） |
| 4 | SCREEN | FLANK | 展开+侧翼 |
| 5 | SCREEN | WEDGE | 展开+楔形 |
| 6 | CLOSE | LINE | 压近咬住（现状 kite>0.60） |
| 7 | CLOSE | FLANK | 压近+包抄（反风筝） |
| 8 | CLOSE | WEDGE | 压近+楔形突击（反贴脸/爆发） |

现有 `learn_apply` 只用到 3/5/6/7 四个组合，B 把它扩成完整 9 个并加上 `force/ammo/phase/support` 四维输入——这是"策略表"相对手写规则的全部增量，风险低。

v2 已扩展动作维度（2026-12-20 落地）：
- 目标优先级 `{PLAYER_FIRST, COLONY_FIRST, SUPPORT_FIRST}` × 9 = 27 动作；
- 小队级局部动作（`ADVANCE/HOLD/REARM`），每队一张 12×3 小表，与全局表分层。

### 2.3 A 的参数表（连续层，约 50 个可解释参数）

所有参数**有界、有基线（= 当前常量）、可单独回退**。分四组：

**G1 执行几何**（直接替换 `SQUAD_CFG` 与 `Squad.layout` 中的字面量）

| 参数 | 当前值 | 搜索范围 | 位置 |
|---|---|---|---|
| `standoff.SCREEN` | 520 | 360–760 | `:3584` |
| `standoff.CLOSE` | 340 | 200–520 | `:3584` |
| `standoff.HOLD` | 700 | 520–1000 | `:3584` |
| `advance_rate` | 0.55 | 0.15–1.20 | `:3586` |
| `max_advance` | 300 | 80–600 | `:3587` |
| `retreat_rate` | 90 | 20–200 | `:3588` |
| `separation` | 22 | 8–60 | `:3582` |
| `slot_reach` | 32 | 12–80 | `:3580` |
| `layout.line_fwd/lat` | 60 / 85 | 30–160 / 40–160 | `:3711-3712` |
| `layout.wedge_fwd/lat` | 110 / 60 | 60–220 / 30–120 | `:3711-3712` |
| `layout.skirmish_fwd/lat` | 150 / 95 | 80–260 / 50–180 | `:3706-3707` |
| `layout.flank_fwd/off` | 90 / 260 | 40–200 / 140–420 | `:3708-3709` |
| `layout.support_back/step/lat` | 240 / 70 / 150 | 120–420 / 30–140 / 80–260 | `:3702-3704` |
| `overrun_range/speed` | 110 / 1.30 | 60–180 / 1.0–1.6 | `:3596-3597` |
| `rearm_time/amount` | 8.0 / 0.65 | 4–14 / 0.3–0.9 | `:3593-3594` |
| `cover_reduction` | 0.30 | 0.10–0.35（上限保护） | `:3591` |

**G2 决策阈值与迟滞**（`LEARN_CFG` 与 `learn_apply`）

| 参数 | 当前值 | 搜索范围 | 位置 |
|---|---|---|---|
| `kite_state`（进 CLOSE） | 0.60 | 0.35–0.80 | `:17248` |
| `kite_flank`（FLANK） | 0.55 | 0.35–0.80 | `:17250` |
| `brawler_wedge` | 0.65 | 0.35–0.80 | `:17252` |
| `burst_wedge` | 0.65 | 0.35–0.80 | `:17254` |
| `switch_cd` | 18.0 | 4–30 | `:3604`/`:17259` |
| `observe_interval` | 8.0 | 2–12 | `:3603` |
| `smooth` | 0.6 | 0.2–0.85 | `:3606` |
| `dominance_margin`（新增） | 0.15 | 0.05–0.35 | 风格分桶迟滞 |
| `decision_tick`（新增） | 1.0 | 0.5–2.0 | B 决策间隔 |
| `min_switch`（新增） | 3.0 | 2–8 | 防抖动 |

**G3 公平性护栏**（新增少量约束代码，均由 A 优化但设硬上限）
- `max_flank_squads`（同时 FLANK 的小队数，默认 2，上限 4）
- `max_assaulters`（同时 CLOSE 的突击单位，默认 2，上限 4）
- `reaction_delay`（≥0.25s，硬下限）
- `dps_budget_mult`（≤1.20，硬上限；超出直接判非法候选）
- `intel_gate_flank`（情报低于该值禁用 FLANK/WEDGE，默认 0.30）

**G4 难度混合参数**（不参与优化，仅手调/网格）
- 每档难度的 `ai_temperature`（softmax 温度）、`ai_mask`（禁用动作）、`ai_explore_eps`。

> 说明：G3 是新加的 5 段小守卫代码（~60 行），其余都是把常量换成从 `game.ai_policy.P` 读取。

### 2.4 运行侧混合与难度

```python
def decide(game, state):                       # 每 decision_tick 调用
    q    = game.ai_policy.q[state]             # 9 维
    prior = rule_prior(state, game.ai_policy.P) # 现有手写规则映射成 9 维先验
    score = (1 - beta) * q + beta * prior      # beta 默认 0.25，由 A/G4 调
    score = mask_infeasible(score, state, game) # 情报/冷却/护栏/难度 mask
    score += temperature_noise(difficulty["ai_temperature"], rng)
    return argmax(score)
```

- **难度分档用于"AI 强度"**：简单档 `ai_mask` 禁用 FLANK/WEDGE、高温度近似随机、偶尔回退手写规则；普通档全动作、低温度；困难档全动作 argmax。这样难度差异的一部分由"它有多会打"承担，而不是全靠堆数值。
- **数值标定另行处理**（§4），两者不混在优化器里。

### 2.5 接入点清单（主文件改动，预计 +200~300 行）

| 位置 | 改动 |
|---|---|
| `SQUAD_CFG` 后（`:3600` 附近） | 新增 `AI_POLICY_CFG` 默认值 + `load_ai_policy()` + `class AIPolicy`（约 180 行） |
| `Squad.layout`（`:3681`） | 槽位字面量改为读 `self.P["layout"]`（无策略时回退现有值） |
| `Squad.update`（`:3717`） | `standoff/advance/retreat/overrun/rearm` 改读 `self.P` |
| `Game.learn_apply`（`:17241`） | 保留原逻辑作 `rule_prior` + 回退；主路径改为 `self.ai_policy.decide(self)` |
| `Game.__init__` / `start_new_game` | 首次加载 `resource/data/ai_policy.json`（或 `PROJECT2606_AI_POLICY` 指定路径） |
| `draw_squad_debug`（`:17198` 附近） | F8 显示：状态桶、当前动作、Q top3、温度/掩码 |
| 环境变量 | `PROJECT2606_AI_POLICY=off/path` 用于 A/B 对照与回滚 |

- 策略文件**不进存档**；`Game.learn` 仍只存 beliefs/doctrine（现有存档兼容不变）。
- 加载失败/版本不符 → 打印一次警告并回退默认常量（等价当前行为）。

---

## 3. 训练侧设计

### 3.1 无头环境（复用现有测试设施）

- 复用 `tools/smoke_test.py:load_module()` 的模块加载方式（`SDL_VIDEODRIVER=dummy`、`PROJECT2606_HEADLESS=1`、`--no-draw`）。
- 每个候选/回合：`mod.Game()` + `start_new_game()`，重设 `random.seed(seed)`；**不重载模块**（pygame 初始化一次），只在 worker 生命周期内复用。
- 固定 `dt = 1/60`（与正式游戏一致）；训练期可试 `1/30` 加速，但验收用 `1/60` 复核。
- **玩家 bot**（通过 `game.read_move_input` 注入，与 `difficulty_probe.py` 一致）：
  - `novice`：绕圈 + 间歇反向（现有 probe 的 bot）；
  - `kite`：持续远离最近敌人；
  - `brawler`：持续贴近最近敌人；
  - `strafe`：切向绕行（检验侧翼、集火）。
- **场景**（短场景训练，长局只做验收）：
  - `S1 skirmish`：固定 2–3 个巡逻小队，60–90s，无导演/无随机波次；
  - `S2 c4isr`：AWACS + S300 + 炮兵 + 密集阵 + 1 队护卫，90–120s；
  - `S3 wave`：小规模波次 + 导演，120–150s；
  - `S4 full`：默认 `start_new_game` 无上帝模式，300–900s（只做验收）。
- **遥测（Telemetry）**：env 挂 `game.telemetry` 对象；默认空实现，零开销。按秒聚合：决策 (state,a)、玩家受击/护盾/装甲、击杀、最近距离、支援单位开火、cohesion、动作切换次数；按事件记录：单位死亡、弹尽、rearm、overrun、AWACS 掉线。
- **并行**：`multiprocessing.Pool(12)`（本机 12 逻辑核）；每 worker 跑完整候选或完整回合，结果只传回指标 dict。注意每 worker 定期重建 Game 防状态累积，任务分批提交。
- **耗时估算**（先跑 benchmark 确认）：当前 600s 无头探针约 1.5–2 分钟；则 60–90s 场景约 15–25s/回合。12 worker 并行下：
  - A：种群 16 × 30 代 × 4 场景（每场景 2 seed ≈ 高成本）——通过共享 rollout 降本，预计 30–60 分钟/轮；
  - B：3000–6000 回合约 1–3 小时（可隔夜）；
  - 联合交替 2–3 轮 = 一个通宵量级（**估算，Phase 0 实测后写死预算**）。

### 3.2 训练 A：CMA-ES

- 库：`cma`（轻量、纯 Python）。无该库时退化到内置 `(1+λ)-ES`。
- 编码：所有参数归一化到 [0,1] 后拼成 θ ∈ R^n，`n ≈ 45–55`；CMA 的 σ0=0.25，种群 λ=16，代 30–50。
- 适应度（与 B 共享同一套指标，定义见 §3.4）：

```
J(θ, Q) = wT * T(θ,Q) - wP * D_dev(θ,Q) - wD * Degenerate(θ,Q)
硬约束：D_dev > ε_max 或 违反护栏（dps_budget/max_flankers/reaction）→ 直接拒绝
T     = 战术质量分（多方向、射程带、补位、体系参与、多样性、响应性、可读性）
D_dev = 难度探针曲线相对当前目标的归一化偏差（见 §4.1）
```

- 稳健聚合：候选的适应度取"场景×seed"的 **中位数，并对最差场景加惩罚**，避免对单一 bot 过拟合。
- 训练/验证种子分离：训练用 `2606, 7, 99`，验证用 `2026, 314, 42`；训练 bot 用 novice/kite/brawler，验证留一个 `strafe` + 真实试玩。
- 产出：`out/a_params.json`（含 theta、适应度历史、每项指标）。

### 3.3 训练 B：表格 Q-learning

- 决策 epoch：每 `decision_tick` 秒（默认 1.0s），对全局巡逻小队选一个姿态 a；`min_switch` 秒内不切。
- 状态/动作：§2.1/§2.2；表 `Q[2304, 9]`（float32，~83 KB）。
- **初始化**：用现有 `learn_apply` 规则给 `Q(s, a_prior)=0.5`，其余 0；ε 从 0.30 退火到 0.05。冷启动至少等于当前 AI。
- 奖励（每个决策间隔聚合；系数先取占位，Phase 0 由遥测标定）：

```
r_t = 0.35 * pressure_band_reward   # 压力落在目标带内≈1，过低/过高为负
    + 0.30 * tactical_quality       # 多方向/射程带/补位/集火
    + 0.20 * system_engagement      # AWACS/S300/炮兵/EW 的参与与存活
    + 0.15 * diversity_anti_osc     # 动作熵、切换频率在带内
    - penalties                     # 长时间无接触、单动作垄断、读心
用势能塑形（r += γφ(s') - φ(s)）抑制奖励漂移
```

- 更新：`Q(s,a) += α [r + γ max_a' Q(s',a') - Q(s,a)]`，α=0.1，γ 按决策间隔取 0.95–0.97；ε-greedy 采集，短场景回合成批跑；监控 Q 表覆盖率与动作熵。
- **两个备选**（若 Q-learning 在该环境上噪声过大）：
  1. 表格 Monte-Carlo control：按回合回报更新访问过的 (s,a)，实现更简单；
  2. CEM 在 9 维 logits 上做策略搜索（本质仍是"策略表"，不是神经网络）。
  实现时先做 Q-learning，Phase 2 用 100 回合小规模对比三者，选稳定的那个。
- 产出：`out/b_qtable.json`（状态桶、动作表、Q 数据）。

### 3.4 A+B 联合交替训练

```python
theta = baseline_A
Q     = init_from_rule()
for round in range(R):                 # R = 2~3
    # 1) B：冻结 A，ε-greedy 采集 + 更新 Q
    Q = train_q(policy=(theta, Q), episodes=E_b, eps_schedule=...)
    # 2) A：冻结 B（argmax，带温度），CMA-ES 优化 theta
    theta = cmaes(fitness(policy=(theta, Q)), gens=G_a)
    # 3) 混合参数网格：beta、switch_cd、ai_temperature
    beta = grid_search_holdout(...)
    # 4) 验收：held-out 种子+bot；检查难度偏差与退化指标
    ckpt.append(best_so_far)
```

- **防振荡**：A 训练时对 B 使用"当前 Q 表 + 上一轮 Q 表"的混合（各 50% argmax 或随机取一个）做多策略评估；只保留在 held-out 上 Pareto 更好的检查点。
- **防过拟合**：每轮换一批随机种子与 bot 组合；最终报告必须含 held-out 结果。
- **训练产物唯一真相**：`ai_policy.json` = 冻结的 `theta + Q + meta`（含 seed、指标、`schema_hash`）。

### 3.5 指标与验收

战术/体系指标（沿用并量化 `docs/敌人AI战术体系大纲.md` §12）：

| 指标 | 目标 | 采集 |
|---|---|---|
| 直线追击时间占比 | <35% | 单位速度方向与"指向玩家"夹角 |
| ≥2 方向接近的交战占比 | >60% | 每 120° 扇区来袭方向数 |
| 远程单位在射程带内时间 | >75% | S300/炮兵/SPG 与玩家距离 |
| 减员后 3s 内完成补位 | >90% 小队 | 小队事件日志 |
| 出现 BREAK/RETREAT | 0 | 事件日志 |
| 体系参与（AWACS/S300/炮兵/EW 开火或生效） | ≥当前基线 | 遥测 |
| 动作熵（B 表实际使用） | ≥1.5 bit | 决策日志 |
| 单一动作占比 | ≤55% | 决策日志 |
| 玩家风格变化后 2 个窗口内换动作 | ≥80% | 决策日志 |
| 决策切换频率 | 在带内（防抖动） | 决策日志 |
| 玩家承受 DPS / TTK | 当前基线 ±15% / ±10% | 整局统计 |
| 180 敌人帧率 | ≥58 | `tools/perf.py` |
| 全部回归测试 | exit 0 | 现有测试集 |

**难度偏差**是硬约束：任一 held-out bot 的探针曲线偏离目标带 > 阈值即拒绝该检查点。

---

## 4. 用数值换机制

### 4.1 先锁目标，再谈变强

- 以当前（2026-12-19 下调后）的构建为**难度基准**：用 `tools/difficulty_probe.py` 的同款 bot 与场景，在 3 档难度、若干 seed 上记录 `(存活时间, min_hp, kills, peak_enemies, 承伤曲线)`，冻结成 `out/target_profile.json`。
- 目标不是"更难"，而是 **AI 变聪明后，玩家体验曲线回到当前这条线**。这样"大幅下调数值"的成果不会被 AI 升级吃掉。
- 多 bot 共同构成目标，避免"只对新手 bot 回到基线、对老手 bot 变难"。

### 4.2 优化器不许碰数值

- 训练 A/B 的适配度里数值是**冻结常量**；`DIFFICULTY`/`BALANCE`/`SPAWN`/`DIRECTOR` 不进入搜索空间。
- 否则优化器会走捷径（把敌人调到很弱来满足压力约束），这就是 Goodhart 陷阱。
- 数值只由独立 `calibrate.py` 调，且只调下面这几个"压力旋钮"。

### 4.3 自动标定闭环

**旋钮优先级**（先动对"手感/身份"破坏最小的，玩家伤害 `player_dmg` 尽量不动）：

1. `DIFFICULTY[tier]["enemy_dmg"]`（直接压力）
2. `DIFFICULTY[tier]["spawn_rate"]`
3. `DIRECTOR["allow_per_sec"]` / `DIRECTOR["max_batch"]`
4. `SPAWN["base_interval"]` / `SPAWN["min_interval"]`
5. `DIFFICULTY[tier]["enemy_hp"]`
6. 时间成长 `BALANCE["enemy_scale_per_sec"]`、`enemy_damage_scale_per_sec"`

流程（`calibrate.py`）：

```
输入：ai_policy.json、target_profile.json、档位、bot 列表、seeds
while 偏差 > 容差（±10%） and 迭代 < N:
    并行跑所有 (bot×seed×档位) 探针
    对偏差最大的档位，按优先级取下一个旋钮，做 ±10% 试探评估
    取使 |D_dev| 下降最多的方向，步进 10~20%（必要时二分）
    若 3 个旋钮都试过仍不达标 → 停，输出报告（说明是机制侧需要改）
输出：difficulty_compensation.json（每档建议乘子）+ 探针对照表
```

- 单个旋钮的弹性（压力对乘子的敏感度）**实测得到**，不要凭直觉写死比例。
- 标定后同步回写主文件 `DIFFICULTY`/`DIRECTOR`/`SPAWN` 常量，并在文档里记录"AI 版本 ↔ 数值乘子"对照表。
- 可加一个总开关常量 `AI_STRENGTH_COMPENSATION`（每档一个乘子），方便线上快速回滚。

### 4.4 机制换数值（v2）：指挥预算

让"聪明"本身消耗有限资源，而不是永远白嫖：

- 任务集群带 `command_budget`，随时间回复（如 1 点/s，上限 20）。
- 动作有成本：`HOLD`=0、`SCREEN`=1、`CLOSE`=2；`FLANK`/`WEDGE` 额外 +1。预算不足时 B 只能选可支付动作（或退回 SCREEN/LINE）。
- 玩家行为影响预算：打断 AWACS/协调节点 → 回复变慢；打掉补给 → 动作成本上升。这样"断体系"有了数值出口，也天然限制 AI 无限切姿态。
- 预算参数（回复率、上限、各动作成本）属于 A/G3 的可解释参数，由训练/标定确定；默认关闭，v2 开启。

### 4.5 数值与机制的分工（拍板用）

| 保持靠"数值" | 升级靠"机制" |
|---|---|
| 玩家伤害 `player_dmg`（手感） | B 的姿态选择 |
| 敌方 HP/伤害/刷怪/导演（标定下限） | A 的站位/节奏/几何 |
| 玩家技能数值 | 体系协同（AWACS/S300/炮兵/EW） |
| 难度时间曲线 | 指挥预算、损耗预算、波次间隙 |

---

## 5. 新增库与依赖策略

| 库 | 用途 | 状态 |
|---|---|---|
| `numpy` | Q 表、CMA 统计、指标聚合 | 训练侧必需；当前 `.pylibs` 只有 pygame，需要加装 |
| `cma` | CMA-ES（方案 A） | 训练侧必需；轻量纯 Python；不可用则内置 ES 降级 |
| `tqdm` | 训练进度 | 可选 |
| `optuna` | G4/超参搜索、实验管理 | 可选，第一版不需要 |
| `pytest` | 训练脚本单测 | 可选；仓库现用纯脚本，保持脚本风格即可 |

- **不引入**：PyTorch / Stable-Baselines3 / JAX —— 决策空间只有 2304×9，神经网络既无必要也不可解释；确有需要再单独立项。
- 运行侧（游戏本体）**零新依赖**，只用 `json` 读策略文件；缺 numpy/cma 时游戏照常启动（只影响训练脚本）。
- 安装与隔离：`pip install numpy cma tqdm` 或写到 `tools/ai_train/requirements.txt`；若坚持离线，可把 wheel 放进 `.pylibs` 并沿用项目现有的 `PYTHONPATH=.pylibs` 约定。

---

## 6. 文件布局与产物

```
tools/ai_train/
  requirements.txt
  README.md
  env.py            # 无头环境：load_module、场景、玩家 bot、Telemetry
  bots.py           # novice/kite/brawler/strafe
  metrics.py        # 战术/体系/难度指标
  stats.py          # 状态编码 + 动作集 + 参数 schema（单一真相）
  train_a.py        # CMA-ES（方案 A）
  train_b.py        # Q 表（方案 B）
  train_joint.py    # A+B 交替训练
  calibrate.py      # 数值换机制标定
  arena.py          # 多 bot×seed 评估报告（markdown/表格）
  out/
    a_params.json
    b_qtable.json
    ai_policy.json          # 最终合并产物
    target_profile.json
    difficulty_compensation.json
    report.md
resource/data/ai_policy.json  # 运行侧读取的冻结产物（由 out/ 拷贝）
```

`ai_policy.json` 结构示例：

```json
{
  "schema": "ai_policy_v1",
  "game_version": "2606-v0.1",
  "trained": "2026-12-20",
  "a": {
    "standoff": {"SCREEN": 520.0, "CLOSE": 340.0, "HOLD": 700.0},
    "advance_rate": 0.55,
    "max_advance": 300.0,
    "retreat_rate": 90.0,
    "separation": 22.0,
    "slot_reach": 32.0,
    "layout": {"line_fwd": 60, "line_lat": 85, "wedge_fwd": 110, "wedge_lat": 60,
               "skirmish_fwd": 150, "skirmish_lat": 95, "flank_fwd": 90, "flank_off": 260,
               "support_back": 240, "support_step": 70, "support_lat": 150},
    "overrun_range": 110.0, "overrun_speed": 1.30,
    "rearm_time": 8.0, "rearm_amount": 0.65,
    "thresholds": {"kite_state": 0.60, "kite_flank": 0.55, "brawler_wedge": 0.65,
                   "burst_wedge": 0.65, "switch_cd": 18.0, "observe_interval": 8.0,
                   "smooth": 0.6, "dominance_margin": 0.15, "decision_tick": 1.0, "min_switch": 3.0},
    "guards": {"max_flank_squads": 2, "max_assaulters": 2, "reaction_delay": 0.25,
               "dps_budget_mult": 1.15, "intel_gate_flank": 0.30}
  },
  "b": {
    "state_fields": ["intel", "dist", "style", "force", "ammo", "phase", "support"],
    "buckets": {"intel": 4, "dist": 4, "style": 4, "force": 3, "ammo": 2, "phase": 3, "support": 2},
    "actions": ["HOLD/LINE", "HOLD/FLANK", "HOLD/WEDGE",
                "SCREEN/LINE", "SCREEN/FLANK", "SCREEN/WEDGE",
                "CLOSE/LINE", "CLOSE/FLANK", "CLOSE/WEDGE"],
    "q_shape": [2304, 9],
    "q": []
  },
  "blend": {"beta": 0.25},
  "difficulty": {"easy": {"ai_temperature": 0.8, "ai_mask": ["FLANK", "WEDGE"]},
                 "normal": {"ai_temperature": 0.2, "ai_mask": []},
                 "hard": {"ai_temperature": 0.0, "ai_mask": []}}
}
```

（`q` 为空 = 用先验规则；有值则长度 = 2304×9，可稀疏化存储。）

---

## 7. 实施路线（估算，可独立验收）

| 阶段 | 内容 | 产物 | 估算 |
|---|---|---|---|
| P0 基线与环境 | `env.py`/`bots.py`/`stats.py`/`metrics.py`；锁定目标 profile；benchmark 单回合耗时 | 可直接跑的无头环境 + `target_profile.json` + 耗时表 | 1–2 天 |
| P1 方案 A | CMA-ES 调 G1/G2；运行侧接入 A 参数 + `PROJECT2606_AI_POLICY` 开关；对照验收 | `a_params.json`、接入后的主文件、A-only 报告 | 2–3 天 |
| P2 方案 B | Q 表（或备选 MC/CEM）+ 状态/动作实现 + 混合 + 回退 + F8 调试 | `b_qtable.json`、B-only / A+B 对比报告 | 2–4 天 |
| P3 联合 + 标定 | 交替训练 2–3 轮；`calibrate.py` 数值补偿；写回常量 | `ai_policy.json`、`difficulty_compensation.json` | 2–3 天 |
| P4 验收与文档 | held-out 矩阵、回归测试、perf、人工试玩、文档更新 | `report.md`、更新本文件与 `难度改造_实施方案.md` | 1–2 天 |

合计约 8–14 人日；训练机器时间主要发生在 P1/P2/P3，可无人值守（隔夜）。

**关键验收门**：
1. `PROJECT2606_AI_POLICY=off` 时行为与当前版本一致（回归）。
2. A+B 在 held-out bot×seed 上同时满足：战术指标达标 + 难度偏差在容差内 + 无退化模式。
3. 至少两个难度档完成标定，玩家体验曲线回到目标带。
4. 全部现有测试 exit 0、`smoke_test` 1800s 无异常、`perf.py` ≥58fps。
5. F8 能看懂当前状态桶/动作/Q 值；策略文件缺失能安全回退。

---

## 8. 风险与对策

| 风险 | 对策 |
|---|---|
| 训练过拟合到 bot 或种子 | 训练/验证种子分离；留一个未见 bot；多 bot 共同目标；每轮换 seed |
| 仿真与正式游戏有差距 | 训练/验收同一代码路径、同一 dt；最终必须人工试玩；`--no-draw` 只影响绘制 |
| 优化器把数值当捷径 | 数值冻结在优化器外；压力偏差作硬约束；数值只由 `calibrate.py` 按优先级调 |
| B 表在长时程上噪声大 | 初始 Q 用规则先验；短场景训练；Q-learning/MC/CEM 三选一对比；任何可疑状态回退手写规则 |
| A+B 联合训练振荡 | 交替冻结；A 评估时混用多张 Q 表；held-out Pareto 选检查点 |
| 玩家感到"AI 读心" | 状态只取合法可见量；最小决策间隔 1s；最小切换 3s；所有新行为有 telegraph（沿用大纲§9） |
| AI 变强把难度抬回去 | §4 标定闭环；每档一个 `ai_strength` 乘子总开关，可线上回滚 |
| 单文件膨胀/维护 | 运行侧只加 ~200–300 行（读取器+编码器+守卫），训练代码全在 `tools/ai_train/`；schema 带版本 |
| 新库增加环境负担 | 仅训练侧；运行侧零新依赖；无 numpy/cma 也能玩；requirements 固定版本 |
| 训练太久 | P0 先 benchmark；短场景；12 核并行；可断点续训；预算超标时先减场景而不是减验证 |

---

## 9. 一页纸总结

- **A+B 关系**：B 选姿态（9 个 `state×drill`，7 维状态，2304×9 小 Q 表）；A 管执行（~50 个可解释参数：站位、速率、槽位、阈值、迟滞、护栏）；交替冻结训练，B 用现有规则初始化，运行侧按 `Q + 先验` 混合并带回退。
- **库**：训练侧 `numpy + cma`（可选 `tqdm`）；运行侧不新增依赖。
- **用数值换机制**：先冻结当前难度曲线为目标；优化器不碰数值；AI 升级后由 `calibrate.py` 按优先级下调 `enemy_dmg → spawn_rate → DIRECTOR → SPAWN → enemy_hp → 时间成长`，把探针拉回目标带；v2 加"指挥预算"让聪明打法消耗资源。
- **公平性**：只取合法信息、决策 1s/切换 3s、情报门禁、同时包抄/突击上限、DPS 预算 ≤1.2×、保留 `AI_TACTICAL`/`AI_POLICY` 回退开关。
- **落地**：P0 环境与基线 → P1 A → P2 B → P3 联合+标定 → P4 验收；约 8–14 人日。
- **需要拍板**：① 允许安装 `numpy`+`cma`；② 产物路径 `resource/data/ai_policy.json`；③ 难度目标沿用 2026-12-19 下调后的探针曲线；④ 指挥预算 v2 是否做；⑤ 动作集先 9 个，目标优先级（玩家/殖民地/支援）是否进 v2。

---

## 10. 实施状态（2026-12-20）

P0–P4 已全部落地，用户已授权"都行"（装 `numpy`+`cma`、产物路径、难度目标、指挥预算、9 动作集均按上述方案执行）。

### 10.1 已完成

- **P0**：`tools/ai_train/` 无头环境（不写盘/不读档/不发声、固定种子）、4 个测试 bot（circle/kite/brawler/strafe）、9 项指标、基准与目标 profile 锁定（`out/target_profile.json`，种子 2606/2607/2608、live 900s、circle、difficulty=1）。
- **P1（A）**：CMA-ES 12 代×12 个体，reward 0.6352 → **1.4181**；39 参数写入 `resource/data/ai_policy.json`。
- **P2（B）**：表格 Q-learning 10 batch×24 回合，**85 个 Q 状态**；状态编码/规则先验与训练侧 `stats.py` 逐状态一致（2304 状态回归测试）。
- **P3（联合+标定）**：`calibrate.py` 跑完：pressure_ratio=0.954（≤1.0，AI 不比目标更强），归一化偏差最大 0.968（duration，带内 ±10%），**无需下调数值**，主文件数值保持 2026-12-19 下调后的值不变（`out/calibration.json`）。
- **P4**：`tools/ai_policy_test.py` 全绿；F8 调试层新增 `AI policy <state>/<drill> budget=… idx=… src=q/prior mask=…`；`PROJECT2606_AI_POLICY=0` 与缺文件/缺状态回退已测；README 与 `tools/ai_train/README.md` 已更新；运行侧不新增依赖。

### 10.2 验收数据（当前 `resource/data/ai_policy.json`，live 900s × 3 seed mean）

| 指标 | 目标（下调后基线） | 训练后 AI | 归一化偏差 |
|---|---|---|---|
| dmg_per_min | 111.57 | 107.40 | 0.249 |
| kills_per_min | 20.87 | 20.07 | 0.154 |
| hp_mean_frac | 0.842 | 0.788 | 0.645 |
| hp_end_frac | 0.028 | 0.097 | 0.345* |
| duration | 373.1s | 409.2s | 0.968 |
| peak_alive | 99.0 | 104.3 | 0.269 |

\* `hp_end_frac` 接近 0，标定脚本对分数型指标按绝对带（tolerance=0.2）比较，避免相对容差失真。

held-out bot：scout/kite dmg/min=0 kills/min=6.0；combined/brawler dmg/min=272.5 kills/min=17.0；late/strafe dmg/min=178.5 kills/min=11.0（见 `out/eval_policy.json`）。所有 live 局仍会阵亡（survived=0），未出现明显退化。

### 10.3 与原计划的差异

- **指挥预算作为参数而非独立机制落地**：`budget_rate/budget_start/budget_cap` 进入 A 参数集（默认 1.0/2.0/4.0），`learn_tick` 按支援在线与否回复（离线×0.5），`learn_apply` 切换时扣 `AI_ACTION_COST`（HOLD/SCREEN/CLOSE=0/1/2，FLANK/WEDGE 额外 +1，支援离线再 +1）。即"指挥预算 v2"已包含在当前实现中。
- **运行侧状态编码为位掩码 mask**（bit1=支援在线允许 HOLD，bit2=弹药充足允许 CLOSE，bit4=有敌人允许 FLANK/WEDGE），与 `stats.feasible_mask` 的前 9 维 bool 列表等价（v2 起按目标优先级重复 3 份共 27 维；测试逐状态校验）。
- 未做 MC control / CEM 与 Q-learning 的对比（Q-learning 已稳定产出 85 状态，先固化当前结果）。

### 10.4 v2 分层扩展（2026-12-20）

按用户"按方案 v2 扩展"（m01167）落地两项扩展：

**全局动作 27 = 目标优先级(3) × 姿态(3) × 阵型(3)**
- 优先级 `PLAYER_FIRST / COLONY_FIRST / SUPPORT_FIRST`；运行时 `Enemy.combat_target` 由 `enemy_pick_target` 按所属小队的 `target_priority` 选择：
  - `COLONY_FIRST`：直接选最近的存活殖民地（无敌方殖民地时退回默认链）；
  - `SUPPORT_FIRST`：直接选最近的存活巡逻舰（无巡逻舰时退回默认链）；
  - `PLAYER_FIRST`：保持原"玩家 > 巡逻舰 > 殖民地"链。
- 切换成本：`AI_PRIORITY_COST = (0, 1, 1)` 追加到 `learn_apply` 的指挥预算扣费；`doctrine` 元组由 2 元扩为 3 元 `(priority, state, drill)`，旧存档 2 元自动补 `PLAYER_FIRST`。
- 规则先验只在 `intel == 0`（完全丢失玩家情报）时改选 `SUPPORT_FIRST`（支援在线）或 `COLONY_FIRST`（支援离线），掌握玩家情报时仍 `PLAYER_FIRST`，避免削弱对玩家压力。

**小队级局部动作 12×3**
- 局部状态 12 = 强度(3) × 弹药(2) × 贴近玩家(2)，全局 `local_q` 稀疏表 + 每队缓存 `Squad.local_q`；
- 动作 `ADVANCE / HOLD / REARM`（HOLD：成员回锚驻守；REARM：收拢并把弹尽单位转入再武装）；
- 可行性掩码 `ai_local_feasible`：ADVANCE 恒可行；HOLD 需"强度≥1 且贴近且弹药 OK"；REARM 仅弹药告急可行。训练/推理都只在可行集内选，修复了初版"满血小队被学成 HOLD 而停火"的问题；
- 参数新增 `local_switch_margin`（局部切换迟滞），A 参数集由 39 扩到 **40**。

**训练与验收（v2）**
- B 训练（`--mode b --batches 8 --episodes 24`）在修复掩码/先验后：q_states=85、local_q_states=4、mean_reward=0.4869；85 个状态中 72 个首选 `PLAYER_FIRST`、10 个 `COLONY_FIRST`、3 个 `SUPPORT_FIRST`。
- `--mode eval`（10 场景）：live 3 seed（2606/2607/2608）dmg/min=107.71/133.68/109.92（均值 **117.10**，目标 111.57）、kills/min=22.65/22.26/14.64（均值 **19.85**，目标 20.87）、duration=370.9/398.9/278.7（均值 **349.5s**，目标 373.1s），全部存活=0；held-out bot 场景正常（combined/brawler dmg/min=272.5、late/strafe=165.7）。
- `calibrate.py --apply`：基线归一化偏差 **0.633**（dmg 0.331 / kills 0.196 / duration 0.633），pressure_ratio=1.009（≤ good_dev=0.85，直接早停），**6 个数值旋钮全部保持 1.0，主文件难度常量未改动**（`out/calibration.json`）。
- `tools/ai_policy_test.py` 新增局部路由/目标优先级索敌用例后全绿。

### 10.5 继续训练轮次（2026-12-20，用户"继续训练" m01607）

**代码改进**
- 局部动作在成员损失当帧立即重评估（`Squad._local_alive` 变化 → `local_timer=0`）；新增 `Squad.local_n0` 记录编成后最大成员数，修复原 `Squad.n0` 在首个 add 即固定为 1、导致局部强度恒为 0（local_q 只覆盖 4/12 状态）的问题；`_ai_local_buckets` 改为优先读 `local_n0`。
- `train.py` 的 A 评估现在带策略已有的 `q`/`local_q`（A 与 B/L 表联合评估）；B 的 live 回合由 180s 延长到 240s。

**训练过程**
- 第一轮 `--mode ab --gens 10 --popsize 12 --batches 10 --episodes 24`：A reward 0.6838 → **1.9347**；B q_states=117、local_q_states=4、mean_reward=0.4624。
- 修 `local_n0` 后再跑 `--mode b --batches 8 --episodes 24`：q_states=**127**、local_q_states=**9**（状态 0/1/2/3/5/6/7/10/11）、mean_reward=**0.5011**。
- 但第一轮新 A 参数（`standoff_SCREEN=402.2/CLOSE=404.8/HOLD=620.0`、`advance_rate=0.787`、`max_advance=150.1` 等）在 900s live 评估中压力明显下降：live 3 seed dmg/min 均值 91.69、kills/min 15.62、duration 500.3s，超出目标带。
- **取舍**：保留扩充后的 q/local_q，A 参数回退到上一版 39 参数集并补 `local_switch_margin=0.10`。

**回退后验收（当前 `resource/data/ai_policy.json`）**
- live 3 seed：dmg/min 105.77/108.26/121.38（均值 **111.80**，目标 111.57）、kills/min 20.12/18.98/14.56（均值 **17.89**，目标 20.87）、duration 292.2/508.9/288.5（均值 **363.2s**，目标 373.1s），全部阵亡。
- `calibrate.py --apply`：dev=**0.673**（≤0.85，早停），pressure_ratio=0.963，6 个数值旋钮全部 1.0，主文件难度常量未变；顺手修复了调参全 1.0 时 `--apply` 抛 `nothing changed` 的问题（改为打印无需修改）。
- 全量回归：`tools/*_test.py` 23 个测试全部 PASS（含 `ai_policy_test.py`）。
- 备注：本轮的 q/local_q 表更丰富，但 A 参数仍沿用上一版；若后续要继续提升 900s 压力，建议把 900s live 纳入 A 的奖励或做跨轮筛选，避免短场景过拟合。

### 10.6 双线编制接入后的预训练（2026-12-27）

**训练条件**
- 先做 `baseline --mode target --seeds 2606 --seconds 120 --no-save` 自检（通过），确认双线编制的设施/单位统计没有破坏无头训练环境。
- 轮次 1：`python -m tools.ai_train.train --mode ab --rounds 1 --gens 6 --popsize 8 --batches 6 --episodes 20 --workers 8 --out tools/ai_train/out/ai_policy_candidate.json`。以原策略为初值；A reward 0.4907 → **1.0058**；B mean_reward 0.3497，q_states=129、local_q_states=9。
- 轮次 2（打磨）：在候选上再跑 `--gens 8 --popsize 10 --batches 8 --episodes 24`。A 0.8668 → 0.9727，B mean_reward 0.4056、q_states=134；但 eval 总分低于轮次 1，未采用。

**eval 对比（10 场景，held-out seed 2608，workers=8）**

| 策略 | live dmg/min（2606/2608/2607） | live 均值 | live 均值 kills/min | live 均值 duration | 10 场景 reward 合计 |
|---|---|---|---|---|---|
| 训练前 | 64.51 / 103.95 / 92.85 | 87.10 | 19.61 | 459.2s | 11.68 |
| 轮次 1（采用） | 102.55 / 92.84 / 128.39 | 107.93 | 19.32 | 377.3s | **13.36** |
| 轮次 2（仅留档） | 89.02 / 98.83 / 118.38 | 102.08 | 19.59 | 394.7s | 12.67 |

**采用结果与取舍**
- 已采用轮次 1 策略写入 `resource/data/ai_policy.json`；训练前策略备份为 `tools/ai_train/out/ai_policy_before_pretrain.json`，轮次 1/2 产物分别为 `ai_policy_candidate.json` / `ai_policy_polish.json`。
- 采用后 live 压力（dmg/min）高于训练前，击杀率接近，存活时间更短；轮次 2 的 q 表更丰富但综合 reward 与 live 压力都低于轮次 1，因此只留档不启用。
- 未改任何数值难度旋钮，也未动 `calibrate.py` 的既有标定结果；双线系数是行为层的新输入，训练只调整 A 参数与 Q 表。
- `python -m tools.ai_train.calibrate --policy resource/data/ai_policy.json --workers 8`：最终复跑 dev=**0.748**（≤0.85，早停），pressure=0.961，dmg/min=108.5、kills/min=19.6、hp_end=0.066、duration=369s；`enemy_dmg/spawn_rate/director/spawn/enemy_hp/growth` 六个旋钮全部保持 **1.0**，未执行 `--apply`。
- 验收：`python -m py_compile "Project 2606 ver.0.1.py"`、`tools/ai_policy_test.py`、`tools/timed_systems_test.py`、`tools/smoke_test.py --seconds 45 --no-draw` 与带绘制 smoke 均通过。
- 下一轮建议：若继续提升，把 900s live 纳入 A 奖励并做跨轮筛选；当前 900s live 在旧基线与新策略下都会阵亡，短局 reward 对长局压力的指示有限。

