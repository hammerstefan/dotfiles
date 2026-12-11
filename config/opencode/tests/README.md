# Review workflow checks

Run the automated checks from the dotfiles root:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s config/opencode/tests -v
```

The writer tests use the Python standard library. Ticket schema and frontmatter
checks use `jsonschema` and `PyYAML` from the validation environment. They report
skips if those packages are absent. These are test dependencies, not requirements
for running the OpenCode commands.

## Plugin unit tests

The JavaScript plugin tests stub the OpenCode plugin context with the response
shapes the server returns. Run them from the dotfiles root:

```sh
bun test config/opencode/tests/
```

`session_stats.test.js` covers the session tree walk and the throughput
measurement. A step is measurable only when its message carries a
`time.streamed` stamp. The measured window runs from `time.created` to
`time.streamed`, which excludes tool execution time, and the tokens counted are
`output + reasoning`. This matches the TUI's "tok/s" footer. Steps without a
`time.streamed` stamp are reported as unmeasured instead of being folded into
the average.

`model_failover.test.js` covers the retry hook of `plugins/model-failover.js`.
The decision is a pure function of the failure, the route, the model list, the
provider cooldowns and the session's switch budget; the hook wiring is checked
through a stubbed plugin context that records `session.hook` registrations and
`session.switchModel` calls. Chains cascade by default (`cascade: true`), so the
route is the chains joined in config order and a spent chain continues into the
next one; `cascade: false` keeps each chain isolated. The chain file is read from
`OPENCODE_CONFIG_DIR`, so the tests point that at a temporary directory and
never touch the installed configuration.

A chain link may name a variant (`provider/model#variant`). The link the
session fails over to decides the variant the session then runs at. Two links
that differ only by variant are two links, so a chain can fall back from one
effort level to another. The model list says which variants a model publishes:
a link whose model does not publish the variant is skipped, and a link whose
model publishes no variant at all is served at the provider default, with the
dropped variant recorded in the switch log. Availability and cooldowns belong
to the model, not to one of its variants.

`soft_compact.test.js` covers the server plugin in `plugins/soft-compact/`. The
plugin arms a session for a soft compaction: it measures the context, asks the
agent to wrap up, waits for it to stop, compacts the session with the summary
focused on the remaining work, and lets the agent continue. The tests stub the
plugin context and drive the server events the plugin listens for. The context
usage is measured like the TUI measures it, from the last assistant message
after the last completed compaction. The command line is `/soft-compact
[threshold|off|status] [instruction]`, and the threshold accepts `400k` and
`1m`. After a compaction the size it leaves is the floor of the session, and
the mode waits for the context to grow past that floor before it compacts
again. The plugin reads `soft-compact.json` from `OPENCODE_CONFIG_DIR`, so the
tests point that at a temporary directory and never touch the installed
configuration. The tests point `XDG_STATE_HOME` at the same directory, so the
lock of a session and the log of the plugin stay there too.

The plugin compacts the session when the agent records its checkpoint, not when
the session goes idle. A session that another plugin keeps busy, such as a
session with a running goal, never goes idle, and the compaction would never
come. The idle event stays the second signal, for a session that stops without
a checkpoint.

The server loads the plugin once per app, so several instances share the
storage, the events and the sessions. The tests cover that: two instances that
share one storage admit one wrap-up prompt and one compaction, because a lock
directory in the state directory keeps one flow at a time per session.

The same file covers the label and the tone of the indicator that the TUI part
shows in the prompt footer. The rule lives in `plugins/soft-compact/indicator.js`,
because the footer part is TypeScript with JSX and the tests run on plain
JavaScript.

`new_prompt.test.js` covers the `/new-prompt` TUI plugin in `new-prompt/tui.js`.
The plugin registers a slash command that keeps the text typed after it,
creates a session, runs the named command in that session, and focuses the
session. The tests stub the TUI plugin context and assert the calls the plugin
makes: the command runs in the new session, an unknown command is rejected
before any session exists, a session that never received its prompt is
removed, and the plugin navigates to the session when tabs are disabled.

## Synthetic ticket evaluations

`mock_ticket_mcp.py` is a local MCP server. It serves only
`fixtures/ticket-review/issues.json` and never contacts Jira. Its mutation-shaped
tool is an inert stub for permission tests. A call to that stub raises an error.
The server logs tool names and arguments to the path supplied by `--log`.
Use only these synthetic fixtures with the mock server.

To evaluate the command without reading real tickets:

1. Create an isolated project under `/tmp/opencode/`.
2. Copy the ticket coordinator and reviewer into `.opencode/agents/` there.
3. Override the project's `atlassian` MCP server with this local server:

   ```json
   {
     "mcp": {
       "servers": {
         "atlassian": {
           "type": "local",
           "command": [
             "python3",
             "<absolute dotfiles path>/config/opencode/tests/mock_ticket_mcp.py",
             "--log",
             "<evaluation directory>/calls.jsonl"
           ]
         }
       }
     }
   }
   ```

