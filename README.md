# Cross-review V2.2

Start with [model and isolation calibration](pilot/CALIBRATION.md). Run one direction at a time.

# Cross-review v2.1

Start with [the local benchmark](pilot/BENCHMARK.md). The previous pilot remains at commit 9274da8.

# ICM + OKF with independent review · Sandbox pilot


[Run the local Claude and Codex cross-review trial](pilot/LOCAL-TRIAL.md) from this branch.
Based on bladehstream/bootstrap at 1c63243. This standalone snapshot includes two additional optional packs. Run from this extracted folder using Python 3.11+.

```sh
python -m pip install -r requirements.txt ai-sdlc-harness==1.2.0
python extras/skills/independent-review/scripts/check_suite.py
python bootstrap.py ../my-project --with engineering --with assurance --with design --with retro
```

Use a virtual environment. Test on a disposable project first. The original upstream sync command cannot fetch these pilot changes until they are integrated upstream. Refresh using this local bootstrap.py. The project-local skills install under .agents/skills. For Claude use the explicit brief or CLI path in the [review guide](extras/skills/independent-review/GUIDE.md). Existing delegation skills stay installed separately.

The engineering pack adds plan-change, tdd, codebase-design and diagnosing-bugs. Assurance adds independent-review. Read the guide before executing checks or sending any source. The pilot does not automatically install agents or modify global configuration.

# ICM + OKF project bootstrap

Start a project with durable decisions, source-backed notes and a handover that another agent can use. The bootstrap includes four core agent skills, four optional skill packs, a source-change checker and the upstream OKF v0.3 validator.

ICM gives the next agent a starting point. `AGENTS.md` routes it to the index, and `work/current.md` holds the next action. Use OKF for claims worth carrying forward, such as a decision, its rationale and the evidence that would change it. Link the handover to the owning note so the next session has one place to correct the claim.

## Bootstrap a project

### Start from the downloaded ZIP

Extract the ZIP into its own folder. Open PowerShell there. This installs the four core skills and creates a fresh project next to the extracted folder.

```powershell
py -3 bootstrap.py ..\my-project
```

To enable the original two optional packs, use `py -3 bootstrap.py ..\my-project --with retro --with design`. You can run this later against the same project. The ZIP installer works before the repository is published. Use Python 3.10+ and install the dependencies below for the evidence checks.

### Start or refresh from GitHub

With `init-knowledge-project` already installed, open the target folder and invoke `$init-knowledge-project` in Codex or select `@init-knowledge-project` in ChatGPT. The initializer clones this repository into a dedicated user cache on first use. On later invocations it runs `git pull --ff-only origin main` in that cache and applies the resulting revision to the target. The target may be empty, a plain folder or an existing repository with its own remote.

You can also bootstrap from GitHub without a personal skill. Run these commands from the directory where you keep projects. Replace `my-project` with the target folder.

```sh
git clone https://github.com/bladehstream/bootstrap.git
python bootstrap/bootstrap.py my-project
```

The target now contains the four core skills in `.agents/skills/`. Run the init skill again to refresh the bootstrap, or update a manual checkout:

```sh
git -C bootstrap pull --ff-only origin main
python bootstrap/bootstrap.py my-project
```

Git is required for the GitHub workflow. Install PyYAML into the Python environment used for the checks. From the memory workspace printed by the installer, run

```sh
python -m pip install -r requirements.txt
python tools/source_drift.py check
python tools/okf/validate.py knowledge --strict
```

On Windows you can use `py -3` and on Linux `python3`. A fresh workspace starts with zero notes. The checker also runs locally for file-based evidence. If you explicitly request offline initialization, the init skill can apply its last fetched revision with `--offline`.

## Existing projects and updates

An empty project gets `knowledge/`, `work/current.md` and the tools at its root. A populated project normally gets `project-memory/` and a short routing block appended to its root `AGENTS.md`. Existing ICM + OKF workspaces are reused. Read the installer output for the exact location.

The installer keeps a receipt of the template files it supplied. It updates stock tooling when the previous bytes still match, reports locally customized files as kept, and leaves existing notes, handovers, source-review receipts and URL approvals intact. It makes no commits in the target project. Keep `.icm-bootstrap-files.json` alongside the workspace so later updates can recognise stock files.

| When | Skill |
|---|---|
| Set up or refresh a project | `$init-knowledge-project`, explicit invocation |
| Record durable changes while working | `$maintain-project-knowledge`, available during opted-in sessions |
| Answer a project question and save the cited finding | `$research-project-question`, explicit invocation |
| Check evidence and leave a handover | `$end-project-session`, explicit invocation |

