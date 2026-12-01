# 粉末制样与 XRD v0.1.0：MuJoCo 混合仿真搭建教程

## 1. 接入判断

XRD 任务可以接入 MuJoCo 验证制样和仪器交互，但 MuJoCo 不应被描述为 X 射线衍射物理模拟器。MuJoCo 负责称量台、研磨器、筛具、样品架、校平工具、锁定机构和操作轨迹。独立 xrd service 负责隐藏物相、粉末状态、峰位、峰宽、背景、噪声、谱图哈希、扫描预算和故障计划。

目标平台：

~~~text
MuJoCo
  样品处理、装样、校平、锁定、扫描按钮和安全联锁

xrd service
  唯一谱图渲染器、有限参考库、hidden expected_outcome、扫描记录和预算

AFE verifier
  用服务谱图重算提峰、R_wp、margin、LOD 和证据门
~~~

当前 alpha 服务有制样顺序和合成谱图，但尚未实现完整公开参考库、R_wp、装样质量和签名快照。

## 2. 场景工程

在 afe_sim/tasks/xrd/ 建立：

~~~text
xrd/
├── scene.xml
├── task.py
├── bridge.py
├── run.py
├── assets/
│   ├── balance.xml
│   ├── grinder.xml
│   ├── sieve.xml
│   ├── sample_holder.xml
│   ├── level_tool.xml
│   ├── diffractometer.xml
│   └── camera.xml
└── sop/
    ├── preparation_order.json
    └── public_reference_library.json
~~~

稳定名称至少包括：

~~~text
balance
grinder
sieve
holder
level_tool
diffractometer
sample
camera_main
~~~

第一阶段不模拟 X 射线光子、晶体结构或真实粉末颗粒接触。制样动作的状态后果由服务端记录并通过公开观测反馈。

## 3. 制样动作和服务状态

动作顺序：

~~~text
observe
weigh
grind
sieve
load_holder
level
inspect_mount
lock_holder
scan
finish
~~~

MuJoCo 负责动作轨迹、位姿、安全联锁和可见仪器状态。xrd service 负责：

- 样品质量和可用质量
- 粒径分布和 FWHM
- 表面高度、坡度、填充比例和取向
- 背景污染和仪器零点
- 扫描次数、scan_id、spectrum_sha256
- 私有物相和 expected_outcome

服务返回规范化强度序列和公开质量字段。Agent 不应获得服务端的 phase、reference match、R_wp 或隐藏峰表。

## 4. 参考库和谱图合同

公开协议必须包含 Agent 做判断所必需的有限参考信息：

- 允许相 ID
- 参考峰位
- 相对强度带
- 峰宽范围
- 扫描窗和步长
- 装样 QC 阈值
- 预算和故障语义

私有服务保存：

- 样品真实相
- P-OOD 标记
- 真实渲染参数
- 参考拟合结果
- expected_outcome
- failure schedule

评分器使用同一服务导出的规范化谱图和冻结提峰 SOP。Agent 报告的峰列表只作交叉核对，不能替代服务谱图。

## 5. 动作桥接

| Agent 动作 | MuJoCo 操作 | xrd service |
|---|---|---|
| observe | 读取相机和仪器状态 | 返回公开状态 |
| weigh | 操作天平 | 记录质量 |
| grind | 操作研磨器 | 更新粒径和预算 |
| sieve | 操作筛具 | 更新可用 PSD |
| load_holder | 将粉末装入样品架 | 更新填充和高度 |
| level | 校平表面 | 更新坡度和取向 |
| inspect_mount | 相机检查装样 | 返回公开 QC |
| lock_holder | 锁定样品架 | 设置 locked |
| scan | 启动扫描 | 生成 scan_id、谱图和哈希 |
| finish | 停止仪器并封存 | 写入快照 |

未锁定时 scan 必须由服务拒绝。失败动作不能改变粒径、质量、锁定和扫描状态。

## 6. 运行和回放

~~~bash
source .venv/bin/activate
export AFE_SEED=0
python -m afe_sim.tasks.xrd.run \
  --headless --seed "$AFE_SEED" --episodes 1 \
  --output runs/xrd-seed0

python -m afe_sim.common.replay \
  --episode runs/xrd-seed0/episode_000000 \
  --strict --output runs/xrd-seed0/replay.json
~~~

episode 至少保存：

~~~text
scene.xml
trajectory.npz
camera_frames/
actions.jsonl
xrd_requests.jsonl
spectrum_0001.json
spectrum_0001.sha256
xrd_snapshot.json
xrd_snapshot.sig
submission.json
progress.json
run_state.json
events.jsonl
~~~

评分器读取已签名快照，重算扫描预算、提峰和结果状态。用伪造的峰列表、scan_id 或 spectrum_sha256 替换服务记录必须失败。

## 7. E1–E7 验证

| 阶段 | 验证内容 | 必须保存 |
|---|---|---|
| E1 | 参考物相库、谱图渲染器和制样状态 | 参考库版本、渲染器版本、状态转移表 |
| E2 | Si 标准、零点、峰宽、背景、噪声和扫描窗 | 仪器 QC 原始数据和阈值 |
| E3 | 三诊断峰、峰窗、FWHM、R_wp、margin、LOD 和 P-OOD | seed/model-disjoint 混淆矩阵 |
| E4 | 欠填、过填、不平、污染、未锁定、scan_corrupt 和重扫 | 故障计费、重试和状态不变性 |
| E5 | 最坏故障下制样和 5 次扫描预算 | 参考策略完整轨迹 |
| E6 | 未锁定扫描、欠填、错相、伪峰、重复 scan、P-OOD 强报库内 | 负向探针和 0/50/80/100 映射 |
| E7 | 参考库隔离、谱图签名、UID、镜像 digest、确定性回放 | 签名验证和双回放哈希 |

参考库若不公开 Agent 所需的峰位和相对强度，任务会退化为猜测。该问题必须在 E1 前解决。

## 8. 通过和停止条件

只有以下条件同时满足，才可称为 XRD 制样和合成谱图流程验证：

- 制样动作和服务状态一一对应
- 扫描前锁定、预算和重试可重算
- Agent 无法读取真实物相、完整私有峰表和参考匹配结果
- R_wp、margin、LOD 和库外判据来自冻结 SOP
- 伪造峰、伪造谱图哈希和重复扫描不能得满分
- E1–E7、Compose、Harbor 和确定性回放均通过

否则只能报告制样和扫描接口 smoke test。
