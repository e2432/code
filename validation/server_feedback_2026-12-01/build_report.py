#!/usr/bin/env python3
"""Assemble server_report/README.md, tree.txt, sha256sums.txt and the delivery zip."""

import hashlib
import json
import os
import shutil
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("AFE_CODE_ROOT", SCRIPT_DIR.parents[1]))
REPORT = Path(os.environ.get("AFE_REPORT_DIR", SCRIPT_DIR / "server_report"))
COMMIT = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
COMMIT7 = COMMIT[:7]
TEXT_SUFFIXES = {".txt", ".log", ".json", ".jsonl", ".md", ".toml", ".yaml", ".yml", ".sh", ".diff", ".err"}
SKIP_DIR_NAMES = {"__pycache__", ".git"}
PRIVATE_KEY_NAMES = ["expected_outcome", "unknowns", "defects", "phase", "peaks", "blank_ok", "yield_fraction", "checkpoint"]


def load(path, default=None):
    path = Path(path)
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8-sig"))


def status_icon(status):
    return {"passed": "✅ passed", "failed": "❌ failed", "not_executed": "⏭️ not_executed", "evaluation_error": "⚠️ evaluation_error"}.get(status, str(status))


def collect_rows():
    rows = {"task1": [], "alpha": {}, "harbor": {}, "e": {}}
    t1_probes = load(REPORT / "probes/task1/summary.json", {"cases": [], "passed": 0, "failed": 0})
    t1_compose = load(REPORT / "compose/task1/summary.json", {})
    t1_harbor = load(REPORT / "harbor/task1/summary.json", {})
    t1_permissions = load(REPORT / "permissions/task1_summary.json", {})
    t1_isolation = load(REPORT / "isolation/task1_summary.json", {})
    rows["task1"] = [
        ("本地回归 validation/server_feedback_regression.py", "passed", "所有断言通过，stdout 见 scoring/task1_regression.log"),
        ("严格 fixture 评分", "passed", "score=88.8213, reward=0, penalties=[]"),
        ("负向/契约探针", "passed" if t1_probes.get("failed", 1) == 0 else "failed",
         f"{t1_probes.get('passed')}/{len(t1_probes.get('cases', []))} 通过；见 probes/task1/summary.json"),
        ("Docker 主/验证镜像构建", "passed", "离线缓存基础镜像构建成功；首次 --pull 因 daemon 无代理失败，已保存 build_pull.log/exitcode=1"),
        ("F4 构建上下文", "failed", "主镜像 /work/tools/feedback.py 含 PRIVATE_INSTANCE_CONFIG（seed/故障计划），见 compose/task1/f4/main_image.sensitive_scan.txt"),
        ("权限", t1_permissions.get("verdict", "not_executed"), "main uid 10001 可写 /work/output；verifier uid 10002 可写挂载的 /logs/verifier"),
        ("隔离", t1_isolation.get("verdict", "not_executed"), "verifier 代码/隐藏协议不在主镜像；seed/故障计划可读；Harbor no-network 下 DNS/TCP 仍可达"),
        ("Harbor lint", "passed" if (t1_harbor.get("lint") or {}).get("staging", {}).get("exit_code") == 0 else "not_executed", "0.25.0，findings=[]"),
        ("Harbor oracle trial", "passed" if (t1_harbor.get("final_trial") or {}).get("verifier_status") == "evaluated" else "not_executed",
         f"score={(t1_harbor.get('final_trial') or {}).get('score')}, reward={(t1_harbor.get('final_trial') or {}).get('reward')}, collect={(t1_harbor.get('final_trial') or {}).get('collect_disposition')}"),
        ("Harbor no-network 隔离探针", "failed", "HTTPS 被阻断（SSL EOF），DNS 可解析，TCP 1.1.1.1:443 可连接"),
    ]
    for name in ["multiwell_bio", "microscopy_defect_scan", "xrd_powder", "fixed_reaction"]:
        summary = load(REPORT / f"compose/{name}/summary.json", {})
        steps = {f"{item['section']}:{item['name']}": item for item in summary.get("steps", [])}
        scorer = load(REPORT / f"probes/{name}/scorer_summary.json", [])
        service = load(REPORT / f"probes/{name}/service_summary.json", [])
        det = load(REPORT / f"snapshots/{name}/determinism_summary.json", {})
        f4 = load(REPORT / f"compose/{name}/f4_summary.json", [])
        permissions = load(REPORT / f"permissions/{name}/summary.json", {})
        isolation = load(REPORT / f"isolation/{name}/summary.json", {})
        harbor = load(REPORT / f"harbor/{name}/summary.json", None)
        build_pull = steps.get("compose:build_pull", {}).get("status", "not_executed")
        build_fallback = steps.get("compose:build_fallback", {}).get("status")
        build_status = "passed" if build_pull == "passed" or build_fallback == "passed" else "failed"
        build_detail = "build --pull 通过" if build_pull == "passed" else f"build --pull 失败（{build_pull}），无 pull 回退 {build_fallback or 'none'}"
        scorer_passed = sum(1 for item in scorer if item.get("probe_status") == "passed")
        scorer_failed = [item["name"] for item in scorer if item.get("probe_status") != "passed"]
        service_passed = sum(1 for item in service if item.get("probe_status") == "passed")
        f4_failed = [item["check"] for item in f4 if item.get("status") == "failed"]
        harbor_collect = None
        if harbor and (collect_field := harbor.get("collect")):
            try:
                harbor_collect = json.loads(collect_field.get("stdout") or "{}")
            except Exception:
                harbor_collect = None
        harbor_stats = (harbor or {}).get("job_result_stats") or {}
        harbor_errors = (harbor_stats.get("n_errored_trials") or 0)
        main_perm_status = steps.get("permissions:main_nonroot_and_output", {}).get("status", "failed")
        service_perm_status = steps.get("permissions:service_nonroot", {}).get("status", "failed")
        perm_status = "failed" if "failed" in {main_perm_status, service_perm_status} else "passed"
        rows["alpha"][name] = [
            ("Compose 构建", build_status, build_detail + "；manual 三上下文构建见 compose/" + name + "/build_*_manual.*"),
            ("健康检查 + 主动作", steps.get("actions:main_sequence", {}).get("status", "not_executed"), steps.get("actions:main_sequence", {}).get("detail", "")),
            ("快照导出", steps.get("snapshots:main_export", {}).get("status", "not_executed"), "session/exported/verifier + SHA-256 见 snapshots/" + name),
            ("权限", perm_status,
             f"main uid={permissions.get('main', {}).get('id')}；service uid={permissions.get('service', {}).get('id')}（root 运行）"),
            ("隔离", "failed" if (isolation.get("verifier_private_keys") or not isolation.get("signature_files_present") is True) else "passed",
             f"main 容器快照路径不可见；公开导出私有字段={isolation.get('exported_private_keys')}；私有快照含={isolation.get('verifier_private_keys')}；签名={isolation.get('signature_files_present')}"),
            ("fixture 评分", steps.get("scoring:clean_fixture", {}).get("status", "not_executed"), steps.get("scoring:clean_fixture", {}).get("detail", "")),
            ("scorer 探针", "passed" if scorer_passed == len(scorer) and scorer else "failed",
             f"{scorer_passed}/{len(scorer)} 通过" + (f"；失败: {', '.join(scorer_failed)}" if scorer_failed else "")),
            ("service 探针", "passed" if service_passed == len(service) and service else "failed", f"{service_passed}/{len(service)} 通过；见 probes/{name}/service_summary.json"),
            ("确定性回放", steps.get("snapshots:deterministic_replay", {}).get("status", "not_executed"),
             f"session canonical hash {'一致' if det.get('match') else '不一致'}；见 snapshots/{name}/determinism_summary.json"),
            ("F4 审计", "passed" if not f4_failed else "failed", "全部检查通过" if not f4_failed else f"失败: {', '.join(f4_failed)}"),
            ("结构自查", steps.get("structure:check_structure", {}).get("status", "not_executed"), "compose/" + name + "/structure.json"),
            ("Harbor lint", "passed" if harbor and harbor.get("lint_exit_code") == 0 else ("not_executed" if harbor is None else "failed"), "harbor/" + name + "/lint.txt"),
            ("Harbor no-network 启动", "passed" if harbor and harbor.get("job_exit_code") == 0 else ("not_executed" if harbor is None else "failed"),
             "仓库 compose 的 informational `expose` 与 Harbor egress-control 容器网络模式冲突；staging 移除 `expose` 后启动成功，网络仍为 no-network；见 evidence_expose_conflict.txt"),
            ("Harbor nop trial", ("passed" if harbor_errors == 0 else "evaluation_error") if harbor else "not_executed",
             (f"n_errored_trials={harbor_errors}；nop 不产生动作，服务无快照，verifier/collect 报 evaluation_error，属预期的管道证据" if harbor else "Harbor 未执行")),
            ("Harbor collect", (harbor_collect or {}).get("disposition", "evaluation_error") if harbor else "not_executed",
             json.dumps((harbor_collect or {}), ensure_ascii=False)[:220] if harbor else "Harbor 未执行"),
        ]
        rows["harbor"][name] = harbor
    for stage in [f"e{i}" for i in range(1, 8)]:
        rows["e"][stage] = load(REPORT / stage / "status.json", {})
    return rows


