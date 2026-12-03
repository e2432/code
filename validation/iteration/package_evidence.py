"""Bundle the original AFE release with reviewer-only replay evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import tomllib
from zipfile import ZIP_DEFLATED, ZipFile

from replay import FIELDS, ROOT, TASK_INFO, package, read


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("server_evidence", type=Path)
    parser.add_argument("model_evidence", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--reaction-study", type=Path, help="replacement trial under the clarified result vocabulary")
    parser.add_argument("--reaction-model-evidence", type=Path)
    args = parser.parse_args()
    args.destination.mkdir(parents=True, exist_ok=True)
    for task in ("dilution", *FIELDS):
        task_root = package(task)
        meta = tomllib.loads((task_root / "task.toml").read_text(encoding="utf-8"))["task"]
        version = meta["version"]
        slug = {"dilution": "serial-dilution-pipetting", "multiwell": "multiwell-bio",
                "microscopy": "microscopy-defect-scan", "xrd": "xrd-powder",
                "fixed_reaction": "fixed-reaction"}[task]
        release = ROOT / "dist" / f"afe-{slug}-v{version}{'-submission' if task=='dilution' else ''}.zip"
        result = args.destination / f"{task}-iteration-review.zip"
        prefix = "supplementary/agent_iteration/"
        runs = []
        use_new = task == "fixed_reaction" and args.reaction_study is not None
        src = (args.reaction_study if use_new else args.server_evidence) / task
        model_root = (args.reaction_model_evidence if use_new else args.model_evidence) / task
        with ZipFile(release) as original, ZipFile(result, "w", compression=ZIP_DEFLATED) as bundle:
            for info in original.infolist():
                bundle.writestr(info, original.read(info))
            bundle.write(Path(__file__).with_name("verify_evidence.py"), prefix + "verify_evidence.py")
            for path in sorted(model_root.glob("model-*/*")):
                bundle.write(path, prefix + path.relative_to(model_root).as_posix())
            for case in sorted(p for p in src.iterdir() if p.is_dir() and (p / "input.json").exists()):
                for path in sorted(case.rglob("*")):
                    if path.is_file():
                        bundle.write(path, prefix + path.relative_to(src).as_posix())
                for output in sorted(case.glob("*/logs/afe_result.json")):
                    attempt = output.parents[1]
                    runs.append({"path": attempt.relative_to(src).as_posix(), "score": read(output)["score"]})
            manifest = {"task": task, "version": version, "source_archive": release.name,
                        "source_sha256": hashlib.sha256(release.read_bytes()).hexdigest(),
                        "score_sha256": hashlib.sha256(original.read("task_package/tests/score.py")).hexdigest(),
                        "snapshot_env": None if task == "dilution" else TASK_INFO[task]["snapshot_env"],
                        "runs": runs}
            bundle.writestr(prefix + "index.json", json.dumps(manifest, indent=2))
            trace = " → ".join(str(r["score"]) for r in runs if r["path"].startswith("train/"))
            new_cases = [r for r in runs if r["path"].startswith("new-") and r["path"].endswith("/frozen")]
            passed = sum(r["score"] == 100 for r in new_cases)
            guide = f"""# {meta["name"]} 独立复核

原包版本为 {version}。评审附件保存运行时的公开输入、策略、完整提交、评测快照和原始评分。
模型收到题面、公开数据结构、当前策略与各轮分数和处罚类别，自行写出下一版策略。
第零轮沿用历史草稿。前置操作已有账本，本实验验证报告或暂停证据的修订。

修订实例各轮分数为 {trace}。冻结策略在本包 {len(new_cases)} 个附加检查中有 {passed} 个得到 100。
附加检查使用合成观测；连续稀释限于低库存暂停，其他任务限于合成样品判读。
查看 index.json 定位每一次评分。train 下有完整修订过程，check 和 new-* 保存冻结策略复验。
model-* 下的 prompt.txt 和 model.jsonl 可以核对当轮提示和实际模型回答。

在解压目录运行：

```bash
python3 supplementary/agent_iteration/verify_evidence.py
```

在已安装 Apptainer 的 Linux 服务器上指定 Python 3.11 SIF，可同时断网重执行各轮策略并核对其决策输出：

```bash
python3 supplementary/agent_iteration/verify_evidence.py --image /absolute/path/python-ecr.sif
```

评审附件含私有评分材料，运行 Agent 时仅提供该轮公开输入。不同模型重新生成策略可能得到不同轨迹。
"""
            bundle.writestr(prefix + "README.zh.md", guide)
        print(result.name, len(runs), flush=True)


if __name__ == "__main__":
    main()
