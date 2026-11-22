#!/usr/bin/env python3
"""Plan, render and spawn hwt worktree sessions for wayfinder tickets.

Verbs:
  plan    find the open wayfinder:map issue, compute the frontier when asked,
          preflight each ticket skip-first, derive slug, branch, space name,
          base and model, and list the worktrees already running
  render  render one brief and one goal per passable ticket from a plan and
          per-ticket notes
  spawn   dry-run hwt, check what it printed, inject the checkout path, spawn

The plan is the single source of truth for every rendered brief, so the shared
blocks (wayfinder skill note, map and ticket references, push rules, report
protocol) cannot drift between briefs.

Exit codes: 0 ok, 1 refused or failed, 2 bad usage or an answer needed from
the person (an ambiguous map, a slug collision).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ARTICLES = {
    "a",
    "an",
    "and",
    "for",
    "from",
    "in",
    "into",
    "of",
    "on",
    "or",
    "the",
    "to",
    "with",
}
LEADING_VERBS = {
    "add",
    "apply",
    "audit",
    "build",
    "chart",
    "choose",
    "close",
    "conclude",
    "create",
    "cut",
    "debug",
    "decide",
    "define",
    "document",
    "drop",
    "extract",
    "fix",
    "grill",
    "implement",
    "investigate",
    "keep",
    "land",
    "make",
    "measure",
    "move",
    "provision",
    "record",
    "refresh",
    "remove",
    "rename",
    "replace",
    "research",
    "resolve",
    "retire",
    "run",
    "split",
    "state",
    "stop",
    "teach",
    "test",
    "update",
    "verify",
    "write",
}
TYPES = ("research", "prototype", "grilling", "task")
WORKTREE_PREFIXES = ("wayfinder/", "research/")
WAYFINDER_SKILL_PATH = Path.home() / ".agents" / "skills" / "wayfinder" / "SKILL.md"
REQUIRED_NOTES = ("Why", "Files", "Done when", "Goal")
SECTION_RE = re.compile(r"^## +(.+?)\s*$", re.MULTILINE)

TYPE_METHOD = {
    "grilling": (
        "Work the decision with the person: load the `grilling` and "
        "`domain-modeling` skills, ask through the `question` tool, and never "
        "answer your own questions."
    ),
    "prototype": (
        "Load the `prototype` skill, build the cheap artifact, and link it "
        "from the ticket."
    ),
    "research": (
        "Load the `research` skill, investigate against primary sources, and "
        "write the findings file where the repository keeps such notes, "
        "citing each claim."
    ),
    "task": (
        "Deliver what the ticket names and verify it on this host; hand the "
        "person a precise checklist for what only they can do."
    ),
}

PUSH_RULE_PR = (
    "Push `{branch}` and open one pull request whose body names the map and "
    "the ticket. Merge it only as the repository's tracker law states."
)
PUSH_RULE_RESEARCH = (
    "Push `{branch}` and open no pull request for it; it is a throwaway "
    "record, and the repository's tracker law carries the findings to `main`."
)


def fail(message: str, code: int = 1) -> "NoReturn":  # type: ignore[name-defined]
    print(f"wayfinder-hwt: {message}", file=sys.stderr)
    raise SystemExit(code)


class Refusal(Exception):
    """One ticket cannot be spawned; the run records it and continues."""


def run(
    argv: list[str], cwd: str | None = None, check: bool = False
) -> subprocess.CompletedProcess:
    try:
        result = subprocess.run(
            argv, cwd=cwd, capture_output=True, text=True, check=False
        )
    except OSError as exc:
        fail(f"cannot run {argv[0]}: {exc}")
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        fail(f"{' '.join(argv[:3])} failed: {detail}")
    return result


def git(repo: str, *args: str, check: bool = False) -> subprocess.CompletedProcess:
    return run(["git", "-C", repo, *args], check=check)


def repo_root(path: str) -> str:
    result = git(path, "rev-parse", "--show-toplevel")
    if result.returncode != 0:
        fail(f"not a git repository: {path}")
    return result.stdout.strip()


def default_branch(repo: str) -> str:
    result = git(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if result.returncode == 0 and result.stdout.strip():
        return result.stdout.strip().split("/", 1)[-1]
    return "main"


def choose_base(repo: str, explicit: str | None) -> tuple[str, str]:
    if explicit:
        return explicit, "passed with --base"
    current = git(repo, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    branch = default_branch(repo)
    if current in (branch, f"origin/{branch}"):
        return "HEAD", f"the checkout is on {branch}"
    return (
        f"origin/{branch}",
        f"the checkout is on {current}, which is not {branch}; "
        f"basing on origin/{branch} keeps unrelated commits out of the pull request",
    )


def gh_json(argv: list[str]) -> dict:
    result = run(["gh", *argv])
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        fail(f"gh {' '.join(argv[:2])} failed: {detail}")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        fail(f"gh returned no JSON: {exc}")
    return {}


def gh_repo() -> tuple[str, str]:
    repository = gh_json(["repo", "view", "--json", "owner,name"])
    return repository["owner"]["login"], repository["name"]


def find_open_maps() -> list[dict]:
    return gh_json(
        [
            "issue",
            "list",
            "--label",
            "wayfinder:map",
            "--state",
            "open",
            "--json",
            "number,title,url",
        ],
    )


def issue_facts(number: int) -> dict:
    facts = gh_json(
        [
            "issue",
            "view",
            str(number),
            "--json",
            "number,title,state,labels,assignees,body,url",
        ]
    )
    facts["labels"] = [label["name"] for label in facts.get("labels", [])]
    facts["assignees"] = [who["login"] for who in facts.get("assignees", [])]
    return facts


def gh_graphql(owner: str, name: str, query: str) -> dict:
    result = run(["gh", "api", "graphql", "-f", f"query={query}"])
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        fail(f"gh api graphql failed: {detail}")
    return json.loads(result.stdout)["data"]["repository"]["issue"]


def open_blockers_of(owner: str, name: str, number: int) -> list[dict]:
    node = gh_graphql(
        owner,
        name,
        f"""
