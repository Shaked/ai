#!/usr/bin/env python3
import argparse
import json
from pathlib import Path
import re
import sys

WORKFLOWS = ".github/workflows"
USES = re.compile(r"^\s*(?:-\s*)?uses:\s*['\"]?([^\s'\"#]+)")
SECRET = re.compile(r"\bsecrets(?:\.|\[\s*['\"])([A-Za-z_][A-Za-z0-9_]*)")
STEP = re.compile(r"^(\s*)-\s")
BUILT_IN_SECRETS = {"GITHUB_TOKEN"}


class DefaultsError(Exception):
    pass


def load_json(path, what):
    try:
        return json.loads(Path(path).read_text())
    except OSError:
        raise DefaultsError(f"{what} cannot be read: {path}")
    except ValueError:
        raise DefaultsError(f"{what} is not JSON: {path}")


def load_defaults(path):
    data = load_json(path, "the defaults file")
    items = data.get("defaults") if isinstance(data, dict) else None
    if data.get("schema") != 1 or not isinstance(items, list) or not items:
        raise DefaultsError("the defaults file needs schema 1 and a list of defaults")
    name = data.get("exceptionsFile")
    if not isinstance(name, str) or not name or name.startswith("/") or ".." in Path(name).parts:
        raise DefaultsError("the defaults file needs exceptionsFile, a path inside the repository")
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not isinstance(item.get("checks"), list):
            raise DefaultsError("each default needs an id and a list of checks")
    return name, items


def load_exceptions(root, name, ids):
    path = root / name
    if not path.exists():
        return {}
    data = load_json(path, "the exceptions file")
    found = data.get("except") if isinstance(data, dict) else None
    if not isinstance(found, dict):
        raise DefaultsError(f"{name} needs an object named except")
    for key, reason in found.items():
        if key not in ids:
            raise DefaultsError(f"{name} names an unknown default: {key}")
        if not isinstance(reason, str) or len(reason.strip()) < 10:
            raise DefaultsError(f"{name} gives no reason for {key}")
    return found


def workflow_files(root):
    folder = root / WORKFLOWS
    if not folder.is_dir():
        return []
    return sorted(path for path in folder.iterdir() if path.suffix in (".yml", ".yaml"))


def without_comment(line):
    quote = None
    for index, char in enumerate(line):
        if quote:
            if char == quote:
                quote = None
        elif char in "'\"":
            quote = char
        elif char == "#" and index and line[index - 1].isspace() and "${{" not in line[index:]:
            return line[:index].rstrip()
    return line


def code_lines(path):
    lines = [without_comment(line) for line in path.read_text().splitlines()]
    return [line for line in lines if not line.lstrip().startswith("#")]


def indent_of(line):
    return len(line) - len(line.lstrip())


def job_level(lines, index):
    start = next((at for at, line in enumerate(lines) if re.match(r"^jobs:\s*$", line)), None)
    if start is None or index <= start:
        return False
    body = [at for at in range(start + 1, index + 1) if lines[at].strip()]
    name_indent = indent_of(lines[body[0]])
    if name_indent == 0:
        return False
    headers = [at for at in body if indent_of(lines[at]) == name_indent]
    if any(indent_of(lines[at]) < name_indent for at in body):
        return False
    first_child = next((at for at in body if at > headers[-1]), None)
    return first_child is not None and indent_of(lines[index]) == indent_of(lines[first_child])


def lookup(data, dotted):
    for part in dotted.split("."):
        if not isinstance(data, dict) or part not in data:
            return False, None
        data = data[part]
    return True, data


def check_file(root, check, _facts):
    path = root / check["file"]
    if not path.is_file():
        return [f"{check['file']} does not exist"]
    text = path.read_text()
    return [f"{check['file']} does not contain {part}" for part in check.get("contains", []) if part not in text]


def check_json(root, check, _facts):
    path = root / check["json"]
    if not path.is_file():
        return [f"{check['json']} does not exist"]
    try:
        data = json.loads(path.read_text())
    except ValueError:
        return [f"{check['json']} is not JSON"]
    found = []
    for key, wanted in check.get("keys", {}).items():
        present, value = lookup(data, key)
        if not present:
            found.append(f"{check['json']} has no {key}")
        elif wanted is not None and value != wanted:
            found.append(f"{check['json']}: {key} is not {json.dumps(wanted)}")
    return found


def rule_runs_on(path, lines, check, _facts):
    wanted = re.sub(r"\s+", "", check.get("value", ""))
    found = []
    for index, line in enumerate(lines):
        match = re.match(r"^(\s*)runs-on:\s*(.*?)\s*$", line)
        if not match or not job_level(lines, index):
            continue
        value = match.group(2)
        if not value:
            items = []
            for later in lines[index + 1:]:
                item = re.match(r"^\s*-\s*(.+?)\s*$", later)
                if not item or len(later) - len(later.lstrip()) < len(match.group(1)):
                    break
                items.append(item.group(1))
            value = "[" + ", ".join(items) + "]"
        if "${{" not in value and re.sub(r"[\s'\"]+", "", value) != wanted:
            found.append(f"{path.name} runs on {value}")
    return found


def passed_secrets(lines):
    names, call, block, child, in_on = set(), None, None, None, False
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        if block is not None and indent > block:
            child = indent if child is None else child
            key = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*):", line)
            if key and indent == child:
                names.add(key.group(1))
            continue
        block = None
        if indent == 0:
            in_on, call = bool(re.match(r"^[\"']?on[\"']?:\s*(#.*)?$", line)), None
            continue
        if call is not None and indent <= call:
            call = None
        if in_on and re.match(r"^\s*workflow_call:\s*(#.*)?$", line):
            call = indent
        elif call is not None and re.match(r"^\s*secrets:\s*(#.*)?$", line):
            block, child = indent, None
    return names


