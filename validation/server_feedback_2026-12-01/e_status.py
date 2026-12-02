#!/usr/bin/env python3
"""Generate the E1-E7 status packages. All stages are not_executed."""

import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("AFE_CODE_ROOT", SCRIPT_DIR.parents[1]))
REPORT = Path(os.environ.get("AFE_REPORT_DIR", SCRIPT_DIR / "server_report"))
COMMIT = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
PACKAGES = ["task1", "multiwell_bio", "microscopy_defect_scan", "xrd_powder", "fixed_reaction"]

STAGES = {
    "e1": {
        "title": "E1 状态模型与守恒/预算公式",
        "required": "状态模型、动作输入表、状态转移、守恒/预算公式及确定性测试。",
        "reason": "本轮只执行服务器工程回放；未建立并验收正式状态转移表、守恒公式和预算计费模型。",
        "partial": [
            "task1: task_package/tests/protocol.json 与 score.py 已实现可重放状态，但未作为 E1 标定证据验收。",
            "alpha: 服务端为骨架状态；Compose 动作响应和快照只证明接口存在。",
        ],
    },
    "e2": {
        "title": "E2 噪声、重复性与偏差",
        "required": "噪声、重复性、偏差和边界样品原始数据。",
        "reason": "本轮未生成多 seed 重复数据、噪声分布或边界样品集。",
        "partial": [
            "task1: 同一实例两次回放可复现，但不是重复性标定。",
            "alpha: 服务端使用常量或确定性合成值，不能用于噪声/偏差标定。",
        ],
    },
    "e3": {
        "title": "E3 阈值敏感性与 holdout",
        "required": "阈值敏感性、holdout、混淆矩阵、误报和漏报统计。",
        "reason": "本轮未做阈值扫描、holdout 划分或混淆矩阵统计。",
        "partial": [
            "多孔板 B=8 µM、显微镜 POD/尺寸门、XRD R_wp/margin、固定反应各阈值仍标记为 pending_calibration。",
        ],
    },
    "e4": {
        "title": "E4 故障计划、重试账本与预算",
        "required": "故障计划、重试账本、预算消耗和结果映射。",
        "reason": "本轮只执行了少量服务级拒绝探针，未验收完整故障计划和预算计费轨迹。",
        "partial": [
            "task1 回归覆盖 retry_of/预算探针；alpha 服务覆盖读板/帧/扫描/tip 预算拒绝探针，但均不是 E4 闭环。",
        ],
    },
    "e5": {
        "title": "E5 最坏故障参考策略与完成率",
        "required": "最坏故障参考策略及 100% 完成率证据。",
        "reason": "本轮未构造最坏故障实例或参考策略完成率实验。",
        "partial": [
            "task1 Harbor oracle 只在 default/无故障计划下跑通一次；不等于最坏故障完成率。",
        ],
    },
    "e6": {
        "title": "E6 负向探针闭环与 0/50/80/100 映射",
        "required": "所有负向探针原始输出、结果状态和评分映射。",
        "reason": "本轮执行了工程级负向探针（server_report/probes），但未形成完整的 E6 科学闭合包和全量映射验收。",
        "partial": [
            "task1: 24 项探针与评分结果在 probes/task1/summary.json。",
            "alpha: 每包 scorer/service 探针在 probes/<pkg>/scorer_summary.json 与 service_summary.json。",
            "这些结果不能替代 E6 的全量故障计划、边界条件与科学阈值标定。",
        ],
    },
    "e7": {
        "title": "E7 隔离、签名、权限、构建上下文与确定性",
        "required": "隔离、签名、权限、构建上下文和确定性回放证据。",
        "reason": "本轮收集了 F4/权限/隔离/两次回放证据，但快照签名缺失、Harbor no-network 隔离被实测为不完整（DNS/TCP 可达），E7 未闭合。",
        "partial": [
            "F4 证据在 compose/<pkg>/f4/；权限在 permissions/<pkg>/；隔离在 isolation/<pkg>/；Harbor 在 harbor/<pkg>/。",
            "task1 主镜像仍可读取 seed/故障计划（feedback.py），F4 记为 failed。",
            "Harbor no-network 探针显示 HTTPS 被阻断但 DNS/TCP 未阻断（harbor/task1/evidence/network_probe/）。",
        ],
    },
}


def main():
    for stage, spec in STAGES.items():
        directory = REPORT / stage
        directory.mkdir(parents=True, exist_ok=True)
        status = {
            "stage": stage,
            "title": spec["title"],
            "commit": COMMIT,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "status": "not_executed",
            "reason": spec["reason"],
            "required": spec["required"],
            "partial_evidence_not_closure": spec["partial"],
            "packages": {pkg: {"status": "not_executed", "reason": spec["reason"]} for pkg in PACKAGES},
            "evidence_boundary": "fixture 分数、接口回放和工程探针不得写成科学标定、隐藏真值隔离或正式 L1 验证。",
        }
        (directory / "status.json").write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
        lines = [
            f"# {spec['title']}",
            "",
            f"- 状态：`not_executed`",
            f"- commit：`{COMMIT}`",
            f"- 要求：{spec['required']}",
            f"- 未执行原因：{spec['reason']}",
            "",
            "## 本轮已有的工程证据（不构成 E" + stage[1] + " 闭合）",
            "",
        ]
        lines += [f"- {item}" for item in spec["partial"]]
        lines += [
            "",
            "## 证据边界",
            "",
            "fixture 分数、接口回放和工程探针不得写成科学标定、隐藏真值隔离或正式 L1 验证。",
        ]
        (directory / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("E1-E7 status packages written")


if __name__ == "__main__":
    main()
