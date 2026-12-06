# SmartVar live experiment with gemini-3.1-flash-lite

## Results on 120 real Java cases

| Strategy | Exact match | Top-3 | Subtoken F1 | Coverage | Abstention | Error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fixed_C1 | 14.2% | 34.2% | 33.9% | 100.0% | 0.0% | 0.0% |
| fixed_C2 | 32.5% | 51.7% | 49.9% | 100.0% | 0.0% | 0.0% |
| fixed_C3 | 31.7% | 55.8% | 52.9% | 100.0% | 0.0% | 0.0% |
| adaptive | 14.2% | 35.8% | 33.5% | 99.2% | 0.8% | 0.0% |
| adaptive_no_evidence | 14.2% | 34.2% | 33.9% | 100.0% | 0.0% | 0.0% |

## Costs for each strategy

| Strategy | Contexts reached | Reported replay tokens | Attempts with token counts | Replay mean seconds |
| --- | ---: | ---: | ---: | ---: |
| fixed_C1 | 120 | 24,239 | 120/126 | 341.50 |
| fixed_C2 | 120 | 39,947 | 120/120 | 335.19 |
| fixed_C3 | 120 | 210,409 | 120/129 | 348.33 |
| adaptive | 125 | 26,435 | 125/131 | 353.14 |
| adaptive_no_evidence | 120 | 24,239 | 120/126 | 341.50 |

Replay includes the context requests each strategy reached and the validation of distinct candidates on those contexts. Reported token totals sum available provider counts. Strategy latency is estimated from recorded request and validation times.

## Observed shared collection

Observed shared collection logged 375 HTTP attempts and 0 HTTP 429 responses. Provider token totals were available for 360 attempts. The aggregate of available totals was 274595. The sum of measured CLI session durations was 5439.4937 seconds.

Each repository contributed 24 cases. The comparison shares one recorded outcome per case and context. Reference identifiers provide a reproducible accuracy target, and candidate compilation checks Java acceptance. Model access errors and abstentions remain in the evaluation denominators.
