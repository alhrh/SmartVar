"""Opt-in overlap of Gemini requests and isolated Maven candidate builds."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import ExitStack
from hashlib import sha256
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Lock, Semaphore
import time

import run
from smartvar import LEVELS, WORK, read_json, write_json

HTTP_WORKERS = 12
MAVEN_WORKERS = 3


class SharedBudget:
    def __init__(self, budget):
        self.budget = budget
        self.lock = Lock()
        self.pause = None

    def __getattr__(self, key):
        return getattr(self.budget, key)

    def take(self):
        with self.lock:
            if self.pause:
                raise run.CollectionPaused(self.pause.reason, wait_until=self.pause.wait_until)
            self.budget.take()

    def stop(self, pause):
        with self.lock:
            if self.pause is None or (
                self.pause.reason == "request_budget" and pause.reason != "request_budget"
            ) or (pause.wait_until or 0) > (self.pause.wait_until or 0):
                self.pause = pause


class CachedMaven:
    """Reuse successful evidence for identical candidate bytes within the frozen run."""
    def __init__(self, builder, run_key):
        self.builder = builder
        self.root = WORK / "candidate-cache" / run_key
        self.jdk = subprocess.check_output(["java", "-version"], stderr=subprocess.STDOUT, timeout=30)
        self.slots = Semaphore(MAVEN_WORKERS)

    def compile(self, repo, log, source_path):
        start = time.monotonic()
        metadata = [repo.name, run.REPOSITORIES[repo.name][1], source_path.relative_to(repo).as_posix(),
                    self.builder.command_for(repo), str(self.builder.cache), self.jdk.decode(errors="replace")]
        digest = sha256(json.dumps(metadata, sort_keys=True).encode() + b"\0" + source_path.read_bytes())
        path = self.root / f"{digest.hexdigest()}.json"
        if path.exists():
            cached = read_json(path)
            if cached["state"] == "pass" and cached.get("class_sha256"):
                return dict(cached, cache_hit=True, cache_lookup_seconds=time.monotonic() - start)
        with self.slots:
            result = self.builder.compile(repo, log, source_path)
        if result["state"] == "pass" and result.get("class_sha256"):
            write_json(path, result)
        return result


def response_path(args, row, level):
    return args.output / "checkpoints" / row["id"] / f"{level}.response.json"


def event_path(args, row, level):
    return args.output / "checkpoints" / row["id"] / f"{level}.json"


def fetch(args, row, level, budget):
    try:
        run.load_response(args, row, level, response_path(args, row, level), budget)
    except run.CollectionPaused as pause:
        budget.stop(pause)


def validate_case(args, java, row, run_key):
    levels, prior = {}, {}
    for level in LEVELS:
        path = event_path(args, row, level)
        if path.exists():
            event = read_json(path)
        else:
            response = read_json(response_path(args, row, level))
            previously_checked = set(prior)
            event = run.validate_level(args, java, row, response, prior, run_key)
            for candidate in event["candidates"]:
                if candidate["name"] not in previously_checked and candidate.get("cache_hit"):
                    candidate["validation_seconds"] += candidate["seconds"]
            write_json(path, event)
        prior.update({c["name"]: c for c in event["candidates"]})
        levels[level] = event
    return list(run.evaluate(row, levels))


def collect_cases(args, java, rows, run_key, budget, progress):
    saved = args.output / "results.json"
    completed = {}
    for record in read_json(saved):
        completed.setdefault(record["id"], []).append(record)
    if any({r["mode"] for r in group} != set(run.MODES) or len(group) != len(run.MODES)
           for group in completed.values()):
        raise ValueError("Refusing parallel resume with incomplete saved strategy records")
    queue = [row for row in rows if row["id"] not in completed]
    progress.update(completed_cases=len(completed),
                    case=queue[0]["id"] if queue else None, level="pending")
    if args.provider == "gemini":
        budget.interval = max(4.1, budget.interval)
    shared = SharedBudget(budget)
    waiting = {row["id"]: sum(not event_path(args, row, level).exists()
                             and not response_path(args, row, level).exists() for level in LEVELS)
               for row in queue}
    if getattr(args, "builder", None) and not isinstance(args.builder, CachedMaven):
        args.builder = CachedMaven(args.builder, run_key)
    with ExitStack() as stack:
        network = stack.enter_context(ThreadPoolExecutor(HTTP_WORKERS))
        lanes = {repo: stack.enter_context(ThreadPoolExecutor(1)) for repo in
                 {row["source"] for row in queue}}
        validation = {}
        errors = []

        def mark_failed(case, phase, error):
            errors.append((case, phase, type(error).__name__))
            with (args.output / "parallel-worker-errors.log").open("a", encoding="utf-8") as log:
                log.write(f"{case} {phase}: {type(error).__name__}\n")
            print(f"{case}: {phase} failed ({type(error).__name__}); continuing other work.", flush=True)

        def submit(row):
            job = lanes[row["source"]].submit(validate_case, args, java, row, run_key)
            validation[job] = row["id"]

        for row in queue:
            if not waiting[row["id"]]:
                submit(row)
        # Interleave repositories so compilation can begin in separate checkouts early.
        by_repo = {repo: [row for row in queue if row["source"] == repo] for repo in sorted(lanes)}
        ordered = [group[i] for i in range(max(map(len, by_repo.values()), default=0))
                   for group in by_repo.values() if i < len(group)]
        futures = {
            network.submit(fetch, args, row, level, shared): (row, level)
            for row in ordered for level in LEVELS
            if not event_path(args, row, level).exists() and not response_path(args, row, level).exists()
        }

        def flush(done):
            for job in done:
                case = validation.pop(job)
                try:
                    records = job.result()
                    completed[case] = records
                    write_json(saved, [record for row in rows for record in completed.get(row["id"], ())])
                except Exception as error:
                    mark_failed(case, "validation_or_publication", error)
                    continue
                progress.update(completed_cases=len(completed), case=case, level="C3")
                print(f'{case}: {len(completed)}/{len(rows)} evaluated', flush=True)

        for done in as_completed(futures):
            row, level = futures[done]
            try:
                done.result()
            except Exception as error:
                mark_failed(row["id"], level, error)
            if response_path(args, row, level).exists():
                waiting[row["id"]] -= 1
                if not waiting[row["id"]]:
                    submit(row)
            flush([job for job in validation if job.done()])
        for done in as_completed(tuple(validation)):
            flush([done])
    if shared.pause:
        raise shared.pause
    if errors:
        raise RuntimeError(f"{len(errors)} worker errors; saved responses remain available for resume")


def launch():
    # Keep the original runner and manifest fingerprint intact for serial fallback.
    import gemini_gui
    from recover_validation import edit_or_compile_original

    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--handoff", type=Path, required=True)
    args, rest = parser.parse_known_args()
    gate = args.handoff.resolve()
    if not gate.is_relative_to(WORK.resolve()) or gate.exists():
        parser.error("Handoff must be a new directory inside .smartvar")
    gate.mkdir(parents=True)
    prompt = gemini_gui.ask_key

    def gated_key():
        key = prompt()
        if not key:
            return key
        write_json(gate / "ready.json", {"process": os.getpid()})
        print("Parallel launcher ready. Waiting for the serial launcher to stop safely.", flush=True)
        deadline = time.monotonic() + 3600
        while time.monotonic() < deadline:
            if (gate / "release.json").is_file():
                return key
            time.sleep(1)
        raise SystemExit("Parallel handoff expired. No collection requests were sent.")

    sys.argv[1:] = rest
    gemini_gui.ask_key = gated_key
    run.collect_cases = collect_cases
    run.edit_file = edit_or_compile_original
    gemini_gui.main()


if __name__ == "__main__":
    launch()
