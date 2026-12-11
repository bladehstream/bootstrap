---
name: domain-modeling
description: Sharpen disputed project terms and record important design trade-offs during a design discussion. Follow the project's existing glossary and OKF decision conventions.
---

# Domain modeling in an ICM + OKF project

Start with root AGENTS.md and the knowledge index. Look up the term in its existing owning glossary, implementation or standard. When two meanings would change a decision, name both and test one concrete example that distinguishes them. Check factual questions against the evidence. Ask the user to resolve a genuine choice.

Capture an agreed definition in its existing home. If the project lacks an owning glossary, create an OKF `Term` in `knowledge/terms/` once a term has been settled and link it from the index. See [glossary format](GLOSSARY-FORMAT.md). Use project-specific terms, define their scope and include a boundary example when useful.

Offer an architectural decision record when reversing the decision would be costly, its rationale would surprise a future maintainer, and meaningful alternatives existed. Use the project's existing decision process. For this bootstrap, use [decision format](ADR-FORMAT.md). Record ordinary operational decisions through the maintenance skill when they matter for handover, even if a full architectural decision record is unnecessary.

Work with the maintenance skill to capture sources, check records, and retain supersession history.
