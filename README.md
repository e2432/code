# AFE 科学具身智能任务

本仓库包含五个独立的 AFE L1 合成仿真任务。当前发行包见下表。四个服务型任务处于 alpha 阶段，科学参数仍待标定。

连续稀释 v0.5.10 已在 sn02 验证私有服务账本、逐动作反馈重放、三维入管边界及服务重启恢复。E2 仅覆盖合成噪声。[当前验证记录及复核命令](docs/validation_record.md)

上一轮五包 E1–E7 分项验证中，连续稀释 v0.5.6 从 MuJoCo 实际末端位姿核验每次到位，固定反应 v0.1.4-alpha 从服务账本核对取样前搅拌时长。[实验范围、未通过项与服务器复核命令](docs/sn02-E1-E7.md)

五个任务均附有当时发行版本的小样本 Agent 自主修订记录，包含各轮公开输入、模型代码、提交、评分和冻结策略复验。对照覆盖 20 例，反馈的独立因果效应及对新实例的泛化仍待验证。下载入口、实验范围和服务器复核命令见[五包 Agent 自主修订实证](docs/五包Agent自主修订实证.md)。

| 任务 | 当前发行包 | 本版评分关注点 |
|---|---|---|
| 连续稀释与定量移液 | [v0.5.10](dist/afe-serial-dilution-pipetting-v0.5.10-submission.zip) | 标准样例 100 分、reward 1，仅作诊断的连续基础分 88.8213。预设低库存正确暂停且证据齐全得 100 |
| 多孔板 | [v0.1.3-alpha](dist/afe-multiwell-bio-v0.1.3-alpha.zip) | 按公开标准曲线复算估计量，区分提交缺失和服务账本缺失 |
| 显微镜 | [v0.1.1-alpha](dist/afe-microscopy-defect-scan-v0.1.1-alpha.zip) | 8×8 合成像素、逐帧哈希、候选位置、干净与带标记样品配对 |
| 粉末制样与 XRD | [v0.1.3-alpha](dist/afe-xrd-powder-v0.1.3-alpha.zip) | 诊断峰一一匹配，记录匹配峰位残差 |
| 固定配方化学反应 | [v0.1.4-alpha](dist/afe-fixed-reaction-v0.1.4-alpha.zip) | 浊度时刻、空白身份、上下部位置、测量 ID、皮重、恒重和保留产率 |

连续稀释 v0.5.2 ZIP 已弃用。v0.5.3 记录了使用连续基础分结算的历史结果。v0.5.4 按四管逐项容差和证据结算，在同一组 256 个开发种子上得到 254 个满分。参考策略、两个超差种子和可调体积对照详见[连续稀释 v0.5.4 实验记录](docs/连续稀释v0.5.4评分与反馈实验.md)。四个后续任务的源码目录沿用 `first_versions/*_v0.1.0/`，包版本以 `task.toml` 为准。旧服务器教程中的 ZIP 文件名请替换为上表对应版本。

## 发行包校验与服务器复核

在仓库根目录使用 Python 3.11+。每个 ZIP 的 `supplementary/BUILD_INFO.json` 记录源码提交、版本、提交时间、评分器及标准提交样例的 SHA-256。以下命令只比较 Git 对象、包内文件和权限，无需 Docker。

```bash
python3 validation/release_packages.py
```

服务器评分复核入口如下。第一条覆盖连续稀释实例钉扎、低库存及各包证据缺失，第二条通过本机 HTTP 服务产生显微镜和反应账本。两条命令均在仓库根目录执行，Compose、Harbor 和科学标定单独留存原始结果。

```bash
python3 validation/server_feedback_regression.py
python3 validation/service_evidence_regression.py
```

历史发行回归中，sn02 用普通账号和 Apptainer 1.3.2 对五个发行 ZIP 执行 53 个评分用例，全部符合预期。Harbor 0.25.0 lint 通过。原生作业受 Singularity 后端网络能力限制，E1–E7 科学标定仍待完成。环境、前后对照、原始结果位置与复核命令见 [sn02 服务器实验记录](docs/sn02-Apptainer验证记录.md)。

服务器首轮仿真入口见 [`docs/四个首版任务包-服务器仿真回放教程.md`](docs/四个首版任务包-服务器仿真回放教程.md)。建议在 Ubuntu 上按多孔板、显微镜、XRD、固定配方化学的顺序执行 Compose 配置检查、镜像构建、服务健康检查、最小动作调用、快照导出和评分器 fixture 回放。该轮结果标记为 alpha smoke test，用于发现工程和接口问题。