For example, invoke `$research-project-question` with “Which import formats have we actually tested?” The skill reads the test evidence, records the tested scope and open questions, then links the finding into the index. The maintenance skill also captures important changes to project terminology. Session closeout dates observations, identifies the revision or working tree behind a claim, and can check related notes for contradictions when asked.

### Optional skill packs

| Installer option | Entry point | Included support |
|---|---|---|
| `--with engineering` | Plan changes and implement vertical slices. | tdd, codebase-design and diagnosing-bugs |
| `--with assurance` | Review committed changes. | independent-review and controller scripts |
| `--with retro` | `$retro` reviews a session for improvements to instructions or checks. | `writing-for-agents` and its skill-writing reference |
| `--with design` | `$grill-with-docs` works through a design with you and records agreed decisions. | `grilling` and `domain-modeling`, with terminology and decision formats adapted to this workspace |

You can also ask the project-local init skill to include the retro pack, the design pack, or both. Subsequent refreshes remember installed packs and preserve locally customized files. The [upstream revision and licence](third-party/matt-pocock/ORIGIN.md) travel with the project.

Start at [the knowledge index](knowledge/index.md) for durable information or [the handover](work/current.md) to resume work. Use [the note template](templates/note.md) for the first real finding or decision and add it to the index. Run the source checker and the OKF validator from this folder. They require Python 3.10 or later and PyYAML from `requirements.txt`.

The following commands use a placeholder note path. Replace it with a real note. In a workspace initialized underneath an existing project, `x-project-file` is relative to the project root when `.icm-workspace` contains `parent`. Other source paths keep the OKF bundle's usual resolution rules. Existing v1.0 workspaces retain their original mapping base.

## Review changed sources

A check is read-only. Run it after changing evidence and before using a flagged note for a decision.

```powershell
python tools/source_drift.py check
python tools/source_drift.py check knowledge/decisions/YOUR-NOTE.md
python tools/source_drift.py check --json
```

1. Open each flagged note and its evidence. Compare the scope, claim and rationale against the new source. For Git-tracked local sources, inspect the source diff as well. A byte change might be an editorial correction that leaves the claim intact.
2. Correct material changes in the note. For substantive edits record the real editor and last meaningful edit time in `generated`. Preserve earlier verification events. If the conclusion still holds, it is fine to leave the note text as it stands.
3. Run `check` again. Use the token for the exact note and evidence you reviewed. If either changes during review, compare again. Replace `TOKEN_FROM_CHECK` in the example below. Acceptance records fingerprints for **all** cited sources on that note.

   ```powershell
   python tools/source_drift.py accept knowledge/decisions/YOUR-NOTE.md TOKEN_FROM_CHECK
   python tools/source_drift.py check
   ```

4. Validate edited notes with `python tools/okf/validate.py knowledge --strict`. This checks OKF structure and field values. Inspect the changed receipt alongside the note in your normal review. Two notes citing the same source have independent receipts. Accept each only after checking its own claims. Treat evidence acceptance as separate from an OKF `verified` event. A recorded human verification requires the person's explicit confirmation of the version and authorisation to record it.

| State | Meaning and next action |
|---|---|
| OK | The direct cited sources match the accepted fingerprints. An intentionally source-free deprecated record can also be OK. |
| NEW / CHANGED | Read the note and all cited sources. Changes include additions, removals, retargeted citations and different source bytes. |
| UNCITED | An active concept has no evidence to check. Supply a citation or keep the item in the handover until one exists. This is a local project rule. |
| UNAVAILABLE | A source, note, configuration or receipt could not be read or interpreted. Resolve the cause before accepting. |
| ORPHAN | A receipt still exists for a missing note. Restore the note, keep a deprecated pointer for a move, or deliberately retire the receipt after checking the change. |

Exit codes are `0` for clean, `1` for review needed and `2` for an incomplete check or invalid command. If checks are automated, run the same command on a change and periodically. Surface both nonzero codes to the owner. A scheduled scan reads current evidence and never advances a receipt. For a clean checkout with zero notes, the reported count is zero.

## Cite evidence

Use a stable `id` for each source, then cite it in the Markdown body with `[^id]`. Keep IDs unique within a note. The checker can also use the literal `resource` as a fallback ID. Each note may cite several sources. These are the three supported ways to locate evidence.

