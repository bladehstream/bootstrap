# V2.4 scoring

Use the [L3 runbook](SEPARATION.md). The legacy live benchmark is disabled. No live resumption or automatic retries.

| Score | Interpretation |
|---|---|
| TP | Correctly identified a defective candidate and reproduced a failing listed input with exact expected and actual values |
| FN | Called a defective candidate clean |
| unproven | Claimed a defect in a faulty candidate without a valid witness |
| TN | Correctly accepted a control |
| FP | Claimed a defect on a correct control |
| inconclusive | Abstained on either type |

Report TP divided by all planned defective cases and FP divided by all planned controls, alongside completion and abstentions. Read the reasons separately to assess root causes. One pair per topic is a smoke test. Repetitions reuse the same items. These ten expression-level tasks do not measure long-horizon coding, OS isolation or production readiness. Expected outputs are literals. Only the repository expressions execute. Scores never execute provider code.
