# 在新服务器运行原生 Harbor 0.25.0

目标是在原始发行 ZIP 上，由 Harbor 启动解题容器及科学服务，收取服务快照，再启动独立 verifier。先运行一个无需模型凭据的连续稀释参考作业，通过后再测其他包。五包可独立运行。

## 1. 准备 Linux 环境

需要 Git、Bash、unzip、Python 3.12 或更高版本、Docker Engine 和 Docker Compose 插件。当前用户应有已授权的 Docker endpoint。构建阶段需能获取基础镜像和 Python 依赖，任务运行时保持包内声明的网络策略。四个 HTTP 服务包使用固定名称的快照卷，同一 Docker endpoint 上请串行测试并使用没有旧同名卷的实验环境。

```bash
git clone --branch test/agent-view-regression https://github.com/e2432/code.git afe-code
cd afe-code
git rev-parse HEAD
python3.12 -m venv ../afe-harbor-025
source ../afe-harbor-025/bin/activate
python -m pip install 'harbor==0.25.0'
harbor --version
docker info --format '{{.ServerVersion}}'
docker compose version
command -v unzip
```

预期 Harbor 输出 0.25.0，Docker 输出服务端版本。如果这一步报 socket 权限错误，请用集群已授权的 Docker context 或换到能运行 Docker 的节点。

## 2. 校验并解压五个发行包

```bash
export AFE_RUN_ROOT="$(mktemp -d "$HOME/afe-harbor-025-XXXXXX")"
bash validation/native_harbor.sh prepare
echo "$AFE_RUN_ROOT"
```

脚本逐个核对 ZIP 与 Git 构建提交，保留解包权限，记录版本和 SHA-256，再执行 Harbor lint 与 Compose 配置检查。每次新实验新建目录。重开终端时，激活同一虚拟环境，将 AFE_RUN_ROOT 设回上一步输出的绝对路径即可使用已准备的任务。

| 任务标识 | 版本 | 服务 |
|---|---|---|
| serial-dilution-pipetting | 0.5.10 | dilution，Unix socket |
| multiwell-bio | 0.1.4-alpha | reader |
| microscopy-defect-scan | 0.1.1-alpha | microscope |
| xrd-powder | 0.1.4-alpha | xrd |
| fixed-reaction | 0.1.6-alpha | reaction |

## 3. 先跑连续稀释的有效交付

```bash
bash validation/native_harbor.sh reference serial-dilution-pipetting
```

这个 Harbor 自定义 Agent 把仓库的公开接口参考策略上传到解题容器，以普通动作完成四管制备。它按本次观测写报告。脚本为服务与 verifier 提供 default 实例和相同作业编号。健康的交付会生成 evaluated 和对应的 reward。该包正式运行使用随机种子，逐管超差可能得 0。查看 raw.penalties 可区分科学失败与环境异常。新服务器还需要核对本次私有导出快照与执行账本随作业正常交接。

## 4. 逐包检查空交付与模型作业

```bash
for slug in serial-dilution-pipetting multiwell-bio microscopy-defect-scan xrd-powder fixed-reaction; do
    bash validation/native_harbor.sh nop "$slug" || echo "请检查 $slug 的日志"
done
```

空操作预期为 invalid_submission、score 0、reward 0，错误码为 missing_output 或 missing_submission。服务启动或快照收集失败需单独记录，即使 CLI 返回 0 也应检查试次结果。空操作只验证缺交付路径。

四个服务包的有效交付可用 Harbor 的宿主侧 Terminus 2 模型 Agent 测试。先按照模型提供方要求在宿主机配置授权，并设置 AFE_MODEL 为已配置的模型标识，再运行以下命令。模型调用产生的费用取决于所用提供方。

```bash
: "${AFE_MODEL:?请先设置提供方支持的模型标识}"
for slug in multiwell-bio microscopy-defect-scan xrd-powder fixed-reaction; do
    bash validation/native_harbor.sh model "$slug" || echo "请检查 $slug 的日志"
done
```

脚本显式把四个 verifier 的快照环境变量指向 task.toml 声明收集的 verifier_session.json。每项保存 Harbor 的解析配置、作业日志及独立结果。模型能否拿到满分要以实际提交及评分为准。

## 5. 验收和回传

```bash
find "$AFE_RUN_ROOT" -type f \( -name afe_result.json -o -name reward.json -o -name exception.txt \) | sort
```

上面也会列出解包 fixture。实测只取本次运行目录下 jobs/trial/<试次>/verifier/ 的文件。请保存 commit.txt、archives.sha256、Harbor/Docker 版本、对应的 lint.json、harbor.log、trial 的 result.json、verifier 输出和服务导出记录。对于模型作业，回传前请检查配置和轨迹中是否含提供方凭据。

| 现象 | 判读 |
|---|---|
| build 拉取基础镜像或依赖失败 | 保存原始错误，核对构建网络和仓库访问 |
| 提示 expose 与 container 网络模式冲突，或 HTTP 服务名无法解析 | 记录原包、后端版本、Compose 错误和 trial。四个 HTTP 服务需要内部服务通信，曾有旧版诊断采用临时 Compose 副本。修改副本的结果应单列 |
| 缺少实例或提示 snapshot_job_mismatch | 核对本次服务和 verifier 的实例、作业 ID，以及收集到的快照路径 |
| evaluation_error、缺少 verifier 文件、容器启动失败 | 本次尚未得到有效科学成绩，保留错误日志 |
| evaluated 且 reward 与 score 一致 | 独立评分已执行。结合服务导出及本次动作判断有效交付；科学满分另看 score 是否为 100 |

sn02 已验证发行物与断网 Apptainer 用例。sn02 的原生 Harbor Docker 作业受当前账号访问 Docker socket 的权限限制。新服务器运行结果请单独记录。
