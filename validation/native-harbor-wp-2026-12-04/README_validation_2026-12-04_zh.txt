================================================================================
五包原生 Harbor 验证说明（2026-12-04，主机 wp）
================================================================================

一句话总结
  本目录是 2026-12-04 在具备 Docker 权限的主机 wp 上，对 AFE 五个发行任务包执行
  Harbor 0.25.0 原生端到端参考（reference）试次的完整证据归档。五个包全部得到
  status=evaluated / score=100 / reward=1，并收集到本局服务快照。

详细分析文档（建议先读）：
  harbor_validation_feedback_2026-12-04.md


--------------------------------------------------------------------------------
1. 背景：为什么要做这次验证
--------------------------------------------------------------------------------
- 任务包发布在 GitHub e2432/code 仓库的 test/agent-view-regression 分支。
- 本次验证的发布提交：
  3fdfe3603a749cb1441b04d534c87c6e33f9dfe4（简称 3fdfe36）。
- 上一台验证机 sn02 完成了 ZIP/源码校验、五个包的公开接口参考运行（均 100 分），
  但运行 Harbor 的账号无权访问 Docker socket，五条原生作业都停在容器启动前。
- 本次在主机 wp 上补跑原生端到端：准备发行包、构建镜像、启动科学仪器服务、
  执行参考 Agent、收集本局快照、由独立 verifier 评分。
- 参考 Agent 不需要模型 API 密钥。它验证的是任务包管线、服务接口与评分器，
  不代表任何大模型的实际能力。

五个任务包：
  连续稀释与定量移液     0.5.10       参考动作 37
  多孔板                 0.1.5-alpha  参考动作 22
  显微镜导航与缺陷扫描   0.1.2-alpha  参考动作 56（27 张图像）
  粉末 XRD               0.1.5-alpha  参考动作 10（1 次成功扫描）
  固定配方化学反应       0.1.7-alpha  参考动作 23


--------------------------------------------------------------------------------
2. 一次原生试次做了什么
--------------------------------------------------------------------------------
1) prepare：校验五份 dist ZIP 与提交源码一致、运行 harbor lint、解析 Compose，
   并把 ZIP 解包到证据根目录的 releases/ 下。
2) 环境构建：Docker Compose 构建 main 与仪器服务镜像。HTTP 包另有 Harbor 的
   egress-control sidecar（用于执行 no-network 策略）；连续稀释的两个服务本身
   声明为 network_mode: none。
3) 参考 Agent：在 main 容器内运行固定策略，通过公开客户端调用仪器服务
   （连续稀释走 Unix socket；四个 HTTP 包走服务接口），产生动作账本与输出。
4) 采集：verifier 的 collect 钩子在服务容器内导出本局快照，并随 artifacts 收集。
5) 评分：独立 verifier 环境（tests/ 镜像）读取快照，输出 afe_result.json 和
   reward.json。

验收合同（与 validation/native_harbor.sh 一致）：
- 四个确定性 HTTP 包：status=evaluated、score=100、reward=1。
- 连续稀释：status=evaluated、0<=score<=100、reward == int(score==100)，
  且必须存在非空的本次快照；随机移液误差可能造成科学失分，低于 100 时查看
  raw.penalties。
- 每个参考试次只允许一个 verifier/afe_result.json，且试次不能有异常。


--------------------------------------------------------------------------------
3. 结果总表
--------------------------------------------------------------------------------
  目录名中的 reference-<任务标识>-<随机后缀> 与运行时的 Evidence 路径一致。

  包                 目录（evidence/ 下）                          结果
  -----------------  --------------------------------------------  -----------------------
  连续稀释            reference-serial-dilution-pipetting-ym9F11     evaluated / 100 / 1
  多孔板（成功）       reference-multiwell-bio-DVtKK6                 evaluated / 100 / 1
  多孔板（失败尝试1）  reference-multiwell-bio-D8WJC9                 expose/网络模式冲突
  多孔板（失败尝试2）  reference-multiwell-bio-V3s4dm                 Harbor !reset 解析错
  显微镜              reference-microscopy-defect-scan-ikCPEQ        evaluated / 100 / 1
  XRD                 reference-xrd-powder-WoFvmg                    evaluated / 100 / 1
  固定反应            reference-fixed-reaction-JIJ6zw                evaluated / 100 / 1