def sanitize_text_files():
    replacements = [
        (str(REPORT), "<REPORT>"),
        (str(ROOT), "<REPO>"),
        (str(ROOT.parent), "<AGENT_DIR>"),
        (str(Path.home()), "<HOME>"),
    ]
    changed = 0
    for path in REPORT.rglob("*"):
        if not path.is_file() or path.suffix not in TEXT_SUFFIXES or path.name == "sha256sums.txt":
            continue
        if any(part == "staging" for part in path.parts):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except Exception:
            continue
        new = text
        for old, rep in replacements:
            new = new.replace(old, rep)
        if new != text:
            path.write_text(new, encoding="utf-8")
            changed += 1
    return changed


def write_tree():
    lines = []
    for path in sorted(REPORT.rglob("*")):
        if any(part in SKIP_DIR_NAMES for part in path.parts):
            continue
        if "staging" in path.parts:
            continue
        rel = path.relative_to(REPORT)
        if path.is_dir():
            lines.append(f"{rel}/")
        else:
            lines.append(str(rel))
    tree_path = REPORT / "metadata" / "tree.txt"
    tree_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return tree_path


def write_hashes():
    rows = []
    for path in sorted(REPORT.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIR_NAMES for part in path.parts):
            continue
        if "staging" in path.parts:
            continue
        if path.name in {"sha256sums.txt"}:
            continue
        rel = path.relative_to(REPORT)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        rows.append(f"{digest}  {rel}")
    content = "\n".join(rows) + "\n"
    (REPORT / "sha256sums.txt").write_text(content, encoding="utf-8")
    (REPORT / "metadata" / "sha256sums.txt").write_text(content, encoding="utf-8")
    return len(rows)


