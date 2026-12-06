"""Verify one Gemini generation on an operator-confirmed no-billing project."""
import argparse
from datetime import datetime, timezone
from getpass import getpass
import hashlib
import os
import sys
from pathlib import Path
from types import SimpleNamespace

from run import CollectionPaused, PROMPT, RequestBudget, get_reply
from smartvar import ROOT, read_json, write_json

MODEL = "gemini-3.1-flash-lite"
DATASET = ROOT / "datasets/real_build_verified.json"


def main(argv=None, api_key=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rpm", required=True, type=int, help="Model requests/minute shown in AI Studio")
    parser.add_argument("--tpm", required=True, type=int, help="Model input tokens/minute shown in AI Studio")
    parser.add_argument("--rpd", required=True, type=int, help="Model requests/day shown in AI Studio")
    parser.add_argument("--confirm-free-no-billing", action="store_true")
    parser.add_argument("--output", type=Path, default=ROOT / "results/gemini-preflight.json")
    args = parser.parse_args(argv)
    if not args.confirm_free_no_billing or min(args.rpm, args.tpm, args.rpd) <= 0:
        parser.error("Confirm Free tier with billing disabled and enter positive limits from AI Studio")
    row = max(read_json(DATASET), key=lambda case: len(case["C3"].encode()))
    print(f'{MODEL}, {row["id"]} C3. Up to two preflight attempts. Use the key for the confirmed Free project.')
    if not (api_key or os.environ.get("GEMINI_API_KEY")):
        if not sys.stdin.isatty():
            parser.error("Use a local interactive terminal for hidden key entry")
        key = getpass("Gemini API key (hidden): ").strip()
        if not key:
            parser.error("No key entered")
        os.environ["GEMINI_API_KEY"] = key
        del key
    client = SimpleNamespace(provider="gemini", model=MODEL, attempts=2, timeout=90, api_key=api_key)
    try:
        result = get_reply(client, row["C3"], "C3", RequestBudget(2))
    except CollectionPaused as pause:
        parser.exit(1, f"Preflight paused ({pause.reason}). No verified receipt written.\n")
    attempt = result["attempts"][-1]
    usage = attempt.get("usage", {})
    if not result["reply"] or type(usage.get("input")) != int or type(usage.get("total")) != int:
        diagnostic = {name: attempt[name] for name in
                      ("status", "http_status", "error", "response_stage", "finish_reason") if name in attempt}
        parser.exit(1, f"No verified receipt. Preflight diagnostic {diagnostic}.\n")
    if usage["input"] > args.tpm:
        parser.exit(1, "The largest test prompt exceeds the Free-tier input-token minute budget.\n")
    record = dict(status="pass", billing="disabled_confirmed_by_operator", model=MODEL,
                  case=row["id"], level="C3", usage=usage, measured_seconds=result["seconds"],
                  attempts_used=len(result["attempts"]),
                  checked_at_utc=datetime.now(timezone.utc).isoformat(),
                  dataset_sha256=hashlib.sha256(DATASET.read_bytes()).hexdigest(),
                  prompt_sha256=hashlib.sha256(PROMPT.encode()).hexdigest(),
                  quota_from_ai_studio=dict(rpm=args.rpm, tpm=args.tpm, rpd=args.rpd))
    write_json(args.output, record)
    print(f"Verified model access and JSON response. Reported input: {usage['input']}; total: {usage['total']}.", flush=True)
    print(f"Recorded AI Studio limits and measured usage in {ascii(str(args.output))}", flush=True)


if __name__ == "__main__":
    main()