关键计数与原始字段（详见各包 verifier/afe_result.json 的 raw）：
- 连续稀释：37 个动作，快照 6,656 字节；penalties=[]，outcome=completed；
  本次随机种子 7053689800321373539；raw.base_score=92.7621，
  primary_concentration_score=93.4757，volume_auxiliary_score=79.8162，
  quality_score=100.0，worst_tube_margin_ul=3.535。
- 多孔板：22 个动作，快照 10,026 字节；outcome=completed，penalties=[]，
  标准曲线 rms=0.0，band_status=pending_calibration。
- 显微镜：56 个动作、27 帧，快照 24,653 字节；missed_defects=0，
  false_positives=0，expected_outcome=conforming。
- XRD：10 个动作、scan_count=1、scanned=true，快照 21,639 字节；
  三峰 39.4 / 43.1 / 47.5 度，残差约 0，expected_outcome=phase_identified。
- 固定反应：23 个动作，快照 7,753 字节；retained_yield_fraction=0.98002，
  blank_ok=true，constant_mass_delta_g=0.0，checkpoint=true。

参考动作数、显微镜帧数、XRD 扫描次数均与各分包教程的默认样例一致。


--------------------------------------------------------------------------------
4. 如何阅读本目录
--------------------------------------------------------------------------------
本目录结构：

  README_validation_2026-12-04_zh.txt        本说明
  harbor_validation_feedback_2026-12-04.md   详细反馈（逐包、异常、建议）
  MANIFEST.sha256                            本目录全部文件的 SHA-256 清单
  tools/sitecustomize.py                     Harbor 0.25.0 的 YAML 兼容 shim
  evidence/                                  原 AFE_RUN_ROOT 原样归档
    commit.txt                               验证提交（3fdfe36）
    harbor-version.txt                       Harbor 版本（0.25.0）
    active-archives.txt                      参与验证的 ZIP 列表
    archives.sha256                          五份 ZIP 的 SHA-256
    releases/<包>/                             prepare 解包的执行副本
    releases/<包>/lint.json                   harbor lint 结果（均为 []）
    reference-<任务标识>-<后缀>/                每个试次的证据（见下）

一个试次目录里通常有：
  harbor.log                     Harbor CLI 的 stdout（无 TTY 时可能为空）
  resolved.json                  本次作业配置（任务路径、Agent、环境变量）
  docker-version.txt             Docker 服务端版本
  docker-error.log               获取 Docker 版本时的错误（成功时为空）
  shared-sidecar.yaml            HTTP 包使用的共享命名空间覆盖（见第 6 节）
  jobs/trial/result.json         作业级结果（含试次列表与异常）
  jobs/trial/job.log             Harbor 作业日志
  jobs/trial/<trial>/result.json        试次结果（开始/结束时间、异常信息）
  jobs/trial/<trial>/trial.log          构建与容器运行日志
  jobs/trial/<trial>/agent/              Agent 侧日志（若有）
  jobs/trial/<trial>/verifier/afe_result.json  科学评分（status/score/raw）
  jobs/trial/<trial>/verifier/reward.json      奖励（0 或 1）
  jobs/trial/<trial>/artifacts/manifest.json   采集清单与状态
  jobs/trial/<trial>/artifacts/...      本局快照、submission、events、progress 等

建议阅读顺序：
  1) verifier/afe_result.json 和 reward.json：先看结论（status/score/raw）。
  2) artifacts/manifest.json：确认快照等证据确实被收集（status=ok）。
  3) artifacts 下的快照：看本局服务端账本（动作、读数、扫描/帧等）。
  4) result.json：核对无异常、时间与用时。
  5) 需要排障时才看 trial.log / job.log / harbor.log。

