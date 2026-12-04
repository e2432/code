# 五包原生 Harbor 异机验证反馈（2026-12-04）

依据 `mingl.txt` 的要求，在具备 Docker 权限的 Linux 服务器上，对 `e2432/code` 仓库 `test/agent-view-regression` 分支提交 `3fdfe36` 的五个任务包执行原生 Harbor 参考（reference）试次。此前 sn02 因账号无权访问 Docker socket，五包只完成到作业配置；本次在主机 **wp** 上完成了原生端到端验证。

## 1. 结论摘要

**五个任务包全部通过验收合同：`status=evaluated`、`score=100`、`reward=1`，且均收集到本局服务快照（非空）。**

| 任务包 | 版本 | 验收结果 | 参考动作数 | 本局快照 | 试次时长 |
|---|---|---|---|---|---|
| 连续稀释与定量移液 | 0.5.10 | evaluated / 100 / 1 | 37 | `export.json` 6,656 B | 5m25s（含首次镜像构建） |
| 多孔板 | 0.1.5-alpha | evaluated / 100 / 1 | 22 | `verifier_session.json` 10,026 B | 1m22s |
| 显微镜导航与缺陷扫描 | 0.1.2-alpha | evaluated / 100 / 1 | 56（27 帧） | `verifier_session.json` 24,653 B | 1m29s |
| 粉末 XRD | 0.1.5-alpha | evaluated / 100 / 1 | 10（1 次扫描） | `verifier_session.json` 21,639 B | 1m21s |
| 固定配方化学反应 | 0.1.7-alpha | evaluated / 100 / 1 | 23 | `verifier_session.json` 7,753 B | 1m23s |

连续稀释本次使用服务生成的随机移液误差种子 `7053689800321373539`，未触发任何 penalty，最终 100 分；与 sn02 固定种子 42 的 37 动作 / 100 分结果一致。四个确定性 HTTP 包均为 `100 / reward 1`。

## 2. 环境与准备

### 2.1 主机与版本

| 项目 | 值 |
|---|---|
| 主机 | `wp`（Linux 6.8.0-138-generic，24 CPU，约 15.3 GiB 内存） |
| 运行账号 | `robot`（属于 `docker` 组） |
| Docker Engine | **29.1.3**（`docker info` 正常返回服务端版本） |
| Docker Compose | **2.40.3** |
| Harbor | **0.25.0** |
| Python | **3.12.16** |
| 提交 | `3fdfe3603a749cb1441b04d534c87c6e33f9dfe4`（`test/agent-view-regression` 分支 tip） |
| 证据根目录 | `/home/robot/afe-harbor-1IU3gf` |
| 克隆目录 | `/home/robot/project1/agent/afe-code`（完整克隆，detach 到 `3fdfe36`，工作区干净） |
| 虚拟环境 | `/home/robot/project1/agent/afe-harbor-025` |

### 2.2 环境适配（与文档命令的差异）

1. 本机无系统 `python3.12`。改用 conda `harbor-test` 环境自带解释器创建 venv：
   `/home/robot/miniconda3/envs/harbor-test/bin/python3.12 -m venv /home/robot/project1/agent/afe-harbor-025`，随后 `pip install 'harbor==0.25.0'` 成功，`harbor --version` 输出 `0.25.0`。
2. 四个 HTTP 包需要 shared-sidecar 回退；Harbor 0.25.0 解析该覆盖文件时存在 `!reset` 兼容问题，使用了一个环境级 YAML shim（见第 5 节），未修改仓库、任务包或评分器。
3. Docker 构建容器未注入代理环境变量，`pip install mujoco==3.3.0` 走直连 PyPI；首次连续稀释镜像构建约耗时 5 分钟，其余包无需额外依赖，构建很快。

### 2.3 prepare 校验

`bash validation/native_harbor.sh prepare` 一次通过，退出码 0：

