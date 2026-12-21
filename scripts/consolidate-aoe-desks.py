#!/usr/bin/env python3
"""Consolidate the Build/Review and Personal Build/Personal Review AoE desks into the
own desks `work` and `personal`.

The desks plugin owns ~/.agent-of-empires/plugin-data/agent-of-empires.desks. This is a
one-time migration: it backs up that tree, writes the two full definitions and merged
stores, and moves the four old desk folders to the plugin's `removed/` folder so the
plugin does not re-read them. Run with the AoE daemon stopped.

Default is a dry run. Pass --apply to write (after stopping the daemon).
"""
import argparse
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path.home() / ".agent-of-empires" / "plugin-data" / "agent-of-empires.desks"
DESKS = Path.home() / ".config" / "agent-of-empires" / "desks"
BACKUPS = Path.home() / ".agent-of-empires" / "backups"
PLUGIN_SOURCE = Path.home() / ".local" / "share" / "aoe-dev-sources" / "agent-of-empires.desks"
ISSUES_URL = "https://github.com/agent-of-empires/plugin-desks/issues"

OLD = ("build", "review", "personal-build", "personal-review")
ACTIVE_STATES = ("active", "open", "answered")

STAGES = [
    {"id": "working", "label": "Working"},
    {"id": "waiting", "label": "Waiting", "group": "waiting"},
    {"id": "queued", "label": "Queued", "group": "queued"},
]

WORK_RULES = """How the Work desk works: it takes a work idea or issue to a merged pull request and brings the maintainer the work PRs and issues that need them, each reviewed or triaged by a session first. Each item's key is for commands only; its stage is "working" while a session is on it, "waiting" while it waits on someone or something other than the maintainer, or "queued" while it waits for a free session slot, as the desk instructions describe; Waiting and Queued are groups of their own on the page, folded and out of the in-progress count. A work session builds it in its own worktree and branch. You route between the session and the maintainer. A relayed answer is what the maintainer decided. It does not say who acts. The desk instructions decide who posts, pushes, or merges.
- New work: what the maintainer asks for here (free text, an issue number or URL), the issues the desk instructions point you at, or Linear issues assigned to the maintainer. Make its item, work out the repository and the issue (ask on the card when you cannot tell), and ask before starting a session (a card with buttons such as Start and Not now).
- Starting: {P}.session.plan {"key", "role": "work", "repo", "brief"?: what the desk instructions say this work needs} picks a branch build/<key>-<slug> unless you send "branch" and "base". Plan a review session with {"key", "role": "review", "repo", "pr"?, "brief"?: what to look at and the posting style}. When you start or plan a session, its first message tells it what the desk instructions say about who acts, quoting their line or section.
- The work session writes plan, question, demo, pr (the PR text it drafted), reply or replies (replies to review comments it drafted) and done files, each a session_file event. Read the file and write the card it calls for, with "session" set so the answer reaches it: a plan to approve; its questions as it wrote them; a demo with its "media" and captions; the PR text under a fold, as it will post; its replies.json (or reply.json) as one card with "replies": true. Its progress goes on the feed.
- Put the PR's number on the item ({P}.item.put "pr") so the desk watches it. Pass each github event about its CI and review comments to the session. Tell the session what you did (its "send" line). When the item's PRs merge or close, end it and purge its session. posted.json is optional: if the session writes one, its links go on the item's feed.
- Finding work: at each refresh, find what the desk instructions ask about with gh, read-only, one query per person or team they name (for example `gh search prs --state open --review-requested <login> --json number,title,repository,updatedAt`), then `gh pr view` for what you need. An item with an open card or a running review needs nothing new; one whose PR moved since its card needs a new look.
- Reviewing: make the item with its context, then {P}.session.plan {"key", "role": "review", "repo", "brief"?: what to look at, the posting style, and whether the desk instructions let it run this author's code, quoting their line}. Its result.json (verdict, findings, the drafted review or reply, inline comments) is a session_file event: write the card with the verdict and what it rests on in the body and "session" set so the answer reaches the session. A PR's review goes on it with "review": true, with the verdicts as buttons (the session's as rec) and one such as "Hold" or "Change it"; a drafted reply to an issue goes under a fold as it will post, with buttons such as "Post as drafted" (rec) and "Change it". GitHub takes no Request changes or Comment review without a review text: if one comes back with the review text skipped, ask again before posting. A relayed answer is what the maintainer decided. It does not say who acts. The desk instructions decide who posts, pushes, or merges. posted.json is optional.
- When a re-check finds the PR's head moved, review it again before you ask again. When the PR merges or closes, or the issue is answered, end the item and purge its session."""

