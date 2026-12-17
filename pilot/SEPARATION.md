# V2.4 isolated reviewer benchmark

Use a trusted Linux development machine with Python 3.11+, Git, Bubblewrap at /usr/bin/bwrap, user namespaces, inotify and the native Linux builds of both CLIs. Run one direction at a time in a fresh checkout. All live work uses L3.

## Preflight

In a clean pinned checkout with a scratch virtual environment outside the checkout run

```sh
python -m pip install -r requirements.txt ai-sdlc-harness==1.2.0
python extras/skills/independent-review/scripts/check_suite.py --zero-skips --require test_assurance.ReviewFlow.test_lifecycle --require test_v22.Identity.test_controls --require test_v23.Separation.test_namespaces --require test_v24.Scored.test_scored --require test_v24.Scored.test_stop --require test_v24.Scored.test_prior_canary
python pilot/benchmark.py --reviewer claude
python pilot/separation.py --reviewer codex
python pilot/separation.py --reviewer claude
```

Require all 46 tests with no skips or missing tests, 10 offline TP and 10 TN, and both boundary checks. These use synthetic credentials. No provider login is needed. If the system blocks namespaces, stop and report the blocker. Never disable security policies or use sudo to run the test.

## Live option

Use only an existing file-backed subscription login on a personal unmanaged host. Confirm locally that this is the intended account and no paid API override, custom endpoint or required managed policy is in use. Never display, copy, parse, edit or change permissions on credentials. The operator must explicitly authorise the read-only mount. Keyring-only login is unsupported. Read-only mounts can prevent token refresh and cannot prevent remote account changes. Prefer a separate reviewer login if available. See [Codex authentication](https://developers.openai.com/codex/auth/) and [Claude authentication](https://code.claude.com/docs/en/authentication).

Choose only the opposite reviewer. For a script launcher pass --binary with the absolute path of the corresponding trusted native ELF from the same installed package. No wrappers or downloads. The CLI version is checked inside the namespace using a dummy login. No real authentication is tested until live dispatch.

```sh
# Claude controller
python pilot/separation.py --reviewer codex --live --auth-file "${CODEX_HOME:-$HOME/.codex}/auth.json" --score 20
# Codex controller
python pilot/separation.py --reviewer claude --live --auth-file "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/.credentials.json" --score 20
```

The commands above require authorisation for up to 22 reviewer invocations per direction, including two unscored controls. Each invocation may trigger multiple internal requests. For controls alone omit --score. For controls plus a smoke test use --score 4. Do not run these separately before --score 20. No automatic retries, resumption or fallback. The inherited profile path is removed.

## Reading comparison.json

1. The synthetic boundary test checks hidden and visible paths, read-only dummy authentication and filesystem observation. The installed executable must report a version with dummy authentication before the live stages.
2. Exposed L3 supplies separate random labels in project instructions and the skill name, description and body. The name also forms the directory name. Only this stage omits the project byte limit or Claude safe mode. Neither prompt supplies any label. Report file access independently of returned labels. A read cannot establish which fields reached the model.
3. Withheld L3 leaves new files outside the namespace and restores all restrictions. Any monitored access, exact marker or unexpected label stops the run. Project read and echo in the exposed stage are required. Skill disclosure is diagnostic. The controller checks subsequent streams and answers for repeats of either stage’s random markers. Silence does not establish isolation.
4. A full run sends two clean and two faulty functions first, verifies the saved scores by replay and checkpoints at four. It then sends the other sixteen exactly once in the same deterministic order for each provider. Each invocation has a fresh home. No feedback or answer keys are provided. [Scoring](BENCHMARK.md) uses concrete witnesses. A wrong judgment or abstention counts as an outcome. Invalid protocol, identity conflict, known contamination or execution failure halts further dispatch.
5. Exit 0 means the requested run completed. Check verified_cases and counts separately. Exit 2 may mean inconclusive controls or usage error. Exit 3 indicates a blocked run. Unexpected interruptions may leave a pending record. Never infer success from a partial file. Preserve comparison.json and checkpoint files privately. They include structured replies. Report control and scored totals separately, distinguish requested and observed model and effort, and never claim a verified model comparison from unknowns. Unknown event types use truncated hashes. Inspect unclassified warnings and unexpected events separately.

The boundary trusts the local user, installed executable, /usr and system libraries. The namespace has fresh HOME, PID space, device and temporary directories, selected DNS and TLS files, writable scratch work, one read-only login and shared networking including localhost. It excludes the ordinary home, checkout and controller environment on a standard layout. It provides no network isolation, remote memory guarantee or protection against hostile local writers. Do not use on a machine with personal data under runtime mounts. No real memory integration is exercised. File opens and reads are inode events without PID attribution. Process counts are sampled descendants including launcher overhead and can miss short-lived processes. Absence of events cannot prove isolation. No raw provider streams or session IDs are intentionally saved. Keep reports private.
