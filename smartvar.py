"""Shared Java bridge and dataset I/O."""
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
WORK = ROOT / ".smartvar"
PLACEHOLDER = "var1"
LEVELS = ("C1", "C2", "C3")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def encode(value):
    return base64.b64encode(value.encode()).decode()


def decode(value):
    return base64.b64decode(value).decode()


class Java:
    def __init__(self, jar):
        classes = WORK / "classes"
        classes.mkdir(parents=True, exist_ok=True)
        jar = os.path.relpath(Path(jar).resolve(), ROOT)
        subprocess.run(["javac", "-encoding", "UTF-8", "-cp", str(jar), "-d", str(classes.relative_to(ROOT)),
                        "Rename.java"], cwd=ROOT, check=True, timeout=120)
        self.classpath = os.pathsep.join(map(str, (jar, classes.relative_to(ROOT))))

    def edit(self, requests):
        if not requests:
            return {}
        with tempfile.TemporaryDirectory(dir=WORK) as temp:
            manifest = Path(temp) / "requests.tsv"
            manifest.write_text("\n".join(
                "\t".join((key, encode(str(path.resolve())), str(line), old, new))
                for key, path, line, old, new in requests
            ), encoding="utf-8")
            process = subprocess.run(
                ["java", "-cp", self.classpath, "Rename", str(manifest.relative_to(ROOT))], cwd=ROOT,
                capture_output=True, encoding="utf-8", check=True, timeout=180
            )
        results = {}
        for row in process.stdout.splitlines():
            key, state, *fields = row.split("\t")
            if state == "ok":
                source, *contexts = map(decode, fields[:-1])
                results[key] = dict(source=source, references=int(fields[-1]), **dict(zip(LEVELS, contexts)))
            else:
                results[key] = {"error": decode(fields[0])}
        if results.keys() != {request[0] for request in requests}:
            raise RuntimeError("Java bridge returned incomplete results")
        return results


def leakage(reference, context):
    return re.search(r"(?<![\w$])" + re.escape(reference) + r"(?![\w$])",
                     context, re.IGNORECASE) is not None
