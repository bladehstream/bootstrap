---
name: init-knowledge-project
description: On explicit user invocation, pull the public ICM + OKF bootstrap and initialize or refresh project memory in the selected folder.
---

# Initialize knowledge project

1. Identify the selected project folder and read its existing instructions. Use the current folder unless the user named another. If there is no unambiguous writable target, ask for it.
2. Run this skill's `scripts/sync.py` with Python 3.10+ and the absolute target folder. Resolve the script relative to this SKILL.md. The first run clones the public bootstrap and subsequent runs use a fast-forward pull of main in a separate cache. The installer reports which project files it changed and which customizations it kept. If the user requests optional skills, pass `--with retro` for the retrospective pack, `--with design` for the design workshop, or --with engineering and --with assurance for development and independent reviews when supported upstream. Repeat flags to combine. Later refreshes retain installed packs. Pass `--offline` only when the user requests the last fetched copy. Report a failed update as such. Preserve the project's existing origin, branches and working tree.
3. From the reported memory workspace run `python tools/source_drift.py check` and `python tools/okf/validate.py knowledge --strict`. Use the project's interpreter or an isolated environment with the supplied `requirements.txt`. If dependencies are unavailable, identify the pending checks. Preserve unresolved source reviews for the owner.
4. Record supported project context supplied in this session. Preserve existing handovers and knowledge on a repeat invocation. Report the upstream revision, workspace path, checks, and how to invoke `$end-project-session` when work finishes.
