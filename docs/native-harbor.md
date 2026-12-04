# 在另一台 Linux 服务器验证五个发行 ZIP

在目标服务器用运行试次的账号操作。五包使用 Harbor 0.25.0、Docker Engine 和 Compose v2 插件或更新版本。一次完整试次包含参考 Agent 操作、科学服务生成账本、Harbor 收集本局快照，以及独立 verifier 评分。参考 Agent 无需模型 API 密钥。sn02 的 Docker socket 拒绝了当前账号的访问，五包原生作业均待异机验证。

## 先确认 Docker endpoint 可用

```bash
docker context ls
docker context show
id -nG
docker info --format '{{.ServerVersion}}'
docker compose version
```

看到 Docker 服务端版本后继续。如果访问的是本机默认 endpoint，执行 `ls -l /var/run/docker.sock` 核对属组。根据目标机实际配置选择以下一条路径。

| 现象 | 处理与复验 |
|---|---|
| `permission denied`，socket 属于 `root:docker` | 使用管理员已授权给该账号的 Docker context，或请管理员按该节点的授权流程开通 Docker 访问。若采用 docker 组，由管理员执行 `usermod -aG docker <运行账号>`；重新 SSH 登录，再执行 `id -nG` 和 `docker info`。docker 组拥有宿主机级权限。 |
| 已提供用户级 rootless Docker | 在 `docker context ls` 中确认名称后执行 `docker context use rootless`。如果会话设过 `DOCKER_HOST` 或 `DOCKER_CONTEXT`，核对它们指向的 endpoint。再次运行 `docker info`。 |
| 准备新建 rootless Docker | 用目标账号运行 `dockerd-rootless-setuptool.sh check`。由管理员补齐检查报告所列的 UID/GID 映射工具及该账号的 subordinate ID 范围；确认允许用户级服务后按该机 rootless Docker 安装流程启动 daemon，再检查服务端版本。 |
| `Cannot connect` 或 socket 不存在 | 核对 context 和 daemon 状态。系统级安装可查 `systemctl status docker`，用户级安装可查 `systemctl --user status docker`。 |
| daemon 可访问但镜像构建失败 | 新机构建需要访问包内 Dockerfile 的基础镜像与软件源或等价镜像缓存。连续稀释的服务和评分环境还需要 `mujoco==3.3.0`。保留首次构建错误。 |

## 下载并核对发行物

使用完整 Git 克隆。发行校验会读取打包时的历史 Git 对象。以下命令在新目录执行，后续五条命令都在同一 Bash 会话、同一仓库根目录执行。

```bash
git clone --branch test/agent-view-regression https://github.com/e2432/code.git afe-code
cd afe-code
python3.12 -m venv ../afe-harbor-025
source ../afe-harbor-025/bin/activate
python -m pip install 'harbor==0.25.0'
command -v unzip
export AFE_RUN_ROOT="$(mktemp -d "$HOME/afe-harbor-XXXXXX")"
bash validation/native_harbor.sh prepare
echo "$AFE_RUN_ROOT"
```

`prepare` 核对五份 ZIP、源码和文件权限，在 `releases/` 下解包，写入 `commit.txt`、`archives.sha256`、各包的 `lint.json` 并解析 Compose。中途失败后可换用新的空证据目录重跑。重开终端时激活同一虚拟环境，将 `AFE_RUN_ROOT` 设回已准备完成的绝对路径。四个 HTTP 包声明固定名称的快照卷，请在独立 Docker 实验环境逐条运行。

## 五个任务包

| 任务包 | 版本 | 指令与故障定位 |
|---|---|---|
| 连续稀释与定量移液 | 0.5.10 | [连续稀释](harbor/serial-dilution-pipetting.md) |
| 多孔板 | 0.1.5-alpha | [多孔板](harbor/multiwell-bio.md) |
| 显微镜导航与缺陷扫描 | 0.1.2-alpha | [显微镜](harbor/microscopy-defect-scan.md) |
| 粉末制样与 XRD | 0.1.5-alpha | [XRD](harbor/xrd-powder.md) |
| 固定配方化学反应 | 0.1.7-alpha | [固定反应](harbor/fixed-reaction.md) |

```bash
bash validation/native_harbor.sh reference serial-dilution-pipetting
bash validation/native_harbor.sh reference multiwell-bio
bash validation/native_harbor.sh reference microscopy-defect-scan
bash validation/native_harbor.sh reference xrd-powder
bash validation/native_harbor.sh reference fixed-reaction
```

## 读取试次结果

每条命令都会打印本次证据目录。先看该目录的 `docker-error.log` 和 `harbor.log`，再看 `jobs/trial/<试次>/result.json`、`artifacts/manifest.json` 和 `verifier/{afe_result.json,reward.json}`。脚本检查本局的服务快照、试次异常、科学结果和 reward。四个确定性 HTTP 参考作业应为 `evaluated / 100 / 1`。连续稀释含随机移液误差，完整试次可能产生科学失分，判读见分包教程。

HTTP 包若报 `expose` 与 container network mode 冲突，或在两个容器共用 Harbor 网络命名空间时无法解析仪器服务名，可按分包教程重试。运行器通过 Harbor 的 `--extra-docker-compose` 记录本次覆盖配置，清除冗余 expose，客户端在共用命名空间内访问回环地址。报告须注明是否使用 `shared-sidecar.yaml`。该配置已通过 Compose 解析，原生运行结果以目标机试次为准。

已有模型凭据时可用 `AFE_MODEL=<已配置模型> bash validation/native_harbor.sh model <任务标识>` 测模型表现。空操作诊断为 `bash validation/native_harbor.sh nop <任务标识>`；部分服务在首次操作才生成快照，空作业可能停在收集阶段。
