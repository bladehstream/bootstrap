# Independent review pilot

Work in a trusted local Git repository. Use Python 3.11+, Git, PyYAML and Evidence Harness 1.2.0. Install the latter with `uv tool install ai-sdlc-harness==1.2.0` or in a virtual environment with `python -m pip install ai-sdlc-harness==1.2.0`. Confirm `evidence-harness --version` and that the selected provider CLI is installed and authenticated. No provider is needed for manual review.

## Run from the project root

1. Run `evidence-harness init` and commit the reviewed .gitignore and project scaffolding. Run `evidence-harness task start "Signed sums"` for a sample task or use your own name. Substitute the printed slug below. Use the plan-change skill, fill in the task documents and follow `evidence-harness status --task signed-sums` through planning. Freeze acceptance and test contract before building.
2. Record the base commit. Dispatch to the builder using your existing delegation skill. Check the changes, including newly added files. Commit only the intended change. Complete the implementation evidence and verification before preparing review. Choose a meaningful controller-owned check. For this example the check is the project's unittest suite. Use an explicit command that fails on empty coverage. The supplied unittest wrapper requires a passing test and a successful suite. Other commands are assessed by exit code only.
3. Run the following commands in PowerShell or a POSIX shell. Replace BASE_SHA with the full ancestor commit. The check must come last.

```sh
python .agents/skills/independent-review/scripts/review.py prepare --task signed-sums --base BASE_SHA --builder codex --check python .agents/skills/independent-review/scripts/check_suite.py
```

4. Inspect brief.txt and check.log in the printed review folder. They may contain sensitive data. The brief includes acceptance, test contract and the Git patch. Remove unintended content at its source and re-prepare before sharing. Give only the brief to a fresh reviewer. Save its raw JSON response outside the checkout.

```sh
python .agents/skills/independent-review/scripts/review.py submit --task signed-sums --reply ../answer.json
python .agents/skills/independent-review/scripts/review.py status --task signed-sums
```

Alternatively replace --reply and its path with --send claude for a Codex build or --send codex for a Claude build. This transmits the brief to the selected provider using the local CLI and may consume quota. Explicit send only. No automatic fallback. For live submission also supply --auth-file PATH to the approved owner-only auth.json (Codex) or .credentials.json (Claude). Only Linux L3 is supported. Use --binary PATH if the installed launcher wraps a native ELF. A non-JSON reply blocks submission. Use --timeout SECONDS before --check or --send to adjust the default 600 seconds.

5. Check each observation against the actual log and reviewer findings. Resolve every material issue. A change request or inconclusive result exits nonzero. After edits, prepare a new review against the original base. Harness keeps the old records. Run status again immediately before any human decision and check the target branch has not moved. Review the full task separately using evidence-harness validate. No command merges or approves changes.

## Limits

One controller per task. Newest review wins. Never edit generated records. If interrupted after preparation, inspect the record and prepare again. Git must have a clean working tree. The controller checks committed changes and the seven Harness inputs. Ignored files, runtime dependencies and branch movement are outside this check. Use small text-only patches (up to 100 files, Harness size limits and a 450 KB brief). No submodules, external filters, special Git index flags or LFS. Exclude sensitive content and builder narratives from the patch itself.

This is a local workflow for trusted contributors. Temporary clones still execute code with the controller's user privileges, environment and network. Use a separate disposable runner for untrusted projects. CLI flags and fresh contexts do not enforce separate OS identities. Local writers can alter evidence. Blind review covers only the packet. A zero exit and clean verdict still require human examination. Keep raw records private. Save a reviewed copy outside the workspace for retention.

## V2 semantics

For a Python application, add --zero-skips and one --require FULL.TEST.ID for each required test after check_suite.py. Capture the list independently before dispatch. Read the final JSON line of check.log for passed, missing and skipped IDs. Without explicit IDs, a generic command still relies on its own exit policy. The balance verifier additionally checks application IDs independently.

Submit and status use 0 for clean, 10 for changes requested, 11 for inconclusive and 2 for blocked. A completed review prints a final JSON outcome. Each live attempt writes metadata with output hashes. Missing model, session and usage remain unknown. The original reply retains finding confidence. Submit a valid JSON object or one fenced JSON object. Use a new prepare after interrupted writes. A fresh disposable home is mandatory for automated review. V2.1 live replies require native structured output and local schema validation. Project review attempts keep hashes and metadata without synthetic benchmark previews.

## V2.2 provider identity

The installed scripts/reviewers.json file selects models, reasoning effort and additional Codex restrictions for this project. Review it before sending. Each attempt records requested settings, invocation flags, observed provider values when supplied, and event counts without event payloads. An explicit mismatch blocks. An unreported value stays unknown. The profile is a local policy, not an attestation. In a bootstrap checkout see pilot/CALIBRATION.md for synthetic isolation checks. Never pass hidden markers, private reviews or memory contents to the builder.

## V2.4 live prerequisites

Use only a trusted unmanaged Linux host with /usr/bin/bwrap, inotify, working user namespaces and file-based subscription login. The credential file is mounted read-only. No copies or environment tokens are passed. The controller verifies a synthetic boundary and native version before sending. The installed path sends one approved brief, without pilot calibration or scoring. Missing prerequisites block. Use manual review on other platforms.

The sandbox shares networking and mounts /usr and selected system files. Trust the CLI and local runtime. Read-only mounts cannot prevent provider-side account changes or guarantee refresh. Keep checkouts and personal data outside runtime mounts. Never bypass managed policy.
