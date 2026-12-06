# Report, presentation, and demonstration

## Report draft

**Research question.** How does escalating Java context when the available evidence is insufficient affect variable name agreement, coverage, and inference cost compared with fixed context levels?

**Method.** Use the pinned Java repositories and the declaration-to-use masking protocol in METHODS.md. Compare the three fixed conditions with adaptive selection and the evidence-grounding ablation. For the main result table report the corpus, case count, exact match, top-3 accuracy, subtoken F1, coverage, abstention, candidate compilation, and error rates. Use a second table for selected contexts, reported token totals and latency. Include a dataset flow table that distinguishes provenance, scope checks, masked compilations and probe compilations.

**Current evidence.** All 120 real-source cases passed pinned provenance, scope round-trip, and leakage checks. Both Maven compilation variants regenerated a primary class for every case. Each repository batch contained 24 independent local edits. Nine cases additionally passed two isolated Maven invocations. The student cohort is empty, and the 150 authored synthetic sources passed javac.

The 12-case scripted synthetic run exercised all 60 case-strategy records. Adaptive used C2 in all 12 cases and the evidence ablation used C1 in all 12. The one-case jsoup fixture exercised real-project candidate compilation. Three scripted candidates compiled. Adaptive abstained because its scripted evidence did not occur in the real contexts. The checkpoint repair exercise recovered the decision without repeating a request. Use the generated dataset inventory and per-case receipts for preparation claims. The scripted fixture demonstrates software behavior. Historical Gemini pilots used the earlier runner, whose fixed conditions could select invalid candidates and whose outputs lack the current controlled protocol. Put any future comparative accuracy or efficiency conclusions after a live controlled run with a frozen manifest.

## Presentation outline

1. Introduce variable name recommendation with one Java local and its uses.
2. Show C1, C2, and C3 for the same masked case from the verified dataset.
3. Walk through pinned provenance and the independent mask and rename compilations.
4. Show the adaptive decision path and what the evidence ablation changes.
5. Present the dataset flow and completed comparisons with their actual denominators.
6. Close with scope limits, possible memorization, and how an acceptable alternative name can differ from the mined label.

## Live demo

1. Open one case in `datasets/real_scope_verified.json`. Show its source link, commit, path, and declaration line. Copy only a masked context to the panel used for modeling.
2. Open the case's receipt under results/builds or results/batch-builds. Identify the regenerated class for each variant and whether the build was isolated or batched. A baseline receipt is useful to explain dependency setup separately.
3. Run the local fixture command in REPLICATION.md and open its chart. In the fixture, C1 deliberately returns an evidence excerpt absent from its input. Adaptive escalates to C2. The evidence ablation accepts the viable C1 candidate.
4. Run the same command again to demonstrate checkpoint reuse.
5. If an authorized live model and cached environment are available, use a fresh output folder with `--limit 1` and identify the run as a live demonstration.
