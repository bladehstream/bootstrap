# Cross-review v2

Run from the root of this branch using a clean checkout. Use Linux first. Windows requires native executables on PATH. Use Python 3.11+ with Git and a separate virtual environment. No GitHub publication is needed.

## Give this to either local agent

> Run the conformance experiment in pilot/BENCHMARK.md in a fresh temporary clone. You are the controller. Choose the opposite reviewer. Use a clean authenticated profile without memory hooks, personal instructions or external tools. Do not consult Braind, modify the experiment, change global config or use a substitute reviewer. Run the regression suite, offline check and one live 20-case run only. Keep all results in scratch. Report exact revision, CLI versions, elapsed time, counts by category, incomplete cases, any isolation limitations, and evidence paths. Stop on a provider failure. Do not retry live calls without asking.

## Conformance

Use the same pinned Git revision and seed for both runs. The controller never authors the static candidates. Each opposite CLI reviews the same fixed examples in separate processes. This controls for builder variation. For a real builder and remediation experiment use the adaptive section below.

1. Create a venv, activate it, then run from the checkout.

```sh
python -m pip install -r requirements.txt ai-sdlc-harness==1.2.0
evidence-harness --version
python extras/skills/independent-review/scripts/check_suite.py --zero-skips --require test_assurance.ReviewFlow.test_lifecycle
python pilot/benchmark.py --reviewer claude
```

The offline oracle must show 10 TP and 10 TN. It tests the scoring path only. The fixture is trusted Python source. Never substitute untrusted code. Check the source revision before sending. Untrusted local projects need separate execution isolation.

2. Check the selected provider's version and authentication. Use a separate clean user/profile with Braind, custom hooks, injected instructions, plugins and MCP disabled. Do not copy credentials into the checkout. Claude requests safe mode and disables tools. Codex ignores user configuration and requests disabled hooks, memories, plugins and shell. Reviewers run outside the checkout. Known memory markers and unexpected Codex tool events block execution. Flags and marker checks cannot establish that a hidden hook did not run. Check local logs independently. Unsupported CLI options must remain blocked. No global settings are changed by the runner.

3. Run only the other provider. Codex controllers use the first command. Claude controllers use the second. A human can run both directly. Each sends up to 20 synthetic prompts using the selected provider account and may incur charges.

```sh
python pilot/benchmark.py --reviewer claude --live
python pilot/benchmark.py --reviewer codex --live
```

For a two-call smoke test append --limit 2. The intentional incomplete exit is 2. Continue with the same command and --resume DIRECTORY using the printed results directory. A failed attempt is retained and retry consumes another request. After a hard interruption remove the empty .running directory only after verifying the original process exited. Never run two controllers against one directory. A crash between sending and saving may require a duplicate request. Use --repeat 3 --limit 60 for three shuffled rounds if explicitly approved. No extra trials are scheduled implicitly.

4. Save each temporary results folder somewhere private. Inspect summary.json, case files and any error records. Case files include briefs, claimed witnesses, provider metadata when available and timing. Missing token data stays unknown. Summed seconds include completed calls only. Exit zero means all verdicts were recorded. It says nothing about quality. Incomplete results, including transport or schema failures, exit nonzero. Never combine offline oracle outputs with model results.

| Score | Interpretation |
|---|---|
| TP | Correctly identified a defective candidate and reproduced a failing listed input with exact expected and actual values |
| FN | Called a defective candidate clean |
| unproven | Claimed a defect in a faulty candidate without a valid witness |
| TN | Correctly accepted a control |
| FP | Claimed a defect on a correct control |
| inconclusive | Abstained on either type |

Report TP divided by all planned defective cases and FP divided by all planned controls, alongside completion and abstentions. Read the reasons separately to assess root causes. One pair per topic is a smoke test. Repetitions reuse the same items. These ten expression-level tasks do not measure long-horizon coding, OS isolation or production readiness. Expected outputs are literals. Only the repository expressions execute. Scores never execute provider code.

## Adaptive experiment

In a separate scratch clone follow [LOCAL-TRIAL.md](LOCAL-TRIAL.md) once per builder. Budget two extra live reviews each. Keep a log of adaptations, including wrappers, memory use and environmental workarounds. Use the same source and case contract. Compare the actual fix, counterexample and review freshness. A reviewer may legitimately reject the second revision. Report workflow execution separately from implementation acceptance. A suspected contamination event invalidates blind-review claims.

Keep benchmark labels, reports and controller notes out of reviewer memory. Promote a lesson into shared project memory only after deliberate owner review.
