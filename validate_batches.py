"""Compile independent local edits in repository batches and record every regenerated class."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import hashlib
from pathlib import Path

from build_real import REPOSITORIES
from smartvar import Java, PLACEHOLDER, ROOT, WORK, read_json, write_json
from validate_builds import Maven, PROBE, check_checkout, edit_file


def class_path(repo, row):
    module, _, source = row["path"].partition("src/main/java/")
    if not source:
        raise ValueError(f'{row["id"]}: not a Maven main source')
    target = (repo / module / "target/classes").resolve()
    artifact = (target / Path(source).with_suffix(".class")).resolve()
    if not artifact.is_relative_to(target) or not target.is_relative_to(repo):
        raise ValueError("Class output escaped the scratch checkout")
    return artifact


def run_variant(repo, rows, sources, builder, label):
    with ExitStack() as changes:
        artifacts = {}
        for row in rows:
            key = row["id"]
            if "error" in sources[key]:
                continue
            file = repo / row["path"]
            pinned = WORK / "original" / row["source"] / row["path"]
            if file.read_bytes().replace(b"\r\n", b"\n") != pinned.read_bytes().replace(b"\r\n", b"\n"):
                raise ValueError(f"{key}: working file differs from verified blob")
            changes.enter_context(edit_file(file, sources[key]["source"]))
            output = class_path(repo, row)
            output.unlink(missing_ok=True)
            artifacts[key] = output
        log = WORK / "logs" / "batch" / repo.name / f"{label}.log"
        build = builder.compile(repo, log)
        result = {}
        for row in rows:
            key = row["id"]
            if key not in artifacts:
                result[key] = {"state": "rejected", "reason": sources[key]["error"]}
                continue
            record = dict(build, mode="repository_batch", batch_size=len(artifacts))
            output = artifacts[key]
            if build["state"] == "pass" and output.is_file():
                record.update(regenerated_class=output.relative_to(repo).as_posix(),
                              class_sha256=hashlib.sha256(output.read_bytes()).hexdigest())
            elif build["state"] == "pass":
                record.update(state="error", error="ExpectedClassNotRegenerated")
            result[key] = record
        print(f"{repo.name} {label}: {sum(r['state'] == 'pass' for r in result.values())}/{len(rows)}",
              flush=True)
        return result


def run_repo(repo, rows, probes, builder):
    commit = REPOSITORIES[repo.name][1]
    check_checkout(repo, commit)
    masks = {row["id"]: {"source": (WORK / "masked" / repo.name / row["path"]).read_bytes().decode()}
             for row in rows}
    results = ROOT / "results/batch-builds"
    previous = {}
    for key, mask in masks.items():
        path = results / f"{key}.json"
        if path.exists():
            receipt = read_json(path)
            if (receipt.get("commit") == commit and
                    receipt.get("masked_sha256") == hashlib.sha256(mask["source"].encode()).hexdigest()):
                previous[key] = receipt

    def existing(label):
        output = {key: receipt[label] for key, receipt in previous.items()
                  if receipt[label]["state"] == "pass" and receipt[label].get("class_sha256")}
        return output if len(output) == len(rows) else None

    masked = existing("masked") or run_variant(repo, rows, masks, builder, "masked")
    renamed = existing("renamed") or run_variant(repo, rows, probes, builder, "renamed")
    check_checkout(repo, commit)
    for row in rows:
        key = row["id"]
        write_json(results / f"{key}.json", dict(
            id=key, commit=commit, masked_sha256=hashlib.sha256(masks[key]["source"].encode()).hexdigest(),
            probe=PROBE, masked=masked[key], renamed=renamed[key]))


def available():
    rows = read_json(ROOT / "datasets/real_scope_verified.json")
    output = []
    for row in rows:
        for folder in ("builds", "batch-builds"):
            path = ROOT / "results" / folder / f'{row["id"]}.json'
            if not path.exists():
                continue
            receipt = read_json(path)
            masked = (WORK / "masked" / row["source"] / row["path"]).read_bytes()
            if (receipt["commit"] == row["commit"]
                    and receipt["masked_sha256"] == hashlib.sha256(masked).hexdigest()
                    and all(receipt[k]["state"] == "pass" and receipt[k].get("class_sha256")
                            for k in ("masked", "renamed"))):
                output.append(dict(row, validation_status="mask_and_probe_compile_verified",
                                   build_evidence=("isolated" if folder == "builds" else "repository_batch")))
                break
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--maven", type=Path, required=True)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--repos", type=Path, default=WORK / "batch-repos")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--repository", action="append", choices=REPOSITORIES)
    parser.add_argument("--output", type=Path, default=ROOT / "datasets/real_build_verified.json")
    args = parser.parse_args()
    rows = read_json(ROOT / "datasets/real_scope_verified.json")
    java = Java(ROOT / "javaparser-core.jar")
    probes = java.edit([
        (r["id"], WORK / "masked" / r["source"] / r["path"], r["line"], PLACEHOLDER, PROBE)
        for r in rows
    ])
    builder = Maven(args.maven, args.cache)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        pending = [pool.submit(run_repo, args.repos.resolve() / name,
                               [row for row in rows if row["source"] == name], probes, builder)
                   for name in (args.repository or REPOSITORIES)]
        for job in pending:
            job.result()
    finalized = available()
    write_json(args.output, finalized)
    print(f"{len(finalized)} cases have regenerated classes for both variants")


if __name__ == "__main__":
    main()
