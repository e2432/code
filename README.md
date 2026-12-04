# AFE 科学具身智能任务

在新 Linux 服务器试跑，请先阅读[原生 Harbor 0.25.0 启动教程](docs/native-harbor.md)。教程使用 Docker Compose 后端，包含五包解压校验、逐包启动、空操作与有效交付验证及结果回传。

| 任务 | 当前发行包 | 本版评分关注点 | 验证教程 |
|---|---|---|---|
| 连续稀释与定量移液 | [v0.5.10](dist/afe-serial-dilution-pipetting-v0.5.10-submission.zip) | 标准样例 100 分、reward 1，仅作诊断的连续基础分 88.8213。预设低库存正确暂停且证据齐全得 100 | [异机验证](docs/harbor/serial-dilution-pipetting.md) |
| 多孔板 | [v0.1.5-alpha](dist/afe-multiwell-bio-v0.1.5-alpha.zip) | 末次读板前按孔图加齐 15 个未知孔，按标准曲线复算估计量 | [异机验证](docs/harbor/multiwell-bio.md) |
| 显微镜 | [v0.1.2-alpha](dist/afe-microscopy-defect-scan-v0.1.2-alpha.zip) | 8×8 合成像素、逐帧哈希、候选位置、干净与带标记样品配对 | [异机验证](docs/harbor/microscopy-defect-scan.md) |
| 粉末制样与 XRD | [v0.1.5-alpha](dist/afe-xrd-powder-v0.1.5-alpha.zip) | 报告峰、实测谱峰和相库峰须共同匹配至少三组，记录峰位残差 | [异机验证](docs/harbor/xrd-powder.md) |
| 固定配方化学反应 | [v0.1.7-alpha](dist/afe-fixed-reaction-v0.1.7-alpha.zip) | 浊度时刻、空白身份、上下部位置、测量 ID、皮重、恒重和保留产率 | [异机验证](docs/harbor/fixed-reaction.md) |

## 目录

| 目录 | 用途 |
|---|---|
| [tasks/](tasks/) | 五份当前源码，每个子目录内的 `task_package/` 是独立任务根 |
| [dist/](dist/) | 五份当前提交 ZIP，每个都可单独上传或在服务器解压 |
| [validation/](validation/) | 发行校验、回归脚本和按版本保存的实验依据 |
| [afe_sim/](afe_sim/) | MuJoCo 仿真与任务桥接 |
| [docs/](docs/) · [references/](references/) | 操作教程、历史报告、共建指南和官方模板 |

发行包校验需完整 Git 历史。执行 `python3 validation/release_packages.py` 可核对五份 ZIP 的版本、文件内容和权限。历史发行物及旧教师包可从整理前的提交 `bf6ae6a` 取回，例如 `git show bf6ae6a:dist/afe-serial-dilution-pipetting-v0.5.9-submission.zip > /tmp/dilution-v059.zip`。

清理前的四个旧版 ZIP 可从提交 `4cd5f59` 的 `dist/` 取回。

## 已有验证

连续稀释在 sn02 完成了 20 个评分对照、10 个三维边界对照和 6 个 Apptainer 断网实例；原生 Harbor 作业在环境启动时受阻。四个服务包为 alpha，已测确定性边界。适用样品范围、漏检和误判仍需独立观测验证。历史报告中的旧路径对应报告记录的源码版本。

- [当前四包八维评审、HTTP 与断网验收](validation/qualified-services/) · [五包公开接口验证与 Harbor 预检](validation/qualified-services/harbor-preflight.json)
- [历史四包逐点边界与固定反应上限修订](validation/sn02-2026-12-04/four-boundaries/)
- [29774ee 四个服务包初审 ZIP 的 SHA-256、版本与静态检查](validation/sn02-2026-12-04/four-review/manifest.json) · [58 个断网用例的 verifier 输出](validation/sn02-2026-12-04/four-review/verifier-results.json) · [新旧评分器同输入对照](validation/sn02-2026-12-04/four-review/old-new.json) · [合成 HTTP 服务实验](validation/sn02-2026-12-04/four-review/http-services.json)
- [连续稀释发行验证摘要](docs/VALIDATION_SUMMARY.md) · [各版验证记录](docs/validation_record.md)
- [五包 Agent 自主修订记录](docs/五包Agent自主修订实证.md) · [E1–E7 科学标定进度](docs/sn02-E1-E7.md)
- [Apptainer 服务器实验记录](docs/sn02-Apptainer验证记录.md) · [服务器验证回传清单](docs/服务器验证回传数据清单.md)
