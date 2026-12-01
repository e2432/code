# 服务器验证与测试工具（2026-12-01）

本目录保存 2026-12-01 服务器验证轮使用的测试/验证代码，便于同事复跑和审查。
完整原始证据（Compose 日志、快照、Harbor job 目录等）未提交，避免把合成私有快照
和大量二进制日志放进仓库；紧凑结果见 `reports/`，完整服务器验证报告见
[`SERVER_VALIDATION_REPORT.md`](SERVER_VALIDATION_REPORT.md)。

## 内容

| 文件 | 用途 |
|---|---|
| `task1_probes.py` | 任务包 1 v0.5.2 的 24 项负向/契约探针、canonical 哈希、动作账本回放 |
| `agent_driver.py` | 任务包 1 的 agent 侧参考驱动（读取公开协议，调用官方 feedback/progress 工具，生成交付文件） |
| `alpha_packages.py` | 四包场景/服务/探针配置（多孔板、显微镜、XRD、固定反应） |
| `alpha_validate.py` | 四包 Compose 构建、动作、快照、权限、隔离、fixture 评分、探针、确定性、F4、结构自查 |
| `alpha_harbor.py` | 四包 Harbor lint + nop trial + `afe_contract.py collect` |
| `f4_audit.sh` | Dockerfile/COPY/context/镜像层/敏感关键词的 F4 审计 |
| `run_logged.sh` | 命令、退出码、日志记录包装器 |
| `e_status.py` | 生成 E1–E7 `not_executed` 状态包 |
| `build_report.py` | 汇总 `server_report/`、生成 README、tree、sha256sums 和交付 zip |
| `reports/` | 紧凑结果（无原始私有值） |

> `agent_driver.py` 依赖任务包官方工具（`/work/tools/feedback.py`、`progress.py` 等）
> 和 `AFE_WORKDIR` / `AFE_INSTANCE_ID` 环境；具体用法见任务包 instruction。

## 环境变量

脚本默认把代码根目录解析为仓库根目录，把证据目录解析为本目录下的
`server_report/`（已 gitignore）。可通过环境变量覆盖：

```bash
export AFE_CODE_ROOT=/path/to/code          # 仓库根目录
export AFE_REPORT_DIR=/path/to/server_report  # 证据输出目录（可复用已有证据）
export AFE_PYTHON=/path/to/python3.11       # 默认当前解释器
export AFE_HARBOR=/path/to/harbor           # 默认 PATH 中的 harbor
```

依赖：

- Docker Engine + Docker Compose v2（alpha Compose/F4）
- Python 3.11（脚本只使用标准库）
- Harbor 0.25.0（可选；不跑 Harbor 时使用 `--no-harbor`）
- `jq`、`sha256sum` 等命令行工具（可选）

## 复跑顺序

```bash
cd code/validation/server_feedback_2026-12-01

# 1) 任务包 1：探针、canonical 哈希、动作账本
python task1_probes.py

# 2) 四个 alpha 包的 Compose/动作/权限/隔离/评分/探针/确定性/F4/结构
python alpha_validate.py --no-harbor
# 或包含 Harbor lint + nop trial（需要 harbor 0.25.0）
python alpha_validate.py

# 3) 单独的 Harbor lint + nop + collect（如果上一步跳过了 Harbor）
python alpha_harbor.py

# 4) E1–E7 状态包
python e_status.py

# 5) 汇总报告、tree、sha256sums、zip（需要先有证据目录）
python build_report.py
```

输出写入 `$AFE_REPORT_DIR`（默认本目录 `server_report/`）。`build_report.py` 会生成
`README.md`、`metadata/tree.txt`、`sha256sums.txt` 和 `server_report_<commit>_<date>.zip`。

## 证据边界

- `reports/` 是紧凑摘要；完整原始证据未提交。
- 服务器验证结论：任务包 1 的严格 fixture 为 `88.8213 / reward 0`，low_stock 为 `50`，
  Harbor oracle 为 `evaluated / 88.8213 / reward 0`；F4/隔离存在 seed/故障计划泄漏；
  Harbor no-network 下 DNS/TCP 仍可达；四包 fixture 100 只是接口基线。
- E1–E7 全部 `not_executed`；不要把它写成科学标定。
- 与 MuJoCo 操作层相关的发现见
  [`docs/MuJoCo仿真环境测试反馈-2026-12-01.md`](../../docs/MuJoCo仿真环境测试反馈-2026-12-01.md)。
