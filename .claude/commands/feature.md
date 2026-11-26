---
description: Run the Vaayora feature loop (frame → plan → approve → test → build → check → review)
argument-hint: <feature name or description>
---

Feature: $ARGUMENTS

Follow `docs/WORKFLOW.md` §0 and §4 exactly:

1. **Frame** — which persona it helps, what exposure/emission it avoids, 3–6 acceptance criteria.
   Check it is part of the approved plan (`docs/IMPLEMENTATION_PLAN.md`, `docs/FRONTEND_PLAN.md`).
   If it is not, stop and ask.
2. **Plan** — files to create/modify, data flow, fallbacks, risks, tests. List open questions.
3. **Ask** the questions and wait for answers.
4. **Present** the plan and **wait for "PROCEED"**. Do not write code before that.
5. After PROCEED: create branch `feat/<phase>-<slug>`, write failing tests, then the code.
6. Run `/check`; then `/review`; fix findings.
7. Show the user how to try it, then stop for their OK before committing.
8. Update `docs/PROGRESS.md`.

Frontend work must follow `frontend/DESIGN-airbnb.md` and the UI principles in `frontend/CLAUDE.md`.
Every UI string goes in `en.json` and `hi.json`.
