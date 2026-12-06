# Research methods

## Dataset and scope

The frozen sample has 120 Java locals from five pinned Git repositories, 24 per repository and one case per source file. The draft selection used a seeded shuffle of historical candidate TSVs. The archived JFreeChart candidate pool was partial. Retain the original IDs and report all exclusions and denominators. Student submissions require independent provenance and authorization. The 150 authored synthetic cases have repeated operation templates and are used for engineering checks.

The adapter supports a single initialized local declaration directly in a method body. It validates the declaration line and original spelling against the pinned Java file. It selects later simple-name references in that method, rejects competing or unsupported scopes, and edits only verified token positions. The replacement policy rejects existing method identifiers conservatively. Nested ordinary blocks are supported. Lambdas, anonymous or local classes, multi-declarator statements, and other unsupported declaration positions are rejected. This eligibility restriction limits generalizability to Java locals outside the sampled scope.

C1 includes lines with the masked declaration or uses. C2 is the enclosing method. C3 is its enclosing type. All prompts use `var1` and omit provenance fields, original source paths, source labels, and the answer. Comment-stripped contexts are checked for case-insensitive exact reference identifiers, including occurrences in retained literals. A second inventory screens underscore and dollar-sign identifier variants. A source round trip checks that reversing the edit reproduces the pinned source bytes. Related names, naming conventions, and model pretraining on open-source code can still expose semantic or memorized clues.

## Controlled comparison

Collect one response per case and context using the same pinned provider model, temperature setting, prompt and response schema. Keep each level request independent of the other level responses. Validate candidate identifiers in ranked order with the same scope checks and compiler in all strategies. The top three validated suggestions at the selected level form the ranked output.

- Fixed C1, C2, and C3 each choose the first level-specific candidate that passes scope and compilation checks.
- Adaptive starts at C1, then tries C2 and C3. It accepts a level when at least one candidate passes the same checks, the reply reports sufficient evidence, and every returned evidence excerpt occurs verbatim in that context.
- The ablation uses the same sequence, sufficiency decision, responses, and candidate checks. It omits the verbatim evidence requirement.
- A reply with no accepted level produces an abstention. A case-strategy record with exclusively unusable levels is an error. The evidence check tests excerpt presence. Semantic relevance still requires human evaluation.

Replay all strategies on the shared level responses to isolate changes due to the selector. Estimate each strategy's model latency and token consumption using the observed calls for levels that the strategy reaches, including retries and retry backoff for latency. Use the observed-run total for actual collection cost. Report missing token fields and avoid interpreting replay latency as a directly observed deployment benchmark.

## Outcomes

Exact match and top-3 accuracy compare to the mined identifier case-sensitively, using all cases in the denominator. Subtoken F1 compares lowercased camel-case, acronym, digit, and delimiter segments as multisets, with zero for missing selections. Report exact match among accepted cases and coverage alongside the all-case rates. Report abstentions separately from errors and report the selected-context distribution for accepted cases. Candidate compile success uses attempted compiler outcomes. Scope-rejected candidates are counted in checks and excluded from that compiler denominator. Compile-valid coverage uses all cases. A compile pass establishes Java acceptance of the edit. The mined identifier gives a reproducible reference, and a blinded human assessment can evaluate correct alternatives.

Report paired adaptive-minus-comparator differences on the same cases by repository. Treat repositories as clusters and report their variability when interpreting aggregate results. Before collection, freeze the model, cohort and decision logic. Keep historical pilot outputs and fixture results out of the main findings.

The live runner records collection session wall time separately from the strategy replay. See NO_CHARGE_EXPERIMENT.md for the exact attribution of quota-paused attempts, retry time, and candidate-validation time.
