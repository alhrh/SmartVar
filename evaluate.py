"""Summarize SmartVar results and export reproducible CSV and HTML charts."""
import argparse
from collections import Counter, defaultdict
import csv
from html import escape
import re
from statistics import mean

from smartvar import ROOT, read_json, write_json


def subtokens(name):
    words = re.split("[^A-Za-z0-9]+", name)
    return Counter(part.lower() for word in words for part in
                   re.findall(r"[A-Z]+(?=[A-Z][a-z]|[0-9]|$)|[A-Z]?[a-z]+|[0-9]+|[A-Z]", word))


def subtoken_f1(prediction, reference):
    predicted, target = subtokens(prediction or ""), subtokens(reference)
    size = sum(predicted.values()) + sum(target.values())
    return 2 * sum((predicted & target).values()) / size if size else 0.0


def summarize(rows, fixture=False):
    accepted = [row for row in rows if row["outcome"] == "accepted"]
    exact = sum(row["selected"] == row["reference"] for row in rows)
    attempts = [attempt for row in rows for level in row["trace"] for attempt in level["attempts"]]
    checks = [check for row in rows for check in
              {c["name"]: c for level in row["trace"] for c in level["candidates"]}.values()]
    compiled = [check for check in checks if check["state"] in ("pass", "fail")]
    distribution = Counter(row["selected_context"] for row in accepted)
    row_count = len(rows)
    return dict(
        cases=row_count, exact_match=exact / row_count,
        exact_match_among_accepted=exact / len(accepted) if accepted else None,
        top3_accuracy=sum(row["reference"] in row["ranked"] for row in rows) / row_count,
        subtoken_f1=mean(subtoken_f1(row["selected"], row["reference"]) for row in rows),
        coverage=len(accepted) / row_count,
        abstention_rate=sum(row["outcome"] == "abstained" for row in rows) / row_count,
        error_rate=sum(row["outcome"] == "error" for row in rows) / row_count,
        candidate_compile_success=(sum(c["state"] == "pass" for c in compiled) / len(compiled)
                                   if compiled else None),
        candidate_compile_attempts=len(compiled), candidate_checks=len(checks),
        cases_with_compile_valid_selection=len(accepted) / row_count,
        selected_C1=distribution["C1"], selected_C2=distribution["C2"],
        selected_C3=distribution["C3"],
        replay_context_requests=sum(len(row["trace"]) for row in rows),
        replay_http_attempts=len(attempts),
        replay_http_errors=sum("error" in attempt for attempt in attempts),
        replay_mean_model_seconds=(None if fixture else
                                   mean(sum(l["seconds"] for l in row["trace"]) for row in rows)),
        replay_mean_validation_seconds=mean(row["replay_validation_seconds"] for row in rows),
        replay_mean_model_plus_validation_seconds=(None if fixture else mean(
            sum(l["seconds"] for l in row["trace"]) + row["replay_validation_seconds"] for row in rows)),
        **{f"replay_{k}": v for k, v in token_totals(attempts).items()},
    )


def token_totals(attempts):
    metrics = {}
    for key in ("input", "output", "thought", "total"):
        known = [a["usage"][key] for a in attempts if type(a.get("usage", {}).get(key)) is int]
        metrics[f"reported_{key}_tokens"] = sum(known) if known else None
        metrics[f"attempts_with_{key}_tokens"] = len(known)
    return metrics


def measured_collection(run, measured):
    attempts = []
    levels = 0
    responses = list(run.glob("checkpoints/*/*.response.json"))
    for path in responses:
        response = read_json(path)
        attempts += response.get("earlier_collection_attempts", []) + response["attempts"]
        levels += 1
    for path in run.glob("checkpoints/*/*.pending.json"):
        level = path.name.split(".", 1)[0]
        if not path.with_name(f"{level}.response.json").exists():
            attempts += read_json(path)["attempts"]
    if not responses and not attempts:
        attempts = [a for level in measured.values() for a in level["attempts"]]
        levels = len(measured)
    sessions = [read_json(path) for path in run.glob("sessions/*.json")]
    return {"response_checkpoints": levels, "logged_http_attempts": len(attempts),
            "http_attempts_started_in_logged_sessions": (sum(s["api_attempts_started"] for s in sessions)
                                                        if sessions else None),
            "active_wall_seconds": (sum(s["active_wall_seconds"] for s in sessions)
                                    if sessions else None),
            "cli_wall_seconds": (sum(s["cli_wall_seconds"] for s in sessions)
                                 if sessions and all("cli_wall_seconds" in s for s in sessions) else None),
            "pacing_seconds": sum(s["pacing_seconds"] for s in sessions) if sessions else None,
            "http_429_responses": sum(a.get("status") == 429 for a in attempts),
            **token_totals(attempts)}