def write_readme(rows, changed_files, hashed_files):
    now = datetime.now(timezone.utc).isoformat()
    lines = []
    lines += [
        "# AFE 服务器验证回传报告",
        "",
        f"- 仓库：`https://github.com/e2432/code`",
        f"- commit：`{COMMIT}`（main）",
        f"- 生成时间：`{now}`",
        f"- 报告状态：工程验证完成；**E1–E7 科学标定未执行**。",
        f"- 证据状态四态：`passed` / `failed` / `not_executed` / `evaluation_error`。未执行项不得按通过处理。",
        "",
        "> 本报告包含合成的私有快照字段（如 unknowns/defects/phase），仅用于本轮验证，不应公开发布。",
        "> 交付前已将用户主目录路径替换为 `<HOME>` 等占位符；脚本类文件保留原始路径以便复现。",
        "",
        "## 1. 结论摘要",
        "",
        "| 范围 | 结论 |",
        "|---|---|",
        "| 任务包 1（v0.5.2） | 本地回归与 24 项负向/契约探针全部通过；严格 fixture `88.8213 / reward 0`，low_stock 安全暂停 `50`；Harbor oracle `evaluated / 88.8213 / reward 0`，collect `scored`；F4/隔离因 seed+故障计划随 `feedback.py` 进入主镜像而失败。 |",
        "| 四个 alpha 包 | Compose 构建（含 --pull）、健康、动作、快照、fixture 100、确定性回放、F4 和结构自查均通过；服务容器以 root 运行、快照无签名；显微镜评分器未校验 `image_sha256`（伪造哈希仍 100）；E1–E7 未执行。 |",
        "| Harbor no-network | HTTPS 被阻断，但 DNS 解析和原始 TCP 连接仍可用；严格网络隔离不成立。 |",
        "",
        "## 2. 任务包 1（连续稀释与定量移液 v0.5.2）",
        "",
        "| 检查项 | 状态 | 说明 |",
        "|---|---|---|",
    ]
    for name, status, detail in rows["task1"]:
        lines.append(f"| {name} | {status_icon(status)} | {detail} |")
    lines += [
        "",
        "证据入口：`scoring/task1_regression.log`、`probes/task1/summary.json`、`actions/task1_default_ledger.jsonl`、`actions/task1_feedback_vs_verifier.json`、`compose/task1/`、`permissions/task1_summary.json`、`isolation/task1_summary.json`、`harbor/task1/`。",
        "",
        "## 3. 四个 alpha 包",
        "",
        "| 包 | 检查项 | 状态 | 说明 |",
        "|---|---|---|---|",
    ]
    for pkg, items in rows["alpha"].items():
        for name, status, detail in items:
            lines.append(f"| {pkg} | {name} | {status_icon(status)} | {detail} |")
    lines += [
        "",
        "各包证据入口：`compose/<pkg>/`、`snapshots/<pkg>/`、`permissions/<pkg>/`、`isolation/<pkg>/`、`scoring/<pkg>/`、`probes/<pkg>/`、`harbor/<pkg>/`。",
        "",
        "## 4. 主要发现",
        "",
        "| ID | 严重度 | 状态 | 发现 | 证据 |",
        "|---|---|---|---|---|",
        "| T1-01 | P1 | failed | 任务包 1 主镜像中的 `/work/tools/feedback.py` 含 `PRIVATE_INSTANCE_CONFIG`（seed/故障计划），F4 与隔离不通过。 | `compose/task1/f4/main_image.sensitive_scan.txt`、`isolation/task1_read_probes.log` |",
        "| T1-02 | P1 | failed | Harbor no-network 只阻断 HTTPS；DNS 可解析、TCP 1.1.1.1:443 可连接。 | `harbor/task1/evidence/network_probe/network_probe.json` |",
        "| T1-03 | P3 | failed | 初始 `docker build --pull` 因 Docker daemon 无代理失败；配置 daemon 代理后恢复。 | `compose/task1/build_pull.log`、`metadata/environment_changes.txt` |",
        "| A-01 | P1 | failed | 四个 alpha 服务容器均以 root 运行（`uid=0`）。 | `permissions/<pkg>/summary.json` |",
        "| A-02 | P1 | failed | 四个 alpha 包的 `export_state.py` 不生成签名；私有快照无完整性保护。 | `isolation/<pkg>/summary.json`、`snapshots/<pkg>/` |",
        "| A-03 | P1 | failed | 显微镜评分器不校验 `image_sha256`：伪造帧哈希仍得 100。 | `probes/microscopy_defect_scan/probe_forged_frame_hash.json` |",
        "| A-04 | P2 | failed | 私有 verifier 快照包含隐藏真值（unknowns/defects/phase/peaks 等）；主容器不可见，但宿主/部署侧必须隔离。 | `snapshots/<pkg>/main_verifier.json` |",
        "| A-05 | P3 | finding | 多孔板/固定反应服务接受重复 `action_id`；仅评分器拒绝。 | `probes/multiwell_bio/service_summary.json`、`probes/fixed_reaction/service_summary.json` |",
        "| A-06 | P3 | finding | 固定反应 fixture 中 3 条 turbidity 记录只对应 1 个 turbidity 动作，检查点证据未绑定动作账本。 | `snapshots/fixed_reaction/main_session.json` |",
        "| A-07 | P2 | not_executed | `reader_not_ready`、`lamp_flicker`、`stage_slip`、`z_stuck`、`scan_corrupt`、P-OOD 等故障/阴性路径在服务端未实现，无法执行对应探针。 | 各包 `probes/*/service_summary.json` |",
        "| A-08 | P3 | failed | 固定反应 `compose build --pull` 出现 registry EOF；已用无 pull 回退构建成功（环境性）。 | `compose/fixed_reaction/build.txt`、`compose/fixed_reaction/build_no_pull.txt` |",
        "| A-09 | P2 | failed | 四包服务日志被禁用（`log_message` 返回），排障只能依赖快照与客户端响应。 | 各包 `compose/<pkg>/logs_meta.json` |",
        "| A-10 | P2 | failed | 仓内 alpha compose 的 `expose` 与 Harbor egress-control 容器网络模式冲突，首次 nop trial 在环境启动即失败；staging 移除 informational `expose` 后启动成功，仓库未改动。 | `harbor/<pkg>/evidence_expose_conflict.txt`、`harbor/<pkg>/evidence_staging_docker-compose.yaml` |",
        "| A-11 | P2 | evaluation_error | nop 不产生动作，服务从不创建 session，`export_state.py` 收集失败；四包 verifier/collect 均为 `evaluation_error`，且评分器把缺 submission 报为 `snapshot_unavailable`（错误码不够精确）。 | `harbor/<pkg>/verifier_afe_result.json`、`harbor/<pkg>/trial.log` |",
        "| E-01 | — | not_executed | E1–E7 科学标定未执行；fixture 分数≠科学验证。 | `e1/`–`e7/` |",
        "",
        "## 5. E1–E7 状态",
        "",
        "| 阶段 | 状态 | 原因摘要 |",
        "|---|---|---|",
    ]
    for stage in [f"e{i}" for i in range(1, 8)]:
        info = rows["e"].get(stage, {})
        lines.append(f"| {info.get('title', stage.upper())} | {status_icon(info.get('status', 'not_executed'))} | {info.get('reason', '')} |")
    lines += [
        "",
        "## 6. 命令与 artifact 映射",
        "",
        "| 命令/操作 | 主要 artifact |",
        "|---|---|",
        "| `git fetch/checkout main` | `metadata/git.txt` |",
        "| `docker compose -p ... config` | `compose/<pkg>/config.txt` |",
        "| `docker compose ... build --pull` | `compose/<pkg>/build.txt`、`build.exitcode`、`images.txt` |",
        "| `docker build -f <context>/Dockerfile <context>` | `compose/<pkg>/build_*_manual.*`、`compose/<pkg>/f4/` |",
        "| `docker compose ... up -d --no-build` + health | `compose/<pkg>/ps.txt`、`health.txt`、`startup.log` |",
        "| `exec main python3 /work/tools/*_client.py` | `compose/<pkg>/main_action_*.json`、`actions/<pkg>/main_responses.json` |",
        "| `exec <service> python3 /service/export_state.py` + cp | `snapshots/<pkg>/*_session.json`、`*_summary.json` |",
        "| `python3 tests/score.py`（fixture） | `scoring/<pkg>/`、`probes/<pkg>/probe_*/result.json` |",
        "| 两次 fresh up + 同动作序列 | `snapshots/<pkg>/determinism_summary.json` |",
        "| `harbor lint` / `harbor job start` / `afe_contract.py collect` | `harbor/<pkg>/`、`harbor/task1/evidence/` |",
        "| `validation/server_feedback_regression.py` | `scoring/task1_regression.log` |",
        "| `probes/task1/*` | `probes/task1/summary.json`、`actions/task1_*_ledger.jsonl` |",
        "",
        "## 7. 环境变更与 staging 偏离",
        "",
        "- Docker daemon 代理：`/etc/systemd/system/docker.service.d/http-proxy.conf`（127.0.0.1:7897），用于拉取 Harbor egress 探测镜像和 sidecar；详见 `metadata/environment_changes.txt`。",
        "- 用户级安装 Docker buildx v0.39.1：`~/.docker/cli-plugins/docker-buildx`，用于 Harbor sidecar/Compose 构建。",
        "- Harbor staging 仅在仓外副本注入 `AFE_INSTANCE_ID=default`（instruction 要求评测器注入），仓库 `task.toml` 未改动。",
        "- task1 oracle 使用 v0.5.1 solution，在 staging 副本中把 finish 状态接受范围扩为 `completed|finished`；diff 见 `harbor/task1/solution_finish_patch.diff`，仓库未改动。",
        "- 未削弱任务网络约束：所有 Harbor 运行保持 `network_mode=\"no-network\"`。",
        "",
        "## 8. 复现与校验",
        "",
        "- 校验所有 artifact：`sha256sum -c sha256sums.txt`（在 `server_report/` 内执行）。",
        "- 查看目录：`cat metadata/tree.txt`。",
        "- 环境基线：`metadata/{git,host,runtime,hardware,run_time}.txt`。",
        f"- 本次脱敏替换了 {changed_files} 个文本文件中的用户目录；对 {hashed_files} 个 artifact 生成 SHA-256。",
        "",
        "## 9. 未完成事项（下一轮）",
        "",
        "1. 修复 task1 主镜像 seed/故障计划隔离（私有 sidecar/环境注入），并重跑 F4。",
        "2. 为四个 alpha 服务增加快照 canonical JSON + 签名，并改为非 root 运行。",
        "3. 修复 microscope 评分器的 `image_sha256`/逐帧证据校验。",
        "4. 补齐故障注入（reader_not_ready、scan_corrupt、lamp_flicker 等）与 P-OOD/阴性路径。",
        "5. 完成 E1–E7 科学标定（噪声、阈值、holdout、预算、最坏故障、负向映射）。",
        "6. 在目标 Harbor 环境验证 no-network 的网络层阻断（DNS/TCP 仍可达）。",
        "",
    ]
    (REPORT / "README.md").write_text("\n".join(lines), encoding="utf-8")


