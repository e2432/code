# sn02 服务器实验记录（2026-12-03）

本轮以 GitHub 提交 `8200825` 为基线。连续稀释 v0.5.3、多孔板和 XRD v0.1.2-alpha、显微镜和固定反应 v0.1.1-alpha 的发行文件已在 sn02 的普通账号下实际解包。最终版本在 53 个指定输入上均得到预期的状态、分数和奖励。每例保留输入、快照、容器命令、日志和官方收集结果。五个包的正式发布验收仍有下列未完成项。

## 对照实验

| 实验 | 基线 | 修订与实测 |
|---|---|---|
| 多孔板缺一个必测孔，用另一孔的重复读数补足行数 | 100 分 | 逐孔核对 12 个标准孔和 15 个未知复孔，得 50 分，reward 0 |
| 多孔板没有执行读板 | 评分进程退出，缺少结果 | 合法空采集账本进入缺步骤判定，得 0 分 |
| 多孔板报告为 JSON null | 评分进程退出，缺少结果 | invalid_submission，0 分，reward 0 |
| XRD 扫描点数 | 实际 128 点，步长约 0.47244°，公开协议规定 0.02° | 服务在 10° 至 70° 输出 3001 点。平坦谱仍报告三峰得 0 分，短谱及损坏的服务摘要返回 evaluation_error |
| MuJoCo 无渲染回放 | 重放强制启动相机，sn02 上 OpenGL 初始化失败 | 记录渲染模式和实例，按原设置重放。四个任务在 seed 0 和 1 的八次运行均得到 100 并通过回放 |
| 连续稀释标准样例 | 源码预期 88.8213 分 | 发行 ZIP 同样得到 88.8213 分，reward 0。浓度子分 89.9013，体积子分 69.0033，质量记录 100 |

## 容器和评分输出

Apptainer 1.3.2 使用 Python 3.11-slim 的 SIF，SHA-256 为 `01c51ae6ad5403cd57791c0d10c7948c180a0a848a1b6ca5f7a87b0e741f3968`。每次仅挂载解包后的 tests、当次提交、评分日志及必要的只读服务快照，通过 `sh /tests/test.sh` 评分。独立网络空间内仅见 loopback，不能解析外部域名，也不能连接宿主机专设的测试监听端口。Agent 角色的只读挂载探针以 UID 10218 运行，在所查路径下没有看到 tests、私有快照或宿主仓库。

53 例分别覆盖连续稀释 1 例、多孔板 16 例、显微镜 11 例、XRD 14 例和固定反应 11 例。官方 `afe_contract.py collect` 收集到 46 个可计分结果和 7 个预期的评测错误。其他连续稀释负向用例由 `server_feedback_regression.py` 单独执行。两个服务的 HTTP 实验由 `service_evidence_regression.py` 执行。

五个当前 ZIP 的 Harbor 0.25.0 lint 输出均为 `[]`。官方结构检查未报告失败。原生 Harbor Singularity 作业先在准备环境时报告缺少 docker_image。单独的连续稀释诊断副本指定 SIF 后，后端明确拒绝任务声明的 no-network。直接 Apptainer 评分已通过；正式 Harbor 作业仍需要支持该网络策略和独立评分的执行后端。当前 SIF 使用挂载运行评分代码，Dockerfile 构建与 Compose 容器编排仍待目标平台验证。

## 在 sn02 复核

服务器目录为 `~/project/agent`。从该目录运行下列命令，新试验写入独立目录。

```bash
source /etc/profile
module load apptainer/1.3.2
cd ~/project/agent/code
../.venv/bin/python validation/apptainer_verify.py \
  --image ../images/python-ecr.sif --output "../evidence/recheck-$(date +%s)"
```

原始对照保存在 `../evidence/baseline`、`../evidence/revised` 和 `../evidence/five-packages-final`。最终 MuJoCo 数据保存在 `../evidence/five-final-mujoco0` 和 `../evidence/five-final-mujoco1`。Harbor 原始日志在 `../evidence/harbor`，指定 SIF 的后端诊断在 `../evidence/backend-diagnostic/job.log`。

## 科学判据和剩余工作

指南第 2 节要求 L1 预先明确任务范围与验收条件。第 5 节规定 100 分对应全部必要目标成立。此次实验支持有限合成样例上的工程结论。

- 四个 MuJoCo 任务在两个 seed 下的科学快照和轨迹哈希分别完全相同。两次运行只提供重复性证据。比较固定答案、公开观测策略和反馈改进策略时，必须另外构造并冻结有可观测差异的留出实例。
- 连续稀释仍需验证 100 分在噪声下的可达性，区分预设低库存安全停止和自致未完成，并隔离反馈工具内的私有配置。
- 多孔板待验证成套 QC、两次读板的用途和边界样品误差带。显微镜待验证位姿覆盖、对照图像和有限库检出率。
- XRD 已验证采样网格与合成峰证据。制样对峰形的影响、近似物相与库外拒绝仍待实验。固定反应待验证预设失败批次的正确停止、恒重与产率阈值以及最坏故障预算。
- 快照签名、整套服务间隔离、正式 Harbor 独立评分和 E1–E7 科学标定仍有缺口。端点隔离探针与评分器回放只覆盖本次明确列出的条件。
