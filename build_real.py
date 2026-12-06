"""Verify real draft provenance and regenerate contexts from pinned Git blobs."""
import argparse
import hashlib
from pathlib import Path
import subprocess

from smartvar import Java, LEVELS, PLACEHOLDER, ROOT, WORK, leakage, read_json, write_json

REPOSITORIES = {
    "commons-lang": ("apache/commons-lang", "6586fbf3b469afe2092605cb154371dbf795b5e7"),
    "commons-io": ("apache/commons-io", "51360218136749b895c8b0eed696a39d5ecf4f65"),
    "jsoup": ("jhy/jsoup", "d90d57521d931db7bf7ee464a4c0a1a9293db088"),
    "gson": ("google/gson", "e5ab9264f801b68c775091be52fe76fd5b5f7511"),
    "jfreechart": ("jfree/jfreechart", "98d9c90b6e0a1e553a506497daaf64a5704a4413"),
}


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], timeout=60)


def stage(rows, repos):
    originals = WORK / "original"
    requests = []
    seen = set()
    for row in rows:
        case, name, rel = (row[key] for key in ("id", "source", "path"))
        remote, commit = REPOSITORIES[name]
        expected = f"https://github.com/{remote}/blob/{commit}/{rel}#L{row['line']}"
        if row["url"] != expected or row["commit"] != commit or (name, rel) in seen:
            raise ValueError(f"{case}: invalid or repeated provenance")
        seen.add((name, rel))
        repo = repos / name
        source = git(repo, "show", f"{commit}:{rel}")
        target = originals / name / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source)
        row["original_sha256"] = hashlib.sha256(source).hexdigest()
        requests.append((case, target, row["line"], row["reference"], PLACEHOLDER))
    return requests


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repos", type=Path, default=WORK / "repos")
    parser.add_argument("--jar", type=Path, default=ROOT / "javaparser-core.jar")
    parser.add_argument("--draft", type=Path, default=ROOT / "inputs/real_dataset_draft.json")
    parser.add_argument("--out", type=Path, default=ROOT / "datasets")
    args = parser.parse_args()
    rows = read_json(args.draft)
    if len({row["id"] for row in rows}) != len(rows):
        raise ValueError("Duplicate draft IDs")
    for name, (_, commit) in REPOSITORIES.items():
        head = git(args.repos / name, "rev-parse", "HEAD").decode().strip()
        if head != commit:
            raise ValueError(f"{name}: expected {commit}, found {head}")

    java = Java(args.jar)
    requests = stage(rows, args.repos)
    edits = java.edit(requests)
    reverse = []
    accepted = []
    audits = []
    for row, (_, path, line, original, _) in zip(rows, requests):
        key = row["id"]
        edit = edits[key]
        status = {"id": key, "source": row["source"], "commit": row["commit"], "path": row["path"],
                  "line": line, "original_sha256": row["original_sha256"], "provenance": "verified"}
        audits.append(status)
        if "error" in edit:
            status["scope"] = "rejected"
            status["reason"] = edit["error"]
            continue
        if any(leakage(original, edit[level]) for level in LEVELS):
            status["scope"] = "rejected"
            status["reason"] = "Exact reference name remains in context"
            continue
        masked = WORK / "masked" / row["source"] / row["path"]
        masked.parent.mkdir(parents=True, exist_ok=True)
        masked.write_bytes(edit["source"].encode())
        reverse.append((key, masked, line, PLACEHOLDER, original))
        accepted.append((row, status, path, edit))

    reverted = java.edit(reverse)
    output = []
    for row, status, path, edit in accepted:
        reverse_edit = reverted[row["id"]]
        source = reverse_edit.get("source", "").encode()
        # Restoring the mined name can be conservatively rejected when it exists elsewhere in the file.
        # A fresh disposable replacement must still be independently validated and compiled.
        if source != path.read_bytes() or reverse_edit.get("references") != edit["references"]:
            status["scope"] = "rejected"
            status["reason"] = reverse_edit.get("error", "Round-trip source or reference-count mismatch")
            continue
        status.update(scope="verified", references=edit["references"])
        output.append(dict(row, **{level: edit[level] for level in LEVELS},
                           kind="real", validation_status="scope_verified_compile_pending"))
    write_json(args.out / "real_scope_audit.json", audits)
    write_json(args.out / "real_scope_verified.json", output)
    write_json(args.out / "synthetic.json", [dict(row, kind="synthetic", line=0)
                                           for row in read_json(ROOT / "benchmark.json")])
    write_json(args.out / "student.json", [])
    print(f"Verified provenance for {len(rows)} cases and scope for {len(output)} cases")


if __name__ == "__main__":
    main()
