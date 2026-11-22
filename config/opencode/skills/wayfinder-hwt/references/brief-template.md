You are starting work in a fresh git worktree.

Checkout: {{CHECKOUT}}
Repository: {{REPO}}  Branch: {{BRANCH}}  Base: {{BASE}}

# Ask

`/wayfinder #{{MAP_NUMBER}} #{{TICKET_NUMBER}}`

# Why

{{WHY}}

# Where things stand

- `AGENTS.md` and the files it points at: the repository rules.
- {{FILES}}
- The map is [{{MAP_TITLE}}]({{MAP_URL}}) (`#{{MAP_NUMBER}}`); the ticket is
  [{{TICKET_TITLE}}]({{TICKET_URL}}) (`#{{TICKET_NUMBER}}`). Read both with
  `gh issue view`.
- {{HOST}}
- The `wayfinder` skill is installed at `~/.agents/skills/wayfinder` with
  `disable-model-invocation: true`, so it is absent from the skill catalog.
  Load it with the skill tool, id `wayfinder`.

# What to do

1. Load the `wayfinder` skill with the skill tool, id `wayfinder`, then read
   this ticket's `wayfinder:{{TYPE}}` label.
2. Claim the ticket: `gh issue edit {{TICKET_NUMBER}} --add-assignee @me`.
   This is the first write.
3. {{TYPE_METHOD}}
4. Push `{{BRANCH}}` and open one pull request whose body names the map and
   the ticket; a `research` ticket pushes and opens none. Merge it only as
   the repository's tracker law states.
5. Record the resolution on the ticket with its pull request URL, close it,
   and append the context pointer to the map's Decisions so far.

# Rules

- Read `AGENTS.md` and every file it points at before editing.
{{RULES_EXTRA}}- Commit on `{{BRANCH}}`. {{PUSH_RULE}} Never force-push, and never touch another branch.
- Ask before {{ASK_BEFORE}}.

# Done when

{{DONE_WHEN}}

# Report

Before the report, call `todowrite` once with every item still remaining —
work only the person can finish, a step you could not run, a check you did
not verify, a decision still open — one todo each, each one `pending`, and
nothing that is already done. That list is how the person sees what is left
after this session stops; it replaces any earlier list, so write all of it,
and write an empty list when nothing remains rather than an invented todo.

Finish with: what you did, what you found, what you did not verify, and what
you need from the person.