def report(run, out):
    manifest = read_json(run / "manifest.json")
    rows = read_json(run / "results.json")
    groups = defaultdict(list)
    for row in rows:
        groups[row["kind"], row["mode"]].append(row)
    fixture = manifest["provider"] == "fixture"
    table = [{"kind": kind, "mode": mode, **summarize(group, fixture)}
             for (kind, mode), group in groups.items()]
    measured = {}
    for row in rows:
        for level in row["trace"]:
            measured[row["id"], level["level"]] = level
    summary = {"manifest": manifest, "completed_cases": len({r["id"] for r in rows}),
               "planned_cases": len(manifest["ids"]), "metrics": table,
               "strategy_cost_basis": "Replay over reached contexts; excludes quota-paused episodes and pacing",
               "observed_run": measured_collection(run, measured)}
    by_case = defaultdict(dict)
    for row in rows:
        by_case[row["kind"], row["source"], row["id"]][row["mode"]] = row
    paired = defaultdict(list)
    for (kind, source, _), modes in by_case.items():
        adaptive = modes["adaptive"]
        for mode, comparator in modes.items():
            if mode != "adaptive":
                exact_delta = int(adaptive["selected"] == adaptive["reference"]) - int(
                    comparator["selected"] == comparator["reference"])
                coverage_delta = int(bool(adaptive["selected"])) - int(bool(comparator["selected"]))
                paired[kind, source, mode].append((exact_delta, coverage_delta))
    summary["paired_deltas_by_source"] = [
        {"kind": kind, "source": source, "comparator": mode, "cases": len(values),
         "adaptive_minus_comparator_exact_match": mean(v[0] for v in values),
         "adaptive_minus_comparator_coverage": mean(v[1] for v in values)}
        for (kind, source, mode), values in paired.items()
    ]
    write_json(out / "metrics.json", summary)
    with (out / "metrics.csv").open("w", newline="", encoding="utf-8") as handle:
        if table:
            writer = csv.DictWriter(handle, fieldnames=list(table[0]))
            writer.writeheader()
            writer.writerows(table)
    heading = "Scripted fixture run" if fixture else f'{manifest["provider"]} / {manifest["model"]}'
    labels = {"exact_match": "Exact match", "top3_accuracy": "Top-3 accuracy", "coverage": "Coverage"}
    chart = ['<!doctype html><html lang="en"><meta charset="utf-8"><title>SmartVar results</title>',
             '<style>body{font:16px system-ui;max-width:960px;margin:3rem auto;padding:0 1rem}'
             'section{margin:1.5rem 0}label{display:block;margin:.5rem 0}'
             'meter{width:min(60%,32rem);margin:0 .75rem;vertical-align:middle}</style>',
             f'<h1>{escape(heading)}</h1><p>{summary["completed_cases"]} of {summary["planned_cases"]} cases</p>']
    for row in table:
        chart.append(f'<section><h2>{escape(row["kind"])} / {escape(row["mode"])}</h2>')
        for key, label in labels.items():
            value = row[key]
            chart.append(f'<label>{label}<meter min="0" max="1" value="{value}">{value}</meter>'
                         f'{value:.1%}</label>')
        chart.append("<h3>Context selected</h3>")
        for level in ("C1", "C2", "C3"):
            count = row[f"selected_{level}"]
            chart.append(f'<label>{level}<meter min="0" max="{row["cases"]}" value="{count}">'
                         f'{count}</meter>{count} of {row["cases"]}</label>')
        chart.append("</section>")
    (out / "chart.html").write_text("\n".join(chart) + "</html>\n", encoding="utf-8")
    print(f"Wrote metrics for {len(rows)} case-strategy records")


def main():
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "results/evaluation")
    args = parser.parse_args()
    report(args.run, args.out)


if __name__ == "__main__":
    main()