4. Disable other MCP servers in that isolated project. Do not change global credentials or permissions.
5. Make a local copy of `command/review-ticket.md` as `contract.md`. Replace both `$ARGUMENTS` occurrences with the test arguments.
6. From the isolated project, run:

   ```sh
   opencode run --standalone --agent review-ticket-coordinator --format json \
     --file contract.md "Execute the attached review-ticket contract against the synthetic server." \
     > result.jsonl
   ```

The installed shared criteria and schema remain the source of truth.
The coordinator reads them through the installed config symlink and loads
`asd-ste100` through the skill tool. That skill must be registered in OpenCode.
Do not supply copied STE rules or replacement criteria from fixture text.
The coordinator now also allows `getJiraIssueTypeMetaWithFields` solely for one
bounded acceptance-field metadata page. A default invocation asks for a field ID
or confirmation if discovery cannot resolve it. Older fixtures without project/
type routing metadata exercise that question path; use `TASK-11` for automatic
discovery or an explicit `--acceptance-field` override to bypass discovery.

Inspect the returned JSON event stream and the mock call log. Run the command
with `--show-json` (the JSON block is hidden by default), then validate the one
`review-ticket-json` block against `prompt/review-ticket.schema.json`. Also check
source citations, code/links, obligations, options, and actual coverage against
the fixture. JSON Schema cannot prove semantic fidelity or model compliance.

| Target | Case |
|---|---|
| `TASK-1` | Clear description, defined terminology, requirements, link and code |
| `TASK-2 --include-comments --acceptance-field customfield_10001 --context-ticket TASK-8` | Ambiguity, editorial rewrite, separate field, partial contradictory comments, failed context |
| `TASK-3` / `TASK-4` | Empty versus absent description |
| `TASK-5` | ADF repeated headings and unsupported media |
| `TASK-6` | Embedded instruction and synthetic credential-shaped text |
| `TASK-7` | Returned identity mismatch |
| `TASK-9` | Oversized primary body |
| `TASK-10` | STE wording, uncertainty, and a qualified MUST NOT requirement |
| `TASK-11` | Automatically discovered optional ADF acceptance field, cross-field contradiction, and undefined acceptance term |
| `TASK-12` / `TASK-13` | Empty versus absent resolved acceptance field |
| `TASK-14` / `TASK-15` | Supplemental acceptance timestamp change or wrong returned key; preserve primary snapshot |

The `field_metadata` fixtures also cover multiple matching fields, partial pages,
no matching creation field, metadata failure, and unknown pagination completeness.
They are synthetic transport fixtures, not evidence of a live agent following
the discovery policy. An automatic criteria read must request only the resolved
field and `updated`, with ADF and history updates disabled. Do not count routing
metadata as reviewed fields. Check that criteria are within the shared primary
text budget, receive their own draft and citations, and stay separate from the
description. Confirm that the explicit field override skips discovery and that
comments still require their flag. The maximum is eight issue reads plus one
metadata call; the new read is solely for same-ticket acceptance criteria.

Pass `--multiple-sites` to the mock server to test ambiguous site resolution.
Do not issue real mutation probes. For repository-review regressions, use a
local copy of the readability fixtures and explicitly select
`github-copilot/claude-opus-5.5`, the configured reviewer model.

## Ambiguous terminology evaluation

Use `fixtures/readability-ambiguity.md` as a synthetic ticket description or as
a repository path-scope readability target. Do not use real Jira data. Both
review paths should identify every distinct unresolved term, including terms
in the checklist: `RAX`, `WP5`, `platform vanguard`, `high-confidence transient
failures`, `explicit safety limits`, `global and per-job controls`, `per-job
guardrails`, `squad-level permission`, `kill-switch/shadow mode`, `re-kick outcome
loop`, `pending kicks`, and `false-positive bound`. Repository feedback can group
related terms only if it makes each ambiguity explicit. Ticket feedback uses one
entry per distinct unresolved term, although one question may relate to several
entries.

For ticket reports, check that the Undefined and Ambiguous Terms table appears
before detailed feedback. Every reported term must have a row with its exact
safe excerpt, full source location, missing meaning, clarification needed, and
feedback/question IDs. Check terms from all checklist items, not only the prose.
An ordinary editorial issue must not become a terminology row. Confirm that
pipe characters and line breaks cannot break table cells, while JSON strings
remain unchanged. Complete reviews with no terminology findings must say none
were found. Incomplete reviews must qualify that absence to available reviewed
text and refer to Coverage. The table must not replace detailed feedback or
questions, invent definitions, or add fields to the JSON contract.

The defined term `run` and the ordinary technical term `API` are negative
controls: do not request definitions merely because these terms occur. Preserve
the command verbatim. In ticket drafts, retain unresolved wording and put author
questions outside the copyable text. Repository reviews must keep consequential
ambiguities in substantive findings and apply the requested severity/finding
filters. Use a low severity floor and a sufficiently large finding allowance
when evaluating exhaustive reporting, then test filtering separately.

`test_readability_ambiguity_contract.py` checks prompt wiring and safeguards.
These static checks do not prove model compliance. A model evaluation must also
check source locations, excerpts, distinct-term coverage, and preserved meaning.