query {{
  repository(owner: "{owner}", name: "{name}") {{
    issue(number: {number}) {{
      blockedBy(first: 20) {{ nodes {{ number title state }} }}
    }}
  }}
}}
""",
    )
    return [
        {"number": item["number"], "title": item["title"]}
        for item in node["blockedBy"]["nodes"]
        if item["state"] == "OPEN"
    ]


def map_children(owner: str, name: str, map_number: int) -> list[dict]:
    """Every child of the map with the fields the frontier needs."""
    node = gh_graphql(
        owner,
        name,
        f"""
query {{
  repository(owner: "{owner}", name: "{name}") {{
    issue(number: {map_number}) {{
      subIssues(first: 100) {{
        nodes {{
          number title state url
          assignees(first: 5) {{ nodes {{ login }} }}
          labels(first: 10) {{ nodes {{ name }} }}
          blockedBy(first: 20) {{ nodes {{ number title state }} }}
        }}
      }}
    }}
  }}
}}
""",
    )
    children = []
    for item in node["subIssues"]["nodes"]:
        children.append(
            {
                "number": item["number"],
                "title": item["title"],
                "state": item["state"],
                "url": item.get("url", ""),
                "assignees": [who["login"] for who in item["assignees"]["nodes"]],
                "labels": [label["name"] for label in item["labels"]["nodes"]],
                "open_blockers": [
                    {"number": b["number"], "title": b["title"]}
                    for b in item["blockedBy"]["nodes"]
                    if b["state"] == "OPEN"
                ],
            }
        )
    return children


def slug_for(title: str) -> str:
    words = re.sub(r"[^a-z0-9 ]+", " ", title.lower()).split()
    if words and words[0] in LEADING_VERBS | {"re", "pre", "non"}:
        words = words[1:]
    kept = [word for word in words if word not in ARTICLES]
    return "-".join(kept[:4]) or "ticket"


def space_name_for(map_number: int, number: int, slug: str) -> str:
    """The Herdr space's name: map and ticket numbers, then the slug's first three words."""
    return f"#{map_number}:{number} " + "-".join(slug.split("-")[:3])


def branch_for(ticket_type: str, slug: str) -> str:
    prefix = "research" if ticket_type == "research" else "wayfinder"
    return f"{prefix}/{slug}"


def type_label_of(labels: list[str]) -> str:
    found = [
        label.split(":", 1)[1] for label in labels if label.startswith("wayfinder:")
    ]
    for label in found:
        if label in TYPES:
            return label
    return ""


def branch_state(repo: str, branch: str) -> tuple[bool, str]:
    exists = (
        git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}").returncode
        == 0
    )
    worktree = ""
    listing = git(repo, "worktree", "list", "--porcelain").stdout
    for block in listing.split("\n\n"):
        if f"branch refs/heads/{branch}" in block:
            for line in block.splitlines():
                if line.startswith("worktree "):
                    worktree = line.split(" ", 1)[1]
    return exists, worktree


def running_wayfinder_worktrees(repo: str) -> list[dict]:
    found = []
    listing = git(repo, "worktree", "list", "--porcelain").stdout
    for block in listing.split("\n\n"):
        path = ""
        branch = ""
        for line in block.splitlines():
            if line.startswith("worktree "):
                path = line.split(" ", 1)[1]
            elif line.startswith("branch "):
                branch = line.split(" ", 1)[1].removeprefix("refs/heads/")
        if branch.startswith(WORKTREE_PREFIXES):
            found.append({"branch": branch, "path": path})
    return found


def detect_model() -> tuple[str, str]:
    """This session's model as provider/model(#variant), or the reason it is unknown."""
    sid = os.environ.get("OPENCODE_SESSION_ID", "")
    if not sid:
        return "", "OPENCODE_SESSION_ID is unset"
    result = run(["opencode", "session", "export", sid])
    if result.returncode != 0:
        return "", "opencode session export failed"
    try:
        model = json.loads(result.stdout)["info"]["model"]
    except (json.JSONDecodeError, KeyError, TypeError):
        return "", "session export unreadable"
    ref = f"{model['providerID']}/{model['id']}"
    if model.get("variant"):
        ref += f"#{model['variant']}"
    return ref, ""


