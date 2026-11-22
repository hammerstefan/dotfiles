#!/usr/bin/env python3
"""Offline gates for wayfinder_hwt.py: real git, stub gh, hwt and opencode.

Any failure disqualifies the run. Run from anywhere:

    python3 config/opencode/skills/wayfinder-hwt/tests/test_wayfinder_hwt.py
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
SCRIPT = SKILL / "scripts" / "wayfinder_hwt.py"
REPO_URL = "https://github.com/acme/demo/issues"


def write_stub(bin_dir: Path, name: str, body: str) -> None:
    path = bin_dir / name
    path.write_text("#!/usr/bin/env python3\n" + body)
    path.chmod(0o755)


GH_STUB = r"""
import json, re, sys, os
args = sys.argv[1:]
fix = os.environ["WF_FIXTURES"]
def emit(obj): print(json.dumps(obj))
if args[:2] == ["repo", "view"]:
    emit(json.load(open(f"{fix}/repo.json"))); raise SystemExit
if args[:2] == ["issue", "list"]:
    emit(json.load(open(f"{fix}/maps.json"))); raise SystemExit
if args[:2] == ["issue", "view"]:
    number, fields = args[2], args[4]
    data = json.load(open(f"{fix}/issue-{number}.json"))
    emit({k: data[k] for k in fields.split(",") if k in data}); raise SystemExit
if args[:2] == ["api", "graphql"]:
    query = args[args.index("-f") + 1]
    if "subIssues" in query:
        print(open(f"{fix}/children.json").read()); raise SystemExit
    number = int(re.search(r"issue\(number: (\d+)\)", query).group(1))
    print(open(f"{fix}/blockers-{number}.json").read()); raise SystemExit
sys.stderr.write(f"gh stub: unhandled {args}\n"); raise SystemExit(1)
"""

HWT_STUB = r"""
import json, os, sys
argv = sys.argv[1:]
if os.environ.get("WF_HWT_LOG"):
    with open(os.environ["WF_HWT_LOG"], "a") as fh:
        fh.write(json.dumps(argv) + "\n")
if os.environ.get("WF_HWT_REFUSE"):
    sys.stderr.write("hwt: refused: a checkout already exists\n"); raise SystemExit(1)
def value(flag):
    return argv[argv.index(flag) + 1] if flag in argv else ""
branch = argv[-1]
repo = os.environ.get("WF_REPO", os.getcwd())
checkout = os.environ.get("WF_CHECKOUT_BASE", "/tmp") + "/" + branch
if "-n" in argv:
    print(f"hwt: repository {repo}")
    print(f"hwt: checkout {checkout} (branch {branch})")
    print("hwt: session new")
    task = value("--task-file")
    print(f"hwt: task {os.path.getsize(task)} characters from {task}")
    print("hwt: goal " + open(value("--goal-file")).read().strip())
    print(f"hwt: herdr space.new {value('--space-name')} --folder {branch}")
    print("hwt: focus stays on the space it is on now")
else:
    print(f"hwt: {branch} -> {checkout}")
    print(json.dumps({"space": "space-123"}))
"""

OPENCODE_STUB = r"""
import json, os, sys
if os.environ.get("WF_NO_MODEL"):
    raise SystemExit(1)
print(json.dumps({"info": {"model": {
    "providerID": "zai-coding-plan", "id": "glm-5.3-flash", "variant": "high"}}}))
