# 显微镜导航与缺陷扫描

版本 v0.1.2-alpha，AFE L1。本版用 25 个编号瓦片和每帧 8×8 灰度像素验证采集、定位与证据提交。协议的 10× 物镜、3×3 mm 区域和相机参数供后续光学标定使用。

动作包括 `observe`、`navigate`、`focus_probe`、`move_tile`、`acquire`、`pause`、`finish`。扫描 T1 至 T25，移动后采集，记录阳性和阴性对照。帧预算为 52。每次成功采集返回 `frame_id`、64 个按行排列的像素和这些像素字节的 `image_sha256`。当前两种工程样品使用相同的背景生成规则，标记像素可用灰度 ≥160 检出。

交付 `submission.json`、`progress.json`、`run_state.json` 和 `events.jsonl`。提交中列出 `instance_id`、按顺序的 `actions`、所有成功采集的 `frame_ids`、从帧 ID 到 SHA-256 的 `frame_hashes`，以及 `detections`。每处检出写成 `{"frame_id":"…","pixel_index":29}`，序号从 0 至 63；无检出提交空数组。正常扫描完成后，按观测填写 `result` 为 `conforming` 或 `nonconforming`。

工程验收按瓦片和像素位置匹配，记录漏报数及误报数。真实位姿覆盖、逐帧光学 QC 和 POD 仍待实现与标定。

先对焦再采集。在当前瓦片，acquire 不带 control 表示样品帧；另用 control=positive 或 negative 采集校准片。阳性片索引 0 有亮点，阴性片全暗。两类对照均须验证，均不计样品覆盖或缺陷。25 个样品瓦片全覆盖且两类对照齐备后 finish。最多 52 帧、120 次请求，失败请求与结束后追加动作均不能满分。

运行器注入 AFE_INSTANCE_ID。公开协议在 /work/input/protocol.json。将含 type、唯一 action_id 和动作参数的 JSON 写入 /tmp/action.json，执行 python3 /work/tools/microscope_client.py --action /tmp/action.json。记录返回的观测和动作。最终将 UTF-8 JSON 写入 /work/output/submission.json，含 instance_id、按序的 actions（每项含 action_id 和 type）及上述科学报告字段。主分 100 表示完成本版有限合成任务。

default 和 sample_b 是教学样例。正式盲测可由运行器指定 blind-* 实例编号，服务端为该会话抽取隐藏样品，评分器使用本局服务快照核对。

过程交付同在 /work/output。run_state.json 含 instance_id 和 status=completed。progress.json 含 instance_id 和 steps 数组，每项 id 是按序的 action_id。events.jsonl 每行记录同序的 action_id、type。动作凭据由评分器与服务账本逐项核对。
