# V2.3 reviewer comparison

Use a trusted Linux development machine with Python 3.11+, Git, Bubblewrap at /usr/bin/bwrap, user namespaces, inotify and the native Linux builds of both CLIs. This is an unscored experiment. The installed skill and ordinary benchmark still use [L2](CALIBRATION.md). Never substitute them for a failed L3 test. Run one direction at a time.

## Preflight

In a clean pinned checkout with a scratch virtual environment outside the checkout run

```sh
python -m pip install -r requirements.txt ai-sdlc-harness==1.2.0
python extras/skills/independent-review/scripts/check_suite.py --zero-skips --require test_assurance.ReviewFlow.test_lifecycle --require test_v22.Identity.test_controls --require test_v23.Separation.test_namespaces
python pilot/benchmark.py --reviewer claude
python pilot/separation.py --reviewer codex
python pilot/separation.py --reviewer claude
```

Require all 39 tests with no skips or missing tests, 10 offline TP and 10 TN, and both boundary checks. These use synthetic credentials. No provider login is needed. If the system blocks namespaces, stop and report the blocker. Never disable security policies or use sudo to run the test.

## Live option

Use only an existing file-backed subscription login on a personal unmanaged host. Confirm locally that this is the intended account and no paid API override, custom endpoint or required managed policy is in use. Never display, copy, parse, edit or change permissions on credentials. The operator must explicitly authorise the read-only mount. Keyring-only login is unsupported. Read-only mounts can prevent token refresh and cannot prevent remote account changes. Prefer a separate reviewer login if available. See [Codex authentication](https://developers.openai.com/codex/auth/) and [Claude authentication](https://code.claude.com/docs/en/authentication).

Choose only the opposite reviewer. For a script launcher pass --binary with the absolute path of the corresponding trusted native ELF from the same installed package. No wrappers or downloads. The CLI version is checked inside the namespace using a dummy login. No real authentication is tested until live dispatch.

```sh
# Claude controller
python pilot/separation.py --reviewer codex --live --auth-file "${CODEX_HOME:-$HOME/.codex}/auth.json" --include-l2
# Codex controller
python pilot/separation.py --reviewer claude --live --auth-file "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/.credentials.json" --include-l2
```

Two L3 invocations plus one optional L2 invocation, no automatic retries. Each CLI invocation can make several internal requests. Omit --include-l2 to avoid personal profile exposure. The L2 arm runs with the real inherited environment, normal CLI side effects and possible hook activity. Use it only when explicitly approved. A failed stage stops subsequent calls. Missing echoes in the exposed arm allow collection of the withheld and reference observations but keep the overall result inconclusive.

## Interpretation

1. A synthetic shell check reads both mounted files and checks their absence in a second namespace. It tests read-only authentication with a dummy file. Watchers attach before launch. No personal skill is planted or edited.
2. Exposed L3 mounts random project instructions and a skill description in an otherwise empty work directory. Native discovery is permitted by omitting the Codex project byte override or Claude safe mode only here. Other tool restrictions remain. No labels are in the prompt.
3. Withheld L3 generates fresh files outside the mount set and restores all adapter restrictions. Compare its reported input with the optional inherited L2 reference, which uses the same prompt template, model request and native binary without synthetic files. The exposed stage changes two variables and cannot isolate the effect of a single flag.
4. Exit 0 requires both exposed labels echoed and no withheld signal. Exit 2 means at least one channel lacked sensitivity. Exit 3 means blocked or alerted. Inspect the printed private comparison.json for stage status, actual option names versus base flags, warning categories, event counts, token usage and identity. Unknown model and effort stay unknown. Claude usage keys may include helper models. Conflicts still block conservatively. Never infer fallback or accuracy from these controls.

The boundary trusts the local user, installed executable, /usr and system libraries. The namespace has fresh HOME, PID space, device and temporary directories, selected DNS and TLS files, writable scratch work, one read-only login and shared networking including localhost. It excludes the ordinary home, checkout and controller environment on a standard layout. It provides no network isolation, remote memory guarantee or protection against hostile local writers. Do not use on a machine with personal data under runtime mounts. No real memory integration is exercised. File opens and reads are inode events without PID attribution. Process counts are sampled descendants including launcher overhead and can miss short-lived processes. Absence of events cannot prove isolation. No raw provider streams or session IDs are intentionally saved. Keep reports private.

Keep scored and adaptive trials disabled pending a separate decision. If blocked, retain only sanitised diagnostics and report the stage. Never retry automatically.
