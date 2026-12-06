"""Resume local validation from saved Gemini responses without making API requests."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
import traceback
from types import SimpleNamespace

import finalize_live
from parallel_live import CachedMaven, event_path, response_path
import run
from smartvar import Java, LEVELS, ROOT, WORK, read_json, write_json
from validate_builds import Maven, check_checkout, edit_file


@contextmanager
def edit_or_compile_original(path, source):
    original = path.read_bytes()
    replacement = source.encode()
    if b"\r\n" in original and b"\r\n" not in replacement:
        replacement = replacement.replace(b"\n", b"\r\n")
    if original == replacement:
        # The candidate can recover the exact reference name. The caller still
        # forces Maven to regenerate the target class using the pinned source.
        yield
    else:
        with edit_file(path, source):
            yield


def atomic_publish(path, value):
    # Distinct temporary files avoid a collision with an older collector.
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf-8") as f:
        temp = Path(f.name)
        json.dump(value, f, indent=2, ensure_ascii=False)
        f.write("\n")
    try:
        for attempt in range(5):
            try:
                os.replace(temp, path)
                return
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.2 * (attempt + 1))
    finally:
        temp.unlink(missing_ok=True)


def reconcile(args, rows):
    path = args.output / "results.json"
    before = {}
    for record in read_json(path):
        before[(record["id"], record["mode"])] = record
    recovered = []
    assembled = []
    for row in rows:
        keys = [(row["id"], mode) for mode in run.MODES]
        if all(key in before for key in keys):
            assembled.extend(before[key] for key in keys)
            continue
        events = {level: event_path(args, row, level) for level in LEVELS}
        if all(f.is_file() for f in events.values()):
            results = list(run.evaluate(row, {level: read_json(f) for level, f in events.items()}))
            for record in results:
                key = (record["id"], record["mode"])
                assembled.append(before.get(key, record))
            recovered.append(row["id"])
        else:
            assembled.extend(before[key] for key in keys if key in before)
    if recovered:
        atomic_publish(path, assembled)
        print(f"Published {len(assembled) // 5}/120 cases. Recovered {', '.join(recovered)}.", flush=True)
    return assembled


def validate_ready(args, java, row, run_key):
    prior = {}
    for level in LEVELS:
        path = event_path(args, row, level)
        if path.is_file():
            event = read_json(path)
        else:
            response = response_path(args, row, level)
            if not response.is_file():
                return
            prior_names = set(prior)
            event = run.validate_level(args, java, row, read_json(response), prior, run_key)
            for candidate in event["candidates"]:
                if candidate["name"] not in prior_names and candidate.get("cache_hit"):
                    candidate["validation_seconds"] += candidate["seconds"]
            if not path.is_file():
                write_json(path, event)
        prior.update({c["name"]: c for c in event["candidates"]})


def ready(args, row):
    for level in LEVELS:
        if not event_path(args, row, level).is_file():
            return response_path(args, row, level).is_file()
    return False


def append_failure(path, row):
    with path.open("a", encoding="utf-8") as log:
        log.write(f"\n{datetime.now(timezone.utc).isoformat()} {row['id']}\n")
        traceback.print_exc(file=log)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=ROOT/"results/gemini-free")
    cli.add_argument("--reconcile-only", action="store_true")
    cli.add_argument("--jobs", type=int, default=3, choices=range(1, 6))
    args = cli.parse_args()
    args.output = args.output.resolve()
    args.repos = WORK / "batch-repos"
    rows = read_json(ROOT / "datasets/real_build_verified.json")
    manifest = read_json(args.output / "manifest.json")
    assert [r["id"] for r in rows] == manifest["ids"] and len(rows) == 120
    assert hashlib.sha256((ROOT/"datasets/real_build_verified.json").read_bytes()).hexdigest() == manifest["dataset_sha256"]
    assert all(hashlib.sha256((ROOT/name).read_bytes()).hexdigest() == digest
               for name,digest in manifest["source_sha256"].items())
    reconcile(args, rows)
    if args.reconcile_only:
        return
    for name, (_, commit) in run.REPOSITORIES.items():
        check_checkout(args.repos / name, commit)
    run.edit_file = edit_or_compile_original
    java = Java(ROOT / "javaparser-core.jar")
    maven = next((WORK/"tools").glob("apache-maven-*/bin/mvn.cmd"))
    # This separate checkout set also isolates edits from any surviving collector tasks.
    run_key = "offline-recovery-" + hashlib.sha256(
        json.dumps(manifest, sort_keys=True).encode()).hexdigest()[:16]
    args.builder = CachedMaven(Maven(maven, WORK/"m2"), run_key)
    errors = args.output / "validation-recovery-errors.log"
    retry_at = {}
    jobs = {}
    with ThreadPoolExecutor(args.jobs) as pool:
        while True:
            for repo, (future, row) in list(jobs.items()):
                if future.done():
                    del jobs[repo]
                    try:
                        future.result()
                    except Exception:
                        append_failure(errors, row)
                        print(f"Validation worker failed for {row['id']}; see the recovery error log.", flush=True)
                        retry_at[row["id"]] = time.monotonic() + 90
            assembled = reconcile(args, rows)
            if len(assembled) == 600 and not jobs:
                finalize_live.publish(args.output)
                print("Published final report, presentation materials, and package.", flush=True)
                return
            for row in rows:
                repo = row["source"]
                if len(jobs) >= args.jobs:
                    break
                if repo not in jobs and time.monotonic() >= retry_at.get(row["id"], 0) and ready(args,row):
                    future = pool.submit(validate_ready,args,java,row,run_key)
                    jobs[repo] = future,row
            time.sleep(2)


if __name__ == "__main__":
    main()
