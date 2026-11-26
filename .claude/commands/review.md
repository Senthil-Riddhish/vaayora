---
description: Review the current diff with the four Vaayora specialist reviewers in parallel
---

1. Get the change set: `git diff main...HEAD` plus uncommitted changes (`git diff`, `git status`).
2. Launch these agents **in parallel**, each given the list of changed files:
   - `security-reviewer`
   - `a11y-reviewer` (only if `frontend/` changed)
   - `domain-reviewer`
   - `test-writer` (in review mode: report missing tests, do not write them)
3. Merge their findings into one list, de-duplicated, sorted by severity
   (blocker → should fix → nice to have), each with `file:line` and a concrete fix.
4. Do not change code. Ask the user which findings to fix.