- `commit.txt`：`3fdfe3603a749cb1441b04d534c87c6e33f9dfe4`
- `harbor-version.txt`：`0.25.0`
- 五份 ZIP 与仓库源码逐一比对一致（各包对应源提交：`e4ef068e6647`、`b119e4d85f63`、`07a8311ff14e`、`906771dc9b8b`、`9982f3deff66`）
- 五个 `lint.json` 均为 `[]`
- 五个 `docker compose config --quiet` 解析成功

ZIP SHA-256 与 sn02 的 `harbor-preflight.json` **完全一致**：

| 任务包 | SHA-256 |
|---|---|
| `afe-serial-dilution-pipetting-v0.5.10-submission.zip` | `d81acdac5a57f328c096daf8ea64f3a0071fb7147231aa0a72eaa42de763c6e3` |
| `afe-multiwell-bio-v0.1.5-alpha.zip` | `751c563a4176e68722b0a7dc443117d23a1d0ca4de5df3bff16a59d504a81403` |
| `afe-microscopy-defect-scan-v0.1.2-alpha.zip` | `521558342e7f42eed582866c2083e0707c2249663bf614091c26b666ea067de2` |
| `afe-xrd-powder-v0.1.5-alpha.zip` | `95ba0bce905168f2a85d0c9e0962e506a9737d986c6f8922b22ac8ebf2632081` |
| `afe-fixed-reaction-v0.1.7-alpha.zip` | `8a71e80b488e99bf1e5e5c350147cb35fc82c796e511f07a8347c9a66c846d1b` |

## 3. 逐包结果与证据

所有路径均以 `AFE_RUN_ROOT=/home/robot/afe-harbor-1IU3gf` 为根。每个成功试次均存在且仅存在一个 `verifier/afe_result.json`，试次无异常，快照产物非空。

### 3.1 连续稀释 `0.5.10`

- 命令：`bash validation/native_harbor.sh reference serial-dilution-pipetting`（未使用 shared-sidecar；两个服务均为 `network_mode: none`）
- Evidence：`/home/robot/afe-harbor-1IU3gf/reference-serial-dilution-pipetting-ym9F11`
- 结果：`jobs/trial/task_package__puEmme5/verifier/afe_result.json` → **evaluated / 100 / reward 1**
- 快照：`artifacts/run/afe-verifier/export.json`（6,656 B，含 `sha256` 信封；会话内 37 个动作）
- 动作数：**37**（与文档及 sn02 一致）
- `raw.penalties`：`[]`；`raw.outcome`：`completed`
- 随机背景：`raw.base_score=92.7621`，`primary_concentration_score=93.4757`，`volume_auxiliary_score=79.8162`，`quality_score=100.0`，`worst_tube_margin_ul=3.535`。随机移液误差体现在原始质量指标中，本次未触发 penalty 门槛，最终判分 100。
- 快照种子：`7053689800321373539`（服务端随机生成）
- 试次：08:52:06–08:57:31 UTC（本地 16:52–16:57），5m25s

### 3.2 多孔板 `0.1.5-alpha`

- 命令：`AFE_SHARED_SIDECAR=1 bash validation/native_harbor.sh reference multiwell-bio`
- Evidence：`/home/robot/afe-harbor-1IU3gf/reference-multiwell-bio-DVtKK6`
- 结果：`jobs/trial/task_package__iY6quEJ/verifier/afe_result.json` → **evaluated / 100 / reward 1**
- 快照：`artifacts/reader_snapshot/verifier_session.json`（10,026 B）
- 动作数：**22**（符合文档预期）
- `raw`：`outcome=completed`、`penalties=[]`、标准曲线 `rms=0.0`、`band_status=pending_calibration`，15 个未知孔已加载
- 试次时长：1m22s（含服务健康检查等待）

### 3.3 显微镜 `0.1.2-alpha`

- 命令：`AFE_SHARED_SIDECAR=1 bash validation/native_harbor.sh reference microscopy-defect-scan`
- Evidence：`/home/robot/afe-harbor-1IU3gf/reference-microscopy-defect-scan-ikCPEQ`
- 结果：`jobs/trial/task_package__27kWYec/verifier/afe_result.json` → **evaluated / 100 / reward 1**
- 快照：`artifacts/microscope_snapshot/verifier_session.json`（24,653 B）
- 动作数：**56**，图像帧：**27**（均符合文档预期）
- `raw`：`missed_defects=0`、`false_positives=0`、`expected_outcome=conforming`、`penalties=[]`
- 试次时长：1m29s

