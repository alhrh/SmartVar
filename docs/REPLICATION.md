# Replicate SmartVar Part 3

Use Python 3.10+, Git, a JDK 21 installation, Maven, and JavaParser Core 3.26.3 downloaded as described in the README. Use dedicated writable Git checkouts under `.smartvar/repos`. Keep original repositories and coursework outside these scratch checkouts.

On Windows, put the JDK's actual bin directory first on PATH before running the commands. Here PowerShell found Oracle's Java aliases on PATH, but using the installed JDK directly resolved startup and Unicode argument issues.

```powershell
$env:JAVA_HOME = 'C:/Program Files/Java/jdk-21'
$env:Path = "$env:JAVA_HOME/bin;$env:Path"
python build_real.py
python -m unittest -v test_smartvar
python validate_builds.py --maven 'C:/path/to/apache-maven/bin/mvn.cmd' --cache '.smartvar/m2'
```

Prepare the dedicated checkouts from the remotes and exact revisions in the table below, or clone an existing local checkout and check out the given revision. Maven defaults to offline use with a warm cache. The optional `--online` switch lets Maven populate an authorized writable cache. On other platforms give the Maven executable, such as `/usr/bin/mvn`. Maven 3.10.2 and JDK 21.0.2 were used locally. For a quick compilation check use `--per-repo 1`. Omit it for the full cohort.

| Scratch checkout | GitHub repository | Commit |
| --- | --- | --- |
| commons-lang | apache/commons-lang | `6586fbf3b469afe2092605cb154371dbf795b5e7` |
| commons-io | apache/commons-io | `51360218136749b895c8b0eed696a39d5ecf4f65` |
| jsoup | jhy/jsoup | `d90d57521d931db7bf7ee464a4c0a1a9293db088` |
| gson | google/gson | `e5ab9264f801b68c775091be52fe76fd5b5f7511` |
| jfreechart | jfree/jfreechart | `98d9c90b6e0a1e553a506497daaf64a5704a4413` |

`build_real.py` matches the frozen draft to pinned blobs and regenerates the source and all three contexts. The Java bridge protects the scope of the selected declaration and reverts the mask to check every original byte and the reference count. A build receipt records separate Maven invocations for the mask and a disposable probe rename. Before each invocation the validator removes the expected primary class from the scratch output directory and checks that Maven regenerates it. The source file is restored after each invocation. Reports and scripts use repository working directories and the project's own POM and dependencies. Maven test suites are outside this compilation check.

For an alternative full-cohort compilation check, prepare a second clean set of scratch checkouts and run `python validate_batches.py --repos .smartvar/batch-repos --maven PATH_TO_MAVEN --cache .smartvar/m2`. This builds two variants in each repository, one with every mask and one with every probe rename. It verifies each case's regenerated primary class and writes per-case receipts under `results/batch-builds`. Use `datasets/real_build_verified.json` for the combined cohort. Its `build_evidence` field records whether a case passed isolated invocations or passed the repository batch. Local renames do not change cross-file signatures.

`datasets/real_scope_audit.json` covers the full cohort. `datasets/real_scope_verified.json` contains the scope-reviewed cases, and `datasets/real_build_verified.json` is the full build-verified cohort. `datasets/student.json` is empty. `datasets/synthetic.json` contains the authored benchmark. The input JSON retains only the frozen case IDs and provenance needed to rebuild the contexts. `ExtractReal.java` can scan a new candidate pool. Local build receipts are regenerated under `results/`.

## Local fixture

```powershell
python run.py --provider fixture --model scripted-v2 --dataset datasets/synthetic.json --limit 12 --output results/demo
python evaluate.py results/demo --out results/demo-evaluation
```

The fixture drives the same rank filtering and gates with scripted suggestions. Open the generated `chart.html` locally. To regenerate the original authored dataset into a new file, run `python prepare.py --output benchmark-rebuilt.json`.

## Controlled model run

See [No-charge experiment setup](NO_CHARGE_EXPERIMENT.md) for the Gemini Free-tier quota check, hidden key entry, live preflight, and resumable collection. The same page documents the local Ollama fallback.

The manifest prevents reusing a checkpoint directory across different input datasets, providers or experimental settings. Use one process per output directory and one process per scratch checkout set. Preserve the run manifest, response and candidate checkpoints, session logs, metrics, and build logs needed for audit.

Source context excerpts retain upstream provenance. The package is intended for project replication. Review repository license and notice obligations before redistributing excerpts, particularly the archived draft and generated datasets. Clone exact revisions to obtain the complete upstream source, license and notice history.
