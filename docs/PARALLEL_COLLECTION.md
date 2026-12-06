# Parallel collection and handoff

The serial launcher is the fallback. The parallel launcher uses the same runner module, manifest, prompt, structured response schema, dataset and five paired policies. It schedules only missing context responses. It retains completed result records and the original candidate-validation checkpoints.

The network pool permits 12 in-flight jobs. A shared limiter spaces request starts by at least 4.1 seconds and honors stricter TPM pacing from the Free-tier receipt. Every HTTP attempt counts against the request budget. A pause stops new dispatches after outstanding starts drain. In-flight responses are saved as they finish. Per-attempt durations exclude time in the queue. Run-wide wall time includes overlapping network, pacing and compiler work, so sums of individual durations may exceed elapsed time.

There is one validation lane per repository, and at most three Maven invocations run at once. Use a dedicated clean copy of each pinned checkout, with the same offline Maven cache and JDK. Each successful candidate build can be reused from an immutable receipt keyed to the source bytes, source path, pinned commit, Maven settings and JDK version. Failed builds are not cached. A cache hit retains the original successful compilation evidence. Strategy validation replay charges the original compile duration instead of assuming the copy is free.

The serial launcher has no cooperative stop flag. Prepare and verify the replacement before relinquishing the running process:

1. Check the current manifest, backed-up checkpoints, and clean alternate checkout set.
2. Launch the parallel program with a fresh `--handoff` directory under `.smartvar` and the same output folder. Use the masked dialog to enter the same Free-tier key. The new process waits for a release marker and uses no API quota in that state.
3. Confirm `ready.json` exists. Observe a saved response checkpoint followed by an in-progress Maven build in the old checkout. Stop the old launcher only in that validation window. This leaves no Gemini request in flight at handoff. A candidate whose validation checkpoint was still being written can be checked again using the saved response.
4. Confirm the old launcher exited and the output snapshots remain readable. Create `release.json` in the handoff directory. The parallel launcher uses the alternate checkout set and saved manifest. Never launch both collectors against the same experiment directory.
5. Inspect new checkpoints and the session summary before interpreting results. The launcher publishes only after all 600 records are saved.

The handoff may require re-entering the credential because the serial process holds it only in memory. The marker files contain no credential.