下一轮服务器验证必须按 [`docs/服务器验证回传数据清单.md`](docs/服务器验证回传数据清单.md) 回传原始证据。清单覆盖运行环境、Compose 构建、F4 构建上下文、Harbor lint、隔离、快照签名、非 root 权限、动作账本、评分结果、四个任务包专属数据和 E1–E7 标定。只回传最终分数或截图不足以支持方案改进，未执行项目必须标记为 `not_executed`，不能按通过处理。

四个任务包的独立服务器教程如下。它们都针对 Ubuntu Docker Compose 合成服务，目标 Harbor 版本为 0.25.0。仓库中的 `afe_sim/` 提供 MuJoCo 桥接代码，本版发行包的轨迹与评分仍需在服务器复核。独立服务器教程会分别记录 Docker Compose 构建与运行、F4 构建上下文、F7 Harbor lint、服务隔离、快照签名、非 root 权限、fixture 回放和 E1–E7 标定证据。

- [`服务器验证教程-多孔板生物实验v0.1.0.md`](docs/服务器验证教程-多孔板生物实验v0.1.0.md)
- [`服务器验证教程-显微镜导航与缺陷扫描v0.1.0.md`](docs/服务器验证教程-显微镜导航与缺陷扫描v0.1.0.md)
- [`服务器验证教程-粉末制样与XRDv0.1.0.md`](docs/服务器验证教程-粉末制样与XRDv0.1.0.md)
- [`服务器验证教程-固定配方化学反应v0.1.0.md`](docs/服务器验证教程-固定配方化学反应v0.1.0.md)

若要把四个任务接入具身仿真平台，请先阅读 [`AutoBio-MuJoCo混合仿真平台通用搭建教程.md`](docs/AutoBio-MuJoCo混合仿真平台通用搭建教程.md)，再阅读对应的四份 MuJoCo 搭建教程。多孔板可直接复用 AutoBio 的移液操作层。显微镜、XRD 和固定反应采用 MuJoCo 操作层加任务专用科学服务层，不能把 MuJoCo 本身描述为真实光学、衍射或化学动力学模拟器。

- [`仿真搭建教程-多孔板生物实验v0.1.0.md`](docs/仿真搭建教程-多孔板生物实验v0.1.0.md)
- [`仿真搭建教程-显微镜导航与缺陷扫描v0.1.0.md`](docs/仿真搭建教程-显微镜导航与缺陷扫描v0.1.0.md)
- [`仿真搭建教程-粉末制样与XRDv0.1.0.md`](docs/仿真搭建教程-粉末制样与XRDv0.1.0.md)
- [`仿真搭建教程-固定配方化学反应v0.1.0.md`](docs/仿真搭建教程-固定配方化学反应v0.1.0.md)

## 目录

