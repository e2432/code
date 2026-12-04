# 五个 AFE 任务包的 Agent 自主修订实证

2026-12-03。实验检验一个有限主张：已有操作账本和公开仪器响应时，Agent 能否根据评分反馈自主改写报告或暂停策略，使交付达到预先确定的科学和证据条件。模型调用在本地使用已配置的 Codex CLI 0.163.0（配置模型 gpt-6.1-sol）。策略在 sn02 的断网 Apptainer 中执行，同机独立进程用发行评分器计分。每轮都保存完整提示、模型输出、生成代码、公开输入、提交、评分和 reward。模型各轮通过显式传入上一版代码和历次反馈延续状态。

| 评审包 | 修订实例各轮分数 | 冻结策略的四个附加检查 | 原始策略在同四例得分 |
|---|---|---|---|
| [连续稀释 v0.5.5](../validation/iteration/archives/dilution-iteration-review.zip) | 0 → 50 → 50 → 50 → 100 | 4/4，低库存暂停，变换动作编号、前置观测和凭据缺失类型 | 0、0、50、50 |
| [多孔板 v0.1.3-alpha](../validation/iteration/archives/multiwell-iteration-review.zip) | 0 → 100 | 4/4，重新生成四块板，每块有五个待估样品 | 0、0、0、0 |
| [显微镜 v0.1.1-alpha](../validation/iteration/archives/microscopy-iteration-review.zip) | 0 → 100 | 4/4，依次含 0、1、2、3 个合成标记，按帧和像素位置核验 | 100、0、0、0 |
| [粉末 XRD v0.1.3-alpha](../validation/iteration/archives/xrd-iteration-review.zip) | 0 → 100 | 4/4，四种公开库内物相各一次，重新生成谱图 | 0、100、0、0 |
| [固定反应 v0.1.3-alpha](../validation/iteration/archives/fixed_reaction-iteration-review.zip) | 0 → 100 | 4/4，四个保留质量值，覆盖规格以内及上下限以外 | 0、50、0、50 |

第零轮执行“沿用历史草稿”的初始策略。连续稀释使用先前实际失分的低库存交付；其他四包沿用默认样品上合格的报告字段，配对样品的实际操作和仪器记录照常交接。从第一轮修订开始，各版策略均由模型产生，迭代器只返回分数、状态和问题类别；每个任务预留四次修订。早期草稿由实验提供，四个服务任务都在一次修订后达标。连续稀释还记录了模型对自身 50 分版本的后续修订。各包另复测了一个既有对照；评分器、样品和判据在每次修订实验内固定。

固定反应的 v0.1.2-alpha 原试验在四次修订后仍得 0。其中一轮已正确算出保留产率，但提交的状态名与评分接口不符。题面遗漏了判定枚举，试验数据投影也遗漏了部分公开读数的 `value` 字段。发布 v0.1.3-alpha 时明确列出两种结果名称，并在新试验中提供完整的相应读数。重新启动模型试验后得到表中结果。评分器相同。两项接口修复同时生效，未单独估计各自贡献。[旧版各轮](../validation/sn02-2026-12-03/revision-trial-02/summary.json) · [新版各轮](../validation/sn02-2026-12-03/revision-reaction-03/summary.json)

四个服务任务的附加实例在服务端设置合成样品参数，通过原服务处理实际 HTTP 动作，生成观测与评分快照，模型策略只读公开数据。XRD 的四种物相中有两种曾出现在工程样品中。连续稀释的四例均属于同一不可恢复实例族。对照中的 20 例满分率从 2/20 提高到 20/20。样本用于有限可行性验证，操作计划由既有流程提供；物理操作的优化、大规模泛化、额外评分反馈的独立因果效应和 E1–E7 科学标定仍需另行验证。[逐例原始数据](../validation/sn02-2026-12-03/revision-trial-02/new-specimens.json) · [新版固定反应复验](../validation/sn02-2026-12-03/revision-reaction-03/new-specimens.json)

## 第三方复核

每个 ZIP 都有完整的原版 `task_package/` 以及教师侧 `supplementary/agent_iteration/`。解压任意一个，在解压根目录运行以下命令。第一条从提交和快照重新计分。第二条还会在隔离容器中执行归档的模型策略，逐项核对生成决策、正式提交、完整评分 JSON 和 reward。

```bash
python3 supplementary/agent_iteration/verify_evidence.py
python3 supplementary/agent_iteration/verify_evidence.py --image /absolute/path/python-ecr.sif
```

sn02 对五份最终 ZIP 执行了第二条命令，连续稀释 14 份、其余各 11 份，共 58 份评分记录全部复现。复核已有证据只需 CPU 和相应的 Python 环境。服务真值只供评分和教师复核。受测模型得到的确切提示保存在各包的 `model-*/prompt.txt` 中。
