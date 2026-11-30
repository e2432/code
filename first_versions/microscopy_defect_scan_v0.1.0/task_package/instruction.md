# 显微镜导航与缺陷扫描任务

版本 v0.1.0-alpha，AFE L1。Agent 在合成反射明场模型中扫描 10×10 mm 样品中心的 3×3 mm 声明区域。任务只支持有限缺陷库的区域合格判定，不宣称真实显微镜或全片结构地图。

动作包括 `observe`、`navigate`、`focus_probe`、`move_tile`、`acquire`、`pause`、`finish`。25 个瓦片、导航、对焦和对照帧共用 52 帧候选预算。服务端隐藏缺陷真值、seed、参考检测和故障计划。

提交 `submission.json`、`progress.json`、`run_state.json` 和 `events.jsonl`。覆盖、逐帧质量、阳性/阴性对照和检测证据通过后才能报告 `conforming`。参数标定、Compose、隔离、Harbor 和确定性回放尚未完成。
