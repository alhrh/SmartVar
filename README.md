# SmartVar

SmartVar is a CCSW325 Software Construction research project on context-aware local variable naming in Java. It evaluates fixed C1, C2 and C3 contexts, adaptive context escalation, and an ablation of the evidence requirement on the same model responses.

## Repository contents

- `datasets/real_build_verified.json` contains 120 pinned Java cases, 24 from each of five repositories. The masks and probe renames compiled in the original Maven projects.
- `datasets/synthetic.json` contains 150 authored engineering cases. The verified student cohort is empty.
- `Rename.java`, `ExtractReal.java`, and `build_real.py` implement scope-aware masking and provenance checks.
- `validate_builds.py` and `validate_batches.py` reproduce repository compilation checks.
- `run.py`, `parallel_live.py`, and `recover_validation.py` handle response collection, validation, and recovery. `evaluate.py` generates tables and charts. `finalize_live.py` requires all 600 strategy records before preparing the live research materials.

The completed experiment records, evaluation metrics, and replication materials are available in the [submission folder](submission/README.md). The repository excludes provider credentials, local checkouts, and compiled dependencies.

## Setup

Use Python 3.10 or later, Git, JDK 21, and Maven. Download JavaParser Core 3.26.3 from Maven Central and save it locally as `javaparser-core.jar`. Verify SHA-256 `a24c4fa7799ffe0c7a9af11d4eecd757098ed4498f86067bf28b46b2bfea1833`. [JavaParser artifact](https://repo.maven.apache.org/maven2/com/github/javaparser/javaparser-core/3.26.3/javaparser-core-3.26.3.jar)

```text
python -m unittest -v test_smartvar test_quota test_parallel_live
python run.py --provider fixture --model scripted-v2 --dataset datasets/synthetic.json --limit 2 --output results/demo
python evaluate.py results/demo --out results/demo-evaluation
```

The fixture uses scripted answers to exercise the software. Follow the [replication runbook](docs/REPLICATION.md) to regenerate upstream sources and local compilation receipts before starting a real run. The [methods](docs/METHODS.md) describe metrics and the paired replay design. The [no-charge runbook](docs/NO_CHARGE_EXPERIMENT.md) describes secure local Gemini credential entry.

See [third-party notices](THIRD_PARTY_NOTICES.md) for the licenses and source attribution that apply to the extracted context excerpts.

## Final submission

The [submission folder](submission/README.md) contains the completed report, presentation, offline demo ([HTML](submission/SmartVar_Demo.html) and [PDF](submission/SmartVar_Demo.pdf)), results, and corrected replication package.