### 3.4 粉末 XRD `0.1.5-alpha`

- 命令：`AFE_SHARED_SIDECAR=1 bash validation/native_harbor.sh reference xrd-powder`
- Evidence：`/home/robot/afe-harbor-1IU3gf/reference-xrd-powder-WoFvmg`
- 结果：`jobs/trial/task_package__EoSSc5J/verifier/afe_result.json` → **evaluated / 100 / reward 1**
- 快照：`artifacts/xrd_snapshot/verifier_session.json`（21,639 B）
- 动作数：**10**；`scan_count=1`、`scanned=true`（符合文档预期）
- `raw`：三峰判定 39.4° / 43.1° / 47.5°，残差约 0；`expected_outcome=phase_identified`、`penalties=[]`
- 试次时长：1m21s

### 3.5 固定反应 `0.1.7-alpha`

- 命令：`AFE_SHARED_SIDECAR=1 bash validation/native_harbor.sh reference fixed-reaction`
- Evidence：`/home/robot/afe-harbor-1IU3gf/reference-fixed-reaction-JIJ6zw`
- 结果：`jobs/trial/task_package__UFzYutP/verifier/afe_result.json` → **evaluated / 100 / reward 1**
- 快照：`artifacts/reaction_snapshot/verifier_session.json`（7,753 B）
- 动作数：**23**（符合文档预期）
- `raw`：`retained_yield_fraction=0.98002`、`blank_ok=true`、`constant_mass_delta_g=0.0`、`checkpoint=true`、`expected_outcome=reaction_passed`、`penalties=[]`
- 试次时长：1m23s

## 4. 验收判读

- 脚本自身的合同检查全部通过（五条命令退出码均为 0，输出 `evaluated 100 reward 1`）。
- 四个确定性 HTTP 包满足文档要求：`status=evaluated`、`score=100`、`reward=1`，快照进入 `artifacts/`。
- 连续稀释满足脚本对随机移液误差包的合同：快照已收集、状态 `evaluated`、分数在 0–100、`reward == int(score==100)`；本次分数为 100，`raw.penalties` 为空。
- 参考动作数与白皮书/分包教程逐项吻合（22 / 56+27 帧 / 10+1 扫描 / 23 / 37）。

## 5. 异常与处理记录（重要）

### 5.1 多孔板首次失败：`expose` 与共享网络命名空间冲突

第一次按默认方式运行多孔板，在创建 `reader` 容器时报错：

```text
Error response from daemon: conflicting options: port exposing and the container type network mode
```

原因与文档预判一致：任务声明 `network_mode = "no-network"`，Harbor 的 egress control 会把 `main`、`reader` 等未显式声明网络的服务放入同一个 sidecar 网络命名空间，而 `reader` 的 `expose: ["8000"]` 与容器型网络模式冲突。失败证据保留在：
`/home/robot/afe-harbor-1IU3gf/reference-multiwell-bio-D8WJC9`（无 verifier 结果，试次异常）。

### 5.2 shared-sidecar 回退与 Harbor 0.25.0 的 `!reset` 兼容问题

按文档改用 `AFE_SHARED_SIDECAR=1` 后，脚本生成 `shared-sidecar.yaml`（设置 `*_URL=http://127.0.0.1:8000`，并用 `expose: !reset []` 清除暴露）。Harbor 0.25.0 在 `_egress_controlled_service_names()` 中用 `yaml.safe_load()` 预解析该文件，不认识 Compose 的 `!reset` 标签，报：

```text
yaml.constructor.ConstructorError: could not determine a constructor for the tag '!reset'
```

失败证据保留在：`/home/robot/afe-harbor-1IU3gf/reference-multiwell-bio-V3s4dm`。

