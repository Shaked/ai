import json
import os
import re
import subprocess
import sys
import time

BOT = "dependabot[bot]"
GITHUB = "web-flow"
DEPENDABOT_JOBS = re.compile(r"^(Dependabot|update-.*-graph)$")
PASSED = {"success", "skipped", "neutral"}
HOLD_LABELS = {"hold", "held", "owner"}
UNTESTED = re.compile(r"^\.github/|(^|/)(Dockerfile[^/]*|(docker-)?compose[^/]*\.ya?ml)$")


def lines(text):
    return [line.strip() for line in text.splitlines() if line.strip()]


def gh(path, method="GET", **fields):
    command = ["gh", "api", "-X", method, path]
    for key, value in fields.items():
        command += ["-f", f"{key}={value}"]
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(f"{method} {path}: {done.stderr.strip()}")
    return json.loads(done.stdout) if done.stdout.strip() else None


def pages(path, key=None):
    found = []
    for page in range(1, 31):
        mark = "&" if "?" in path else "?"
        answer = gh(f"{path}{mark}per_page=100&page={page}")
        part = answer[key] if key else answer
        found += part
        if len(part) < 100:
            return found
    raise RuntimeError(f"{path}: more than 3000 entries")


def results(repo, sha):
    runs = pages(f"repos/{repo}/commits/{sha}/check-runs", "check_runs")
    found = [
        {
            "id": run["id"],
            "name": run["name"],
            "result": run["conclusion"] if run["status"] == "completed" else "pending",
            "title": (run.get("output") or {}).get("title") or "",
        }
        for run in runs
    ]
    for status in pages(f"repos/{repo}/commits/{sha}/status", "statuses"):
        found.append({"id": 0, "name": status["context"], "result": status["state"], "title": ""})
    return found


def why_default_branch_waits(found, own_job):
    newest = {}
    for check in found:
        if check["name"] == own_job or DEPENDABOT_JOBS.match(check["name"]):
            continue
        if check["id"] >= newest.get(check["name"], check)["id"]:
            newest[check["name"]] = check
    for check in newest.values():
        if check["result"] not in PASSED:
            return f"{check['name']} is {check['result']}"
    return None


def why_checks_wait(found, needed, allowed):
    for check in found:
        if check["result"] in PASSED:
            continue
        start = allowed.get(check["name"])
        if check["result"] == "failure" and start and check["title"].startswith(start):
            continue
        return f"{check['name']} is {check['result']}"
    for name in needed:
        matching = [check["result"] for check in found if check["name"].startswith(name)]
        if not matching or set(matching) != {"success"}:
            return f"{name} did not pass"
    return None


def why_not_ours(repo, branch, pull):
    if pull["user"]["login"] != BOT:
        return "not opened by Dependabot"
    if not pull["head"]["repo"] or pull["head"]["repo"]["full_name"] != repo:
        return "its branch is in another repository"
    if pull["base"]["ref"] != branch:
        return f"it does not go to {branch}"
    if pull["draft"]:
        return "it is a draft"
    held = HOLD_LABELS & {label["name"] for label in pull["labels"]}
    if held:
        return f"it has the label {sorted(held)[0]}"
    return None


def why_content_waits(commits, files):
    for commit in commits:
        author = (commit["author"] or {}).get("login")
        committer = (commit["committer"] or {}).get("login")
        if author != BOT or committer != GITHUB or not commit["commit"]["verification"]["verified"]:
            return f"commit {commit['sha'][:7]} is not a verified commit of Dependabot"
    for file in files:
        if UNTESTED.search(file["filename"]):
            return f"no check proves {file['filename']}, or this token may not merge it"
    return None


def retry(attempt, tries=4, seconds=5):
    for left in reversed(range(tries)):
        try:
            answer = attempt()
        except RuntimeError:
            if not left:
                raise
            answer = None
        if answer is not None or not left:
            return answer
        time.sleep(seconds)


def start_workflow(repo, branch, workflow):
    gh(f"repos/{repo}/actions/workflows/{workflow}/dispatches", "POST", ref=branch)
    return True


def why_pull_waits(repo, branch, pull, needed, allowed):
    reason = why_not_ours(repo, branch, pull)
    if reason:
        return reason
    number, sha = pull["number"], pull["head"]["sha"]
    reason = why_content_waits(
        pages(f"repos/{repo}/pulls/{number}/commits"), pages(f"repos/{repo}/pulls/{number}/files")
    )
    if reason:
        return reason
    reason = why_checks_wait(results(repo, sha), needed, allowed)
    if reason:
        return reason
    if retry(lambda: gh(f"repos/{repo}/pulls/{number}")["mergeable"]) is not True:
        return "it conflicts, or GitHub does not know yet"
    return None


def main():
    repo, branch = os.environ["GITHUB_REPOSITORY"], os.environ["BRANCH"]
    needed = lines(os.environ["CHECKS"])
    if not needed:
        sys.exit("checks is empty")
    allowed = {}
    for line in lines(os.environ.get("ALLOW", "")):
        name, _, start = line.partition("=")
        if not start.strip():
            sys.exit(f"allow has no title: {line}")
        allowed[name.strip()] = start.strip()

    pulls = [p for p in pages(f"repos/{repo}/pulls?state=open&sort=created&direction=asc") if p["user"]["login"] == BOT]
    if not pulls:
        print("no open pull request of Dependabot")
        return
    ready = []
    for pull in pulls:
        reason = why_pull_waits(repo, branch, pull, needed, allowed)
        print(f"#{pull['number']} {pull['title']}: {'waits, ' + reason if reason else 'ready'}")
        if not reason:
            ready.append(pull)
    if not ready:
        return
    head = gh(f"repos/{repo}/commits/{branch}")["sha"]
    reason = why_default_branch_waits(results(repo, head), os.environ.get("GITHUB_JOB", ""))
    if reason:
        print(f"::warning::nothing merged: on {branch}, {reason}")
        return
    pull = ready[0]
    if os.environ.get("DRY_RUN") == "true":
        print(f"dry run: would merge #{pull['number']}")
        return
    gh(f"repos/{repo}/pulls/{pull['number']}/merge", "PUT", sha=pull["head"]["sha"], merge_method="merge")
    print(f"merged #{pull['number']}")
    for workflow in lines(os.environ.get("AFTER", "")):
        retry(lambda: start_workflow(repo, branch, workflow))
        print(f"started {workflow}")


if __name__ == "__main__":
    main()