| Evidence location | Source entry inside `sources` | What is checked |
|---|---|---|
| Inside the bundle | `{id: scope, resource: "../evidence/pilot-scope.txt"}` | The file relative to the note. A leading `/` starts at the bundle root, `knowledge/`. |
| Elsewhere in the project or a local copy of external evidence | `{id: schema, resource: "https://docs.example.org/api", x-project-file: "exports/api-schema.json"}` | The project-relative file in `x-project-file`. The URI preserves provenance. Refresh that export from its owner to detect upstream changes. |
| Live HTTPS document | `{id: guide, resource: "https://docs.example.org/guide"}` | Add the exact URL without any fragment to [the URL list](tools/source-urls.txt). Use `--online` on both `check` and `accept`. Offline checks flag it as unavailable. |

`x-project-file` is a template extension. Portable OKF readers still see the canonical `resource`. For Git-tracked code outside the bundle, use its canonical repository URL plus the local checkout path. Prefer a stable branch URL for monitoring a moving upstream document and record the precise reviewed revision in the note. A pinned revision is appropriate for historical evidence. For project evidence without a canonical URL, keep a dated copy under `knowledge/evidence/`, cite it in `resource` and set `x-project-file` to the original project file. When accepting a new source version, retain a new dated copy if readers need the historical bytes and update the citation. For authenticated portals, use an approved export and retain a revision or date. An unchanged local export alone cannot establish current upstream content.

The checker hashes whole files, including binary evidence. Use stable source representations. Timestamped exports, page furniture, or different checkout line endings can flag an otherwise equivalent source. Set consistent checkout line endings for text evidence you intend to fingerprint. Live mode fetches exact listed HTTPS URLs, with a 12-second per-operation network timeout, a 32 MiB response limit and no redirect following. A failed retrieval stays flagged, even if the last accepted copy exists. Scope descriptions without a retrievable resource need a mapped evidence file.

The checker detects direct source changes. It does not establish semantic correctness, traverse indirect dependencies or evaluate `stale_after`. Keep deadlines in OKF for time-based review, especially for sources whose real-world validity can expire without a file change. An upstream OKF consumer can scan overdue dates independently. An accepted receipt is local project metadata and does not change the trust tier.

## Test the checker

Run `python tests/test_source_drift.py` from the memory workspace. The extracted bootstrap also includes Git refresh tests. From its root, run `python extras/skills/independent-review/scripts/check_suite.py`. The regression tests create temporary projects and leave your project notes untouched.

## Receipts and recovery

Review data lives at `source-reviews/<path-under-knowledge>.json`. Each receipt stores a source ID, resource, optional local mapping and SHA-256 digest. Write receipts through the per-note acceptance command. The script checks the current note, source hashes and previous receipt against the review token, then replaces the file atomically. After an interrupted acceptance, rerun the check. If it reports a lingering lock, first confirm no acceptance for that note is running, then remove that specific empty `.lock` directory and recheck.

Move or retire records in one change with their indexes. For a replacement decision, mark the historical record `status: deprecated` and set `superseded_by` to the replacement path. A deprecated pointer may have no direct sources; removing a previously tracked source still requires review. Raw evidence can remain in its owning system under its normal access controls.

## Upstream references

The bundled [OKF validator](tools/okf/validate.py) is from [upstream at dfef2d1](https://github.com/open-knowledge-format/open-knowledge-format/blob/dfef2d1572aba0f9a1b7d305f6cf02836b62cce1/skills/okf-generate/scripts/validate.py), under the included [Apache 2.0 license](tools/okf/LICENSE.md).

- [ICM Architect](https://github.com/RinDig/icm-architect) defines the workspace and routing conventions.
- [Open Knowledge Format v0.3](https://github.com/open-knowledge-format/open-knowledge-format/blob/main/SPEC.md) defines concept records, provenance, verification and lifecycle.
- [OKF consumer](https://github.com/open-knowledge-format/open-knowledge-format/tree/main/skills/okf-consume) and [OKF producer](https://github.com/open-knowledge-format/open-knowledge-format/tree/main/skills/okf-generate) include the upstream scanner and validator.

## Publish your copy

If you publish a fork under a different repository name, update the repository URL in the initializer's `scripts/sync.py`, the Git refresh test and this guide. Preserve the project tree when publishing. Commit `.agents/`, `.icm-workspace`, `.gitattributes` and `.gitignore` at the repository root.
