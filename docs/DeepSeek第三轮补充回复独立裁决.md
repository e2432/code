# DeepSeek 第三轮补充回复独立裁决

日期：2026-12-01

## 接受的修正

### 多孔板

- 35 孔板图的分类和 Read 1/Read 2 覆盖集合正确。
- 正常路径动作数按当前板级 API 计算为 74，`max_actions=82` 可以作为加入约 10% 余量后的候选值。
- 24 个吸头只有在每次计划重试都更换吸头时成立。这个条件必须进入污染规则和动作 schema。
- 200 个 holdout 只能支持约 1.5% 的零失败单侧上界。若目标是 95% 上界 1%，至少需要 300 个 holdout，并在出现失败时使用 Clopper–Pearson 区间。

### 显微镜

将 `focus_probe` 定义为曝光动作并计入 16 帧，使用 `set_z` 表示不曝光的 Z 设置，解决了“既计帧又不计帧”的矛盾。52 帧的组成在纸面上闭合。

### XRD

公开结果枚举统一为 `phase_identified`、`out_of_library`、`unscannable`、`safe_stop` 和 `insufficient_budget`。`sample_prep_failed` 降为错误码，`postprocess_failed` 从 XRD 结果枚举中删除，语义更清晰。

### 固定配方化学

将 1230 秒核心步骤与 240 秒显式搬运、观察、空白和清洗开销分开后，1470 秒算术成立。第三个残余离子测量定义为空白，检查点仍只使用 upper/lower。

## 仍需质疑的内容

### B 的 calibration 样本量

300 个 holdout 可以约束误拒绝比例，但用 100 个 calibration seed 估计 99% 分位的 `B` 仍然不稳定。若 B 直接由 99% 分位估计，100 个样本只有极少尾部观测。需要说明 B 是否由更大的 calibration 集合、参数化误差模型，或保守的独立工程上界产生。

### 多孔板动作预算的范围

74 个动作包含 6 次 dispense retry 和 24 次 pick_tip，但没有明确失败动作是否也计入 `max_actions`，也没有明确 `observe/move/incubate/finish` 是否由服务端动作账本统一计数。82 只能在计费定义冻结后保留为候选。

### 化学 1470 秒新增动作

`observe/prepare`、`move_to_filter`、`move_to_dryer`、`move_to_balance`、`blank_prep`、`filter_setup`、`inspect/cleanup` 尚未出现在当前 instruction、client 和 service schema。它们可以使时间表算术成立，但必须逐项定义状态后果、失败码、是否计入重试和是否可由 Agent 调用。否则 1470 秒只是文档加总。

### 统一 300 holdout 的表述

300 holdout 的零失败上界约为 0.995%，但这只适用于特定二项错误比例。POD、误报、曲线误拒绝、XRD 混淆和化学阈值的统计对象不同，不能只因为样本量相同就共用一套科学通过标准。每项仍需单独定义估计量和目标。

## 当前状态

四个任务继续保持 `alpha/pending_calibration`。本轮接受算术和枚举修正，没有冻结服务实现、正式预算、阈值或统计声明。进入代码实现前，还需冻结动作 schema、计费规则、快照投影、错误码和真值表。