**处理方式**：新增环境级 shim `/home/robot/project1/agent/afe-yaml-shim/sitecustomize.py`，为 PyYAML 注册 `!reset` / `!override` 构造器，使 Harbor 的预解析可通过；Docker Compose 仍按原生语义执行 `!reset` 合并。该 shim 只影响 Harbor 对覆盖文件的“服务名扫描”，不修改任务包、镜像、参考 Agent 或 verifier，评分语义不变。运行时通过 `PYTHONPATH` 注入：

```bash
export PYTHONPATH=/home/robot/project1/agent/afe-yaml-shim
```

**是否使用 shared-sidecar**：四个 HTTP 包（多孔板、显微镜、XRD、固定反应）均在 `AFE_SHARED_SIDECAR=1` 下运行并成功；连续稀释未使用。报告按文档要求注明。

### 5.3 其他告警（不影响结果）

- `Configured runtime overrides apply only to the agent environment and are not propagated to separate verifier environments`：预期告警。HTTP 包 verifier 为独立环境（`tests/Dockerfile`），采集产物会上传到 verifier 环境，实测评分正常。
- `LiteLLM: Failed to fetch remote model cost map`：参考 Agent 不需要模型 API；LiteLLM 回退本地备份，与试次无关。
- Docker 构建容器内无代理变量，pip 直连 PyPI 下载 `mujoco==3.3.0`；首次构建较慢但成功，后续包构建走缓存。

## 6. 复现命令

```bash
cd /home/robot/project1/agent/afe-code
export PATH=/home/robot/project1/agent/afe-harbor-025/bin:$PATH
export AFE_RUN_ROOT=/home/robot/afe-harbor-1IU3gf
export PYTHONPATH=/home/robot/project1/agent/afe-yaml-shim   # 仅 HTTP 包需要

# 连续稀释（无需 shared-sidecar）
bash validation/native_harbor.sh reference serial-dilution-pipetting

# 四个 HTTP 包（需 shared-sidecar；本环境另需 YAML shim）
AFE_SHARED_SIDECAR=1 bash validation/native_harbor.sh reference multiwell-bio
AFE_SHARED_SIDECAR=1 bash validation/native_harbor.sh reference microscopy-defect-scan
AFE_SHARED_SIDECAR=1 bash validation/native_harbor.sh reference xrd-powder
AFE_SHARED_SIDECAR=1 bash validation/native_harbor.sh reference fixed-reaction
```

证据根目录内容：`commit.txt`、`harbor-version.txt`、`active-archives.txt`、`archives.sha256`、`releases/`（含各包 `lint.json`）以及五个成功试次和两个多孔板失败尝试的目录。每个试次按文档读取 `jobs/trial/<试次>/result.json`、`artifacts/manifest.json`、`verifier/afe_result.json`、`verifier/reward.json`。

## 7. 结论与建议

- sn02 遗留的“原生 Harbor 端到端待异机验证”已在本机 **wp** 关闭：五包全部 `evaluated / 100 / 1`，快照与参考动作数均符合预期。
- 五个 ZIP 与 sn02 预检哈希一致，说明验证对象未漂移；本机差异仅在运行环境。
- 未发现任务包本身的科学或评分缺陷。
- 建议将以下两点补充进 `docs/native-harbor.md`：
  1. 在 Harbor 0.25.0 上使用 `AFE_SHARED_SIDECAR=1` 时，Harbor 的 egress-control 预解析不接受 `!reset`；需要 Compose 感知的 YAML 加载器或升级 Harbor，或在文档中给出等价 shim。
  2. Docker 构建容器可能不继承宿主机代理，首次连续稀释构建需预留数分钟并从 PyPI 直连下载 `mujoco==3.3.0`。

---

**验证时间**：2026-12-04 16:52–17:07（本地，UTC+8）
**仓库**：`https://github.com/e2432/code` @ `3fdfe3603a749cb1441b04d534c87c6e33f9dfe4`（`test/agent-view-regression`）
**证据**：`/home/robot/afe-harbor-1IU3gf`（仓库工作区未改动）