路径说明：
  日志与 resolved.json 中保留的是原证据根 /home/robot/afe-harbor-1IU3gf 下的
  绝对路径；归档后同一批文件位于本目录 evidence/ 下，内容未改写。
  releases/ 是 prepare 从 dist ZIP 解包出的执行副本；权威源码仍以仓库 tasks/
  在 3fdfe36 提交中的版本为准。复制它们是为了完整保留运行现场。


--------------------------------------------------------------------------------
5. 关于连续稀释的随机性与判分
--------------------------------------------------------------------------------
- 稀释服务默认用 secrets.randbits(63) 生成随机移液误差种子；种子写入本局快照。
  本次种子为 7053689800321373539，动作数 37。
- 参考策略动作是确定的；随机性体现在移液体积/浓度误差上，因此不同种子可能
  产生不同的科学分数。
- 本次 raw.base_score=92.7621（<100），但判分门槛按 penalty 集合映射：
  无 penalty 时最终分为 100；本次 penalties=[]，故最终 100 / reward 1。
- 因此分析该包时不要只看最终分数：结合 raw.penalties、primary/volume/quality
  子分和 worst_tube_margin 一起看。
- sn02 曾用固定种子 42 复验：37 个动作、100 分；与本次结论一致。


--------------------------------------------------------------------------------
6. 异常与处理（重要，分析前必读）
--------------------------------------------------------------------------------
6.1 多孔板第一次尝试失败：expose 与共享网络命名空间冲突
  证据：evidence/reference-multiwell-bio-D8WJC9
  现象：创建 reader 容器时报
        Error response from daemon: conflicting options: port exposing and
        the container type network mode
  原因：任务声明 network_mode=no-network，Harbor 的 egress control 会把 main、
        reader 等未显式声明网络的服务放进同一 sidecar 网络命名空间，而基础
        Compose 中 reader 声明了 expose: ["8000"]，二者冲突。
  处理：按文档改用 AFE_SHARED_SIDECAR=1 回退。

6.2 第二次尝试失败：Harbor 0.25.0 不识别 !reset
  证据：evidence/reference-multiwell-bio-V3s4dm
  现象：Harbor 在 _egress_controlled_service_names() 中用 yaml.safe_load()
        预解析 --extra-docker-compose 文件，遇到 shared-sidecar.yaml 里的
        expose: !reset []，报
        ConstructorError: could not determine a constructor for the tag '!reset'
  原因：!reset 是 Docker Compose 的覆盖标签，但 PyYAML 的安全加载器不认识。
  处理：新增环境级 shim tools/sitecustomize.py，为 PyYAML 注册 !reset 和
        !override 构造器；Harbor 的预解析可通过，Docker Compose 仍按原生语义
        执行 !reset 合并。
  影响范围：shim 只影响 Harbor 对覆盖文件的“服务名扫描”，不修改任务包、
        镜像、参考 Agent 或 verifier，评分语义不变。
  使用方式：运行 HTTP 包时设置 PYTHONPATH=<本目录>/tools，并设置
        AFE_SHARED_SIDECAR=1。native_harbor.sh 会把该 PYTHONPATH 保留下来。

6.3 是否使用了 shared-sidecar
  四个 HTTP 包（多孔板、显微镜、XRD、固定反应）均在 AFE_SHARED_SIDECAR=1 下
  运行成功；连续稀释未使用。shared-sidecar 覆盖会：
    - 把 main 的服务地址环境变量改为 http://127.0.0.1:8000；
    - 用 expose: !reset [] 清除侧车的端口暴露；
    - 让 main 与仪器服务共用 Harbor sidecar 的网络命名空间（保持 no-network）。

6.4 其他告警（均不影响结果）
  - “Configured runtime overrides apply only to the agent environment...”：
    预期告警。HTTP 包的 verifier 是独立环境（tests/ 镜像），其运行不依赖该覆盖；
    采集产物会从 Agent 环境上传到 verifier 环境，实测评分正常。
  - LiteLLM 拉取模型价格表失败：参考 Agent 不使用模型 API，LiteLLM 回退本地
    备份，与本试次无关。
  - Docker 构建容器未继承宿主机代理，pip 直连 PyPI 下载 mujoco==3.3.0；
    首次连续稀释镜像构建约 5 分钟，其余包构建很快。


