# SmartVar live experiment with gemini-3.1-flash-lite - presentation

## 1. Research question

Does context escalation change naming accuracy, coverage, or cost compared with fixed Java contexts?

## 2. Experimental design

120 Java locals across five pinned repositories. One shared outcome at each of C1, C2, and C3 per local. Five paired strategies with the same candidate validation.

## 3. Naming outcomes

| Strategy | Exact match | Top-3 | Subtoken F1 | Coverage | Abstention | Error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fixed_C1 | 14.2% | 34.2% | 33.9% | 100.0% | 0.0% | 0.0% |
| fixed_C2 | 32.5% | 51.7% | 49.9% | 100.0% | 0.0% | 0.0% |
| fixed_C3 | 31.7% | 55.8% | 52.9% | 100.0% | 0.0% | 0.0% |
| adaptive | 14.2% | 35.8% | 33.5% | 99.2% | 0.8% | 0.0% |
| adaptive_no_evidence | 14.2% | 34.2% | 33.9% | 100.0% | 0.0% | 0.0% |

## 4. Context and cost

| Strategy | Contexts reached | Reported replay tokens | Attempts with token counts | Replay mean seconds |
| --- | ---: | ---: | ---: | ---: |
| fixed_C1 | 120 | 24,239 | 120/126 | 341.50 |
| fixed_C2 | 120 | 39,947 | 120/120 | 335.19 |
| fixed_C3 | 120 | 210,409 | 120/129 | 348.33 |
| adaptive | 125 | 26,435 | 125/131 | 353.14 |
| adaptive_no_evidence | 120 | 24,239 | 120/126 | 341.50 |

Observed shared collection logged 375 HTTP attempts and 0 HTTP 429 responses. Provider token totals were available for 360 attempts. The aggregate of available totals was 274595. The sum of measured CLI session durations was 5439.4937 seconds.

## 5. Demonstration and interpretation

Show one saved case trace, its accepted candidate build receipt, and where the evidence gate and its ablation stop. Use the context chart to compare policy behavior. State that strategy costs were replayed.
