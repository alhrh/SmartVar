# No-charge Gemini run

On Windows, run `python gemini_gui.py --confirm-free-no-billing` after setting JAVA_HOME and verifying the project tier. Select Paste from Clipboard or type the key in the desktop dialog. The key is masked by default. Use Show key to inspect it, then select Verify and Run. Blank submissions leave the dialog open. Surrounding whitespace is trimmed, and Gemini verifies the submitted key. The launcher keeps the submitted key in the Python process. The launcher uses 15 RPM, 250,000 TPM and 500 RPD, runs preflight, continues with the full cohort on success, and publishes the evaluation and materials only when all 600 strategy records exist.

1. In [Google AI Studio Projects](https://aistudio.google.com/projects), confirm the project is on Free tier and has no linked billing. Keep it on that tier throughout the run.
2. Create a key for that project on the [API Keys page](https://aistudio.google.com/api-keys). Use the hidden prompt in a local terminal. Keep the key out of chat, command arguments, transcripts, and project files.
3. Look up the active `gemini-3.1-flash-lite` RPM, input TPM and RPD for the same project on the [Rate limits page](https://aistudio.google.com/rate-limit). Replace the uppercase placeholders with the displayed numbers.

```powershell
python gemini_preflight.py --rpm RPM --tpm TPM --rpd RPD --confirm-free-no-billing
```

The helper makes up to two generation attempts on the longest C3 prompt by UTF-8 length. A successful receipt contains the model, quota numbers from AI Studio, and provider-reported token usage. The generation verifies access and schema. The project tier and quotas come from the operator's authenticated AI Studio view. The receipt contains no key.

For collection, open the same workspace and set up the JDK and Maven as described in REPLICATION.md. Use the key from the same Free-tier project. Set `DAILY_REMAINING` below to the available attempts you are allocating to SmartVar today, accounting for the preflight and any other project use. The session budget counts retries and failed requests. Use one collector per output directory.

```powershell
python run.py --provider gemini --model gemini-3.1-flash-lite --prompt-key `
  --gemini-preflight results/gemini-preflight.json `
  --dataset datasets/real_build_verified.json --repos .smartvar/batch-repos `
  --output results/gemini-free --request-budget DAILY_REMAINING `
  --maven '.smartvar/tools/apache-maven-3.10.2/bin/mvn.cmd' --cache '.smartvar/m2'
python evaluate.py results/gemini-free --out results/gemini-free-evaluation
```

The runner spaces calls conservatively based on the recorded RPM, TPM and preflight input usage. It pauses on HTTP 429 and honors a valid Retry-After header. If Gemini supplies no header, check the actual quota and wait for the appropriate reset before restarting. Reuse the output directory and identical experimental settings. The operational request budget and pacing interval can change between sessions. The model and cohort are fixed for a comparison.

Strategy token and latency metrics in replay columns sum the context calls reached by that strategy, including its attempt series within the completed request episode. Quota-paused episodes and operational pacing appear in measured collection totals. Validation timing counts each reached candidate once per case and strategy. Replayed model-plus-validation time estimates sequential execution from these components. Session records measure active wall time for the full shared collection CLI, including validation and pacing. The elapsed time between separate quota sessions falls outside active time. This replay design supplies no independently timed end-to-end deployment runs for individual policies.

## Ollama fallback after approval

Use this route if Gemini cannot verify access or its quota schedule is unsuitable. Installation and downloads require user approval. The local 3B model is listed at approximately 1.9 GB. On the 6 GiB GPU, begin with `qwen2.5-coder:3b` and verify GPU use and performance locally. [Ollama model library](https://ollama.com/library/qwen2.5-coder)

After approval, install Ollama and pull the model. Create an Ollama Modelfile with these two lines and use it to create a pinned local model name, for example `smartvar-qwen-coder`. [Ollama context configuration](https://docs.ollama.com/api/openai-compatibility#setting-the-local-context-size)

```text
FROM qwen2.5-coder:3b
PARAMETER num_ctx 16384
```

Verify the largest C3 prompt is processed without truncation and yields the expected JSON fields and usage metadata. Run a small latency pilot before the full cohort. Use a fresh run directory with `--provider ollama --model smartvar-qwen-coder`. Keep the full comparison on a single provider/model configuration.
