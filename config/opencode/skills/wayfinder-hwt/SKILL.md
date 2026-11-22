---
name: wayfinder-hwt
description: Spawn one hwt worktree session per wayfinder ticket, each running /wayfinder on its ticket, held to a checkable goal. Use for "/wayfinder-hwt 20 21 24", "/wayfinder-hwt frontier", "spawn sessions for these map tickets", or "work the frontier".
---

# Hand wayfinder tickets to worktree sessions

One run turns a list of map tickets into N spawned sessions, each running
`/wayfinder` on its ticket in its own worktree and Herdr space. The script
owns the mechanics: map lookup, the frontier query, preflight, slugs, branch
and space names, the base, this session's model, the dry-run checks, and the
manifest. Your work is the notes: the judgment prose that turns each ticket
into a brief.

## 1. Read the ask

- Numbers, with or without `#` (`20 21 24`) — those tickets, in that order.
- `frontier` alone — plan with `--frontier`, then confirm with the person
  (step 3).
- `frontier` mixed with numbers, or any other word — say "Give ticket
  numbers, or `frontier` alone." Report what was given and spawn nothing.
- Empty — ask which tickets to spawn, or whether to use the frontier.
  Continue once they answer.

## 2. Plan

```sh
python3 <skill>/scripts/wayfinder_hwt.py plan 20 21 24 --json <run>/plan.json
```

`<run>` is a fresh directory outside the repository, for example
`/tmp/opencode/wayfinder-hwt-<timestamp>`. For the frontier, pass
`--frontier` instead of numbers.

The output names the repository, the open `wayfinder:map` issue, the base
and why, this session's model, then one line per ticket: passable tickets
with branch, space name and type, skipped tickets with the reason (claimed,
closed, an open blocker, an existing branch or checkout, no `wayfinder:<type>`
label). It ends with the map body and the body of every passable ticket, so
you never fetch a skipped ticket. The plan never invents a substitute for a
skipped ticket, and stops when every ticket is skipped.

Fix what the plan flags before going on:

- Several maps open — the script exits and lists them. Ask which one, then
  re-run with `--map <n>`.
- A slug collision — ask which word to add, then re-run with
  `--slug <number>=<slug>`.

## 3. Frontier only: confirm the list

Ask with the `question` tool, `multiple: true`: first option `All of them`,
then one option per passable frontier ticket named by its title. Say how
many are spawnable in the question. `All of them` alone means the whole
list; named tickets mean those; an answer with nothing selected cancels the
run. Then re-run `plan` with the chosen numbers.

## 4. Read for the briefs

The plan printed the map body and every passable ticket body. Also read this
repository's `AGENTS.md` and every file it points at — one shell turn —
because each brief's rules come from it.

## 5. Write one notes file per ticket

The notes file is the only per-ticket prose. `render` injects the rest from
one template, so the N briefs cannot drift. Write `<run>/notes/<slug>.md`;
required sections `Why`, `Files`, `Done when`, `Goal`, optional `Host
resources`, `Extra rules`, `Ask before`:

```markdown
## Why
Two to five sentences: the map's destination, what this ticket decides or
delivers, and its wayfinder type.

## Files
The files that hold the decisions this ticket depends on, by name; "none
beyond the map" when that is true.

## Host resources
Host tooling this ticket needs; omit when it needs none.

## Extra rules
- Repository rules only this ticket must obey; omit when AGENTS.md covers it.

## Ask before
The step that destroys state or spends money; omit for the generic wording.

## Done when
The observable end state, in prose: what exists, which command proves it and
what it prints — the closed ticket, the map line naming it, and for every
type but research the pull request for `<branch>` that
`gh pr view <branch> --json state --jq .state` proves by printing `OPEN` or
`MERGED`.

## Goal
One line: the same claim as Done when, as the command that decides it.
```

Write `Done when` and `Goal` together: they are one claim in prose and in a
command, and the reviewer judges the command literally. A `grilling` ticket
has no checkable end state, because its work is a decision the person makes
— give it this goal unless the ticket says otherwise: the decision is
recorded on the ticket, with the person's answer in it, and `gh pr view
<branch> --json state --jq .state` prints `OPEN` or `MERGED`. A `research`
ticket pushes its branch and opens no pull request; its goal names the
findings file and the pushed branch instead.

## 6. Render, then spawn

```sh
python3 <skill>/scripts/wayfinder_hwt.py render \
    --plan <run>/plan.json --notes <run>/notes --out <run>
python3 <skill>/scripts/wayfinder_hwt.py spawn --out <run> --repo "$PWD" --go
```

`render` fails on a missing notes section or an unfilled placeholder, so a
half-written brief cannot go out. `spawn` dry-runs `hwt` for every ticket
and checks five lines before it makes anything: the repository is this one,
the checkout names the branch, the goal reads exactly what you wrote, the
Herdr space is named `#<map>:<n> <words>`, and focus stays where it is. It
then writes the printed checkout path into the brief and, with `--go`,
spawns. It unsets the branch's upstream, so `git push` creates
`origin/<branch>`. A refusal goes into the manifest verbatim, and the run
continues with the next ticket. Nothing is retried, no second branch is
tried, and `--no-space` is never a fallback. Without `--go`, spawn stops
after the dry runs — how to test a change to this skill without making
worktrees.

The base and the model come from the plan: the base from the checkout state,
the model from this session. When the plan's model line said "unknown",
spawn runs without `--model` and the report says the sessions take the
configured default.

## 7. Report

Report from `<run>/manifest.md`:

- one line per spawned session: `#<n> <title> — <branch> — <checkout> —
  space <space name> — <model, or "configured default"> — <brief path> —
  goal: <objective>`
- one line per skipped ticket, with its reason
- `hwt`'s refusal lines verbatim, and which tickets were not attempted
- the `wayfinder/*` and `research/*` worktrees already running, by branch
  and path; the base and why it was chosen
- when anything failed, the exact `/wayfinder-hwt ...` line that retries the
  remaining tickets

End by saying that each spawned session is held to its goal: it works until
an independent reviewer says the objective is met, and a ticket that needs a
decision asks in the Questions panel and waits. The person reads a session's
goal state with `/goal` and resumes it with `/goal resume`, in that
session's tab.

Then stop. The new sessions own the work: do not start it here, do not
write into a new checkout, and do not wait for it.

## Files

- `scripts/wayfinder_hwt.py` — `plan`, `render`, `spawn`.
- `references/brief-template.md` — the brief skeleton `render` fills.
- `evals/evals.json` — session evals.
- `tests/test_wayfinder_hwt.py` — offline gates against stub `gh` and `hwt`.
