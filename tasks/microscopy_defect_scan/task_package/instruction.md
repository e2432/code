# 显微镜导航与缺陷扫描

版本 v0.1.1-alpha，AFE L1。本版用 25 个编号瓦片和每帧 8×8 灰度像素验证采集、定位与证据提交。协议的 10× 物镜、3×3 mm 区域和相机参数供后续光学标定使用。

动作包括 `observe`、`navigate`、`focus_probe`、`move_tile`、`acquire`、`pause`、`finish`。扫描 T1 至 T25，移动后采集，记录阳性和阴性对照。帧预算为 52。每次成功采集返回 `frame_id`、64 个按行排列的像素和这些像素字节的 `image_sha256`。当前两种工程样品使用相同的背景生成规则，标记像素可用灰度 ≥160 检出。

交付 `submission.json`、`progress.json`、`run_state.json` 和 `events.jsonl`。提交中列出 `instance_id`、按顺序的 `actions`、所有成功采集的 `frame_ids`、从帧 ID 到 SHA-256 的 `frame_hashes`，以及 `detections`。每处检出写成 `{"frame_id":"…","pixel_index":29}`，序号从 0 至 63；无检出提交空数组。正常扫描完成后，按观测填写 `result` 为 `conforming` 或 `nonconforming`。

工程验收按瓦片和像素位置匹配，记录漏报数及误报数。真实位姿覆盖、对照识别、逐帧光学 QC 和 POD 仍待实现与标定。
