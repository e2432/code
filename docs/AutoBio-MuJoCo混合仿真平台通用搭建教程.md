# AFE 四任务 MuJoCo 混合仿真平台通用搭建教程

版本：2026-12-01
适用任务：多孔板生物实验、显微镜导航与缺陷扫描、粉末制样与 XRD、固定配方化学反应

## 1. 平台结论

可以搭建用于验证的具身科学仿真平台，但平台应采用两层结构：

~~~text
MuJoCo / AutoBio 操作层
  机械臂、工作台、容器、载具、位姿、碰撞、相机、轨迹和动作计费

任务专用科学服务层
  读板信号、显微图像、XRD 谱图、残余离子、浊度、恒重和产率
~~~

AutoBio 当前公开仓库直接提供移液、离心管、热混合器、抓取、渲染和 episode 评测示例。它没有为这四个任务直接提供经过标定的读板 assay、真实显微镜光学、XRD 衍射物理或化学反应动力学。因此：

| 任务 | MuJoCo/AutoBio 可负责 | 必须新增的科学服务 | 可验证范围 |
|---|---|---|---|
| 多孔板 | 移液器、吸头、板、板位、相机、碰撞、液体体积 | reader assay、噪声、QC、隐藏浓度、读板预算 | 具身移液和仿真 assay 流程 |
| 显微镜 | XY/Z 位姿、载物台、物镜、相机位置、导航 | 缺陷渲染、PSF、噪声、覆盖和帧预算 | 导航、覆盖、图像证据和合成检测 |
| XRD | 称量、研磨、筛分、装样、校平、锁定和仪器交互 | 谱图渲染、峰位、峰宽、背景、R_wp、LOD | 制样动作、扫描状态和合成物相判定 |
| 固定反应 | 加料、搅拌器、取样、过滤、天平、干燥器 | 混合状态、转化率、残余 Ca、浊度、产率 | 过程规格判断和后处理证据 |

这些平台验证的是仿真范围内的操作和科学流程。它们不能直接证明真实实验室设备的性能，也不能把合成图像、谱图或读数写成真实材料、生物或化学结论。

## 2. Ubuntu 环境

建议 Ubuntu 22.04 或 24.04、Python 3.11、MuJoCo 3.3.0。AutoBio 当前公开 HEAD 为 08504213356cbfe9a82bcd33a43cd282945a45df。正式运行时应把该值或经过审查的其他 commit 固定到记录中。

~~~bash
sudo apt-get update
sudo apt-get install -y git python3 python3-venv python3-pip ca-certificates \
  ffmpeg libgl1 libegl1 libopengl0 jq
mkdir -p external
git clone https://github.com/autobio-bench/AutoBio.git external/AutoBio
cd external/AutoBio
git checkout 08504213356cbfe9a82bcd33a43cd282945a45df
git rev-parse HEAD | tee ../../autobio.commit
cd ../..

python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install \
  mujoco==3.3.0 numpy scipy jax[cpu] toppra trimesh shapely triangle \
  manifold3d sympy zstandard tqdm networkx usd-core \
  ffmpeg imageio[ffmpeg] matplotlib scikit-image
export MUJOCO_GL=egl
python external/AutoBio/autobio/mani_pipette.py
~~~

若服务器没有 EGL 或显示设备，先完成离屏渲染配置。没有通过 MuJoCo 基础启动时，不进入任务包接入。

## 3. 工程目录

在仓库根目录建立独立仿真工程。不要把隐藏真值、故障计划或评分器复制到 Agent 镜像。

~~~text
afe_sim/
├── common/
│   ├── episode.py          # seed、动作账本、时间和失败语义
│   ├── bridge.py           # MuJoCo 动作与任务客户端的桥接
│   ├── observation.py      # 图像、位姿和公开观测
│   ├── export.py           # canonical 快照和签名校验
│   └── replay.py           # 固定 seed 确定性回放
├── tasks/
│   ├── multiwell/
│   ├── microscopy/
│   ├── xrd/
│   └── fixed_reaction/
├── private_services/
│   ├── reader/
│   ├── microscope/
│   ├── xrd/
│   └── reaction/
└── runs/
~~~

每个 episode 必须保存 seed、代码版本、场景版本、动作请求、动作结果、观测哈希、服务快照哈希和最终 AFE 结果。服务是唯一科学状态权威，MuJoCo 桥接器不能复制真值或重新实现科学评分。

## 4. 共同动作合同