def check_wayfinder_skill() -> None:
    if not WAYFINDER_SKILL_PATH.is_file():
        fail(
            f"the wayfinder skill is not installed at {WAYFINDER_SKILL_PATH}; "
            "every spawned session is told to load it, so stop here"
        )


def resolve_map(explicit: int | None) -> dict:
    maps = find_open_maps()
    if explicit is not None:
        for issue in maps:
            if issue["number"] == explicit:
                return issue
        fail(f"no open wayfinder:map issue #{explicit}", 2)
    if not maps:
        fail("there is no open wayfinder:map issue in this repository")
    if len(maps) > 1:
        listing = "; ".join(f"#{m['number']} {m['title']}" for m in maps)
        fail(f"several maps are open: {listing}. Ask which one, then pass --map", 2)
    return maps[0]


def skip_reason(ticket: dict) -> str:
    """The first reason, in the command's order, that this ticket is not spawnable."""
    if ticket["assignees"]:
        return "claimed by " + ",".join(ticket["assignees"])
    if ticket["state"] != "OPEN":
        return ticket["state"].lower()
    if ticket["open_blockers"]:
        blocker = ticket["open_blockers"][0]
        return f"blocked by #{blocker['number']} {blocker['title']} (open)"
    if ticket["branch_exists"]:
        if ticket["worktree"]:
            return f"{ticket['branch']} is checked out at {ticket['worktree']}"
        return f"branch {ticket['branch']} already exists"
    if not ticket["type"]:
        return "no wayfinder type label"
    return ""


def finish_ticket(
    repo: str, map_number: int, ticket: dict, slug_overrides: dict[int, str]
) -> None:
    """Derive slug, branch, space name and branch state for one candidate."""
    slug = slug_overrides.get(ticket["number"]) or slug_for(ticket["title"])
    ticket["slug"] = slug
    ticket["type"] = type_label_of(ticket["labels"])
    ticket["branch"] = branch_for(ticket["type"], slug)
    exists, worktree = branch_state(repo, ticket["branch"])
    ticket["branch_exists"] = exists
    ticket["worktree"] = worktree
    ticket["space_name"] = space_name_for(map_number, ticket["number"], slug)
    ticket["skip_reason"] = skip_reason(ticket)
    ticket["passable"] = not ticket["skip_reason"]


