# 显微镜导航与缺陷扫描任务

版本 v0.1.0-alpha，AFE L1。Agent 在合成反射明场模型中扫描 10×10 mm 样品中心的 3×3 mm 声明区域。任务只支持有限缺陷库的区域合格判定，不宣称真实显微镜或全片结构地图。

动作包括 `observe`、`navigate`、`focus_probe`、`move_tile`、`acquire`、`pause`、`finish`。25 个瓦片、导航、对焦和对照帧共用 52 帧候选预算。每个瓦片必须先 `move_tile`，再由一次成功的 `acquire` 产生唯一 `frame_id` 才计入覆盖，移动本身不计覆盖。成功采集返回合成像素数组、`image_sha256`、tile 和质量摘要。服务端隐藏缺陷真值、seed、参考检测和故障计划。

提交 `submission.json`、`progress.json`、`run_state.json` 和 `events.jsonl`，其中 `submission.frame_ids` 必须覆盖服务账本中的成功采集帧。覆盖、逐帧质量、阳性/阴性对照和检测证据通过后才能报告 `conforming`。当前像素模型只证明接口可观测性，不代表缺陷检测能力已经完成。参数标定、Compose、隔离、Harbor 和确定性回放尚未完成。
