---
name: maintain-project-knowledge
description: Maintain durable decisions, findings, procedures and handovers while working in an ICM + OKF project. Use when a decision is adopted or reversed, a test establishes or contradicts a finding, a source or interface changes, a procedure becomes repeatable, or work pauses at a blocker. Also use when an ambiguous project term affects a decision or a source needs review. Activate in projects that opt in through their agent instructions or when the user requests it.
---

# Maintain project knowledge

Read the project's AGENTS.md for the route to its knowledge bundle, handover and checker. Honour the user's scope. In read-only work, give the proposed documentation change in the reply. In an opted-in writable project, update at the first natural checkpoint after a meaningful event, while its evidence is still available.

| Event | Action |
|---|---|
| The user adopts or reverses a decision | Find its existing record. Capture the decision, scope, rationale and source. For a replacement decision, keep the old record, mark it deprecated and link to the successor with `superseded_by`. |
| A reproducible observation settles or contradicts a claim | Update the finding, cite the command result, dated output or source revision, and describe what the observation covers. |
| A project term becomes ambiguous in a way that affects a decision | Check its owning glossary and test one boundary case. When the meaning is resolved, update the glossary or add a sourced OKF `Term` under `knowledge/terms/` and link it from the index. Keep unresolved meanings in the handover. |
| A procedure or interface changes | Update the owning note and check the runbooks that consume it. Keep the implementation at its canonical path. |
| A cited source changes or disappears | Run the project's checker. Inspect the changed evidence and each affected claim. Leave unresolved or inaccessible evidence flagged and identify the specific open question. |
| Work pauses, a blocker appears, or an experiment remains inconclusive | Update the current handover with the open question, next action and evidence link. Promote a finding once supported. |
| The discussion explores an option, repeats an existing fact, or changes formatting | Leave the durable record alone. Record a follow-up only if it changes the next action. |

Before editing, use the bundle index and search for the owning note. Edit it in place for a clarification. Create a record only when there is a distinct claim, procedure or decision that a future reader will need. Add new records to the nearest index. Link from handovers and other records so the fact has one home. Keep conversations and source payloads out of the notes unless directly needed as evidence. Check the project rules before retaining sensitive material.

Keep OKF source paths inside the bundle. Use a real canonical URL for external sources. In this template, `sources[].x-project-file` can point to the project-relative input to monitor. If a project file has no canonical URL, put a dated evidence copy under `knowledge/evidence/`, cite that bundle copy and set `x-project-file` to the original project input. A portable reader can open the snapshot and this checker can still detect changes to the original.

For a substantive change, set `generated` to **one mapping** containing `by` and `at`, for example `generated: {by: "tool/model", at: "2026-06-30T14:00:00Z"}`. Use a slash-delimited actor such as `codex/gpt-6` when that is the actual tool/model, and use the current edit time. The only OKF lifecycle values are `draft`, `stable` and `deprecated`. Preserve prior `verified` events as a list. Record a human verification only if the identified person explicitly confirmed this version and authorised recording it. Keep proposed decisions and uncertain findings visibly draft. When a source has changed but a conclusion survives, retain the conclusion and describe what evidence you checked. Refresh a review date only after the corresponding review.

When this template provides `tools/okf/validate.py`, run `python tools/okf/validate.py knowledge --strict` after editing any concept. Fix findings introduced by the change before closeout.

For projects using `tools/source_drift.py`, run `python tools/source_drift.py check` from the memory workspace containing `knowledge/`. Use the repository's documented online option only for approved external sources. Review the flagged evidence, make any needed note edits, then run the check again. Use the resulting per-note token with `accept` only after comparing that version of the note with every listed source. If a token has changed since the comparison, inspect the changed materials again. Acceptance remembers source bytes. Keep any verification event a separate, truthful action. Skip acceptance if evidence or review is incomplete.

At a checkpoint, report the affected record and any remaining uncertainty in a sentence. When the user invokes `$end-project-session`, that skill handles the final checks and handover. Preserve concurrent edits, leave unrelated records alone, and follow the user's instructions for committing or publishing.
