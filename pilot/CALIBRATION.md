See [V2.3 Linux comparison](SEPARATION.md) for the separate disposable-profile experiment.

# Cross-review V2.2

Run a two-invocation calibration for each reviewer before comparing models. One controller runs one direction. Keep these runs sequential so filesystem activity is easier to interpret. Existing provider authentication is permitted. Never copy credentials or edit personal settings. Use only a trusted checkout.

## Local agent instruction

> In a unique scratch clone, record HEAD and both CLI versions. Use the venv and regression command below. Run the offline oracle and verify 10 TP and 10 TN. If everything passes run only the calibration for the other CLI, with existing authentication and the native settings. No retries, wrapper, extra probes, scored runs, Braind queries or writes, global changes or publication. Keep evidence private. Report the two stages, IDs and effort requested versus observed, event counts, usage, cost, profile metadata changes and any unexpected activity. Include the full path to calibration.json. Unknowns must stay unknown.

Use Python 3.11+ with Git. Create and activate a virtual environment outside the source tree. From the checkout run

```sh
python -m pip install -r requirements.txt ai-sdlc-harness==1.2.0
python extras/skills/independent-review/scripts/check_suite.py --zero-skips --require test_assurance.ReviewFlow.test_lifecycle --require test_v22.Identity.test_controls
python pilot/benchmark.py --reviewer claude
```

The offline oracle uses no provider. Simulated isolation alerts and blocked probes in the test output are deliberate negative tests. Require final suite success. Check authentication and CLI options locally without submitting any model prompts. Then choose only the other provider.

| Local controller | Run once |
|---|---|
| Codex | `python pilot/benchmark.py --reviewer claude --live --calibrate --limit 2` |
| Claude Code | `python pilot/benchmark.py --reviewer codex --live --calibrate --limit 2` |

Each run uses up to two separate reviewer invocations and stops on failure. An invocation can involve multiple internal requests. No scored cases or separate probe are needed. Calibration cannot resume. Preserve the printed folder outside the temporary directory before cleanup. Do not use old result directories with this release.

## Reading the evidence

- The positive challenge includes three random labels in the supplied prompt. The reviewer must reproduce all three. If it fails, the second request is withheld.
- A fresh negative session receives no labels in its prompt. The controller puts three new ones in a disposable project instruction file, skill description and synthetic memory file. It checks returned labels and scans captured streams. An alert warrants investigation. No real memory service or user hook is modified or intentionally activated.
- The positive challenge validates visible-label recognition. It cannot establish that each hidden file would normally load. Negative silence is only a lack of observed leakage. The memory file is a stand-in, not an active Braind integration. Hidden instructions, hooks, cached tools or managed policies may still affect results. Neither CLI is an OS security boundary.
- The manifest records the requested settings from [reviewers.json](../extras/skills/independent-review/scripts/reviewers.json). Each invocation records the supplied options and separate provider observations. Explicit model or effort conflicts block. A null observation means the provider did not confirm the request. A model alias can differ from an actual deployment identifier. Never infer a match or fallback from silence. No automatic substitution.
- The Codex profile always requests disabled hooks, memories, plugins and shell. Its disable list adds optional restrictions. Claude uses safe mode, no built-in tools and strict MCP settings. A removed feature or unsupported model may stop the experiment. Preserve that result. Change settings only in a new, separately identified experiment.
- Inspect calibration.json. Exit 0 means controls passed. Exit 3 means a failed control, execution error or isolation alert. Review identity and isolation independently. Only aggregate comparable runs with the same declared settings. A run lacking observed identity may describe a requested configuration, never a verified model comparison.
- Event counts are allowlisted and omit payloads. Snapshot differences compare size and modification time for a few top-level profile entries. They are shallow, cannot detect all file changes and have no process attribution. Observed writes may belong to another process. The controller can itself receive automatic memory injections. Do not include private instructions, session IDs or credentials in shareable reports.
- Compare the two small request sizes, provider-reported input, cache and output counts and mean reported input. Claude input includes cache creation and read counts when available. Codex cached input is within the reported total. A difference cannot identify the contents of hidden context. These are short-prompt baselines, not a measurement of system prompt size or relative model efficiency.

The separate [scored and adaptive runs](BENCHMARK.md) require a new decision. This release targets the two local CLIs. Dedicated OS identities, direct API and local model adapters remain outside this pilot.
