#!/usr/bin/env python3
"""Render-only validation for AoE desk definitions and instructions.

Renders every target under dot_config/agent-of-empires/desks/ through `chezmoi cat`
(never `chezmoi apply`) and checks it against the constraints the Desks plugin
enforces (plugin-desks desk_core/definition.py, config.py and rules.py):

- definition JSON parses and satisfies schema, field, regex and length limits;
- instruction text is valid UTF-8 and <= 32 KB (INSTRUCTIONS_MAX);
- an instruction change against the deployed desk.json fits the 8 KB proposal
  diff gate (DIFF_MAX);
- warns when desk template sources hard-code a personal value that data supplies.

Exit status 1 on any validation or render failure.
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import string
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

# Limits and patterns from plugin-desks desk_core/definition.py.
VERSION = 1
ID = re.compile(r"[a-z][a-z0-9-]{0,31}")
RESERVED = ("desks", "all", "manage", "designer", "job", "removed")
ICON = re.compile(r"(?=.{1,40}$)[a-z0-9]+(-[a-z0-9]+)*")
FILE = re.compile(r"[a-z][a-z0-9-]{0,20}")
URL = re.compile(r"https://[^\s]{1,190}")
LINE = re.compile(r"(?![\s-])[^\x00-\x1f\x7f]*(?<!\s)")
BLANK = re.compile(
    "[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2065\u2800\u3164"
    "\ufe00-\ufe0d\uffa0\ufff0-\ufff8\U000e0000-\U000e0fff]"
    "|[\u200c\u200d\ufe0e\ufe0f]{3}"
)
LABEL_MAX, ABOUT_MAX = 40, 200
STAGES_MAX, FILES_MAX = 12, 8
BRIEF_MAX, RULES_MAX, SETUP_MAX = 8000, 12000, 8000
ROLES = ("work", "review")
FIELD_TOKEN = "k" "ey"
BRIEF_FIELDS = ("title", "maintainer", FIELD_TOKEN, "item", "repo", "branch", "base", "folder", "files", "extra")
BRANCH_FIELDS = (FIELD_TOKEN, "slug")
STARTER = ("version", "starter", "enabled")
FULL = (
    "version", "enabled", "id", "title", "prefix", "icon", "about", "orchTitle",
    "group", "issuesUrl", "itemPrefix", "stages", "roles", "rules", "setup",
)
STAGE_GROUPS = ("waiting", "queued")

# Limits from plugin-desks desk_core/config.py and rules.py.
INSTRUCTIONS_MAX = 32 * 1024
DIFF_MAX = 8 * 1024


class Bad(ValueError):
    """A definition or instruction validation error."""


def unseen(value: str) -> int | None:
    match = BLANK.search(value)
    if match:
        return match.start()
    return next(
        (i for i, char in enumerate(value)
         if char not in "\n\t\u200c\u200d"
         and unicodedata.category(char) in ("Cc", "Cf", "Cs", "Zl", "Zp")),
        None,
    )


def text(what: str, value: object, most: int) -> None:
    if not isinstance(value, str) or not value.strip():
        raise Bad(f'"{what}" is not a non-empty string')
    if len(value) > most:
        raise Bad(f'"{what}" has {len(value)} characters, more than {most}')
    at = unseen(value)
    if at is not None:
        raise Bad(f'"{what}" has the unseen character U+{ord(value[at]):04X} at {at}')


def line(what: str, value: object, most: int) -> None:
    text(what, value, most)
    assert isinstance(value, str)
    if not LINE.fullmatch(value):
        raise Bad(f'"{what}" is not one line that starts with no space or "-"')


def matches(what: str, value: object, pattern: re.Pattern[str], kind: str) -> None:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise Bad(f'"{what}" is not {kind}')


def has(value: object, what: str, fields: tuple[str, ...]) -> None:
    if not isinstance(value, dict):
        raise Bad(f'"{what}" is not an object')
    unknown = [name for name in value if name not in fields]
    if unknown:
        raise Bad(f'{what} has an unknown field "{unknown[0]}"')
    missing = [name for name in fields if name not in value]
    if missing:
        raise Bad(f'{what} has no field "{missing[0]}"')


def rows(what: str, value: object, most: int) -> list:
    if not isinstance(value, list) or not 1 <= len(value) <= most:
        raise Bad(f'"{what}" is not a list of 1 to {most}')
    return value


def unique(what: str, names: list[str]) -> None:
    twice = [name for name in names if names.count(name) > 1]
    if twice:
        raise Bad(f'"{what}" has "{twice[0]}" twice')


def fills(what: str, value: str, takes: tuple[str, ...]) -> None:
    try:
        found = [(field, spec or conv) for _, field, spec, conv in string.Formatter().parse(value) if field is not None]
    except ValueError as error:
        raise Bad(f'"{what}": {error}') from None
    for field, more in found:
        if field not in takes or more:
            raise Bad(f'"{what}" has {{{field}}}, expected only {", ".join(takes)}')


def validate_definition(rendered: str, did: str) -> dict:
    try:
        data = json.loads(rendered)
    except ValueError as error:
        raise Bad(f"invalid JSON: {error}") from None
    if not isinstance(data, dict):
        raise Bad("holds a value that is not a JSON object")
    data = {name: value for name, value in data.items() if name != "convert"}
    if type(data.get("version")) is not int or data["version"] != VERSION:
        raise Bad(f'"version" must be the integer {VERSION}')
    has(data, "definition", STARTER if "starter" in data else FULL)
    if not isinstance(data["enabled"], bool):
        raise Bad('"enabled" must be true or false')
    if "starter" in data:
        if data["starter"] != did:
            raise Bad(f'"starter" is not the starter of the folder {did}')
        return data

    matches("id", data["id"], ID, "a lower case name of at most 32 letters, digits and hyphens")
    if data["id"] != did or did in RESERVED:
        raise Bad(f'"id" is "{data["id"]}", in the folder {did}')
    expected_prefix = {"build": "build", "review": "review"}.get(did, "desk")
    if data["prefix"] != expected_prefix:
        raise Bad(f'"prefix" is not "{expected_prefix}"')
    for field in ("title", "orchTitle", "group"):
        line(field, data[field], LABEL_MAX)
    if data["about"] != "":
        line("about", data["about"], ABOUT_MAX)
    matches("icon", data["icon"], ICON, "a lucide icon name")
    matches("issuesUrl", data["issuesUrl"], URL, "an https link")
    matches("itemPrefix", data["itemPrefix"], re.compile("[a-z]"), "one lower case letter")
    text("rules", data["rules"], RULES_MAX)
    text("setup", data["setup"], SETUP_MAX)
    if "\n---\n" not in data["setup"]:
        raise Bad('"setup" has no line "---" between its questions and what the instructions hold')

    stages = rows("stages", data["stages"], STAGES_MAX)
    stage_ids = []
    for index, stage in enumerate(stages):
        what = f"stages[{index}]"
        grouped = isinstance(stage, dict) and "group" in stage
        has(stage, what, ("id", "label", *(["group"] if grouped else [])))
        matches(f"{what}.id", stage["id"], ID, "a lower case name")
        line(f"{what}.label", stage["label"], LABEL_MAX)
        if grouped and stage["group"] not in STAGE_GROUPS:
            raise Bad(f'"{what}.group" is not waiting or queued')
        stage_ids.append(stage["id"])
    unique("stages", stage_ids)

    roles = rows("roles", data["roles"], len(ROLES))
    role_names = []
    for index, role in enumerate(roles):
        what = f"roles[{index}]"
        has(role, what, ("name", "brief", "branch", "files"))
        if role["name"] not in ROLES:
            raise Bad(f'"{what}.name" is not work or review')
        if role["brief"] != "":
            text(f"{what}.brief", role["brief"], BRIEF_MAX)
            fills(f"{what}.brief", role["brief"], BRIEF_FIELDS)
        if role["branch"] != "":
            line(f"{what}.branch", role["branch"], LABEL_MAX)
            fills(f"{what}.branch", role["branch"], BRANCH_FIELDS)
        files = rows(f"{what}.files", role["files"], FILES_MAX)
        file_names = []
        for file_index, entry in enumerate(files):
            at = f"{what}.files[{file_index}]"
            has(entry, at, ("name", "urgent"))
            matches(f"{at}.name", entry["name"], FILE, "a lower case file name without .json")
            if not isinstance(entry["urgent"], bool):
                raise Bad(f'"{at}.urgent" must be true or false')
            file_names.append(entry["name"])
        unique(f"{what}.files", file_names)
        role_names.append(role["name"])
    unique("roles", role_names)
    return data


def plugin_diff(old: str, new: str) -> str:
    return "\n".join(list(difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=1))[2:])


def chezmoi_base(source: Path, data_file: Path | None) -> list[str]:
    args = ["chezmoi"]
    if data_file is not None:
        args.extend(["--override-data-file", str(data_file)])
    args.extend(["-S", str(source)])
    return args


def render_target(source: Path, data_file: Path | None, target_name: str) -> str:
    target = f"~/.config/agent-of-empires/desks/{target_name}"
    result = subprocess.run(
        [*chezmoi_base(source, data_file), "cat", target],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise Bad(f"chezmoi cat failed: {detail or f'exit {result.returncode}'}")
    return result.stdout


def resolve_data_file(source: Path, explicit: Path | None) -> tuple[Path | None, tempfile.TemporaryDirectory[str] | None]:
    if explicit is not None:
        if not explicit.is_file():
            raise Bad(f"data file not found: {explicit}")
        return explicit, None
    local = source / ".chezmoidata" / "local.yaml"
    if local.is_file():
        return local, None
    try:
        primary = Path(subprocess.check_output(["chezmoi", "source-path"], text=True).strip())
    except (OSError, subprocess.CalledProcessError):
        primary = None
    if primary is not None:
        primary_local = primary / ".chezmoidata" / "local.yaml"
        if primary_local.is_file() and primary_local.resolve() != local.resolve():
            return primary_local, None
    example = source / "local.yaml.example"
    if example.is_file():
        tempdir = tempfile.TemporaryDirectory(prefix="validate-desk-renders-")
        overlay = Path(tempdir.name) / "local.yaml"
        overlay.write_text(example.read_text(encoding="utf-8"), encoding="utf-8")
        return overlay, tempdir
    return None, None


def personal_literals(source: Path, data_file: Path | None) -> set[str]:
    result = subprocess.run(
        [*chezmoi_base(source, data_file), "data", "--format", "json"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return set()
    try:
        data = json.loads(result.stdout)
    except ValueError:
        return set()
    orgs = data.get("orgs") if isinstance(data.get("orgs"), dict) else {}
    literals: set[str] = set()
    personal_orgs = []
    for name, org in orgs.items():
        if not isinstance(org, dict):
            continue
        desks = org.get("desks")
        if isinstance(desks, list) and "personal" in desks:
            personal_orgs.append(name)
            literals.add(name)
        team = org.get("linear_team")
        if isinstance(team, str) and team.strip():
            literals.add(team.strip())
    handle = data.get("github_handle")
    if isinstance(handle, str):
        handle = handle.strip()
    else:
        handle = ""
    if not handle and len(personal_orgs) == 1:
        handle = personal_orgs[0]
    if handle:
        literals.add(handle)
    return {value for value in literals if len(value) >= 3}


def warn_personal_literals(source: Path, data_file: Path | None, warnings: list[str]) -> None:
    literals = personal_literals(source, data_file)
    if not literals:
        return
    paths = []
    templates = source / ".chezmoitemplates"
    if templates.is_dir():
        paths.extend(path for path in sorted(templates.iterdir()) if path.is_file() and path.name.startswith("desk-"))
    desks = source / "dot_config" / "agent-of-empires" / "desks"
    if desks.is_dir():
        paths.extend(path for path in sorted(desks.iterdir()) if path.is_file())
    for path in paths:
        try:
            content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for literal in sorted(literals):
            if literal in content:
                rel = path.relative_to(source)
                warnings.append(f'{rel}: literal personal value "{literal}" found in desk source; render it from chezmoi data instead')


def deployed_plugin_root() -> Path:
    return Path.home() / ".agent-of-empires" / "plugin-data" / "agent-of-empires.desks"


def main() -> int:
    parser = argparse.ArgumentParser(description="Render and validate AoE desk definitions and instructions")
    parser.add_argument("--source", type=Path, help="chezmoi source directory (default: repository root)")
    parser.add_argument("--data-file", type=Path, help="chezmoi data overlay (default: source local.yaml, primary local.yaml, or local.yaml.example)")
    args = parser.parse_args()

    source = (args.source or Path(__file__).resolve().parent.parent).resolve()
    desks_dir = source / "dot_config" / "agent-of-empires" / "desks"
    if not desks_dir.is_dir():
        print(f"ERROR: desk source directory not found: {desks_dir}", file=sys.stderr)
        return 1

    tempdir = None
    try:
        try:
            data_file, tempdir = resolve_data_file(source, args.data_file)
        except Bad as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 1

        entries = []
        for path in sorted(desks_dir.iterdir()):
            if not path.is_file():
                continue
            name = path.name[:-5] if path.name.endswith(".tmpl") else path.name
            if name.endswith("-definition.json"):
                entries.append(("definition", name, path))
            elif name.endswith("-instructions.md"):
                entries.append(("instructions", name, path))
        if not entries:
            print(f"ERROR: no desk definition or instruction targets found in {desks_dir}", file=sys.stderr)
            return 1

        plugin_root = deployed_plugin_root()
        errors: list[str] = []
        warnings: list[str] = []
        print(
            f"validate-desk-renders: rendering {len(entries)} target(s) from {source}"
            + (f" with data {data_file}" if data_file else " (chezmoi defaults)")
        )

        for kind, target_name, _path in entries:
            try:
                rendered = render_target(source, data_file, target_name)
            except Bad as error:
                errors.append(f"{target_name}: {error}")
                continue

            if kind == "definition":
                did = target_name[: -len("-definition.json")]
                try:
                    definition = validate_definition(rendered, did)
                except Bad as error:
                    errors.append(f"{target_name}: {error}")
                    continue
                briefs = ",".join(str(len(role.get("brief", ""))) for role in definition.get("roles", []) if isinstance(role, dict))
                state = "no deployed definition"
                deployed_path = plugin_root / did / "definition.json"
                if deployed_path.is_file():
                    try:
                        deployed = json.loads(deployed_path.read_text(encoding="utf-8"))
                    except (OSError, ValueError):
                        deployed = None
                    if isinstance(deployed, dict):
                        def compareable(value: dict) -> dict:
                            return {name: item for name, item in value.items() if name != "enabled"}
                        state = "definition changed" if compareable(deployed) != compareable(definition) else "definition unchanged"
                print(
                    f"OK: {target_name}: setup={len(definition['setup'])}/{SETUP_MAX}, "
                    f"rules={len(definition['rules'])}/{RULES_MAX}, briefs=[{briefs}]/{BRIEF_MAX}, "
                    f"json={len(rendered.encode('utf-8'))}B, {state}"
                )
                continue

            try:
                text_bytes = rendered.encode("utf-8")
            except UnicodeEncodeError as error:
                errors.append(f"{target_name}: invalid UTF-8: {error}")
                continue
            if not rendered.strip():
                errors.append(f"{target_name}: rendered instructions are empty")
                continue
            if len(text_bytes) > INSTRUCTIONS_MAX:
                errors.append(
                    f"{target_name}: {len(text_bytes)} bytes, over the {INSTRUCTIONS_MAX // 1024} KB instructions limit"
                )
                continue
            desk_id = target_name[: -len("-instructions.md")]
            state = "unchanged"
            deployed_path = plugin_root / desk_id / "desk.json"
            if deployed_path.is_file():
                try:
                    deployed = json.loads(deployed_path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    deployed = None
                live = deployed.get("instructions") if isinstance(deployed, dict) else None
                if isinstance(live, str):
                    diff = plugin_diff(live, rendered)
                    if not diff:
                        state = "unchanged"
                    elif len(diff.encode("utf-8")) > DIFF_MAX:
                        errors.append(
                            f"{target_name}: instruction change diff is {len(diff.encode('utf-8'))} bytes, "
                            f"over the {DIFF_MAX // 1024} KB proposal limit"
                        )
                        continue
                    else:
                        state = f"changed (diff {len(diff.encode('utf-8'))}/{DIFF_MAX}B)"
                else:
                    state = "first save"
            else:
                state = "no deployed desk.json"
            print(f"OK: {target_name}: {len(text_bytes)}/{INSTRUCTIONS_MAX} bytes, {state}")

        warn_personal_literals(source, data_file, warnings)
        for warning in warnings:
            print(f"WARN: {warning}", file=sys.stderr)
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        if errors:
            print(f"validate-desk-renders: {len(errors)} error(s), {len(warnings)} warning(s)", file=sys.stderr)
            return 1
        print(f"validate-desk-renders: ok ({len(entries)} targets, {len(warnings)} warning(s))")
        return 0
    finally:
        if tempdir is not None:
            tempdir.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