PERSONAL_RULES = """How the Personal desk works: it takes a personal or open-source idea or issue to a merged pull request and brings the maintainer the personal PRs and issues that need them, each reviewed or triaged by a session first. Work-org items belong to the Work desk. Each item's key is for commands only; its stage is "working" while a session is on it, "waiting" while it waits on someone or something other than the maintainer, or "queued" while it waits for a free session slot, as the desk instructions describe; Waiting and Queued are groups of their own on the page, folded and out of the in-progress count. A work session builds it in its own worktree and branch. You route between the session and the maintainer. A relayed answer is what the maintainer decided. It does not say who acts. The desk instructions decide who posts, pushes, or merges.
- New work: what the maintainer asks for here (free text, an issue number or URL) or the issues the desk instructions point you at. Make its item, work out the repository and the issue (ask on the card when you cannot tell), and ask before starting a session (a card with buttons such as Start and Not now).
- Starting: {P}.session.plan {"key", "role": "work", "repo", "brief"?: what the desk instructions say this work needs} picks a branch personal/<key>-<slug> unless you send "branch" and "base". Plan a review session with {"key", "role": "review", "repo", "pr"?, "brief"?: what to look at and the posting style}. Every personal work and review session uses `--tool freebuff`; never omp or pi. When you start or plan a session, its first message tells it what the desk instructions say about who acts, quoting their line or section.
- The work session writes plan, question, demo, pr (the PR text it drafted), reply or replies (replies to review comments it drafted) and done files, each a session_file event. Read the file and write the card it calls for, with "session" set so the answer reaches it: a plan to approve; its questions as it wrote them; a demo with its "media" and captions; the PR text under a fold, as it will post; its replies.json (or reply.json) as one card with "replies": true. Its progress goes on the feed.
- Put the PR's number on the item ({P}.item.put "pr") so the desk watches it. Pass each github event about its CI and review comments to the session. Tell the session what you did (its "send" line). When the item's PRs merge or close, end it and purge its session. posted.json is optional: if the session writes one, its links go on the item's feed.
- Finding work: at each refresh, find what the desk instructions ask about with gh, read-only, one query per person or team they name (for example `gh search prs --state open --review-requested <login> --json number,title,repository,updatedAt`), then `gh pr view` for what you need. An item with an open card or a running review needs nothing new; one whose PR moved since its card needs a new look.
- Reviewing: make the item with its context, then {P}.session.plan {"key", "role": "review", "repo", "brief"?: what to look at, the posting style, and whether the desk instructions let it run this author's code, quoting their line}. Its result.json (verdict, findings, the drafted review or reply, inline comments) is a session_file event: write the card with the verdict and what it rests on in the body and "session" set so the answer reaches the session. A PR's review goes on it with "review": true, with the verdicts as buttons (the session's as rec) and one such as "Hold" or "Change it"; a drafted reply to an issue goes under a fold as it will post, with buttons such as "Post as drafted" (rec) and "Change it". GitHub takes no Request changes or Comment review without a review text: if one comes back with the review text skipped, ask again before posting. A relayed answer is what the maintainer decided. It does not say who acts. The desk instructions decide who posts, pushes, or merges. posted.json is optional.
- When a re-check finds the PR's head moved, review it again before you ask again. When the PR merges or closes, or the issue is answered, end the item and purge its session."""