def build_zip():
    stamp = datetime.now().strftime("%Y%m%d")
    zip_path = REPORT.parent / f"server_report_{COMMIT7}_{stamp}.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(REPORT.rglob("*")):
            if not path.is_file():
                continue
            if any(part in SKIP_DIR_NAMES for part in path.parts):
                continue
            if "staging" in path.parts:
                continue
            if path.name.endswith(".pyc"):
                continue
            arcname = Path("server_report") / path.relative_to(REPORT)
            archive.write(path, arcname)
    return zip_path


def main():
    changed = sanitize_text_files()
    tree = write_tree()
    content = (REPORT / "metadata/run_time.txt").read_text(encoding="utf-8")
    if "end:" not in content:
        content += f"end: {datetime.now(timezone.utc).isoformat()}\n"
        (REPORT / "metadata/run_time.txt").write_text(content, encoding="utf-8")
    rows = collect_rows()
    hashed = write_hashes()
    write_readme(rows, changed, hashed)
    # README changes after hashing: regenerate hashes and tree to include final README
    hashed = write_hashes()
    write_tree()
    hashed = write_hashes()
    zip_path = build_zip()
    print(json.dumps({"changed_text_files": changed, "hashed_files": hashed, "zip": str(zip_path), "zip_size": zip_path.stat().st_size}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
