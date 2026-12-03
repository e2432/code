# afe_sim：五任务 MuJoCo 仿真操作层（alpha smoke）

连续稀释 v0.5.6 可用 `python -m afe_sim.tasks.dilution.run --no-render --instance default --output runs/dilution` 执行。其独立 verifier 使用发行包自带的三轴台模型重放各动作并按到位距离评分。五包无渲染回放与位姿对照见[服务器实验](../docs/sn02-E1-E7.md)。下文四项为原有的 HTTP 服务任务。

本工程按 `docs/AutoBio-MuJoCo混合仿真平台通用搭建教程.md` 和四份
`docs/仿真搭建教程-*.md`，为四个 alpha 任务提供 MuJoCo 操作层：

| 任务 | MuJoCo 场景 | 科学服务（唯一状态权威） |
|---|---|---|
| multiwell | 96 孔板、移液龙门、吸头架、reader 槽、双相机 | `reader_service/server.py` |
| microscopy | 10×10 mm 样品台、XY/Z 载物台、物镜、明场、双相机、对照点 | `microscope_service/server.py` |
| xrd | 天平、研磨器、筛具、样品架、校平工具、衍射仪 | `xrd_service/server.py` |
| fixed_reaction | 试剂瓶、反应瓶、搅拌器、上下取样点、过滤、天平、干燥器 | `reaction_service/server.py` |

> 证据边界：本工程是 **alpha smoke**。MuJoCo 只负责位姿、轨迹、相机和操作层；
> 科学读数仍来自任务服务。它不构成 E1–E7 科学标定，也不能宣称真实光学、衍射、
> 化学动力学、生物学或真实实验室设备能力。

## 环境

- MuJoCo 3.3.0（本机已装于 conda 环境 `afe-v051-test`）
- numpy、Pillow
- 无屏渲染：默认 `MUJOCO_GL=egl`，已在 RTX 4060 + NVIDIA 580 驱动上验证
- 建议命令：

```bash
cd /path/to/code
~/miniconda3/envs/afe-v051-test/bin/python -m afe_sim.smoke \
  --output afe_sim/runs/smoke --seed 0
```

依赖见 [`requirements.txt`](requirements.txt)。

## 目录

```text
afe_sim/
├── common/
│   ├── constants.py          # 四个包的路径、服务、快照环境变量
│   ├── scene_builder.py      # 场景 XML 辅助与笛卡尔龙门几何
│   ├── sim.py                # MjModel/MjData、位置执行器轨迹、EGL 渲染
│   ├── episode.py            # episode 目录、动作账本、相机帧、哈希
│   ├── services.py           # 启动/停止现有 server.py、HTTP 动作
│   ├── service_launcher.py   # 按路径 import Handler，绑定 127.0.0.1:<port>
│   ├── reference.py          # 曲线拟合、提峰、相库匹配、账本动作导出
│   ├── bridge.py             # 两层桥接基类 + verifier 调用
│   ├── runner.py             # 通用 episode 入口
│   └── replay.py             # 确定性 replay + 帧容差比较
├── tasks/
│   ├── multiwell/            # scene.py / scene.xml / bridge.py / run.py
│   ├── microscopy/
│   ├── xrd/
│   └── fixed_reaction/
├── tools/export_scenes.py    # 从 scene.py 生成各任务 scene.xml
├── smoke.py                  # 四任务端到端 + verifier + replay
└── runs/                     # 运行产物（gitignored）
```

`scene.xml` 由 `scene.py` 生成，便于审查；运行时使用 `scene.py` 的构建结果，
并把本次场景复制到 episode 目录。修改场景请改 `scene.py`，再运行
`python -m afe_sim.tools.export_scenes`。

## 两层桥接

- `services.py` 不修改任务包：`service_launcher.py` 按路径加载现有 `server.py`，
  用它的 `Handler` 绑定 `127.0.0.1:<free port>`；状态路径通过
  `READER_STATE_PATH` / `MICROSCOPE_STATE_PATH` / `XRD_STATE_PATH` /
  `REACTION_STATE_PATH` 指向 `episode/private_services/<service>/session.json`。
- 每个高层动作先执行 MuJoCo 轨迹（位姿、搅拌、旋转、开关门等），再向科学服务提交
  同一动作。只有服务返回成功才把动作记为成功；MuJoCo 到达位姿不等于科学动作成功。