def verb_plan(args: argparse.Namespace) -> int:
    check_wayfinder_skill()
    repo = repo_root(args.repo or ".")
    owner, name = gh_repo()
    map_issue = resolve_map(args.map)
    base, base_reason = choose_base(repo, args.base)
    slug_overrides = {}
    for pair in args.slug or []:
        number, _, slug = pair.partition("=")
        if not number.isdigit() or not slug:
            fail(f"--slug expects <number>=<slug>, got {pair!r}", 2)
        slug_overrides[int(number)] = slug

    if args.frontier:
        candidates = map_children(owner, name, map_issue["number"])
        open_count = len(candidates)
        candidates = [
            ticket
            for ticket in candidates
            if ticket["state"] == "OPEN"
            and not ticket["assignees"]
            and not ticket["open_blockers"]
        ]
        frontier_note = (
            f"frontier: {len(candidates)} unclaimed and unblocked of "
            f"{open_count} open children"
        )
    else:
        if not args.tickets:
            fail("give ticket numbers, or --frontier", 2)
        candidates = [issue_facts(number) for number in args.tickets]
        for ticket in candidates:
            ticket["open_blockers"] = open_blockers_of(owner, name, ticket["number"])
        frontier_note = f"{len(candidates)} tickets given"

    for ticket in candidates:
        finish_ticket(repo, map_issue["number"], ticket, slug_overrides)

    passable = [ticket for ticket in candidates if ticket["passable"]]
    skipped = [ticket for ticket in candidates if not ticket["passable"]]

    by_slug: dict[str, list[int]] = {}
    for ticket in passable:
        by_slug.setdefault(ticket["slug"], []).append(ticket["number"])
    collisions = {
        slug: numbers for slug, numbers in by_slug.items() if len(numbers) > 1
    }

    model, model_note = detect_model()
    worktrees = running_wayfinder_worktrees(repo)

    plan = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "repo": repo,
        "map": map_issue,
        "base": base,
        "base_reason": base_reason,
        "model": model,
        "model_note": model_note,
        "frontier_mode": bool(args.frontier),
        "tickets": candidates,
        "collisions": [
            {"slug": slug, "tickets": sorted(numbers)}
            for slug, numbers in sorted(collisions.items())
        ],
        "worktrees": worktrees,
    }
    if args.json:
        json_path = Path(args.json)
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps(plan, indent=2) + "\n")

    print(
        f"wayfinder-hwt: {repo}  map #{map_issue['number']} {map_issue['title']}  "
        f"base {base} ({base_reason})"
    )
    print(f"wayfinder-hwt: {frontier_note}")
    if model:
        print(f"wayfinder-hwt: model {model}")
    else:
        print(f"wayfinder-hwt: model unknown ({model_note}); sessions take the default")
    for ticket in passable:
        print(
            f"#{ticket['number']:<5} {ticket['branch']:<48} "
            f"space {ticket['space_name']}  type {ticket['type']}"
        )
        print(f"       {ticket['title']}")
    for ticket in skipped:
        print(f"#{ticket['number']:<5} skipped: {ticket['skip_reason']}")
        print(f"       {ticket['title']}")
    if collisions:
        for slug, numbers in sorted(collisions.items()):
            print(
                f"slug collision on {slug}: tickets {', '.join('#' + str(n) for n in numbers)}; "
                "ask which word to add, then re-run with --slug <number>=<slug>"
            )
    if worktrees:
        print("wayfinder and research worktrees already running:")
        for entry in worktrees:
            print(f"  {entry['branch']} -> {entry['path']}")

    map_body = gh_json(["issue", "view", str(map_issue["number"]), "--json", "body"])[
        "body"
    ]
    print("--- map body (read once: Destination, Notes, Decisions so far) ---")
    print(map_body.strip())
    for ticket in passable:
        body = gh_json(["issue", "view", str(ticket["number"]), "--json", "body"])[
            "body"
        ]
        print(f"--- ticket #{ticket['number']} body ---")
        print(body.strip())

    if not passable:
        fail("every selected ticket is skipped; nothing to spawn")
    if collisions:
        detail = "; ".join(
            f"{slug}: tickets {', '.join('#' + str(n) for n in numbers)}"
            for slug, numbers in sorted(collisions.items())
        )
        fail(
            f"slug collision on {detail}. Ask which word to add, then "
            "re-run with --slug <number>=<slug>",
            2,
        )
    return 0


