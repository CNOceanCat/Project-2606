"""Project 2606 敌人 AI 离线预训练工具包。

- env.py       无头训练环境（safe isolated cwd / 不污染根目录存档与档案）
- stats.py     状态/动作/参数/策略文件 schema（训练侧单一事实来源）
- bots.py      确定性玩家 bot
- metrics.py   回合指标提取
- baseline.py  目标 profile 与 benchmark
- train.py     A(CMA-ES) + B(Q 表) 交替训练（P1/P2/P3 接入）
- calibrate.py 数值换机制标定（P3）
"""
