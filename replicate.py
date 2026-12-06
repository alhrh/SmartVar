"""Export the verified dataset flow, historical pilot inventory, and a replication ZIP."""
import argparse
import csv
from html import escape
from collections import Counter
import hashlib
import json
import re
from pathlib import Path
import subprocess
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from smartvar import LEVELS, ROOT, WORK, leakage, read_json, write_json


def inventory():
    audit = read_json(ROOT / "datasets/real_scope_audit.json")
    groups = {}
    for row in audit:
        repo = row["source"]
        stats = groups.setdefault(repo, dict(draft=0, provenance=0, scope=0, masked_pass=0,
                                             probe_pass=0, both_pass=0, isolated_both_pass=0))
        stats["draft"] += 1
        stats["provenance"] += row["provenance"] == "verified"
        stats["scope"] += row["scope"] == "verified"
        outcomes = []
        for folder in ("builds", "batch-builds"):
            file = ROOT / "results" / folder / f'{row["id"]}.json'
            if not file.exists():
                continue
            receipt = read_json(file)
            masked = receipt["masked"]["state"] == "pass"
            probe = receipt["renamed"]["state"] == "pass"
            outcomes.append((masked, probe))
            if folder == "builds":
                stats["isolated_both_pass"] += masked and probe
        stats["masked_pass"] += any(masked for masked, _ in outcomes)
        stats["probe_pass"] += any(probe for _, probe in outcomes)
        stats["both_pass"] += any(masked and probe for masked, probe in outcomes)
    return dict(repositories=groups, total={k: sum(s[k] for s in groups.values()) for k in
                                           next(iter(groups.values()))},
                synthetic=len(read_json(ROOT / "datasets/synthetic.json")),
                student=len(read_json(ROOT / "datasets/student.json")))


