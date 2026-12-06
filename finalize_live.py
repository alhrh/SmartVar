"""Publish research materials only after the full live Gemini cohort is recorded."""
import argparse
from pathlib import Path

from evaluate import report
from replicate import package
from run import MODES
from smartvar import ROOT, read_json


def publish(run):
    manifest = read_json(run / "manifest.json")
    rows = read_json(run / "results.json")
    dataset = read_json(ROOT / "datasets/real_build_verified.json")
    expected = {(case["id"], mode) for case in dataset for mode in MODES}
    actual = {(row["id"], row["mode"]) for row in rows}
    if (manifest["provider"] != "gemini" or len(dataset) != 120 or expected != actual
            or len(rows) != len(expected) or any(row["kind"] != "real" for row in rows)):
        raise ValueError("Publishing requires all 600 real-case strategy records from the live Gemini run")
    if len(list(run.glob("checkpoints/*/*.response.json"))) != 360:
        raise ValueError("Expected 360 recorded context outcomes")
    out = run / "evaluation"
    report(run, out)
    result = read_json(out / "metrics.json")
    observed = result["observed_run"]
    if not observed["logged_http_attempts"]:
        raise ValueError("The collected records contain no live HTTP attempts")
    title = f'SmartVar live experiment with {manifest["model"]}'
    table = [
        "| Strategy | Exact match | Top-3 | Subtoken F1 | Coverage | Abstention | Error |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    costs = [
        "| Strategy | Contexts reached | Reported replay tokens | Attempts with token counts | Replay mean seconds |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for row in result["metrics"]:
        rates = [row[k] for k in ("exact_match", "top3_accuracy", "subtoken_f1", "coverage",
                                 "abstention_rate", "error_rate")]
        table.append(f'| {row["mode"]} | ' + " | ".join(f"{x:.1%}" for x in rates) + " |")
        token_count = row["replay_reported_total_tokens"]
        tokens = f"{token_count:,}" if token_count is not None else "unreported"
        costs.append(f'| {row["mode"]} | {row["replay_context_requests"]:,} | {tokens} | '
                     f'{row["replay_attempts_with_total_tokens"]}/{row["replay_http_attempts"]} | '
                     f'{row["replay_mean_model_plus_validation_seconds"]:.2f} |')
    collection = (f'Observed shared collection logged {observed["logged_http_attempts"]:,} HTTP attempts '
                  f'and {observed["http_429_responses"]:,} HTTP 429 responses. '
                  f'Provider token totals were available for {observed["attempts_with_total_tokens"]:,} attempts. '
                  f'The aggregate of available totals was {observed["reported_total_tokens"]}. '
                  f'The sum of measured CLI session durations was {observed["cli_wall_seconds"]} seconds.')
    sections = [
        f"# {title}", "", "## Results on 120 real Java cases", "",
        *table, "", "## Costs for each strategy", "", *costs, "",
        "Replay includes the context requests each strategy reached and the validation of distinct candidates "
        "on those contexts. Reported token totals sum available provider counts. "
        "Strategy latency is estimated from recorded request and validation times.", "",
        "## Observed shared collection", "", collection, "",
        "Each repository contributed 24 cases. The comparison shares one recorded outcome per case and context. "
        "Reference identifiers provide a reproducible accuracy target, and candidate compilation checks Java acceptance. "
        "Model access errors and abstentions remain in the evaluation denominators.", "",
    ]
    (out / "research_report.md").write_text("\n".join(sections), encoding="utf-8")
    slides = [
        f"# {title} - presentation", "",
        "## 1. Research question", "",
        "Does context escalation change naming accuracy, coverage, or cost compared with fixed Java contexts?", "",
        "## 2. Experimental design", "",
        "120 Java locals across five pinned repositories. One shared outcome at each of C1, C2, and C3 per local. "
        "Five paired strategies with the same candidate validation.", "",
        "## 3. Naming outcomes", "", *table, "",
        "## 4. Context and cost", "", *costs, "", collection, "",
        "## 5. Demonstration and interpretation", "",
        "Show one saved case trace, its accepted candidate build receipt, and where the evidence gate and its ablation stop. "
        "Use the context chart to compare policy behavior. State that strategy costs were replayed.", "",
    ]
    (out / "presentation.md").write_text("\n".join(slides), encoding="utf-8")
    package(ROOT / "SmartVar_Part3_Replication.zip", live_run=run)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    publish(args.run.resolve())


if __name__ == "__main__":
    main()