def rule_secrets(path, lines, check, _facts):
    allowed = set(check.get("value", [])) | BUILT_IN_SECRETS | passed_secrets(lines)
    names = sorted({name for line in lines for name in SECRET.findall(line)} - allowed)
    return [f"{path.name} reads the stored secret {name}" for name in names]


def rule_pinned(path, lines, check, facts):
    owner = (facts.get("owner") or "").lower()
    strict = tuple(name.lower() + "/" for name in check.get("value", []))
    found = []
    for line in lines:
        match = USES.match(line)
        if not match:
            continue
        target = match.group(1)
        own = owner and target.lower().startswith(owner + "/") and not target.lower().startswith(strict or ("\0",))
        if target.startswith(("./", "docker://")) or own:
            continue
        if not re.search(r"@[0-9a-f]{40}$", target):
            found.append(f"{path.name} uses {target} without a full commit id")
    return found


def rule_permissions(path, lines, _check, _facts):
    if any(re.match(r"^permissions:", line) for line in lines):
        return []
    return [f"{path.name} sets no permissions at the top"]


def rule_no_target(path, lines, _check, _facts):
    if any(re.search(r"\bpull_request_target\b", line) for line in lines):
        return [f"{path.name} starts on pull_request_target"]
    return []


def rule_checkout(path, lines, _check, _facts):
    found = []
    for index, line in enumerate(lines):
        match = USES.match(line)
        if not match or not match.group(1).startswith("actions/checkout@"):
            continue
        step = STEP.match(line)
        indent = len(step.group(1)) if step else len(line) - len(line.lstrip()) - 2
        rest = []
        for later in lines[index + 1:]:
            again = STEP.match(later)
            if later.strip() and (len(later) - len(later.lstrip()) <= indent or (again and len(again.group(1)) <= indent)):
                break
            rest.append(later)
        if not any(re.match(r"^\s*persist-credentials:\s*['\"]?false['\"]?\s*$", later) for later in rest):
            found.append(f"{path.name} checks out and keeps the credentials")
    return found


WORKFLOW_RULES = {
    "runs-on": rule_runs_on,
    "secrets": rule_secrets,
    "pinned-actions": rule_pinned,
    "permissions": rule_permissions,
    "no-pull-request-target": rule_no_target,
    "checkout-without-credentials": rule_checkout,
}


def check_workflows(root, check, facts):
    rule = WORKFLOW_RULES.get(check["workflows"])
    if rule is None:
        raise DefaultsError(f"unknown workflow rule: {check['workflows']}")
    found = []
    for path in workflow_files(root):
        found.extend(rule(path, code_lines(path), check, facts))
    return list(dict.fromkeys(found))


def check_setting(_root, check, facts):
    settings = facts.get("settings")
    if settings is None:
        return None
    present, value = lookup(settings, check["setting"])
    if not present:
        return None
    if value != check["is"]:
        return [f"the setting {check['setting']} is not {json.dumps(check['is'])}"]
    return []


CHECKS = {"file": check_file, "json": check_json, "workflows": check_workflows, "setting": check_setting}


def applies(root, item, facts):
    when = item.get("when", {})
    if "private" in when:
        private = facts.get("private")
        if private is None:
            return None, "pass --repo-json to say if the repository is private"
        if private != when["private"]:
            return False, "the repository is " + ("private" if private else "public")
    for pattern in when.get("exists", []):
        if not any(root.glob(pattern)):
            return False, f"no {pattern}"
    patterns = when.get("any", [])
    if patterns and not any(any(root.glob(pattern)) for pattern in patterns):
        return False, "none of " + ", ".join(patterns)
    return True, ""


def judge(root, item, facts):
    missing, manual = [], []
    for check in item["checks"]:
        if "manual" in check:
            manual.append(check["manual"])
            continue
        kind = next((key for key in CHECKS if key in check), None)
        if kind is None:
            raise DefaultsError(f"{item['id']} has a check of an unknown kind")
        result = CHECKS[kind](root, check, facts)
        if result is None:
            manual.append(f"the setting {check['setting']} must be {json.dumps(check['is'])}")
        else:
            missing.extend(result)
    return missing, manual


def report(root, defaults_path, repo_json):
    name, items = load_defaults(defaults_path)
    exceptions = load_exceptions(root, name, {item["id"] for item in items})
    facts = {}
    if repo_json:
        settings = load_json(repo_json, "the repository file")
        owner = settings.get("owner", {}).get("login") if isinstance(settings.get("owner"), dict) else None
        facts = {"settings": settings, "private": settings.get("private"), "owner": owner}
    lines, failed = [], False
    for item in items:
        key = item["id"]
        if key in exceptions:
            lines.append(f"except {key}: {exceptions[key].strip()}")
            continue
        fits, why = applies(root, item, facts)
        if fits is None:
            lines.append(f"manual {key}: {why}")
            continue
        if not fits:
            lines.append(f"skip {key}: {why}")
            continue
        missing, manual = judge(root, item, facts)
        for line in missing:
            lines.append(f"missing {key}: {line}")
        for line in manual:
            lines.append(f"manual {key}: {line}")
        if missing:
            failed = True
        elif not manual:
            lines.append(f"ok {key}")
    return lines, failed


def main(argv=None):
    parser = argparse.ArgumentParser(prog="defaults.py")
    parser.add_argument("command", choices=["check"])
    parser.add_argument("--defaults", required=True)
    parser.add_argument("--root", default=".")
    parser.add_argument("--repo-json")
    args = parser.parse_args(argv)
    try:
        lines, failed = report(Path(args.root), args.defaults, args.repo_json)
    except DefaultsError as error:
        print(f"ERR:defaults {error}")
        return 2
    for line in lines:
        print(line)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
