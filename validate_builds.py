"""Compile individual SmartVar edits with the pinned upstream Maven projects."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import os
import shlex
from pathlib import Path
import subprocess
import time

from build_real import REPOSITORIES, git
from smartvar import Java, PLACEHOLDER, ROOT, WORK, read_json, write_json

PROBE = "smartVarValidationLocal"


@contextmanager
def edit_file(path, source):
    original = path.read_bytes()
    replacement = source.encode()
    if b"\r\n" in original and b"\r\n" not in replacement:
        replacement = replacement.replace(b"\n", b"\r\n")
    if replacement == original:
        raise ValueError("Compilation variant has no source edit")
    path.write_bytes(replacement)
    try:
        yield
    finally:
        path.write_bytes(original)


class Maven:
    def __init__(self, executable, cache=None, offline=True):
        self.executable = Path(executable).resolve()
        self.cache = Path(cache).resolve() if cache else None
        self.options = ["-B", "-ntp"]
        if offline:
            self.options.append("-o")
        self.options += ["-DskipTests", "compile"]

    def command_for(self, repo):
        arguments = list(self.options)
        if self.cache:
            arguments.insert(0, f"-Dmaven.repo.local={os.path.relpath(self.cache, repo)}")
        if os.name != "nt" or self.executable.suffix.lower() != ".cmd":
            return [str(self.executable), *arguments]
        # The Windows batch launcher can lose non-ASCII workspace paths.
        # Use its Maven distribution and standard Classworlds entry point with relative paths.
        home = self.executable.parent.parent
        relative = Path(os.path.relpath(home, repo))
        boot, = (home / "boot").glob("plexus-classworlds-*.jar")
        config = repo / ".mvn/jvm.config"
        jvm_options = shlex.split(config.read_text(encoding="utf-8"), comments=True) if config.exists() else []
        return ["java", *jvm_options, f"-Dmaven.home={relative}",
                f"-Dclassworlds.conf={relative / 'bin/m2.conf'}",
                "-Dmaven.multiModuleProjectDirectory=.", "-cp", str(relative / "boot" / boot.name),
                "org.codehaus.plexus.classworlds.launcher.Launcher", *arguments]

    def compile(self, repo, log, source_path=None):
        class_file = None
        if source_path is not None:
            module, _, source = source_path.relative_to(repo).as_posix().partition("src/main/java/")
            if not source:
                raise ValueError("The target must be under src/main/java")
            target = (repo / module / "target/classes").resolve()
            class_file = (target / Path(source).with_suffix(".class")).resolve()
            if not class_file.is_relative_to(target) or not target.is_relative_to(repo.resolve()):
                raise ValueError("Resolved class output is outside the project")
            # Require regeneration of this exact compilation unit's primary class.
            class_file.unlink(missing_ok=True)
        log.parent.mkdir(parents=True, exist_ok=True)
        start = time.monotonic()
        command = self.command_for(repo)
        report = {"log": str(log.relative_to(ROOT)), "command": command}
        try:
            with log.open("wb") as stream:
                process = subprocess.run(command, cwd=repo, stdout=stream,
                                         stderr=subprocess.STDOUT, timeout=300)
            report["returncode"] = process.returncode
            if process.returncode == 0 and b"BUILD SUCCESS" in log.read_bytes():
                if class_file is not None:
                    report["regenerated_class"] = class_file.relative_to(repo).as_posix()
                    if not class_file.is_file():
                        return dict(report, state="error", error="ExpectedClassNotRegenerated",
                                    seconds=round(time.monotonic() - start, 3))
                    report["class_sha256"] = hashlib.sha256(class_file.read_bytes()).hexdigest()
                report["state"] = "pass"
            else:
                report["state"] = "fail"
        except (OSError, subprocess.TimeoutExpired) as error:
            report.update(state="error", error=type(error).__name__)
        report["seconds"] = round(time.monotonic() - start, 3)
        return report


def check_checkout(repo, commit):
    if git(repo, "rev-parse", "HEAD").decode().strip() != commit:
        raise ValueError(f"{repo.name}: wrong commit")
    if git(repo, "status", "--porcelain", "--untracked-files=normal").strip():
        raise ValueError(f"{repo.name}: use a clean, dedicated checkout")


def run_repo(repo, rows, probes, maven, receipts, logs):
    name = repo.name
    commit = REPOSITORIES[name][1]
    check_checkout(repo, commit)
    baseline = receipts / f"baseline-{name}.json"
    base = maven.compile(repo, logs / name / "baseline.log")
    write_json(baseline, dict(base, source=name, commit=commit))
    print(f"{name} baseline: {base['state']}", flush=True)
    if base["state"] != "pass":
        return
    for row in rows:
        case = row["id"]
        path = repo / row["path"]
        if path.read_bytes().replace(b"\r\n", b"\n") != (WORK / "original" / name / row["path"]).read_bytes().replace(b"\r\n", b"\n"):
            raise ValueError(f"{case}: checkout bytes differ from verified source")
        masked = (WORK / "masked" / name / row["path"]).read_bytes()
        masked_hash = hashlib.sha256(masked).hexdigest()
        receipt = receipts / f"{case}.json"
        if receipt.exists():
            cached = read_json(receipt)
            if (cached.get("masked_sha256") == masked_hash and cached.get("commit") == commit
                    and all(cached.get(k, {}).get("state") == "pass" for k in ("masked", "renamed"))):
                continue
        output = dict(id=case, commit=commit, masked_sha256=masked_hash, probe=PROBE)
        with edit_file(path, masked.decode()):
            output["masked"] = maven.compile(repo, logs / name / f"{case}-masked.log", path)
        probe = probes[case]
        if "error" in probe:
            output["renamed"] = dict(state="rejected", reason=probe["error"])
        else:
            with edit_file(path, probe["source"]):
                output["renamed"] = maven.compile(repo, logs / name / f"{case}-renamed.log", path)
        write_json(receipt, output)
        print(f"{case}: mask {output['masked']['state']}, rename {output['renamed']['state']}", flush=True)
    check_checkout(repo, commit)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repos", type=Path, default=WORK / "repos")
    parser.add_argument("--jar", type=Path, default=ROOT / "javaparser-core.jar")
    parser.add_argument("--maven", type=Path, required=True)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--online", action="store_true")
    parser.add_argument("--per-repo", type=int)
    parser.add_argument("--jobs", type=int, default=5)
    args = parser.parse_args()
    rows = read_json(ROOT / "datasets/real_scope_verified.json")
    receipts = ROOT / "results/builds"
    logs = WORK / "logs"
    java = Java(args.jar)
    probes = java.edit([
        (r["id"], WORK / "masked" / r["source"] / r["path"], r["line"], PLACEHOLDER, PROBE)
        for r in rows
    ])
    maven = Maven(args.maven, args.cache, not args.online)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        pending = [
            pool.submit(run_repo, args.repos.resolve() / name,
                        [row for row in rows if row["source"] == name][:args.per_repo],
                        probes, maven, receipts, logs)
            for name in REPOSITORIES
        ]
        for job in pending:
            job.result()

    finalized = []
    for row in rows:
        receipt = receipts / f"{row['id']}.json"
        if not receipt.exists():
            continue
        result = read_json(receipt)
        masked = (WORK / "masked" / row["source"] / row["path"]).read_bytes()
        if (result["commit"] == row["commit"]
                and result["masked_sha256"] == hashlib.sha256(masked).hexdigest()
                and all(result[k]["state"] == "pass" for k in ("masked", "renamed"))):
            finalized.append(dict(row, validation_status="mask_and_probe_compile_verified"))
    write_json(ROOT / "datasets/real.json", finalized)
    print(f"Finalized {len(finalized)} of {len(rows)} scope-verified cases")


if __name__ == "__main__":
    main()
