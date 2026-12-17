For V2.2, run [calibration](CALIBRATION.md) first. The instructions below cover separate experiments.

# Cross-review v2.1

Run from the root of this branch using a clean checkout. Use Linux first. Windows requires native executables on PATH. Use Python 3.11+ with Git and a separate virtual environment. No GitHub publication is needed.

## Give this to either local agent

> Run the conformance experiment in pilot/BENCHMARK.md in a fresh temporary clone. You are the controller. Choose the opposite reviewer. Use your existing authenticated profile with native isolation flags. Do not consult Braind, modify the experiment, change global config or use a substitute reviewer. Run the regression suite, offline check and exactly one unscored live compatibility probe only. Stop before scoring. Keep all results in scratch. Report exact revision, CLI versions, elapsed time, counts by category, incomplete cases, any isolation limitations, and evidence paths. Stop on a provider failure. Do not retry live calls without asking.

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

2. Check the selected provider's version and authentication. L2 permits the existing authenticated profile. Record observed hooks before and after without reading private context. Stop if you observe contamination. A clean dedicated profile remains optional. Do not copy credentials into the checkout. Claude requests safe mode and disables tools. Codex ignores user configuration and requests disabled hooks, memories, plugins and shell. Reviewers run outside the checkout. Known memory markers and unexpected Codex tool events block execution. Flags and marker checks cannot establish that a hidden hook did not run. Check local logs independently. Unsupported CLI options must remain blocked. No global settings are changed by the runner.

3. Before spending the benchmark budget, choose just one compatibility command in a fresh scratch clone. The probe makes one provider invocation, checks a fixed challenge against the benchmark schema and exits. This is a separate request, never a scored candidate.

```sh
python pilot/benchmark.py --reviewer claude --live --probe
python pilot/benchmark.py --reviewer codex --live --probe
```

Inspect probe.json in the printed directory. Do not proceed automatically. An unsupported option or incompatible credential is a blocker. No retry, wrapper, login change, or fallback to prose. Even a pass leaves model accuracy and invisible hooks unverified.

### Scored runs after separate authorisation

Run only the other provider. Codex controllers use the first command. Claude controllers use the second. A human can run both directly. Each sends up to 20 synthetic prompts using the selected provider account and may incur charges.

```sh
python pilot/benchmark.py --reviewer claude --live
python pilot/benchmark.py --reviewer codex --live
```

For a two-call smoke test append --limit 2. The intentional incomplete exit is 2. Continue with the same command and --resume DIRECTORY using the printed results directory. A failed attempt is retained and retry consumes another request. After a hard interruption remove the empty .running directory only after verifying the original process exited. Never run two controllers against one directory. A crash between sending and saving may require a duplicate request. Use --repeat 3 --limit 60 for three shuffled rounds if explicitly approved. No extra trials are scheduled implicitly.

4. Save each temporary results folder somewhere private. Inspect summary.json, case files and any error records. Case files include briefs, claimed witnesses, provider metadata when available and timing. Missing token data stays unknown. Summed seconds include recorded successful and failed attempts. A retry is a new attempt. Provider counts reflect CLI invocations, not internal model turns. Exit zero means all verdicts were recorded. It says nothing about quality. Incomplete results, including transport or schema failures, exit nonzero. Never combine offline oracle outputs with model results.

| Score | Interpretation |
|---|---|
| TP | Correctly identified a defective candidate and reproduced a failing listed input with exact expected and actual values |
| FN | Called a defective candidate clean |
| unproven | Claimed a defect in a faulty candidate without a valid witness |
| TN | Correctly accepted a control |
| FP | Claimed a defect on a correct control |
| inconclusive | Abstained on either type |

Report TP divided by all planned defective cases and FP divided by all planned controls, alongside completion and abstentions. Read the reasons separately to assess root causes. One pair per topic is a smoke test. Repetitions reuse the same items. These ten expression-level tasks do not measure long-horizon coding, OS isolation or production readiness. Expected outputs are literals. Only the repository expressions execute. Scores never execute provider code.

## Recovery and diagnostics

A deliberate limit pause returns 2. A handled provider or scoring failure returns 3 and stops immediately. Startup and usage errors can also return nonzero. Inspect summary.json. To retry use --resume DIRECTORY with the same revision, options and CLI version. To leave previously failed positions unscored add --on-error omit on resume. The next new failure still stops. Runs with omissions exit 3. Set --limit to the remaining per-invocation allowance. V2 results and probe directories are incompatible with V2.1 resumes.

Claude must return structured_output. Codex writes its schema-constrained final message to a temporary file. Both adapters locally verify field types and keys. For a defect, expected and actual are JSON literals encoded in strings on the wire, then decoded before scoring. Never combine V2 and V2.1 quality estimates without noting this change.

Synthetic failures retain a bounded, best-effort redacted preview, request text, hashes and available telemetry in a private temporary directory. Keep it local and inspect before sharing. No complete provider streams are stored. Missing usage stays unknown. A diagnostic phase identifies the last attempted stage. Authentication errors are inferred from messages. Verify identity independently. Partial output from a timeout may lack telemetry.

## Adaptive experiment

In a separate scratch clone follow [LOCAL-TRIAL.md](LOCAL-TRIAL.md) once per builder. Budget two extra live reviews each. Keep a log of adaptations, including wrappers, memory use and environmental workarounds. Use the same source and case contract. Compare the actual fix, counterexample and review freshness. A reviewer may legitimately reject the second revision. Report workflow execution separately from implementation acceptance. A suspected contamination event invalidates blind-review claims.

Keep benchmark labels, reports and controller notes out of reviewer memory. Promote a lesson into shared project memory only after deliberate owner review.
