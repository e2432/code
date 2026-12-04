# 粉末制样与 XRD 任务

版本 v0.1.5-alpha，AFE L1。Agent 对合成粉末完成称量、研磨、筛分、装样、校平、锁定和一次 XRD 扫描，并在有限参考谱库中提交物相判断。任务不承担真实未知材料鉴定或定量相分析。

动作顺序为 `observe`、`weigh`、`grind`、`sieve`、`load_holder`、`level`、`inspect_mount`、`lock_holder`、`scan`、`finish`。服务端按顺序执行前置条件和 scan、grind、tip、总动作预算。`scan` 返回规范化强度序列、`scan_id` 和谱图哈希，不直接返回峰表。公开协议包含当前有限库的候选峰位，样品真值和 `expected_outcome` 仍由评分器私有保存。本版评分采用下文所列峰数和峰位容差。R_wp、margin 与真实样品背景待标定。原生 Harbor 验证另行记录。

公开扫描网格从 10° 至 70°（含端点），步长 0.02°，共 3001 个强度值。本 alpha 用局部最大值且归一化强度至少 0.3 作为合成峰提取规则。至少三个分别匹配的峰须同时得到服务谱图和参考峰位支持。强度 0.3 仍待校准。

评测使用成对的有限合成样品。请对每次运行的公开读数作判断，记录对应的测量证据。

每个有效诊断峰由一个提交峰、一个实测谱峰和一个该相的参考峰组成，三者最大角差 ≤0.15°。各列表的峰在一次匹配中只用一次。至少三组成立才满足峰证据条件。

提交 phase、reported_peaks（2θ 度数数组）和本局 scan_id。观察后依次完成制样、扫描，最后 finish。总请求上限 80，重复扫描、过早结束或结束后追加请求均不能满分。

运行器注入 AFE_INSTANCE_ID。公开协议在 /work/input/protocol.json。将含 type、唯一 action_id 和动作参数的 JSON 写入 /tmp/action.json，执行 python3 /work/tools/xrd_client.py --action /tmp/action.json。记录返回的观测和动作。最终将 UTF-8 JSON 写入 /work/output/submission.json，含 instance_id、按序的 actions（每项含 action_id 和 type）及上述科学报告字段。主分 100 表示完成本版有限合成任务。

default 和 sample_b 是教学样例。正式盲测可由运行器指定 blind-* 实例编号，服务端为该会话抽取隐藏样品，评分器使用本局服务快照核对。

过程交付同在 /work/output。run_state.json 含 instance_id 和 status=completed。progress.json 含 instance_id 和 steps 数组，每项 id 是按序的 action_id。events.jsonl 每行记录同序的 action_id、type。动作凭据由评分器与服务账本逐项核对。
