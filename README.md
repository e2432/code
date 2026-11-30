# AFE 科学具身智能任务

本仓库保存一个面向科学具身智能的 AFE L1 任务包。任务主题是连续稀释与定量移液，Agent 需要在含测量误差和可恢复故障反馈的模拟环境中完成四级连续稀释，并提交可审计的实验质量记录。

GitHub 仓库为 [e2432/code](https://github.com/e2432/code)。

## 当前进度

| 阶段 | 状态 | 说明 |
|---|---|---|
| AFE L1 任务定义 | 已完成 | 目标、输入、输出、资源约束和验收标准已写入任务包 |
| 抽象仿真器和评分器 | v0.5.2 修订 | 评分器使用评分镜像内固定协议和哈希校验，区分 evaluation_error，强制实例钉扎，校准、混匀、测量时机、重复 action_id 和重试预算均由评分器重算 |
| 远程服务器验证 | v0.4.0 已完成 | v0.4.0 在 `ailogin001.ihep.ac.cn` 得到 `score=100`、`reward=1`；v0.5.1 已本地回归，远程待重跑 |
| Linux/Harbor 验证 | 待目标环境执行 | F4.build_context、F7.lint、Linux 实机统计和 v0.5.1 远程结果仍需目标环境确认 |
| 教师审阅材料 | 已完成 | 已提供任务说明、来源说明、验证记录和审阅版压缩包 |
| AutoBio/MuJoCo 场景接入 | 规划中 | 已完成搭建教程，尚未接入真实 MuJoCo 场景和机械臂观测 |
| 多孔板生物实验方案书 | 设计定稿 | 已完成科学目标、assay、单一物理引擎、隔离、QC 和 L1 验收门槛设计，任务包实现与 Harbor/Compose 验证待完成 |
| 显微镜导航与缺陷扫描方案书 | 设计定稿 | 已完成有限缺陷库、导航与扫描流程、图像预算、停止条件、负结果条件和三轮对抗性审查，参数标定与任务包实现待完成 |
| 粉末制样与 XRD 方案书 | 设计定稿 | 已完成有限合成谱库、制样状态耦合、峰位与拟合判据、故障、预算、评分真值表和三轮 DeepSeek 审查，E1–E7 与入包验证待完成 |
| 固定配方化学反应方案书 | 设计定稿 | 已完成固定批次过程规格、检查点、混合状态、双空白、滤膜保留产率、预算和三轮 DeepSeek 审查，E1–E7 与入包验证待完成 |
| 工程经验总结 | 已完成 | 已合并第一个任务包 v0.5.1 的验证经验和多孔板任务的设计约束 |

当前可运行任务包版本为 `v0.5.2`。Ubuntu v0.5.1 反馈已形成 P0/P1 修订，v0.5.2 本地五实例回归保持四个完成实例 100 分和低库存安全暂停 50 分。新增探针已确认评分器不再信任 Agent 侧协议、无实例钉扎会产生 `evaluation_error`、空管测量和超界混匀会进入科学门、先混匀后再次进液会失败、重复 `action_id` 会被拒绝。真实 Docker 构建和 Harbor 目标环境重跑仍需执行。反馈工具仍是静态 L1 工具，私有实例配置隔离尚未达到 Compose 服务级别，不能把这一点写成已完成。显微镜、XRD 和固定配方化学目前是设计定稿，尚未完成对应的 E1–E7、Compose、隔离、服务导出、Harbor 构建和确定性回放。AutoBio 仿真接入属于下一阶段。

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
│   ├── v0.5.2-ubuntu反馈修订与审阅记录.md   # Ubuntu 反馈、独立裁决和未完成 DeepSeek 审阅
│   └── 仿真实验室搭建教程-AutoBio参考.md  # AutoBio/MuJoCo 接入教程
└── dist/
    ├── afe-serial-dilution-pipetting-v0.5.2-submission.zip
    ├── afe-serial-dilution-pipetting-v0.5.1-submission.zip
    └── afe-serial-dilution-pipetting-v0.5.1-teacher-review.zip
```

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
