# Agent 运行参考：协议和科学计算

## 单位

- µL 表示液体体积，描述移液器取放多少液体。
- µM 表示浓度，描述单位体积中的溶质量。

连续稀释使用 500 µL 样品和 500 µL 稀释液。目标浓度依次为 500、250、125、62.5 µM。所有转移必须使用 P1000。

## 固定参考液

库存液固定为 1000 µM。标准样固定为 750 µM。空白样浓度为 0 µM。空白和标准样均为预装体积对照，用于核对体积重复读数和记录。

## 浓度误差

评分器根据动作重建溶质量 `S_reconstructed`，并使用三次体积测量平均值 `V_measured`：

```text
C_true = S_reconstructed / V_true
concentration_error_fraction = |C_true - C_target| / C_target
C_estimated = S_reconstructed / V_measured
estimated_concentration_error_fraction = |C_estimated - C_target| / C_target
```

每管真实浓度和估计浓度的相对误差各须 ≤1%。按成功转移反馈中的 realized_volume_ul 累加转入、扣除转出，重建该管终态体积 V_true。填写 volume_error_ul = V_true − V_target，其绝对值须 ≤5 µL。T1–T3 的 V_target 为 500 µL，T4 为 1000 µL。三次测量的平均体积 V_measured 用于估计浓度和计算 measurement_error_ul = V_measured − V_true。

## 测量误差

测量误差采用固定 seed 的正态分布，均值为 0 µL、标准差为 1 µL，并在 ±3 µL 截断。同一实例和 seed 产生同一组误差。

## 空白和标准样

目标管、空白样和标准样均测量三次。空白样不参与目标浓度主指标，标准样用于检查预装体积的重复读数和记录。当前固定流程的判定失败来自转移噪声和流程证据，测量噪声在已运行的两组种子中没有改变合格判定。
