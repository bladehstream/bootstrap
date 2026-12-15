---
name: plan-change
description: Turn agreed intent into testable Evidence Harness tasks and challenge the plan before dispatch.
---
Read the routed ICM handover and relevant OKF decisions. Check real interfaces, dependency availability and the simplest experiment that could disprove the approach. Resolve consequential unknowns with the owner.
Group work into small user-visible outcomes with explicit dependencies. For each, use evidence-harness task start, then follow status. Keep a single task record. Give each requirement an ID, an observable end-to-end example with an independent expected result, protected behaviour, exclusions, and a failure case. Record the test command and owner in test-contract.md.
For consequential changes ask a fresh opposite-model reviewer to find a false assumption in the plan using the spec, dependencies and actual signatures. Resolve blockers before dispatch. Delegate one outcome to the existing builder skill. Give it the base SHA and task path. Use tdd and codebase-design for each slice, diagnosing-bugs when reproduction is unclear.
After the controller checks the diff and writes verification and evidence, invoke independent-review. Keep project decisions in OKF and the next action in work/current.md. Never auto-publish tickets or merge.
