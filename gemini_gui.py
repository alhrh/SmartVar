"""Collect the authorized Gemini Free-tier run using an in-memory GUI credential."""
import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import time
import tkinter as tk
from tkinter import ttk

import finalize_live
import gemini_preflight
import run
from smartvar import ROOT, WORK, read_json

RPM, TPM, RPD = 15, 250_000, 500


def ask_key():
    root = tk.Tk()
    root.title("SmartVar Gemini Free-tier setup")
    root.resizable(False, False)
    root.attributes("-topmost", True)
    frame = ttk.Frame(root, padding=18)
    frame.grid(sticky="nsew")
    ttk.Label(
        frame, text="Enter the Gemini API key for your Free-tier project with no linked billing.",
        wraplength=400,
    ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))
    ttk.Label(frame, text="Gemini API key").grid(row=1, column=0, columnspan=2, sticky="w")
    entry = ttk.Entry(frame, width=54, show="*", exportselection=False)
    entry.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(4, 8))
    visible = tk.BooleanVar(value=False)
    status = tk.StringVar(value="Preflight runs first. Collection starts only if it succeeds.")
    key = None

    def paste():
        try:
            value = root.clipboard_get().strip()
        except tk.TclError:
            status.set("The clipboard does not contain text.")
            return
        entry.delete(0, "end")
        entry.insert(0, value)
        entry.focus_set()
        status.set("Clipboard text pasted.")

    def show_or_hide():
        entry.configure(show="" if visible.get() else "*")

    def submit(_event=None):
        nonlocal key
        value = entry.get().strip()
        if not value:
            status.set("Enter a Gemini API key.")
            entry.focus_set()
            return
        key = value
        entry.delete(0, "end")
        root.quit()

    ttk.Button(frame, text="Paste from Clipboard", command=paste).grid(row=3, column=0, sticky="w")
    ttk.Checkbutton(frame, text="Show key", variable=visible, command=show_or_hide).grid(
        row=3, column=1, sticky="e")
    ttk.Label(frame, textvariable=status, wraplength=400).grid(
        row=4, column=0, columnspan=2, sticky="w", pady=12)
    ttk.Button(frame, text="Verify and Run", command=submit).grid(row=5, column=1, sticky="e")
    root.bind("<Return>", submit)
    root.protocol("WM_DELETE_WINDOW", lambda: status.set("Enter a key and select Verify and Run."))
    root.after_idle(entry.focus_force)
    try:
        root.mainloop()
        return key
    finally:
        root.destroy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm-free-no-billing", action="store_true")
    parser.add_argument("--output", type=Path, default=ROOT / "results/gemini-free")
    parser.add_argument("--maven", type=Path)
    parser.add_argument("--repos", type=Path, default=WORK / "batch-repos")
    args = parser.parse_args()
    if not args.confirm_free_no_billing:
        parser.error("Confirm the key belongs to a Free-tier project with no linked billing")
    tools = sorted((WORK / "tools").glob("apache-maven-*/bin/mvn.cmd"))
    maven = args.maven or (tools[-1] if tools else None)
    if not maven or not maven.is_file():
        parser.error("Supply the local Maven executable")
    if os.name == "nt" and "JAVA_HOME" in os.environ:
        os.environ["PATH"] = os.pathsep.join((str(Path(os.environ["JAVA_HOME"]) / "bin"), os.environ["PATH"]))
    receipt = args.output / "preflight.json"
    if receipt.exists():
        preflight = read_json(receipt)
        quota = {"rpm": RPM, "tpm": TPM, "rpd": RPD}
        if (preflight.get("status") != "pass"
                or preflight.get("quota_from_ai_studio") != quota
                or preflight.get("model") != gemini_preflight.MODEL):
            parser.error("The saved preflight differs from the current Free-tier configuration")
        print("Reusing the verified preflight. Enter the same Free-tier key.", flush=True)
    try:
        key = ask_key()
    except tk.TclError:
        parser.exit(1, "The GUI could not open. Launch from your Windows desktop session.\n")
    if not key or not key.strip():
        parser.exit(1, "Credential entry cancelled. No requests sent.\n")
    key = key.strip()
    if not receipt.exists():
        gemini_preflight.main([
            "--rpm", str(RPM), "--tpm", str(TPM), "--rpd", str(RPD),
            "--confirm-free-no-billing", "--output", str(receipt),
        ], api_key=key)
    # Reserve prior attempts from the last 24 hours across restarts.
    preflight = read_json(receipt)
    now = datetime.now(timezone.utc)
    recent = 0
    if (now - datetime.fromisoformat(preflight["checked_at_utc"])).total_seconds() < 86400:
        recent = preflight["attempts_used"]
    for path in (args.output / "sessions").glob("*.json"):
        session = read_json(path)
        age = (now - datetime.fromisoformat(session["started_at_utc"])).total_seconds()
        if age < 86400 + session.get("active_wall_seconds", 0):
            recent += session["api_attempts_started"]
    # Account for checkpointed calls even if an earlier Windows process stopped
    # before its session summary was flushed.
    response_counts = 0
    for path in (args.output / "checkpoints").glob("*/*.response.json"):
        if now.timestamp() - path.stat().st_mtime < 86400:
            response = read_json(path)
            response_counts += len(response["attempts"]) + len(response.get("earlier_collection_attempts", []))
    for path in (args.output / "checkpoints").glob("*/*.pending.json"):
        if (now.timestamp() - path.stat().st_mtime < 86400
                and not path.with_name(path.name.replace(".pending.", ".response.")).exists()):
            response_counts += len(read_json(path)["attempts"])
    preflight_allowance = (preflight["attempts_used"]
                           if (now - datetime.fromisoformat(preflight["checked_at_utc"])).total_seconds() < 86400
                           else 0)
    budget = RPD - max(recent, preflight_allowance + response_counts)
    if budget <= 0:
        print("The rolling request allowance is exhausted. Resuming automatically in 24 hours.", flush=True)
        time.sleep(86_400)
        budget = RPD
    pauses = 0
    # The runner persists each answered context before candidate compilation.
    while True:
        status = run.main([
            "--provider", "gemini", "--model", gemini_preflight.MODEL,
            "--dataset", str(gemini_preflight.DATASET), "--output", str(args.output),
            "--repos", str(args.repos), "--maven", str(maven),
            "--cache", str(WORK / "m2"), "--gemini-preflight", str(receipt),
            "--request-budget", str(budget),
        ], api_key=key)
        if status == "complete":
            finalize_live.publish(args.output.resolve())
            return
        if status not in {"http_429", "retry_after", "request_budget"}:
            parser.exit(1, f"Collection paused ({status}). Completed checkpoints are available.\n")
        session = read_json(max((args.output / "sessions").glob("*.json")))
        budget -= session["api_attempts_started"]
        pauses += 1
        retry_at = session.get("wait_until_utc")
        server_delay = ((datetime.fromisoformat(retry_at) - datetime.now(timezone.utc)).total_seconds()
                        if retry_at else 0)
        # Four successive quota pauses or exhaustion trigger a conservative full-day wait.
        if budget <= 0 or pauses >= 4:
            delay = max(86_400, server_delay)
            budget = RPD
            pauses = 0
        else:
            delay = max(server_delay, min(300, 60 * pauses))
        print(f"Quota pause. Resuming automatically in {round(delay)} seconds.", flush=True)
        time.sleep(delay)


if __name__ == "__main__":
    main()