```text
.
├── task_package/                         # 可运行的 AFE 任务包
│   ├── task.toml                         # 任务和运行配置
│   ├── instruction.md                    # Agent 读取的任务说明
│   ├── environment/                      # 解题环境和输入协议
│   └── tests/                             # 独立评分环境、评分程序和标准 fixture
│       └── fixtures/                      # 可复现的标准提交、状态和事件记录
├── docs/
│   ├── Agent Frontier Exam 共建指南.pdf  # AFE 共建指南
│   ├── sources.md                        # 设计来源和材料说明
│   ├── reproduction.md                   # 标准结果与 Docker 构建复现
│   ├── validation_record.md               # 当前验证记录
│   ├── 多孔板生物实验任务包方案书.md       # 第二个任务包设计定稿
│   ├── 显微镜导航与缺陷扫描任务包方案书.md # 第三个任务包设计定稿
│   ├── 粉末制样与XRD任务包方案书.md        # 第四个任务包设计定稿
│   ├── 固定配方化学反应任务包方案书.md      # 第五个任务包设计定稿
│   ├── 粉末XRD与固定配方化学-定稿说明.md    # XRD 与化学方案的定稿边界
│   ├── 粉末XRD与固定配方化学-作者决策与修订记录.md # DeepSeek 意见的独立裁决
│   ├── 粉末XRD与固定配方化学-第一轮对抗性审查.md
│   ├── 粉末XRD与固定配方化学-第二轮审查.md
│   ├── 粉末XRD与固定配方化学-第三轮审查.md
│   ├── 显微镜导航与缺陷扫描-第二轮审查与v1.1修订.md
│   ├── 显微镜导航与缺陷扫描-第三轮审查与v1.2最小方案.md
│   ├── 任务包设计决策说明.md               # 决策背景、已定方案和实施依赖
│   ├── 任务包工程经验总结.md               # 两个任务包的工程经验与剩余 L1 问题
│   ├── ubuntu_v051_verification.md         # Ubuntu、Docker 和 Harbor 复核命令
│   ├── 服务器验证回传数据清单.md             # 下一轮服务器验证必须回传的原始证据
│   ├── v0.5.2-ubuntu反馈修订与审阅记录.md   # Ubuntu 反馈、独立裁决和未完成 DeepSeek 审阅
│   ├── DeepSeek第八轮回复独立裁决.md        # Q1–Q14 回复后的证据分层和代码裁决
│   ├── 仿真实验室搭建教程-AutoBio参考.md  # AutoBio/MuJoCo 接入教程
│   └── 四个首版任务包-服务器仿真回放教程.md # 四个 alpha 包的 Ubuntu/Compose 回放
├── first_versions/
│   ├── multiwell_bio_v0.1.0/              # 多孔板生物实验 alpha 首版
│   ├── microscopy_defect_scan_v0.1.0/    # 显微镜 alpha 首版
│   ├── xrd_powder_v0.1.0/                # 粉末 XRD alpha 首版
│   └── fixed_reaction_v0.1.0/             # 固定配方化学 alpha 首版
└── dist/
    ├── afe-serial-dilution-pipetting-v0.5.10-submission.zip
    ├── afe-serial-dilution-pipetting-v0.5.1-submission.zip
    ├── afe-serial-dilution-pipetting-v0.5.1-teacher-review.zip
    ├── afe-multiwell-bio-v0.1.3-alpha.zip
    ├── afe-microscopy-defect-scan-v0.1.1-alpha.zip
    ├── afe-xrd-powder-v0.1.3-alpha.zip
    └── afe-fixed-reaction-v0.1.4-alpha.zip
```

四个后续任务包可以分别提交。每个 alpha ZIP 的根部只包含 `task_package/` 和 `supplementary/`，结构与第一个任务包一致。服务型任务包在 `task_package/environment/docker-compose.yaml` 中定义主容器、服务容器和快照导出，评分入口统一为 `task_package/tests/test.sh`。

官方结构自查已对四个独立包逐一执行。四包均无 F6 缓存目录失败，F4 构建上下文和 F7 Harbor lint 仍标记为待目标环境核实。

正式提交包的 ZIP 根目录直接包含 `task_package/` 和 `supplementary/`；审阅包保留 `teacher_review/` 外层目录。打包时排除 `__pycache__/`、`.pyc` 和其他本地缓存。

## 任务摘要

- 初始库存液浓度为 1000 µM
- 连续制备 500、250、125、62.5 µM 四级样品
- 每一级使用 500 µL 前一级样品和 500 µL 稀释液
- 评分器重建液体体积和溶质浓度
- 评分器检查体积守恒、浓度误差、样品来源、混匀、吸头复用和动作合法性

连续稀释使用 MuJoCo 三轴台核验中心对接；体积和溶质量由独立服务记录。动作反馈包含实际末端坐标。图像识别、液流和硬件误差标定仍待验证。

## 本地运行评分器

任务包遵循 AFE 1.0 目录结构。直接运行评分器时，可以用环境变量把工作目录和日志目录映射到用户可写路径：

```bash
AFE_INSTANCE_ID=default \
AFE_DILUTION_SNAPSHOT=/path/to/evaluator/export.json \
AFE_WORKDIR=/path/to/work \
AFE_LOG_DIR=/path/to/logs \
python3 task_package/tests/score.py
```

标准接口结果写入 `afe_result.json` 和 `reward.json`。完整任务说明见 `task_package/instruction.md`。

Ubuntu、Docker 构建、官方结构自查和 Harbor 结果收集命令见 [`docs/ubuntu_v051_verification.md`](docs/ubuntu_v051_verification.md)。

四个首版任务包的服务器冒烟、服务调用、快照导出和 fixture 回放命令见 [`docs/四个首版任务包-服务器仿真回放教程.md`](docs/四个首版任务包-服务器仿真回放教程.md)。