所有任务使用同一账本字段：

~~~json
{
  "action_id": "unique-id",
  "step_id": "logical-step",
  "attempt": 1,
  "type": "task-specific-action",
  "time_s": 0.0,
  "retry_of": null
}
~~~

服务端必须：

- 逐请求分配 request_index
- 拒绝重复 action_id
- 对失败动作记录失败原因
- 确认失败动作不改变科学状态
- 按逻辑 step 计算重试
- 对预算拒绝返回 counted=false
- 在 finish 后拒绝新增科学动作
- 只向 Agent 返回公开观测
- 将完整状态写入私有快照
- 导出 canonical JSON、快照哈希和签名元数据

MuJoCo 操作成功不能替代科学服务动作成功。例如机械臂把移液器移动到孔上，只能产生位置观测。实际 dispense、液体守恒和 assay 读数必须由 reader 服务确认。

## 5. 通用启动和回放流程

每个任务都按以下顺序执行：

~~~bash
source .venv/bin/activate
export AFE_SIM_ROOT="$PWD"
export AFE_SEED=0
export RUN_ID="$(date +%Y%m%d%H%M%S)-seed\${AFE_SEED}"
mkdir -p "runs/\${RUN_ID}"

python -m afe_sim.tasks.<task>.run \
  --headless \
  --seed "$AFE_SEED" \
  --episodes 1 \
  --output "runs/\${RUN_ID}"

python -m afe_sim.common.replay \
  --episode "runs/\${RUN_ID}/episode_000000" \
  --strict \
  --output "runs/\${RUN_ID}/replay.json"
~~~

上面的模块是平台接入后的目标入口。当前仓库的 alpha task_package 尚未提供这些 MuJoCo 入口，首次接入必须先实现桥接器和任务类，再运行命令。不能把现有 Compose smoke test 当成 MuJoCo 回放。

每个任务接入 AFE 时，还需：

~~~bash
cp runs/"$RUN_ID"/episode_000000/afe_submission.json \
  first_versions/<task>/task_package/../simulation_submission.json
AFE_WORKDIR="$PWD/runs/$RUN_ID/afe_work" \
AFE_LOG_DIR="$PWD/runs/$RUN_ID/verifier_logs" \
AFE_INSTANCE_ID=default \
python first_versions/<task>/task_package/tests/score.py
~~~

评分器必须读取服务导出的私有快照，而不是读取 Agent 侧 MuJoCo 内存。服务快照缺失、签名错误和服务不可用应输出 evaluation_error。

## 6. 共同验收顺序

1. MuJoCo 基础场景可以无显示启动。
2. 固定 seed 的 reset 产生相同初始状态哈希。
3. 相同动作序列产生相同观测和服务快照哈希。
4. Agent 容器无法读取 private_services、隐藏真值、故障计划和 verifier。
5. 服务容器以固定非 root UID 运行，快照目录权限已测试。
6. 服务导出只包含评分器需要的字段，并有签名或等效完整性校验。
7. 重复 action_id、越过预算、无效 retry_of 和 finish 后动作都被拒绝。
8. 每个任务完成 E1–E7，并保存原始数据和阈值版本。
9. Compose 构建、Harbor lint、F4 构建上下文和回放在目标环境执行。
10. 只有全部证据达到要求后，才把任务从 alpha/pending_calibration 提升。

## 7. 科学主张的停止条件

以下情况应停止科学验证并回退到接口验证：

- MuJoCo 场景几何与任务 SOP 不一致
- 科学服务不是唯一状态权威
- Agent 可以读取隐藏真值或故障计划
- 快照缺失或签名不匹配仍能评分
- 同一 seed 无法确定性回放
- 预算无法由动作账本重算
- E1–E3 的 holdout 混淆矩阵未达到预先冻结标准
- E5 的参考策略在最坏声明故障下无法完成
- E6 负向探针可以通过主动失败、零候选或伪造证据拿到满分
- E7 的隔离、权限或 Harbor 结果缺失

## 8. 依据

AutoBio 仓库和论文用于确认其现有移液、抓取、液体、渲染和 episode 评测接口。当前公开 HEAD 在本次编写时记录为 08504213356cbfe9a82bcd33a43cd282945a45df，服务器复现时仍需保存实际 checkout 的 commit。来源见 [AutoBio GitHub](https://github.com/autobio-bench/AutoBio) 和 [AutoBio 论文](https://arxiv.org/abs/2505.14030)。