def parse_notes(path: Path, slug: str) -> dict[str, str]:
    if not path.is_file():
        fail(f"no notes for {slug}: {path} is missing")
    text = path.read_text()
    sections: dict[str, str] = {}
    matches = list(SECTION_RE.finditer(text))
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        sections[match.group(1).strip().lower()] = text[start:end].strip()
    missing = [name for name in REQUIRED_NOTES if name.lower() not in sections]
    if missing:
        fail(
            f"{path} is missing sections: {', '.join('## ' + name for name in missing)}"
        )
    return sections


def render_ticket(
    template: str, plan: dict, ticket: dict, sections: dict[str, str]
) -> tuple[str, str]:
    ticket_type = ticket["type"]
    push_rule = (
        PUSH_RULE_RESEARCH.format(branch=ticket["branch"])
        if ticket_type == "research"
        else PUSH_RULE_PR.format(branch=ticket["branch"])
    )
    host = sections.get("host resources", "").strip() or (
        "No special host tooling is named for this ticket."
    )
    extra = sections.get("extra rules", "").strip()
    extra_rules = ""
    if extra:
        extra_rules = (
            "\n".join(
                f"- {line.lstrip('- ').strip()}"
                for line in extra.splitlines()
                if line.strip()
            )
            + "\n"
        )
    ask_before = sections.get("ask before", "").strip() or (
        "any step that destroys state or spends money"
    )
    values = {
        "CHECKOUT": "PENDING: from the spawn dry run",
        "REPO": plan["repo"],
        "BRANCH": ticket["branch"],
        "BASE": plan["base"],
        "MAP_NUMBER": str(ticket["map_number"]),
        "MAP_TITLE": ticket["map_title"],
        "MAP_URL": ticket["map_url"],
        "TICKET_NUMBER": str(ticket["number"]),
        "TICKET_TITLE": ticket["title"],
        "TICKET_URL": ticket["url"],
        "TYPE": ticket_type,
        "TYPE_METHOD": TYPE_METHOD[ticket_type],
        "WHY": sections["why"],
        "FILES": sections["files"],
        "HOST": host,
        "PUSH_RULE": push_rule,
        "RULES_EXTRA": extra_rules,
        "ASK_BEFORE": ask_before,
        "DONE_WHEN": sections["done when"],
    }
    brief = template
    for key, value in values.items():
        brief = brief.replace("{{" + key + "}}", value)
    leftover = re.findall(r"\{\{[A-Z_]+\}\}", brief)
    if leftover:
        fail(
            f"unfilled placeholders for {ticket['slug']}: "
            f"{', '.join(sorted(set(leftover)))}"
        )
    return brief.rstrip() + "\n", sections["goal"].strip() + "\n"


def verb_render(args: argparse.Namespace) -> int:
    plan_path = Path(args.plan)
    if not plan_path.is_file():
        fail(f"no plan at {plan_path}; run the plan verb first")
    plan = json.loads(plan_path.read_text())
    wanted = {int(number) for number in args.only.split(",")} if args.only else None
    notes_dir = Path(args.notes)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    template = Path(args.template).read_text()

    rendered = 0
    for ticket in plan["tickets"]:
        if not ticket["passable"]:
            continue
        if wanted is not None and ticket["number"] not in wanted:
            continue
        ticket["map_number"] = plan["map"]["number"]
        ticket["map_title"] = plan["map"]["title"]
        ticket["map_url"] = plan["map"].get("url", "")
        sections = parse_notes(notes_dir / f"{ticket['slug']}.md", ticket["slug"])
        brief, goal = render_ticket(template, plan, ticket, sections)
        prompt_path = out / f"hwt-prompt-{ticket['slug']}.md"
        goal_path = out / f"hwt-goal-{ticket['slug']}.md"
        prompt_path.write_text(brief)
        goal_path.write_text(goal)
        print(f"wayfinder-hwt: rendered {prompt_path} and {goal_path}")
        rendered += 1

    if rendered == 0:
        fail("no passable ticket had a notes file; write the notes first")
    plan["rendered"] = [t["slug"] for t in plan["tickets"] if t["passable"]]
    (out / "plan-rendered.json").write_text(json.dumps(plan, indent=2) + "\n")
    return 0