--------------------------------------------------------------------------------
7. 复现方法
--------------------------------------------------------------------------------
前提：Linux 服务器；运行账号可用 Docker；Docker Compose v2；Harbor 0.25.0。
四个 HTTP 包使用固定名称快照卷，必须逐条串行运行。

  git clone --branch test/agent-view-regression https://github.com/e2432/code.git afe-code
  cd afe-code
  git checkout --detach 3fdfe36

  # 本机没有系统 python3.12，使用 conda harbor-test 环境中的解释器；
  # 有 python3.12 的机器直接用它即可。
  /home/robot/miniconda3/envs/harbor-test/bin/python3.12 -m venv ../afe-harbor-025
  source ../afe-harbor-025/bin/activate
  python -m pip install 'harbor==0.25.0'

  export AFE_RUN_ROOT="$(mktemp -d "$HOME/afe-harbor-XXXXXX")"
  bash validation/native_harbor.sh prepare

  # 连续稀释（不需要 shared-sidecar）
  bash validation/native_harbor.sh reference serial-dilution-pipetting

  # 四个 HTTP 包：本机（Harbor 0.25.0）需要 YAML shim
  export PYTHONPATH=/path/to/validation/native-harbor-wp-2026-12-04/tools
  AFE_SHARED_SIDECAR=1 bash validation/native_harbor.sh reference multiwell-bio
  AFE_SHARED_SIDECAR=1 bash validation/native_harbor.sh reference microscopy-defect-scan
  AFE_SHARED_SIDECAR=1 bash validation/native_harbor.sh reference xrd-powder
  AFE_SHARED_SIDECAR=1 bash validation/native_harbor.sh reference fixed-reaction

注意：
- prepare 会对 ZIP 与 HEAD 源码做一致性校验，必须使用完整克隆并处于 3fdfe36。
- 若使用更新版本的 Harbor 已支持 !reset 预解析，可去掉 PYTHONPATH shim。
- 连续稀释的分数受随机种子影响；需要固定种子复验时参见分包教程。


--------------------------------------------------------------------------------
8. 结论、适用范围与限制
--------------------------------------------------------------------------------
结论：
- 五个任务包在主机 wp 上完成了原生 Harbor 端到端验证（构建、服务、参考动作、
  快照收集、独立 verifier 评分），全部 evaluated / 100 / 1。
- sn02 遗留的“原生 Harbor 待异机验证”事项已在本次关闭。
- 五份 ZIP 的 SHA-256 与 sn02 预检完全一致，验证对象未漂移。
- 未发现任务包本身的科学或评分缺陷。

适用范围与限制：
- 参考 Agent 验证的是任务包管线与评分，不代表模型能力；模型表现需另用
  AFE_MODEL=... 的 model 模式测试。
- 本次为 2026-12-04 的单次运行；连续稀释分数受随机移液种子影响，复验分数
  可能不同（但合同允许，且需结合 raw.penalties 判读）。
- 四个 HTTP 包依赖 shared-sidecar 回退；Harbor 0.25.0 另需 YAML shim。
  换用 Harbor 版本或 Compose 实现时请重新确认。
- 证据中的绝对路径、主机名与版本信息来自原验证机 wp。


--------------------------------------------------------------------------------
9. 完整性校验与文件说明
--------------------------------------------------------------------------------
- MANIFEST.sha256 列出本目录下除自身外所有文件的 SHA-256。校验方式：

    cd validation/native-harbor-wp-2026-12-04
    sha256sum -c MANIFEST.sha256

- 仓库 .gitignore 忽略 *.log；本归档已用 git add -f 将日志强制纳入，以保证
  证据完整。releases/ 下为解包执行副本，ZIP 原件仍在仓库 dist/。
- 本目录只新增归档文件；未修改任务包、参考 Agent、verifier、评分器或构建脚本。

================================================================================
归档生成时间：2026-12-04（主机 wp）
验证提交：3fdfe3603a749cb1441b04d534c87c6e33f9dfe4
================================================================================