SETUP = """1. Which repositories should the desk build in and review? Offer the projects from {P}.state.
2. Which issues should it pick up without being asked (a label, issues assigned to them, none: only what they ask for)? For the work desk, also confirm how Linear issues assigned to the maintainer are reconciled.
3. How should work and review sessions start (aoe profile, sandbox, harness, permission flags, model), and whether a second session on another harness should review a change? Offer: never sandboxed, the harness's auto mode where applicable, never a mode that skips permission prompts. Personal work and review sessions use freebuff.
4. Which harnesses do they have credits on, and how should work spread across them?
5. What are this machine's limits: memory, free disk (and the container disk, if sessions are sandboxed), and does CI run on it too? How many heavy builds (a full compile or test suite) may run at once, and who watches the machine's health?
6. When does work need a plan approved before building? Offer: anything beyond one small file, and none for a fix the issue spells out.
7. When does a change need a demo, and how is it recorded? For agent-of-empires offer: the session runs a real `aoe serve`, drives it in Chromium and attaches the MP4 to the PR.
8. How should PR titles, descriptions, reviews and replies read (title convention, length, tone, any footer)?
9. What may you do without asking, and what always waits for their answer (posting a review or reply, merging, approving fork CI, closing, pushing to anyone else's branch)? Ask who posts, pushes, and merges (the orchestrator, the session, or a split). Offer: the orchestrator does all three. Write their words as the Who acts line; they may edit or delete it. The plugin does not read that line.
10. How should PRs merge (the merge queue, a method), and when is an admin merge acceptable?
11. Besides building and reviewing, which one-off jobs may the desk take on, and may it take on sessions it did not start?
---
- a "## Sessions" section: how to start each session (profile, sandbox, harness and its flags, model, any second session), written as the `aoe add` flags you will use, and how to spread work across the harnesses they have credits on. Personal sessions use freebuff and the desk's native cap is 5.
- a "## Asking first" section with what waits for their answer and what does not, starting from the default. Keep the Who acts line, in their words; they may edit or delete it. The plugin does not read it.
- a "## Machine" section: its limits, how many heavy builds run at once, whether CI shares it, and who to tell when it runs short.
- a "## Card style" section: the item's context written first and kept current, a card answerable from the page alone, the decision first, evidence under folds, plain words.
Start from this document, filled in with their answers:

Desk instructions: how ideas and issues become merged PRs here, and which PRs and issues need me.

## Work
- Repositories: (their answer)
- Pick up on my own: (their answer)

## Sessions
- Start work and review sessions with: (their answer: profile, sandbox, harness and its flags, model)
- Second sessions: (their answer: none, or which harness reviews a change, and when)
- Harnesses: (their answer: the harnesses with credits, and how to spread work across them)

## Machine
- Limits: (their answer: memory, free disk, the container disk if sessions are sandboxed, whether CI runs here)
- Heavy builds at once: (their answer: full compiles or test suites, across all desks)
- Watched by: (their answer: who to tell when memory or disk runs short)

## Asking first
- Who acts: the orchestrator posts, pushes, and merges after an answer. Sessions do not. Edit or delete this.
- Post only what the maintainer approved on a card, as they approved it; with their reply, as their reply changes it.
- Merge, close, push to anyone else's branch, or post anything (a PR for review, a reply, a comment, an issue, a review) only after their answer on a card.
- Without asking: the work session pushes to its own branch; rerun a failed CI job once.
- Before carrying out an answer, check the branch head and the PR's state; if either moved since the card, ask again.
- Decisions go on cards: anything undecided, a draft or a permission that needs the maintainer goes on a card, never only in a note or in chat. Chat is for clarifying; a decision that comes up there becomes a card.

## Plan
- A plan approved on a card before building anything beyond one small file. No plan card for a fix the issue spells out.

## Demo
- (when a change needs a recording, and how it is made)

## Posting
- (PR title convention, description length, reply style, any footer)

## Merge
- (merge queue or method; when an admin merge is acceptable)

## Other jobs
- (their answer: the one-off jobs it may take on, each after their answer on a card; whether it may take on running sessions)

## Stages
- Needs you: a card waits on the maintainer.
- Working: a session is on it now.
- Waiting: blocked on someone or something else, such as CI, a reviewer, the author, a release or another item.
- Parked: shelved by the maintainer, or nothing to do until something outside changes.
- Queued: waiting for a free session slot.
- The specifics go in the item's note ("plan ready", "waiting on the author's rebase").

## Driving work to done
- At every refresh, who has the next move comes from the PR itself (its latest reviews, pushes, comments and checks), never from the item's last note or a session's report. If the newest review asks for changes and nothing that answers it came after it, the move is ours: set the item to Working and start on it.
- After 24 hours waiting on someone (a reviewer, a release), put up a card with the choices that fit, such as a reminder to them, another reviewer, or leaving it. If they leave it, ask again only when something changes.

## Ownership
- Branches starting with build/ (Work desk) or personal/ (Personal desk) are this desk's: it opened their PRs and owns them through merge. Other desks and sweeps leave them alone.

## Card style
- Every item's context (about, origin, now) is written before its first card and kept current; the body leads with what to decide.
- A card can be answered from the page alone: every term, PR and option it uses is explained or linked. Evidence and logs go under a fold.
- Name items by their title, or their PR or issue number, wherever the maintainer reads: card text, buttons, notes and the feed. Item keys are internal ids.
- Short, plain sentences; no restating the title, stage or context."""