def verify_dry_run(
    text: str, repo: str, branch: str, goal: str, space_name: str
) -> str:
    checkout = ""
    for line in text.splitlines():
        if line.startswith("hwt: repository"):
            printed = line.split("hwt: repository", 1)[1].strip()
            if Path(printed).resolve() != Path(repo).resolve():
                raise Refusal(f"dry run names repository {printed}, not {repo}")
        elif line.startswith("hwt: checkout"):
            checkout = line.split("hwt: checkout", 1)[1].strip().split(" ", 1)[0]
            if branch not in line:
                raise Refusal(f"dry run checkout does not name {branch}: {line}")
        elif line.startswith("hwt: goal"):
            printed = line.split("hwt: goal", 1)[1].strip()
            if printed != goal.strip():
                raise Refusal(
                    "dry run goal does not match the goal file: "
                    f"printed {printed!r}, file {goal.strip()!r}"
                )
        elif line.startswith("hwt: herdr") and space_name not in line:
            raise Refusal(f"dry run space line does not name {space_name}: {line}")
        elif line.startswith("hwt: focus") and "stays on" not in line:
            raise Refusal(f"dry run would move the window: {line}")
    if not checkout:
        raise Refusal("dry run printed no checkout line")
    return checkout


def hwt_argv(repo: str, base: str, agent: str, model: str) -> list[str]:
    argv = ["hwt", "-r", repo, "-b", base, "--agent", agent, "--no-focus"]
    if model:
        argv += ["--model", model]
    return argv


