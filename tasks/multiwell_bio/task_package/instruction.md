# 多孔板生物实验任务

版本 v0.1.4-alpha，等级 AFE L1。第一版的标定、Compose 联调和 Harbor 回放尚未完成。

目标是按公开终点荧光 SOP 完成 96 孔板的加样、混匀、孵育和读板，使用预装标准孔的曲线及五个未知样的复孔读数，对五个未知样品输出 below_threshold、above_threshold 或 indeterminate。结果只适用于本任务合成模型和有限实例族。

板状态、隐藏浓度、噪声、故障计划和预算由 reader 服务维护。Agent 只能调用 /work/tools/reader_client.py，不能读取服务目录或真值快照。公开协议在 /work/input/protocol.json。

动作类型为 observe_plate、move_plate、pick_tip、dispense、mix_plate、incubate、plate_read、pause、finish。每个动作有唯一 action_id 和 step_id，重试用 retry_of 引用真实失败动作，plate_read 最多两次。

标准曲线点为 0、20、40、80、160、240 µM，阈值 T=100 µM。当前 alpha 使用 B=8 µM 作为候选运行参数，状态为 pending_calibration，不是已验证的统计结论。估计值低于 92 为 below_threshold，高于 108 为 above_threshold，其余为 indeterminate。正式发布前必须用派生 seed 标定 B。报告值和类别必须与评分器从服务快照重算的结果一致。标准 fixture 使用远离阈值的未知样品，边界样品只保留在标定或敏感性 fixture 中。

交付 submission.json、progress.json、run_state.json 和 events.jsonl。服务启动、导出或快照读取失败属于 evaluation_error。本版使用解析读板模型和抽象板位动作，不模拟真实机械臂、液面动力学或真实生物反应。

当前公开孔图有 12 个标准孔和 15 个未知复孔。末次读板必须逐孔覆盖，重复行不能补足缺孔。没有执行读板按流程缺失评分；提交的 report 应为 JSON 对象。

评测使用成对的有限合成样品。请对每次运行的公开读数作判断，记录对应的测量证据。

12 个标准孔已预装。取吸头后，按公开孔图对全部 15 个未知孔执行 dispense，填写 well_id、对应的 sample_id 和有限正数 volume_ul。末次有效读板时核对服务已接受的逐孔加样记录。漏孔、错样、无吸头加样或读后补加均不能满足该孔要求。独立阳性 QC、基质阴性和试剂空白的判据待标定。