EMPTY_ORCH = {
    "terminal": True, "session": None, "gen": 0, "genStarted": None, "title": None, "settings": {},
    "status": "starting", "reason": "", "turns": 0, "seen": None, "briefed": False,
    "pendingRefresh": False, "nudged": None, "events": [], "notes": [], "memory": "",
    "batch": 0, "sent": [], "old": [], "order": [], "home": "",
    "failure": None, "fails": 0, "blocked": None, "lastCreate": None,
    "briefVersion": None, "changes": [],
}


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".migrate.", suffix=path.suffix, dir=path.parent)
    try:
        with os.fdopen(fd, "w") as f:
            f.write(json.dumps(data, indent=1, sort_keys=True))
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


def item_identity(it):
    repo = it.get("repo")
    num = it.get("pr") or it.get("issue") or it.get("num")
    return (repo, num) if repo and num is not None else None


def merge_items(base_items, other_items, target_id):
    items = {}
    duplicates = []
    for source, raw in (("base", base_items), ("other", other_items)):
        for key, it in raw.items():
            if it.get("state") not in ACTIVE_STATES and not it.get("card"):
                continue
            if key in items:
                raise SystemExit(f"{target_id}: item key collision {key}")
            items[key] = copy.deepcopy(it)
    by_identity = {}
    for key, it in list(items.items()):
        ident = item_identity(it)
        if ident is None:
            continue
        if ident not in by_identity:
            by_identity[ident] = key
            continue
        other_key = by_identity[ident]
        a, b = items[other_key], items[key]

        def score(item, key):
            return (1 if item.get("card") else 0, 1 if item.get("session") else 0, 1 if key == other_key else 0)

        survivor_key = other_key if score(a, other_key) >= score(b, key) else key
        drop_key = key if survivor_key == other_key else other_key
        survivor, dup = items[survivor_key], items[drop_key]
        for field, value in dup.items():
            if field not in survivor or survivor[field] in (None, "", [], {}):
                survivor[field] = copy.deepcopy(value)
        feed = {}
        for entry in [*(survivor.get("feed") or []), *(dup.get("feed") or [])]:
            feed[(entry.get("at"), entry.get("by"), entry.get("text"))] = entry
        if feed:
            survivor["feed"] = [feed[k] for k in sorted(feed, key=lambda x: (x[0] or "", x[1] or "", x[2] or ""))]
            survivor["lastFeed"] = max(e.get("at") or "" for e in survivor["feed"])
        if not survivor.get("history") and dup.get("history"):
            survivor["history"] = copy.deepcopy(dup["history"])
        duplicates.append((drop_key, survivor_key, ident))
        del items[drop_key]
    return items, duplicates


def merge_look(base, other):
    out = copy.deepcopy(base or {})
    other = other or {}
    for key in ("repos", "loose"):
        merged = copy.deepcopy(out.get(key) or {})
        for k, v in (other.get(key) or {}).items():
            if k not in merged or (v.get("at") and v.get("at") > (merged[k].get("at") or "")):
                merged[k] = copy.deepcopy(v)
        if merged:
            out[key] = merged
    if "told" in other:
        out["told"] = max(out.get("told") or 0, other.get("told") or 0)
    out["wrong"] = 0
    return out


def combine_memory(a, b, a_label, b_label):
    parts = []
    for label, text in ((a_label, a), (b_label, b)):
        if text and text.strip():
            parts.append(f"## {label}\n{text.strip()}")
    memory = "\n\n".join(parts)
    if len(memory) > 24 * 1024:
        memory = memory[-(24 * 1024):]
    return memory