def verb_spawn(args: argparse.Namespace) -> int:
    repo = repo_root(args.repo or ".")
    out = Path(args.out)
    plan_path = out / "plan-rendered.json"
    if not plan_path.is_file():
        fail(f"no rendered plan at {plan_path}; run the render verb first")
    plan = json.loads(plan_path.read_text())
    wanted = {int(number) for number in args.only.split(",")} if args.only else None
    base_argv = hwt_argv(
        repo, plan["base"], args.agent, args.model or plan.get("model", "")
    )

    spawned = []
    refused: list[dict] = []
    for ticket in plan["tickets"]:
        if not ticket["passable"]:
            continue
        if wanted is not None and ticket["number"] not in wanted:
            continue
        slug = ticket["slug"]
        prompt_path = out / f"hwt-prompt-{slug}.md"
        goal_path = out / f"hwt-goal-{slug}.md"
        if not prompt_path.is_file() or not goal_path.is_file():
            fail(f"render the briefs first: {prompt_path} or {goal_path} is missing")
        goal = goal_path.read_text()

        dry = run(
            [
                base_argv[0],
                "-n",
                *base_argv[1:],
                "--task-file",
                str(prompt_path),
                "--goal-file",
                str(goal_path),
                "--space-name",
                ticket["space_name"],
                ticket["branch"],
            ]
        )
        if dry.returncode != 0:
            detail = (dry.stderr or dry.stdout).strip().splitlines()
            refused.append(
                {
                    "ticket": ticket,
                    "reason": "hwt refused the dry run: "
                    + (detail[-1] if detail else f"exit {dry.returncode}"),
                }
            )
            continue
        try:
            checkout = verify_dry_run(
                dry.stdout, repo, ticket["branch"], goal, ticket["space_name"]
            )
        except Refusal as exc:
            refused.append({"ticket": ticket, "reason": str(exc)})
            continue

        brief = prompt_path.read_text()
        brief = re.sub(r"(?m)^Checkout: .*$", f"Checkout: {checkout}", brief, count=1)
        prompt_path.write_text(brief)

        if not args.go:
            print(
                f"wayfinder-hwt: planned #{ticket['number']} {ticket['branch']} "
                f"-> {checkout} (space {ticket['space_name']})"
            )
            spawned.append(
                {
                    "ticket": ticket,
                    "checkout": checkout,
                    "space_name": ticket["space_name"],
                    "space": "",
                    "spawned": False,
                }
            )
            continue

        real = run(
            [
                base_argv[0],
                *base_argv[1:],
                "--task-file",
                str(prompt_path),
                "--goal-file",
                str(goal_path),
                "--space-name",
                ticket["space_name"],
                ticket["branch"],
            ]
        )
        if real.returncode != 0:
            detail = (real.stderr or real.stdout).strip().splitlines()
            refused.append(
                {
                    "ticket": ticket,
                    "reason": "hwt refused the spawn: "
                    + (detail[-1] if detail else f"exit {real.returncode}"),
                }
            )
            continue
        printed = [
            line
            for line in real.stdout.splitlines()
            if line.startswith("hwt: ") and "->" in line
        ]
        space = ""
        blob = real.stdout[real.stdout.find("{") : real.stdout.rfind("}") + 1]
        if blob.strip().startswith("{"):
            try:
                space = json.loads(blob).get("space", "")
            except json.JSONDecodeError:
                space = ""
        upstream = git(
            repo, "rev-parse", "--abbrev-ref", f"{ticket['branch']}@{{upstream}}"
        )
        if upstream.returncode == 0:
            git(repo, "branch", "--unset-upstream", ticket["branch"])
        print(printed[0] if printed else f"wayfinder-hwt: spawned {ticket['branch']}")
        spawned.append(
            {
                "ticket": ticket,
                "checkout": checkout,
                "space_name": ticket["space_name"],
                "space": space,
                "spawned": True,
            }
        )

    manifest = [
        f"# Run {plan['generated_at']}",
        "",
        f"Repository: {plan['repo']}",
        f"Map: #{plan['map']['number']} {plan['map']['title']}",
        f"Base: {plan['base']} ({plan['base_reason']})",
        f"Model: {plan.get('model') or 'configured default'}",
        "",
        "| Ticket | Branch | Checkout | Space name | Space | Spawned |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for entry in spawned:
        ticket = entry["ticket"]
        manifest.append(
            f"| #{ticket['number']} {ticket['title']} | `{ticket['branch']}` "
            f"| {entry['checkout']} | {entry['space_name']} "
            f"| {entry['space'] or '-'} "
            f"| {'yes' if entry['spawned'] else 'planned only'} |"
        )
    manifest += ["", "## Briefs", ""]
    manifest += [
        f"- #{entry['ticket']['number']}: "
        f"{out / ('hwt-prompt-' + entry['ticket']['slug'] + '.md')} and "
        f"{out / ('hwt-goal-' + entry['ticket']['slug'] + '.md')}"
        for entry in spawned
    ]
    if refused:
        manifest += ["", "## Refused", ""]
        manifest += [
            f"- #{entry['ticket']['number']} {entry['ticket']['title']}: {entry['reason']}"
            for entry in refused
        ]
    (out / "manifest.md").write_text("\n".join(manifest) + "\n")
    print(f"wayfinder-hwt: manifest {out / 'manifest.md'}")
    for entry in refused:
        print(
            f"wayfinder-hwt: refused #{entry['ticket']['number']} "
            f"{entry['ticket']['title']}: {entry['reason']}",
            file=sys.stderr,
        )
    return 1 if refused else 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="wayfinder_hwt.py", description=__doc__)
    sub = parser.add_subparsers(dest="verb", required=True)

    plan = sub.add_parser(
        "plan", help="find the map, preflight tickets, derive branches"
    )
    plan.add_argument("tickets", nargs="*", type=lambda s: int(s.lstrip("#")))
    plan.add_argument(
        "--frontier", action="store_true", help="query the map's takeable tickets"
    )
    plan.add_argument("--map", type=int, default=None, help="map issue number")
    plan.add_argument("--repo", default=".")
    plan.add_argument("--base", default=None)
    plan.add_argument(
        "--slug",
        action="append",
        default=None,
        help="override one ticket's slug, as <number>=<slug>",
    )
    plan.add_argument("--json", default=None, help="write the plan to this path")
    plan.set_defaults(func=verb_plan)

    render = sub.add_parser("render", help="render briefs and goals")
    render.add_argument("--plan", required=True)
    render.add_argument("--notes", required=True)
    render.add_argument("--out", required=True)
    render.add_argument(
        "--template",
        default=str(
            Path(__file__).resolve().parent.parent / "references" / "brief-template.md"
        ),
    )
    render.add_argument("--only", default=None, help="ticket numbers, comma separated")
    render.set_defaults(func=verb_render)

    spawn = sub.add_parser("spawn", help="dry-run, verify, then spawn")
    spawn.add_argument("--out", required=True)
    spawn.add_argument("--repo", default=".")
    spawn.add_argument("--agent", default="opencode")
    spawn.add_argument("--model", default=None)
    spawn.add_argument("--only", default=None, help="ticket numbers, comma separated")
    spawn.add_argument(
        "--go", action="store_true", help="spawn; without it, dry run only"
    )
    spawn.set_defaults(func=verb_spawn)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
