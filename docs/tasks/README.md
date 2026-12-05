# How a task chat works

A task chat does one task from `docs/plans/TRACKER.md`, with its brief `docs/tasks/<ID>.md`, and nothing else. The
coordinator (`.claude/skills/coordinate/SKILL.md`) writes the brief and starts the chat; `CLAUDE.md` still applies in
full (locked files, real PK-Sim only, CHANGELOG, §4.1).

## Read only this
1. `CLAUDE.md`, this file, your row in the tracker and its "Decisions" section, and your brief.
2. The files and doc sections your brief names. Search (`grep`, line ranges) rather than reading whole files.
   `CHANGELOG.md` is about 340,000 tokens: never read it whole, search it.
3. Re-read a file only when it changed, when verification needs it, or when context is missing.

## Work in this order
1. **Branch** from the latest `origin/main`.
2. **Failing test first:** write the brief's "Done when" as a test and watch it fail. For a bug, find the root cause
   before changing code (`superpowers:systematic-debugging`).
3. **Fix**, smallest change that passes.
4. **Verify:** run the brief's test plus `make test` and `make lint` (and `npm --prefix apps/web run typecheck` and
   `build` when `apps/web` changed). Show the real output (`superpowers:verification-before-completion`).
5. **Review once, at the level the risk needs** (below). Fix Critical and Important findings; list the rest in the
   PR. An unresolved Critical correctness, security or science finding blocks the merge.
6. **Record:** the CHANGELOG entry (when behaviour changed), §4.1 of the continuation doc (when a stage changed), and
   your tracker row: status, PR, one-line result.
7. **Merge** into `main` per `CLAUDE.md` (fast-forward or merge commit, never a force-push) and push. If `main` moved,
   rebase and re-run the tests first.

| Risk | Examples | Review |
|---|---|---|
| docs | plans, briefs, docs | none; check links and facts |
| ui | a screen, wording, layout | typecheck, build, one screenshot checked |
| normal | API, store, a feature | `/code-review` once, medium effort |
| science | builder, rulesets, fitting, units, the send to PK-Sim | `/code-review` once, high effort, plus the owner's approval for locked files |
| security | auth, signatures, audit chains (Part 11) | `/code-review` and `/security-review`, once each |

## Stop rules
- **Two failed attempts at one approach:** stop. Report what you tried, what you saw and your next idea. Do not try a
  third time unasked.
- **Bigger than the brief:** stop and say so; do not expand the task.
- **Out of scope:** note it in one line under "Parked" in your final report; do not do it.
- **Needs the owner** (locked file, science decision, server or Mac action): ask once, clearly, and wait.

## Report
While working: 5 lines or fewer per reply. At the end, exactly this:

```
TASK <ID>: done | not done | blocked
Evidence: <test names and the command output's last lines>
PR / commit: <link or hash>; tracker row updated: yes/no
Needs the owner: <or "nothing">
Parked: <one line each, or "nothing">
```

## Brief template (`docs/tasks/<ID>.md`, written by the coordinator)

```
# <ID>: <title>
Why: <2–3 lines: the problem and what it blocks>
Read: <files and doc sections, nothing else>
Keep: <interfaces other tasks rely on: API fields, units, file formats, names>
Done when: <one test that fails today and must pass>, plus make test and make lint green
Out of scope: <what not to touch>
Owner approval needed for: <locked files / science decisions, or "nothing">
Model / risk: <Opus or Sonnet> / <docs | ui | normal | science | security>
```