def build_definitions(root):
    pb = load(root / "personal-build" / "definition.json")
    pr = load(root / "personal-review" / "definition.json")
    roles_pb = {r["name"]: r for r in pb["roles"]}
    roles_pr = {r["name"]: r for r in pr["roles"]}
    work_brief = roles_pb["work"]["brief"]
    review_brief = roles_pr["review"]["brief"]
    if not work_brief or not review_brief:
        raise SystemExit("missing existing work/review briefs in source definitions")

    def definition(did, title, icon, about, orch_title, group, item_prefix, branch, rules):
        return {
            "version": 1,
            "enabled": True,
            "id": did,
            "title": title,
            "prefix": "desk",
            "icon": icon,
            "about": about,
            "orchTitle": orch_title,
            "group": group,
            "issuesUrl": ISSUES_URL,
            "itemPrefix": item_prefix,
            "convert": None,
            "stages": copy.deepcopy(STAGES),
            "roles": [
                {
                    "name": "work",
                    "brief": work_brief,
                    "branch": branch,
                    "files": [
                        {"name": "plan", "urgent": False},
                        {"name": "question", "urgent": True},
                        {"name": "demo", "urgent": False},
                        {"name": "pr", "urgent": False},
                        {"name": "done", "urgent": False},
                    ],
                },
                {
                    "name": "review",
                    "brief": review_brief,
                    "branch": "",
                    "files": [
                        {"name": "result", "urgent": False},
                        {"name": "question", "urgent": True},
                    ],
                },
            ],
            "rules": rules,
            "setup": SETUP,
        }

    return {
        "work": definition("work", "Work desk", "briefcase",
                           "Work ideas, issues and PRs to done: build and review through the sessions its orchestrator runs.",
                           "Work orchestrator", "Work desk", "w", "build/{key}-{slug}", WORK_RULES),
        "personal": definition("personal", "Personal desk", "sparkles",
                               "Personal and open-source ideas and PRs to done: build and review through freebuf sessions.",
                               "Personal orchestrator", "Personal desk", "p", "personal/{key}-{slug}", PERSONAL_RULES),
    }


def build_store(target, base_id, other_id, root, instructions, cap, next_prefix):
    base = load(root / base_id / "desk.json")
    other = load(root / other_id / "desk.json")
    items, duplicates = merge_items(base.get("items") or {}, other.get("items") or {}, target)
    sessions = {}
    for label, store in ((base_id, base), (other_id, other)):
        for sid, rec in (store.get("sessions") or {}).items():
            if sid in sessions:
                raise SystemExit(f"{target}: duplicate session {sid}")
            if rec.get("key") not in items:
                print(f"WARN: {target}: session {sid} for unmigrated item {rec.get('key')} carried over", file=sys.stderr)
            sessions[sid] = copy.deepcopy(rec)
    trashed = {}
    for store in (base, other):
        trashed.update(copy.deepcopy(store.get("trashed") or {}))
    acp_said = {}
    for store in (base, other):
        acp_said.update(copy.deepcopy(store.get("acpSaid") or {}))
    relays = []
    for store in (base, other):
        relays.extend(copy.deepcopy(store.get("relays") or []))
    nums = []
    for key in items:
        if key.startswith(next_prefix) and key[len(next_prefix):].isdigit():
            nums.append(int(key[len(next_prefix):]))
    next_id = max([base.get("nextId") or 1, other.get("nextId") or 1, *[n + 1 for n in nums]])
    # Do not jump over unused keys in the target prefix just because the other desk used a different prefix.
    if next_prefix == "p":
        next_id = max([base.get("nextId") or 1, *[n + 1 for n in nums]])
    memory = combine_memory(base.get("orch", {}).get("memory") or "",
                            other.get("orch", {}).get("memory") or "",
                            base_id.replace("-", " ").title(), other_id.replace("-", " ").title())
    orch = copy.deepcopy(EMPTY_ORCH)
    note = (f"This desk consolidated the old {base_id} and {other_id} desks. Its native session cap is {cap}; "
            "the merged instructions are live. Notes below from the old orchestrators are historical unless they still match.")
    orch["memory"] = (note + "\n\n" + memory)[-(24 * 1024):]
    store = copy.deepcopy(base)
    store.update({
        "version": 2,
        "items": items,
        "nextId": next_id,
        "sessions": sessions,
        "trashed": trashed,
        "relays": relays,
        "acpSaid": acp_said,
        "orch": orch,
        "status": {"github": None, "lastPass": None},
        "look": merge_look(base.get("look"), other.get("look")),
        "focus": None,
        "aside": False,
        "focusBefore": False,
        "focusVersion": None,
        "recent": [],
        "feed": [],
        "paused": None,
        "instructions": instructions,
        "rulesHistory": [],
        "proposed": None,
        "cap": {"n": cap, "line": "", "at": now_iso()},
        "notify": True,
        "view": None,
    })
    # Remove fields from the old base that only leaked in through desktop-specific history.
    for key in ("orchStall",):
        store.pop(key, None)
    return store, duplicates


