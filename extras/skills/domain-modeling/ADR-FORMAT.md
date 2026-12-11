# Architecture decision records

Use an existing authoritative decision record if one exists. Otherwise start with the workspace's note template, use `type: Decision` and save it in `knowledge/decisions/`. Link it from the nearest index.

Give the choice, scope, alternatives actually considered, why the choice was made and the source that records the decision. Keep the rationale short enough for a future maintainer to use it.

When a decision is replaced, retain the original, set `status: deprecated` and link to the replacement through `superseded_by`. The replacement has its own evidence and date.