- 参考 submission 从服务响应和服务快照生成，动作账本顺序与服务 `actions` 一致；
  verifier 读取服务快照，不读取 MuJoCo 内存。

## 运行

```bash
# 单任务
python -m afe_sim.tasks.multiwell.run --seed 0 --output afe_sim/runs/multiwell
python -m afe_sim.tasks.microscopy.run --seed 0 --output afe_sim/runs/microscopy
python -m afe_sim.tasks.xrd.run --seed 0 --output afe_sim/runs/xrd
python -m afe_sim.tasks.fixed_reaction.run --seed 0 --output afe_sim/runs/fixed-reaction

# 严格 replay
python -m afe_sim.common.replay \
  --episode afe_sim/runs/multiwell/episode_000000 --strict

# 四任务 smoke（含 replay）
python -m afe_sim.smoke --output afe_sim/runs/smoke --seed 0
```

- `--service-mode http`（默认）启动本地科学服务；`--service-mode stub` 只跑 MuJoCo，
  不运行 verifier。
- `--no-render` 跳过 PNG 渲染；`--headless` 为教程兼容参数，渲染始终是离屏的。

## episode 产物

```text
episode_000000/
├── scene.xml
├── episode.json              # seed/commit/scene hash/action count/哈希/verifier
├── trajectory.npz            # time/qpos/qvel/ctrl/tool pose
├── camera_main/*.png
├── camera_wrist/*.png 或 camera_objective|overview/*.png
├── actions.jsonl             # MuJoCo + service 账本
├── service_requests.jsonl
├── private_services/<svc>/session.json   # 服务唯一权威状态
├── submission.json / progress.json / run_state.json / events.jsonl
└── verifier/{afe_result.json,reward.json,stdout.log}
```

## 确定性 replay

replay 重建同一场景与 seed，重放 `actions.jsonl` 的逻辑动作，重新启动服务，比较：

- 初始/最终 MuJoCo 状态哈希；
- 动作账本 canonical 哈希；
- 服务快照 canonical 哈希；
- 相机帧：GPU 离屏渲染有 ≤1 LSB 的舍入差异，strict 使用
  `max_diff <= 1` 且变化像素 ≤0.1% 的容差，并保留原始帧哈希清单；
- verifier 状态与分数。

## 预期结果（接口基线）

四个参考 episode 调用现有 alpha 评分器，预期均为
`status=evaluated`、`score=100`、`reward=1`、`penalties=[]`。
这只是 **接口/桥接基线**，不是 E1–E7 科学标定；具体结果见
`afe_sim/runs/smoke/smoke_summary.json` 与各 episode 的 `verifier/afe_result.json`。

本机 2026-12-01 的 smoke 结果：

| 任务 | 动作数 | verifier | replay |
|---|---|---|---|
| multiwell | 22 | `evaluated / 100 / reward 1` | passed |
| microscopy | 54 | `evaluated / 100 / reward 1` | passed |
| xrd | 10 | `evaluated / 100 / reward 1` | passed |
| fixed_reaction | 21 | `evaluated / 100 / reward 1` | passed |

独立重跑的初始/最终状态、动作账本、服务快照哈希与首次运行一致；相机帧按 1 LSB
容差比较。`stub` 模式（不启动服务）也可运行，verifier 标记为 `not_executed`。

## 已知限制

- 操作层是简化的三轴笛卡尔龙门 + 位置执行器，不是 7-DOF 机械臂；后续可替换为
  AutoBio/六轴臂。
- 容器位置固定、无位置随机化；seed 接口已保留，但第一阶段不做随机化。
- 无接触/碰撞动力学、无液体流动、无真实光学/衍射/化学模型；科学读数由现有服务
  提供（当前仍是 alpha 常量或合成模型）。
- 服务以本地进程运行，私有快照在磁盘上并非 Agent 不可见；快照签名、非 root 容器、
  镜像隔离和 E1–E7 均未完成，不能作为正式 L1 验证。
- 参考策略是脚本化策略，不是 LLM agent；不用于评估模型能力。

## 任务包未改动

`afe_sim/` 是新增工程；四个 `first_versions/*/task_package` 与现有评分器未修改。
`service_launcher.py` 只是在外部 import 现有 `server.py` 的 Handler。
