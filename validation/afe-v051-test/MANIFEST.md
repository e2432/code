# AFE v0.5.1 验证证据包

本目录是 AFE 任务包 `afe/serial-dilution-pipetting` v0.5.1 的实验 Agent 验证证据与汇报，上传自本地 `afe-v051-test/`。

## 包含

- `汇报文档.md`：综合汇报（Agent 测试、Docker/Harbor、MuJoCo 视频）。
- `report/AFE_v051_settings_report.md`：完整 25 例负向/信任测试与不合理设置清单。
- `checks/`：Docker 构建日志、Harbor lint/运行日志、官方收集器输出、结构自查、结果汇总。
- `runs/`：A/B/C/D 各用例的 `afe_result.json`、`reward.json` 与提交产物。
- `harness/`：实验 Agent 求解器、变异矩阵、容器布局脚本。
- `harbor_task/`、`harbor_task_public/`：Harbor Oracle 测试副本（原配置 / 仅放宽网络策略的诊断副本）。
- `harbor_jobs/`：Harbor 诊断 trial 的日志、verifier 输出与 artifacts。
- `mujoco_demo/`：AutoBio MuJoCo 移液视频（3 个 MP4）、关键帧与摘要。
- 环境与完整性记录：`env.txt`、`env_freeze.txt`、`baseline*.sha256`、`after*.sha256` 等。

## 未包含（体积/第三方原因）

- `AutoBio/`：第三方仓库浅克隆（约 105 MB，含独立 `.git`），未上传；视频与摘要已保留。
- `podman_root/`：本地容器存储（约 153 MB）。
- `python311slim.tar`（约 124 MB，超过 GitHub 单文件限制）与 `alpine3234.tar`（约 8.4 MB）。
- `mujoco_demo/autobio_logs/`：AutoBio 状态回放日志（约 162 MB，含 `model.mjb`）。

## 评分声明

所有分数均为实际运行结果；任务包未被修改。Harbor 诊断 trial（仅 `network_mode` 放宽为 `public`）的官方 verifier 结果为 **0 分**，根因是独立评分环境缺少 `/work/input/protocol.json`；未做任何刷分或针对性优化。