def copy_sidecars(source_root, target_dir, sources):
    for kind in ("briefs", "media"):
        dest = target_dir / kind
        for source in sources:
            src = source_root / source / kind
            if not src.is_dir():
                continue
            dest.mkdir(parents=True, exist_ok=True)
            for entry in src.iterdir():
                out = dest / entry.name
                if out.exists():
                    continue
                if entry.is_dir():
                    shutil.copytree(entry, out, symlinks=True)
                else:
                    shutil.copy2(entry, out)


def validate_definitions(definitions):
    if not PLUGIN_SOURCE.is_dir():
        print("plugin source not found; skipping plugin definition parser validation")
        return
    sys.path.insert(0, str(PLUGIN_SOURCE))
    try:
        from desk_core import definition as definition_mod
        from desks import build as build_mod, review as review_mod
        templates = {"build": build_mod.DESK, "review": review_mod.DESK}
        for did, data in definitions.items():
            definition_mod.desk_of(data, did, templates)
            print(f"definition valid: {did} (rules {len(data['rules'])}, setup {len(data['setup'])})")
    finally:
        sys.path.pop(0)


def daemon_running():
    try:
        result = subprocess.run(["aoe", "serve", "--status"], capture_output=True, text=True, timeout=8)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="write the migration (requires the daemon stopped)")
    parser.add_argument("--skip-daemon-check", action="store_true", help="testing only: allow apply with a running daemon")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--desks", type=Path, default=DESKS)
    parser.add_argument("--backups", type=Path, default=BACKUPS)
    args = parser.parse_args()
    root = args.root
    for did in OLD:
        if not (root / did / "desk.json").is_file():
            raise SystemExit(f"missing source desk {did} in {root}")
    for did in ("work", "personal"):
        if (root / did).exists():
            raise SystemExit(f"{root / did} already exists; refusing to overwrite")
    work_instructions = (args.desks / "work-instructions.md").read_text(encoding="utf-8")
    personal_instructions = (args.desks / "personal-instructions.md").read_text(encoding="utf-8")
    definitions = build_definitions(root)
    validate_definitions(definitions)
    work_store, work_dupes = build_store("work", "build", "review", root, work_instructions, 10, "w")
    personal_store, personal_dupes = build_store("personal", "personal-build", "personal-review", root, personal_instructions, 5, "p")
    summary = {
        "work": {"items": len(work_store["items"]), "sessions": len(work_store["sessions"]),
                 "open_cards": sum(1 for it in work_store["items"].values() if it.get("card")),
                 "nextId": work_store["nextId"], "cap": work_store["cap"]["n"], "duplicates": work_dupes},
        "personal": {"items": len(personal_store["items"]), "sessions": len(personal_store["sessions"]),
                     "open_cards": sum(1 for it in personal_store["items"].values() if it.get("card")),
                     "nextId": personal_store["nextId"], "cap": personal_store["cap"]["n"], "duplicates": personal_dupes},
    }
    print(json.dumps(summary, indent=2))
    if not args.apply:
        print("dry run only; pass --apply after stopping the daemon")
        return
    if daemon_running() and not args.skip_daemon_check:
        raise SystemExit("the AoE daemon is running; stop it first (aoe serve --stop)")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = args.backups / f"agent-of-empires.desks-{stamp}"
    backup.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(root, backup, symlinks=True)
    for src in (Path.home() / ".config" / "agent-of-empires" / "config.toml",
                args.desks / "work-instructions.md", args.desks / "personal-instructions.md"):
        if src.is_file():
            shutil.copy2(src, backup / src.name)
    print(f"backup: {backup}")
    for did in OLD:
        away = root / "removed"
        away.mkdir(parents=True, exist_ok=True)
        name = f"{did}-{stamp}"
        counter = 2
        while (away / name).exists():
            name = f"{did}-{stamp}-{counter}"
            counter += 1
        shutil.move(str(root / did), str(away / name))
        print(f"moved {did} -> removed/{name}")
    for did, store in (("work", work_store), ("personal", personal_store)):
        target = root / did
        target.mkdir(parents=True, exist_ok=True)
        write_json(target / "definition.json", definitions[did])
        write_json(target / "desk.json", store)
        copy_sidecars(backup, target, ("build", "review") if did == "work" else ("personal-build", "personal-review"))
        print(f"wrote {did}: {len(store['items'])} items, {len(store['sessions'])} sessions, cap {store['cap']['n']}")
    write_json(root / "registry.json", {"v": 1, "ids": ["work", "personal"]})
    print("registry: work, personal")


if __name__ == "__main__":
    main()