def dataset_flow(summary):
    cols = list(summary["total"])
    data = {**summary["repositories"], "Total": summary["total"]}
    with (ROOT / "results/dataset_flow.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["repository", *cols])
        writer.writerows([repo, *(stats[col] for col in cols)] for repo, stats in data.items())
    titles = {"draft": "Draft", "provenance": "Pinned provenance", "scope": "Scope and leakage",
              "masked_pass": "Mask compiled", "probe_pass": "Probe compiled",
              "both_pass": "Both compiled", "isolated_both_pass": "Both compiled in isolated runs"}
    chart = [
        '<!doctype html><html lang="en"><meta charset="utf-8"><title>SmartVar dataset flow</title>',
        '<style>body{font:16px system-ui;margin:2rem}td,th{padding:.5rem;text-align:right}'
        'td:first-child,th:first-child{text-align:left}meter{margin-right:1rem;width:10rem}</style>',
        '<h1>SmartVar real dataset flow</h1><table><thead><tr><th>Repository</th>'
        + "".join(f"<th>{titles[c]}</th>" for c in cols) + "</tr></thead><tbody>"
    ]
    for repo, stats in data.items():
        chart.append(f"<tr><th>{escape(repo)}</th>"
                     + "".join(f"<td>{stats[c]}</td>" for c in cols) + "</tr>")
    chart.append("</tbody></table><h2>Overall coverage</h2><ul>")
    for col in cols[1:]:
        result = summary["total"][col]
        chart.append(f'<li><meter min="0" max="{summary["total"]["draft"]}" value="{result}">'
                     f'</meter>{titles[col]} ({result})</li>')
    chart.append("</ul>")
    (ROOT / "results/dataset_flow.html").write_text("\n".join(chart), encoding="utf-8")


def leakage_review():
    rows = read_json(ROOT / "datasets/real_scope_verified.json")
    exact, aliases = [], []
    for row in rows:
        reference = row["reference"].casefold()
        compact = re.sub(r"[_$]", "", reference)
        for level in LEVELS:
            text = row[level]
            if leakage(reference, text):
                exact.append({"id": row["id"], "level": level})
            matches = sorted({token for token in re.findall(r"[\w$]+", text)
                              if token.casefold() != reference
                              and re.sub(r"[_$]", "", token.casefold()) == compact})
            if matches:
                aliases.append({"id": row["id"], "level": level, "tokens": matches})
    return {"contexts_screened": len(rows) * len(LEVELS), "exact_hits": exact,
            "separator_normalized_alias_hits": aliases}


def historical_pilots():
    history = []
    for file in sorted((ROOT / "inputs").glob("*.jsonl")):
        counts = Counter()
        for line in file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            counts["rows"] += 1
            counts["selected"] += bool(row.get("selected"))
            counts["requests_with_errors"] += sum("error" in level for level in row.get("trace", []))
        history.append(dict(file=file.name, **counts))
    return {"classification": "historical exploratory logs using legacy decision rules", "logs": history}


def synthetic_compile():
    rows = read_json(ROOT / "datasets/synthetic.json")
    with tempfile.TemporaryDirectory(dir=WORK) as temp:
        folder = Path(temp)
        java_files = []
        for row in rows:
            name = "Sample" + row["id"]
            path = folder / (name + ".java")
            path.write_text(row["C3"].replace("class Sample", "class " + name, 1), encoding="utf-8")
            java_files.append(path.name)
        result = subprocess.run(["javac", "-encoding", "UTF-8", *java_files],
                                cwd=folder, capture_output=True, text=True, timeout=180)
        generated = sum((folder / name).with_suffix(".class").is_file() for name in java_files)
    return dict(cases=len(rows), class_files=generated, returncode=result.returncode,
                state="pass" if result.returncode == 0 and generated == len(rows) else "fail")


def package(destination, live_run=None):
    patterns = (
        "*.py", "*.java", "README.txt", "benchmark.json", "javaparser-core.jar",
        "docs/*.md", "datasets/*.json", "inputs/*.tsv", "inputs/*.py", "inputs/*.java",
        "inputs/*.txt", "inputs/real_dataset_draft.json", "backups/part3-original/*",
        "results/*.json", "results/builds/*.json", "results/batch-builds/*.json",
        "results/fixture-release/**/*.json", "results/fixture-release-evaluation/*",
        "results/real-fixture-release/**/*.json", "results/real-fixture-release-evaluation/*",
        "results/fixture-quota/**/*.json", "results/fixture-quota-evaluation/*", "licenses/*/*",
        "results/dataset_flow.csv", "results/dataset_flow.html",
        ".smartvar/logs/batch/*/*.log", ".smartvar/logs/*/baseline.log",
    )
    files = sorted({p for pattern in patterns for p in ROOT.glob(pattern) if p.is_file()})
    if live_run:
        files += sorted(p for p in live_run.rglob("*") if p.is_file() and p.suffix in
                        (".json", ".csv", ".html", ".md"))
    files = sorted({p for p in files if p.name != "gemini-preflight.json"})
    manifest = []
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = destination.with_suffix(".tmp")
    with ZipFile(temp, "w", compression=ZIP_DEFLATED) as archive:
        for file in files:
            name = file.relative_to(ROOT).as_posix()
            payload = file.read_bytes()
            manifest.append(f"{hashlib.sha256(payload).hexdigest()}  {name}")
            archive.writestr(ZipInfo(name), payload, compress_type=ZIP_DEFLATED)
        archive.writestr(ZipInfo("SHA256SUMS.txt"), "\n".join(manifest) + "\n",
                         compress_type=ZIP_DEFLATED)
    with ZipFile(temp) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("Replication ZIP failed CRC verification")
        for line in manifest:
            digest, name = line.split("  ", 1)
            if hashlib.sha256(archive.read(name)).hexdigest() != digest:
                raise RuntimeError(f"Replication entry changed while packaging: {name}")
    temp.replace(destination)
    print(f"Verified {len(files)} files in {destination.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path)
    parser.add_argument("--synthetic-compile", action="store_true")
    args = parser.parse_args()
    summary = inventory()
    write_json(ROOT / "results/dataset_inventory.json", summary)
    dataset_flow(summary)
    write_json(ROOT / "results/leakage_review.json", leakage_review())
    write_json(ROOT / "results/historical_pilots_inventory.json", historical_pilots())
    if args.synthetic_compile:
        check = synthetic_compile()
        write_json(ROOT / "results/synthetic_compile.json", check)
        if check["state"] != "pass":
            raise SystemExit("Synthetic benchmark compilation failed")
    if args.zip:
        package(args.zip)


if __name__ == "__main__":
    main()