"""


class Harness:
    """One fixture tracker and repository per test."""

    def __init__(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="wayfinder-hwt-test-"))
        self.bin = self.root / "bin"
        self.bin.mkdir()
        for name, body in (
            ("gh", GH_STUB),
            ("hwt", HWT_STUB),
            ("opencode", OPENCODE_STUB),
        ):
            write_stub(self.bin, name, body)
        self.fixtures = self.root / "fixtures"
        self.fixtures.mkdir()
        self.repo = self.root / "demo"
        self.repo.mkdir()
        self.run_git("init", "-q")
        self.run_git("config", "user.email", "test@example.com")
        self.run_git("config", "user.name", "test")
        (self.repo / "AGENTS.md").write_text("# rules\n")
        (self.repo / "file.txt").write_text("hello\n")
        self.run_git("add", ".")
        self.run_git("commit", "-qm", "init")
        self.run_git("remote", "add", "origin", str(self.root / "origin.git"))
        self.run_git("init", "-q", "--bare", str(self.root / "origin.git"))
        self.run_git("push", "-q", "origin", "HEAD:refs/heads/main")
        self.run_git("branch", "-q", "--set-upstream-to=origin/main")
        self.write_fixtures()

    def write_fixtures(self) -> None:
        def ticket(
            number,
            title,
            state="OPEN",
            assignees=None,
            labels=None,
            body="",
            blockers=None,
        ):
            return {
                "number": number,
                "title": title,
                "state": state,
                "labels": [{"name": label} for label in (labels or [])],
                "assignees": [{"login": who} for who in (assignees or [])],
                "body": body or f"## Question\n\nbody of #{number}\n",
                "url": f"{REPO_URL}/{number}",
            }

        tickets = [
            ticket(20, "Implement the proxy egress fence", labels=["wayfinder:task"]),
            ticket(
                21,
                "Decide the plane workshop provisioning and proxy lifecycle",
                assignees=["hammerstefan"],
                labels=["wayfinder:grilling"],
            ),
            ticket(
                23,
                "Build the plane workshop",
                state="CLOSED",
                labels=["wayfinder:prototype"],
            ),
            ticket(
                18,
                "Verify the v0.56.0 binary in the plane workshop",
                labels=["wayfinder:task"],
            ),
            ticket(25, "Research the egress allowlist options"),
            ticket(
                24,
                "Write the acceptance task and enforce the proxy allowlist",
                labels=["wayfinder:task"],
            ),
            ticket(30, "Implement the proxy egress fence", labels=["wayfinder:task"]),
            ticket(
                26,
                "Research the retry budget for egress",
                labels=["wayfinder:research"],
            ),
        ]
        for item in tickets:
            path = self.fixtures / f"issue-{item['number']}.json"
            path.write_text(json.dumps(item))
        (self.fixtures / "repo.json").write_text(
            json.dumps({"owner": {"login": "acme"}, "name": "demo"})
        )
        (self.fixtures / "maps.json").write_text(
            json.dumps(
                [{"number": 44, "title": "Plane workshop map", "url": f"{REPO_URL}/44"}]
            )
        )
        (self.fixtures / "issue-44.json").write_text(
            json.dumps(
                {
                    "body": "## Destination\n\nA working plane workshop.\n"
                    "## Notes\n\nBe careful.\n"
                    "## Decisions so far\n\n- none\n",
                    "title": "Plane workshop map",
                    "number": 44,
                    "url": f"{REPO_URL}/44",
                }
            )
        )
        children = [
            {
                "number": 20,
                "title": "Implement the proxy egress fence",
                "state": "OPEN",
                "assignees": {"nodes": []},
                "labels": {"nodes": [{"name": "wayfinder:task"}]},
                "blockedBy": {"nodes": []},
                "url": f"{REPO_URL}/20",
            },
            {
                "number": 21,
                "title": "Decide the plane workshop provisioning",
                "state": "OPEN",
                "assignees": {"nodes": [{"login": "hammerstefan"}]},
                "labels": {"nodes": [{"name": "wayfinder:grilling"}]},
                "blockedBy": {"nodes": []},
                "url": f"{REPO_URL}/21",
            },
            {
                "number": 23,
                "title": "Build the plane workshop",
                "state": "CLOSED",
                "assignees": {"nodes": []},
                "labels": {"nodes": [{"name": "wayfinder:prototype"}]},
                "blockedBy": {"nodes": []},
                "url": f"{REPO_URL}/23",
            },
            {
                "number": 18,
                "title": "Verify the v0.56.0 binary",
                "state": "OPEN",
                "assignees": {"nodes": []},
                "labels": {"nodes": [{"name": "wayfinder:task"}]},
                "blockedBy": {
                    "nodes": [
                        {
                            "number": 23,
                            "title": "Build the plane workshop",
                            "state": "OPEN",
                        }
                    ]
                },
                "url": f"{REPO_URL}/18",
            },
            {
                "number": 24,
                "title": "Write the acceptance task and enforce the proxy allowlist",
                "state": "OPEN",
                "assignees": {"nodes": []},
                "labels": {"nodes": [{"name": "wayfinder:task"}]},
                "blockedBy": {"nodes": []},
                "url": f"{REPO_URL}/24",
            },
            {
                "number": 25,
                "title": "Research the egress allowlist options",
                "state": "OPEN",
                "assignees": {"nodes": []},
                "labels": {"nodes": []},
                "blockedBy": {"nodes": []},
                "url": f"{REPO_URL}/25",
            },
        ]
        (self.fixtures / "children.json").write_text(
            json.dumps(
                {"data": {"repository": {"issue": {"subIssues": {"nodes": children}}}}}
            )
        )
        (self.fixtures / "blockers-18.json").write_text(
            json.dumps(
                {
                    "data": {
                        "repository": {
                            "issue": {
                                "blockedBy": {
                                    "nodes": [
                                        {
                                            "number": 23,
                                            "title": "Build the plane workshop",
                                            "state": "OPEN",
                                        }
                                    ]
                                }
                            }
                        }
                    }
                }
            )
        )
        for number in (20, 21, 23, 24, 25, 30, 26, 44):
            if not (self.fixtures / f"blockers-{number}.json").exists():
                (self.fixtures / f"blockers-{number}.json").write_text(
                    json.dumps(
                        {
                            "data": {
                                "repository": {"issue": {"blockedBy": {"nodes": []}}}
                            }
                        }
                    )
                )

    def env(self, **extra) -> dict:
        base = {
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "WF_FIXTURES": str(self.fixtures),
            "WF_REPO": str(self.repo),
            "WF_CHECKOUT_BASE": str(self.root / "checkouts"),
            "OPENCODE_SESSION_ID": "ses_test",
            "HOME": os.environ.get("HOME", str(self.root)),
        }
        base.update(extra)
        return base

    def run(self, *argv, expect=0, extra_env=None) -> subprocess.CompletedProcess:
        result = subprocess.run(
            [sys.executable, str(SCRIPT), *argv],
            capture_output=True,
            text=True,
            env=self.env(**(extra_env or {})),
            cwd=str(self.repo),
        )
        if expect is not None and result.returncode != expect:
            raise AssertionError(
                f"exit {result.returncode}, wanted {expect}\n"
                f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
            )
        return result

    def run_git(self, *argv) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", "-C", str(self.repo), *argv],
            capture_output=True,
            text=True,
            check=True,
        )

    def cleanup(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)


def write_notes(run: Path, slug: str, kind: str = "task") -> None:
    notes = run / "notes"
    notes.mkdir(parents=True, exist_ok=True)
    pr = f"and `gh pr view wayfinder/{slug} --json state --jq .state` prints OPEN"
    if kind == "research":
        pr = "and `git ls-remote --heads origin research/{slug}` lists the branch"
    (notes / f"{slug}.md").write_text(
        f"## Why\n\nThe map needs {slug} decided.\n\n"
        f"## Files\n\n`AGENTS.md` and the map.\n\n"
        f"## Done when\n\nThe work exists {pr}.\n\n"
        f"## Goal\n\nThe work exists {pr}.\n"
    )


class WayfinderHwt(unittest.TestCase):
    def setUp(self) -> None:
        self.h = Harness()

    def tearDown(self) -> None:
        self.h.cleanup()

    # --- plan ---

    def test_plan_frontier_filters_and_skips(self) -> None:
        run = self.h.root / "run"
        result = self.h.run("plan", "--frontier", "--json", str(run / "plan.json"))
        self.assertIn(
            "frontier: 3 unclaimed and unblocked of 6 open children", result.stdout
        )
        self.assertIn("#20    wayfinder/proxy-egress-fence", result.stdout)
        self.assertIn("space #44:20 proxy-egress-fence  type task", result.stdout)
        self.assertIn("#25    skipped: no wayfinder type label", result.stdout)
        self.assertNotIn("skipped: claimed by hammerstefan", result.stdout)
        self.assertNotIn("#23    skipped: closed", result.stdout)
        self.assertNotIn(
            "#18    skipped: blocked by #23 Build the plane workshop (open)",
            result.stdout,
        )
        self.assertIn("#25    skipped: no wayfinder type label", result.stdout)
        self.assertIn("## Destination", result.stdout)
        self.assertIn("body of #20", result.stdout)
        self.assertNotIn("body of #21", result.stdout)
        self.assertIn("model zai-coding-plan/glm-5.3-flash#high", result.stdout)
        plan = json.loads((run / "plan.json").read_text())
        passable = [t["number"] for t in plan["tickets"] if t["passable"]]
        self.assertEqual(passable, [20, 24])
        self.assertEqual(plan["model"], "zai-coding-plan/glm-5.3-flash#high")
        self.assertEqual(plan["base"], "HEAD")

    def test_plan_explicit_numbers(self) -> None:
        result = self.h.run("plan", "20", "24")
        self.assertNotIn("frontier:", result.stdout)
        self.assertIn("#20    wayfinder/proxy-egress-fence", result.stdout)

    def test_plan_explicit_shows_skip_reasons(self) -> None:
        result = self.h.run("plan", "20", "21", "18")
        self.assertIn("#21    skipped: claimed by hammerstefan", result.stdout)
        self.assertIn(
            "#18    skipped: blocked by #23 Build the plane workshop (open)",
            result.stdout,
        )
        self.assertNotIn("body of #18", result.stdout)

    def test_plan_hash_prefixed_numbers(self) -> None:
        result = self.h.run("plan", "#20", "#24")
        self.assertIn("wayfinder/proxy-egress-fence", result.stdout)

    def test_plan_model_unknown_when_no_session(self) -> None:
        result = self.h.run(
            "plan", "20", extra_env={"WF_NO_MODEL": "1", "OPENCODE_SESSION_ID": ""}
        )
        self.assertIn("model unknown", result.stdout)
        self.assertIn("sessions take the default", result.stdout)

    def test_plan_all_skipped_fails(self) -> None:
        result = self.h.run("plan", "21", expect=1)
        self.assertIn("every selected ticket is skipped", result.stderr)

    def test_plan_no_map(self) -> None:
        (self.h.fixtures / "maps.json").write_text("[]")
        result = self.h.run("plan", "20", expect=1)
        self.assertIn("no open wayfinder:map issue", result.stderr)

    def test_plan_ambiguous_map_asks(self) -> None:
        (self.h.fixtures / "maps.json").write_text(
            json.dumps(
                [
                    {
                        "number": 44,
                        "title": "Plane workshop map",
                        "url": f"{REPO_URL}/44",
                    },
                    {
                        "number": 45,
                        "title": "Train workshop map",
                        "url": f"{REPO_URL}/45",
                    },
                ]
            )
        )
        result = self.h.run("plan", "20", expect=2)
        self.assertIn("several maps are open", result.stderr)
        self.assertIn("#45", result.stderr)

    def test_plan_slug_collision_then_override(self) -> None:
        result = self.h.run("plan", "20", "30", expect=2)
        self.assertIn("slug collision on proxy-egress-fence", result.stderr)
        result = self.h.run("plan", "20", "30", "--slug", "30=proxy-egress-fence-two")
        self.assertIn("wayfinder/proxy-egress-fence-two", result.stdout)

    def test_plan_research_branch_prefix(self) -> None:
        result = self.h.run("plan", "26")
        self.assertIn("research/retry-budget-egress", result.stdout)

    def test_plan_lists_running_worktrees(self) -> None:
        self.h.run_git(
            "worktree", "add", "-q", "-b", "wayfinder/old", str(self.h.root / "old")
        )
        result = self.h.run("plan", "20")
        self.assertIn("wayfinder/old ->", result.stdout)

    # --- render ---

    def prep(self, slug: str, number: str = "20", goal_type: str = "task") -> Path:
        run = self.h.root / "run"
        self.h.run("plan", number, "--json", str(run / "plan.json"))
        write_notes(run, slug, goal_type)
        self.h.run(
            "render",
            "--plan",
            str(run / "plan.json"),
            "--notes",
            str(run / "notes"),
            "--out",
            str(run),
        )
        return run

    def test_render_fills_template_without_leftovers(self) -> None:
        run = self.prep("proxy-egress-fence")
        brief = (run / "hwt-prompt-proxy-egress-fence.md").read_text()
        self.assertNotIn("{{", brief)
        self.assertIn("Checkout: PENDING: from the spawn dry run", brief)
        self.assertIn("`/wayfinder #44 #20`", brief)
        self.assertIn("wayfinder:task", brief)
        self.assertIn("wayfinder/proxy-egress-fence", brief)
        self.assertIn(
            "[Plane workshop map](https://github.com/acme/demo/issues/44)", brief
        )
        self.assertIn("Claim the ticket: `gh issue edit 20 --add-assignee @me`", brief)
        self.assertIn("Merge it only as", brief)
        self.assertIn(
            "disable-model-invocation", brief
        )  # the note spawned sessions read
        self.assertIn("todowrite", brief)
        goal = (run / "hwt-goal-proxy-egress-fence.md").read_text()
        self.assertIn("prints OPEN", goal)

    def test_render_research_push_rule(self) -> None:
        run = self.h.root / "run"
        self.h.run("plan", "26", "--json", str(run / "plan.json"))
        write_notes(run, "retry-budget-egress", "research")
        self.h.run(
            "render",
            "--plan",
            str(run / "plan.json"),
            "--notes",
            str(run / "notes"),
            "--out",
            str(run),
        )
        brief = (run / "hwt-prompt-retry-budget-egress.md").read_text()
        self.assertIn("research/retry-budget-egress", brief)
        self.assertIn("open no pull request for it", brief)
        self.assertIn("wayfinder:research", brief)

    def test_render_missing_notes_fails(self) -> None:
        run = self.h.root / "run"
        self.h.run("plan", "20", "--json", str(run / "plan.json"))
        result = self.h.run(
            "render",
            "--plan",
            str(run / "plan.json"),
            "--notes",
            str(run / "notes"),
            "--out",
            str(run),
            expect=1,
        )
        self.assertIn("no notes for", result.stderr)

    def test_render_missing_section_fails(self) -> None:
        run = self.h.root / "run"
        self.h.run("plan", "20", "--json", str(run / "plan.json"))
        notes = run / "notes"
        notes.mkdir(parents=True)
        (notes / "proxy-egress-fence.md").write_text("## Why\n\nwhy\n")
        result = self.h.run(
            "render",
            "--plan",
            str(run / "plan.json"),
            "--notes",
            str(run / "notes"),
            "--out",
            str(run),
            expect=1,
        )
        self.assertIn("missing sections", result.stderr)

    # --- spawn ---

    def test_spawn_dry_run_planned_only(self) -> None:
        run = self.prep("proxy-egress-fence")
        self.h.run("spawn", "--out", str(run), "--repo", str(self.h.repo))
        brief = (run / "hwt-prompt-proxy-egress-fence.md").read_text()
        self.assertIn(
            f"Checkout: {self.h.root / 'checkouts' / 'wayfinder' / 'proxy-egress-fence'}",
            brief,
        )
        manifest = (run / "manifest.md").read_text()
        self.assertIn("planned only", manifest)
        self.assertIn("| #20 Implement the proxy egress fence", manifest)
        self.assertIn("Base: HEAD", manifest)
        self.assertIn("zai-coding-plan/glm-5.3-flash#high", manifest)

    def test_spawn_go_records_calls_and_unsets_upstream(self) -> None:
        run = self.prep("proxy-egress-fence")
        log = self.h.root / "hwt-calls.log"
        # The branch exists and tracks origin/main, as hwt leaves it: the run
        # must unset that upstream so `git push` creates origin/<branch>.
        self.h.run_git("branch", "wayfinder/proxy-egress-fence", "origin/main")
        self.h.run_git(
            "branch", "--set-upstream-to=origin/main", "wayfinder/proxy-egress-fence"
        )
        self.h.run(
            "spawn",
            "--out",
            str(run),
            "--repo",
            str(self.h.repo),
            "--go",
            extra_env={"WF_HWT_LOG": str(log)},
        )
        calls = [json.loads(line) for line in log.read_text().splitlines()]
        self.assertEqual(len(calls), 2)  # dry run, then spawn
        self.assertIn("-n", calls[0])
        self.assertNotIn("-n", calls[1])
        for argv in calls:
            self.assertIn("-b", argv)
            self.assertIn("--no-focus", argv)
            self.assertIn("--space-name", argv)
            self.assertIn("#44:20 proxy-egress-fence", argv)
        upstream = subprocess.run(
            [
                "git",
                "-C",
                str(self.h.repo),
                "rev-parse",
                "--abbrev-ref",
                "wayfinder/proxy-egress-fence@{upstream}",
            ],
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(upstream.returncode, 0)  # unset, so push works
        manifest = (run / "manifest.md").read_text()
        self.assertIn("| yes |", manifest)

    def test_spawn_refusal_recorded_and_continues(self) -> None:
        run = self.h.root / "run"
        self.h.run("plan", "20", "24", "--json", str(run / "plan.json"))
        write_notes(run, "proxy-egress-fence")
        write_notes(run, "acceptance-task-enforce-proxy")
        self.h.run(
            "render",
            "--plan",
            str(run / "plan.json"),
            "--notes",
            str(run / "notes"),
            "--out",
            str(run),
        )
        result = self.h.run(
            "spawn",
            "--out",
            str(run),
            "--repo",
            str(self.h.repo),
            "--go",
            extra_env={"WF_HWT_REFUSE": "1"},
            expect=1,
        )
        self.assertIn("hwt refused", result.stderr)
        manifest = (run / "manifest.md").read_text()
        self.assertIn("## Refused", manifest)
        self.assertIn("#20 Implement the proxy egress fence", manifest)
        self.assertIn("#24 Write the acceptance task", manifest)

    def test_spawn_verify_rejects_wrong_repository(self) -> None:
        run = self.prep("proxy-egress-fence")
        result = self.h.run(
            "spawn",
            "--out",
            str(run),
            "--repo",
            str(self.h.repo),
            extra_env={"WF_REPO": "/somewhere/else"},
            expect=1,
        )
        self.assertIn("dry run names repository", result.stderr)

    def test_spawn_verify_rejects_moved_window(self) -> None:
        run = self.prep("proxy-egress-fence")
        stub = self.h.bin / "hwt"
        stub.write_text(
            stub.read_text().replace(
                "stays on the space", "takes the window to the space"
            )
        )
        result = self.h.run(
            "spawn", "--out", str(run), "--repo", str(self.h.repo), expect=1
        )
        self.assertIn("would move the window", result.stderr)


class StructureGates(unittest.TestCase):
    """Script-verifiable structural gates on the skill's own files."""

    def test_command_is_thin(self) -> None:
        command = Path(SKILL.parent.parent / "commands" / "wayfinder-hwt.md")
        lines = command.read_text().splitlines()
        self.assertLessEqual(len(lines), 12, "command wrapper grew")
        self.assertIn("wayfinder-hwt", command.read_text())

    def test_injected_context_is_fraction_of_the_old(self) -> None:
        # The old flow injected the 254-line command plus the 254-line hwt
        # skill. The thin command plus this skill must stay well under that.
        command = Path(SKILL.parent.parent / "commands" / "wayfinder-hwt.md")
        total = len(command.read_text().splitlines()) + len(
            (SKILL / "SKILL.md").read_text().splitlines()
        )
        self.assertLessEqual(total, 200, "injected context grew past 200 lines")

    def test_script_has_three_verbs(self) -> None:
        text = SCRIPT.read_text()
        for verb in ("plan", "render", "spawn"):
            self.assertRegex(text, rf'add_parser\(\s*"{verb}"')

    def test_template_placeholders_are_renderable(self) -> None:
        import importlib.util

        spec = importlib.util.spec_from_file_location("wayfinder_hwt", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        template = (SKILL / "references" / "brief-template.md").read_text()
        placeholders = set(re.findall(r"\{\{([A-Z_]+)\}\}", template))
        ticket = {
            "slug": "s",
            "type": "task",
            "branch": "wayfinder/s",
            "url": "u",
            "number": 1,
            "title": "t",
            "map_number": 44,
            "map_title": "m",
            "map_url": "u",
        }
        plan = {"repo": "r", "base": "b", "map": {"number": 44}}
        sections = {name.lower(): "x" for name in module.REQUIRED_NOTES}
        module.render_ticket(template, plan, ticket, sections)

    def test_evals_parse(self) -> None:
        evals = json.loads((SKILL / "evals" / "evals.json").read_text())
        self.assertGreaterEqual(len(evals["evals"]), 4)
        self.assertEqual(evals["skill_name"], "wayfinder-hwt")


if __name__ == "__main__":
    unittest.main(verbosity=2)
