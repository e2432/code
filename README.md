# AFE 科学具身智能任务

本仓库保存一个面向科学具身智能的 AFE L1 任务包。任务主题是连续稀释与定量移液，Agent 需要在含测量误差和可恢复故障反馈的模拟环境中完成四级连续稀释，并提交可审计的实验质量记录。

GitHub 仓库为 [e2432/code](https://github.com/e2432/code)。

## 当前进度

| 阶段 | 状态 | 说明 |
|---|---|---|
| AFE L1 任务定义 | 已完成 | 目标、输入、输出、资源约束和验收标准已写入任务包 |
| 抽象仿真器和评分器 | v0.5.2 修订 | 评分器使用评分镜像内固定协议和 canonical JSON 哈希校验，区分 `evaluation_error`，强制实例钉扎，校准、混匀、测量时机、重复 `action_id` 和重试预算均由评分器重算；无门控失败时保留实际 base score，不把普通 fixture 自动提升为 100 |
| 远程服务器验证 | v0.4.0 已完成 | v0.4.0 在 `ailogin001.ihep.ac.cn` 得到 `score=100`、`reward=1`；v0.5.1 已本地回归，远程待重跑 |
| Linux/Harbor 验证 | 待目标环境执行 | F4.build_context、F7.lint、Linux 实机统计和 v0.5.1 远程结果仍需目标环境确认 |
| 教师审阅材料 | 已完成 | 已提供任务说明、来源说明、验证记录和审阅版压缩包 |
| AutoBio/MuJoCo 场景接入 | 规划中 | 已完成搭建教程，尚未接入真实 MuJoCo 场景和机械臂观测 |
| 多孔板生物实验首版 | v0.1.0-alpha | 已形成 reader service、快照导出、评分器、标准 fixture 和 DeepSeek 问题清单，本地 fixture 已回放；E1–E7、Compose、Harbor 和正式标定待完成 |
| 显微镜导航与缺陷扫描首版 | v0.1.0-alpha | 已形成 L1 最小动作、52 帧预算、覆盖/对照评分闭环和 DeepSeek 问题清单；光学标定、检测门、Compose、Harbor 和回放待完成 |
| 粉末制样与 XRD 首版 | v0.1.0-alpha | 已形成制样动作、锁定后扫描、有限峰判据、服务快照和 DeepSeek 问题清单；参考谱库、Rwp、装样阈值和 E1–E7 待完成 |
| 固定配方化学反应首版 | v0.1.0-alpha | 已形成固定沉淀配方、检查点、后处理、空白、产率评分闭环和 DeepSeek 问题清单；阈值标定、损失模型、Compose、Harbor 和回放待完成 |
| 工程经验总结 | 已完成 | 已合并第一个任务包 v0.5.1 的验证经验和多孔板任务的设计约束 |

当前可运行任务包版本为 `v0.5.2`。本轮服务器反馈修订已加入代码和本地回归。任务包 1 的标准 fixture 在严格评分逻辑下得到 `base_score=88.8213`、`reward=0`，低库存安全暂停得到 `50`，这证明评分器不再把无惩罚记录自动提升为 100。四个后续包的干净 fixture 仍为接口回放结果 `100`，不代表科学标定或目标环境能力已经验证。任务包 1 的 seed、故障计划和低库存配置仍随反馈工具进入 Agent 镜像，私有隔离尚未完成。四个后续任务包均为 `v0.1.0-alpha`，科学阈值、真实服务隔离、Harbor 构建和目标环境回放仍待完成。每个包的 DeepSeek 问题单独放在 `docs/`，按多孔板、显微镜、XRD、固定配方化学的顺序人工转发和回收意见。

本轮本地回归入口是 `python validation/server_feedback_regression.py`。它覆盖任务包 1 的 canonical 哈希格式稳定性、实例钉扎、低库存暂停和严格 base score，以及四个 alpha 包的公开证据缺失探针。当前机器没有 Docker 命令，Compose 构建、容器权限、镜像层隔离和 Harbor 回放仍需在 Ubuntu 服务器完成。

服务器首轮仿真入口见 [`docs/四个首版任务包-服务器仿真回放教程.md`](docs/四个首版任务包-服务器仿真回放教程.md)。建议在 Ubuntu 上按多孔板、显微镜、XRD、固定配方化学的顺序执行 Compose 配置检查、镜像构建、服务健康检查、最小动作调用、快照导出和评分器 fixture 回放。该轮结果标记为 alpha smoke test，用于发现工程和接口问题。

下一轮服务器验证必须按 [`docs/服务器验证回传数据清单.md`](docs/服务器验证回传数据清单.md) 回传原始证据。清单覆盖运行环境、Compose 构建、F4 构建上下文、Harbor lint、隔离、快照签名、非 root 权限、动作账本、评分结果、四个任务包专属数据和 E1–E7 标定。只回传最终分数或截图不足以支持方案改进，未执行项目必须标记为 `not_executed`，不能按通过处理。

四个任务包的独立服务器教程如下。它们都针对 Ubuntu Docker Compose 合成服务，目标 Harbor 版本为 0.25.0。当前四个 alpha 包尚未接入 AutoBio 或 MuJoCo，新增的混合仿真教程规定后续接入路径。独立服务器教程会分别记录 Docker Compose 构建与运行、F4 构建上下文、F7 Harbor lint、服务隔离、快照签名、非 root 权限、fixture 回放和 E1–E7 标定证据。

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
    ├── afe-serial-dilution-pipetting-v0.5.2-submission.zip
    ├── afe-serial-dilution-pipetting-v0.5.1-submission.zip
    ├── afe-serial-dilution-pipetting-v0.5.1-teacher-review.zip
    ├── afe-multiwell-bio-v0.1.0-alpha.zip
    ├── afe-microscopy-defect-scan-v0.1.0-alpha.zip
    ├── afe-xrd-powder-v0.1.0-alpha.zip
    └── afe-fixed-reaction-v0.1.0-alpha.zip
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

当前抽象仿真器通过文件状态和反馈工具重放动作。下一阶段会将这些接口接入 AutoBio 的 MuJoCo 场景、机械臂控制、相机观测和多 seed episode 评测。

## 本地运行评分器

任务包遵循 AFE 1.0 目录结构。直接运行评分器时，可以用环境变量把工作目录和日志目录映射到用户可写路径：

```bash
AFE_WORKDIR=/path/to/work \
AFE_LOG_DIR=/path/to/logs \
python3 task_package/tests/score.py
```

标准接口结果写入 `afe_result.json` 和 `reward.json`。完整任务说明见 `task_package/instruction.md`。

Ubuntu、Docker 构建、官方结构自查和 Harbor 结果收集命令见 [`docs/ubuntu_v051_verification.md`](docs/ubuntu_v051_verification.md)。

四个首版任务包的服务器冒烟、服务调用、快照导出和 fixture 回放命令见 [`docs/四个首版任务包-服务器仿真回放教程.md`](docs/四个首版任务包-服务器仿真回放教程.md)。
