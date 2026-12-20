# 敌人 AI 离线训练（P0/P1/P2/P3 工具）

> 详见 `docs/敌人AI预训练方案.md`。这里只说明怎么跑。

## 环境

- 游戏本体运行**不依赖**本目录的任何第三方包，只读写 `resource/data/ai_policy.json`（stdlib json）。
- 训练/标定需要：

```powershell
python -m pip install --target .pylibs -r tools/ai_train/requirements.txt
$env:PYTHONPATH = "$PWD\.pylibs;$env:PYTHONPATH"
$env:PYTHONDONTWRITEBYTECODE = "1"   # 测试与训练都建议设置，避免污染更目录缓存
```

## 快速验证（P0）

```powershell
python -m tools.ai_train.baseline            # 无头补丁自检 + 8 个场景实时倍率
python -m tools.ai_train.baseline --benchmark --workers 4
python -m tools.ai_train.baseline --target  # 生成/锁定目标 profile
```

## 训练（P1/P2/P3）

```powershell
# 方案 A：CMA-ES 调 40 个连续参数（默认 12 代 x 12 个体，约 8-10 分钟）
python -m tools.ai_train.train --mode a --gens 12 --popsize 12 --workers 12

# 方案 B：表格 Q-learning 学习全局 27 动作（优先级×姿态×阵型）+ 局部 12×3 动作（约 3-5 分钟）
python -m tools.ai_train.train --mode b --batches 10 --episodes 24 --workers 12

# A/B 联合交替（A/B 互为环境，冷启动用规则初始化 Q 表）
python -m tools.ai_train.train --mode ab --rounds 2 --gens 8 --popsize 10 --batches 6 --episodes 20 --workers 12

# 验收（held-out bot：circle/kite/brawler/strafe + 4 场景）
python -m tools.ai_train.train --mode eval --out resource/data/ai_policy.json
```

产物：`resource/data/ai_policy.json`（`params` 40 项 + `q` 稀疏表（27 维）+ `local_q` 稀疏表（3 维）+ `meta`）。缺文件/缺状态/`PROJECT2606_AI_POLICY=0` 时运行时自动回退手写规则。

## 数值标定（P3）

AI 变聪明后，用旋钮把玩家体验拉回锁定目标带（**不调整 `player_dmg` 优先**）：

```powershell
python -m tools.ai_train.calibrate --policy resource/data/ai_policy.json
# 满意后写回主文件：
python -m tools.ai_train.calibrate --policy resource/data/ai_policy.json --apply
```

旋钮顺序：`enemy_dmg → spawn_rate → DIRECTOR → SPAWN 间隔 → enemy_hp → 时间成长`；产物 `tools/ai_train/out/calibration.json`。

## 文件

| 文件 | 作用 |
|---|---|
| `stats.py` | 40 个参数定义/范围、状态编码（7 维 2304 状态、全局动作 27 个（目标优先级×姿态×阵型）、局部 12 状态×3 动作、可行性 mask）、规则先验、策略文件读写 |
| `env.py` | 无头环境补丁（不写盘/不读档/不发声音/固定种子）、场景搭建、`SQUAD_CFG` 参数注入、数值旋钮注入 |
| `bots.py` | 四个测试 bot（circle/kite/brawler/strafe），通过指令队列驱动既有控制器 |
| `loop.py` | 无头主循环（按 1/60 步进 `Game.update`，忽略 checkpoint 请求） |
| `metrics.py` | 遥测采样 + 9 项难度/战术指标 |
| `baseline.py` | P0：实时倍率基准、目标 profile 锁定、探针复现 |
| `train.py` | A（CMA-ES）/ B（Q-learning）/ AB（交替）/ eval |
| `calibrate.py` | 数值标定（只下调、逐级） |
