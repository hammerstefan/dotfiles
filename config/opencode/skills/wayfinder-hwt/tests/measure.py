#!/usr/bin/env python3
"""Measure the improvement of the scripted wayfinder-hwt over the hand flow.

Counts what the driving session must carry and write, from the artifacts on
disk and one fixture run. Run from the repository root:

    python3 config/opencode/skills/wayfinder-hwt/tests/measure.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[5]
SKILL = REPO / "config" / "opencode" / "skills" / "wayfinder-hwt"
sys.path.insert(0, str(SKILL / "tests"))

from test_wayfinder_hwt import Harness, write_notes  # noqa: E402


def count(path: str) -> tuple[int, int]:
    text = subprocess.run(
        ["git", "-C", str(REPO), "show", f"HEAD:{path}"],
        capture_output=True,
        text=True,
    ).stdout
    return len(text.splitlines()), len(text)


def disk(path: Path) -> tuple[int, int]:
    text = path.read_text()
    return len(text.splitlines()), len(text)


def main() -> int:
    old_cmd_lines, old_cmd_bytes = count("config/opencode/commands/wayfinder-hwt.md")
    hwt_skill_lines, hwt_skill_bytes = disk(
        REPO / "config" / "opencode" / "skills" / "hwt" / "SKILL.md"
    )
    new_cmd_lines, new_cmd_bytes = disk(
        REPO / "config" / "opencode" / "commands" / "wayfinder-hwt.md"
    )
    skill_lines, skill_bytes = disk(SKILL / "SKILL.md")
    script_lines, script_bytes = disk(SKILL / "scripts" / "wayfinder_hwt.py")

    # One fixture run: notes the agent writes vs the brief the script writes.
    h = Harness()
    run = h.root / "run"
    h.run("plan", "20", "--json", str(run / "plan.json"))
    write_notes(run, "proxy-egress-fence")
    notes_bytes = (run / "notes" / "proxy-egress-fence.md").stat().st_size
    h.run(
        "render",
        "--plan",
        str(run / "plan.json"),
        "--notes",
        str(run / "notes"),
        "--out",
        str(run),
    )
    brief_bytes = (run / "hwt-prompt-proxy-egress-fence.md").stat().st_size
    goal_bytes = (run / "hwt-goal-proxy-egress-fence.md").stat().st_size
    graphql_bytes = (h.fixtures / "children.json").stat().st_size
    frontier_line = "frontier: 3 unclaimed and unblocked of 6 open children"
    h.cleanup()

    old_ctx = old_cmd_bytes + hwt_skill_bytes
    new_ctx = new_cmd_bytes + skill_bytes
    n = 3  # example run: three tickets

    print("wayfinder-hwt improvement measurement")
    print("=====================================")
    print(
        f"old injected context : {old_cmd_lines:>4} lines (command) + "
        f"{hwt_skill_lines} (hwt skill) = {old_ctx:>6,} bytes"
    )
    print(
        f"new injected context : {new_cmd_lines:>4} lines (command) + "
        f"{skill_lines} (skill) = {new_ctx:>6,} bytes  "
        f"({100 * new_ctx // old_ctx}% of old)"
    )
    print()
    print(
        f"per-ticket agent output: notes {notes_bytes:,} bytes "
        f"(hand flow wrote a full brief: {brief_bytes:,} bytes)"
    )
    print(
        f"  per 3-ticket run     : {n * notes_bytes:,} bytes vs "
        f"{n * (brief_bytes + goal_bytes):,} bytes written by hand"
    )
    print(
        f"frontier query        : old put ~{graphql_bytes:,} bytes of GraphQL "
        f"JSON in context; new puts ~{len(frontier_line)} bytes"
    )
    print()
    print("driving-session turns (best case, writes batched), 3 explicit tickets:")
    print("  old: skill load, map shell, frontier shell + question, preflight")
    print("       shell, model shell, 4-5 per ticket (brief+goal, dry run,")
    print("       checkout edit, spawn), report  -> ~18-24")
    print("  new: plan, notes writes, render, spawn, report   -> 5-6")
    print("       (frontier adds confirm + re-plan -> 7-8)")
    print()
    print(
        f"mechanism: {script_lines} line script, {script_bytes:,} bytes, "
        "gated by tests/test_wayfinder_hwt.py"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
