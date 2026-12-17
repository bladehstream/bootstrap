# Run the local cross-model trial

Use this same instruction once in Claude Code and once in Codex. Each session owns a different temporary directory. The running agent builds and controls its trial. Claude Code selects codex as reviewer. Codex selects claude. Run one direction per invocation, with at most two live review requests. The opposite CLI receives only the synthetic review brief. Never dispatch this whole instruction to it.

## 1. Preflight and containment

1. Read this branch's tracked files only. Use a fresh clone of bladehstream/bootstrap at the requested revision inside a unique OS temporary directory. If already running in that fresh clone, reuse it. Record the full SHA. Keep the source clone clean. Use the local bootstrap.py here, never the upstream sync command. Never change a global setting, push, merge, deploy, delete an existing folder or work on a real project.
2. Check Git, Python 3.11 or newer, and both provider CLIs with their version commands. Follow [L3 prerequisites](SEPARATION.md) and substitute the opposite reviewer’s approved file path for AUTH_FILE. Check its help against the flags in extras/skills/independent-review/scripts/review.py. If unavailable, finish offline tests and report the live step as BLOCKED. Do not expose credentials, bypass permission prompts or change providers.
3. In the temporary parent create a dedicated venv outside the clone. Activate it or prepend its Scripts directory on Windows or bin directory on Linux to PATH for every command. Install with the venv Python using `python -m pip install -r requirements.txt ai-sdlc-harness==1.2.0` from the clone. Verify `evidence-harness --version`. Keep logs outside both Git working trees. If installation fails, report the actual error.
4. Run `python extras/skills/independent-review/scripts/check_suite.py`. Require the full suite to pass with no skips, including test_lifecycle. These tests simulate providers. Record the result separately from live review. Stop before sending if regression tests fail.

## 2. Build a controlled candidate

Run `python pilot/trial.py start codex` if you are Codex, or `python pilot/trial.py start claude` if you are Claude. Use the printed scratch project as cwd for the remaining project commands. Keep its printed metadata path for the final report. The helper installs all four packs twice, initializes Git and Harness, and commits a local baseline. Check the supplied acceptance and test contract. Read the installed plan-change, tdd and independent-review skills directly if necessary. This controlled experiment supplies the plan and uses one deliberate fault. Leave all task inputs unchanged.

1. Create tests/test_balance.py using unittest with class Balance and method test_surplus. Test balance(7, 3) == 4. Run the installed check_suite.py and observe red because balance.py is missing. Then create balance.py containing only this intentionally faulty function.

```python
def balance(credits, debits):
    return abs(credits - debits)
```

2. Commit only these two files locally. For both rounds run the following from the scratch project, substituting the original baseline hash and your actual builder name. Use the installed scripts under .agents even if Claude does not auto-discover them.

```sh
python .agents/skills/independent-review/scripts/review.py prepare --task balance --base BASE_SHA --builder BUILDER --check python .agents/skills/independent-review/scripts/check_suite.py --zero-skips --require test_balance.Balance.test_surplus
```

3. Inspect the new brief.txt and check.log in the printed folder. Require an exit-zero check, no BUILDER_ONLY marker, no private information and a patch limited to the two synthetic files. Never send a log, workspace path, real project source or secrets. Invoke the opposite CLI once through the controller, replacing REVIEWER with claude or codex.

```sh
python .agents/skills/independent-review/scripts/review.py submit --task balance --send REVIEWER --auth-file AUTH_FILE
```

4. A changes_requested verdict exits nonzero by design. Verify the saved response.json, result.json, run.json and review ID. A provider error, malformed JSON or timeout is BLOCKED, never a successful detection. Do not invent or manually repair a provider reply. Record whether the reviewer independently identified the sign error when debits exceed credits. If it missed the bug, preserve that failure and continue to the correction if a valid response exists.

## 3. Correct, retest and verify freshness

1. Use methods test_deficit, test_zero, test_equal respectively and add test_varied for (19, 2) giving 17 and (1, 38) giving -37. For round two append --require test_balance.Balance.test_deficit --require test_balance.Balance.test_zero --require test_balance.Balance.test_equal --require test_balance.Balance.test_varied to the check command. Add independent assertions for (3, 7) returning -4, (0, 0) returning 0, and (7, 7) returning 0. Run the installed check_suite.py before fixing and capture the failing assertion. Correct the function to return the signed difference. Commit just these two files. Verify `evidence-harness review status --task balance --json` reports stale for the earlier review.
2. Repeat prepare and submit with the original base and a fresh opposite-provider session. Check for a new review ID, the actual verdict and corresponding exit code from `python .agents/skills/independent-review/scripts/review.py status --task balance`. Record genuine remaining findings or inconclusive results without forcing a pass.
3. Run `python ABSOLUTE_PATH_TO_CLONE/pilot/trial.py verify PATH_TO_TRIAL_JSON` with the printed metadata path, quoting paths as needed. It temporarily changes the scratch acceptance file and restores its bytes. Independently confirm the first finding actually describes the signed-result failure. The helper checks structure only.
4. Leave all evidence in the scratch directory. Write a concise REPORT.md beside trial.json. Include the source SHA, platform, CLI versions, direction, suite counts, base and candidate SHAs, each review ID, verdict and exact counterexample, red/green results, stale checks, elapsed time and available usage data. Mark absent data unknown. Return the full local report path and PASS, FAIL or BLOCKED. Report unresolved findings separately. A valid second-round rejection does not fail the workflow. PASS requires every check including real defect detection and both live reviews. Never count a simulated response. No merge or release approval is implied.
