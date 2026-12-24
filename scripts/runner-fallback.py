"""Set the variable CI_FALLBACK of each private repository the GitHub App is installed on.

"github" sends new jobs to GitHub's machines. "refused" means that GitHub started none, so jobs wait for the own
runners. No variable means that the own runners are online.

This log is public. It never says which repositories there are, how many, or whether the runners are online, and every
run takes the same time, because a longer one would tell.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

API = os.environ.get("GITHUB_API_URL", "https://api.github.com")
VARIABLE = "CI_FALLBACK"
LABEL = "self-hosted"
CHECKS = 3  # A runner is offline for some seconds between two jobs.
RUN_SECONDS = float(os.environ.get("FALLBACK_RUN_SECONDS", "240"))
PAUSE = float(os.environ.get("FALLBACK_PAUSE", "30"))


class ApiError(Exception):
    def __init__(self, status):
        super().__init__(f"GitHub answered {status}")
        self.status = status


def call(method, path, body=None):
    request = urllib.request.Request(
        API + path,
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {os.environ['APP_TOKEN']}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            text = response.read()
    except urllib.error.HTTPError as error:
        raise ApiError(error.code) from None
    except OSError:
        raise ApiError("nothing") from None
    return json.loads(text) if text else None


def pages(path, key):
    items = []
    page = 1
    while True:
        batch = call("GET", f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")[key]
        items += batch
        if len(batch) < 100:
            return items
        page += 1


def online(repo):
    return any(
        runner["status"] == "online" and LABEL in [label["name"] for label in runner["labels"]]
        for runner in pages(f"/repos/{repo}/actions/runners", "runners")
    )


def look(repos):
    """For each repository: is a runner online in one of CHECKS looks? An ApiError when GitHub did not say."""
    found = {repo: False for repo in repos}
    for number in range(CHECKS):
        left = [repo for repo in repos if found[repo] is False]
        if number and left:
            time.sleep(PAUSE)
        for repo in left:
            try:
                found[repo] = online(repo)
            except ApiError as error:
                found[repo] = error
    return found


def get_state(repo):
    try:
        return call("GET", f"/repos/{repo}/actions/variables/{VARIABLE}")["value"]
    except ApiError as error:
        if error.status == 404:
            return ""
        raise


def set_state(repo, old, new):
    if old == new:
        return
    path = f"/repos/{repo}/actions/variables"
    if not new:
        call("DELETE", f"{path}/{VARIABLE}")
    elif old:
        call("PATCH", f"{path}/{VARIABLE}", {"name": VARIABLE, "value": new})
    else:
        call("POST", path, {"name": VARIABLE, "value": new})


def jobs(repo, run):
    return pages(f"/repos/{repo}/actions/runs/{run['id']}/jobs", "jobs")


def waiting_runs(repo):
    """Runs of which no job has started and at least one waits for the own runners, oldest first."""
    found = []
    for run in pages(f"/repos/{repo}/actions/runs?status=queued", "workflow_runs"):
        listed = jobs(repo, run)
        if any(LABEL in job["labels"] for job in listed) and all(
            job["status"] == "queued" or job["conclusion"] == "skipped" for job in listed
        ):
            found.append(run)
    return sorted(found, key=lambda run: run["id"])


def superseded(repo, run):
    """A newer push started the same workflow. Running the older one after it could deploy old code."""
    if run["event"] != "push":
        return False
    branch = urllib.parse.quote(run["head_branch"], safe="")
    workflow = f"/repos/{repo}/actions/workflows/{run['workflow_id']}"
    newest = call("GET", f"{workflow}/runs?event=push&branch={branch}&per_page=100")["workflow_runs"]
    return any(other["id"] > run["id"] for other in newest)


def move(repo):
    """Cancel each waiting run and start it again, because a queued job keeps the machine it asked for."""
    for run in waiting_runs(repo):
        path = f"/repos/{repo}/actions/runs/{run['id']}"
        call("POST", f"{path}/cancel")
        for _ in range(12):
            if call("GET", path)["status"] == "completed":
                break
            time.sleep(PAUSE / 6)
        else:
            continue
        if not superseded(repo, run):
            call("POST", f"{path}/rerun")


def refused_runs(repo):
    """Failed runs of the last day in which every failed job asked for GitHub's machine and got none."""
    since = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    found = []
    for run in pages(f"/repos/{repo}/actions/runs?status=failure&created=%3E{since}", "workflow_runs"):
        failed = [job for job in jobs(repo, run) if job["conclusion"] == "failure"]
        if failed and all(
            "ubuntu-latest" in job["labels"] and not job["steps"] and not job["runner_id"] for job in failed
        ):
            found.append(run)
    return sorted(found, key=lambda run: run["id"])


def rerun_refused(repo):
    runs = refused_runs(repo)
    for run in runs:
        if not superseded(repo, run):
            call("POST", f"/repos/{repo}/actions/runs/{run['id']}/rerun-failed-jobs")
    return bool(runs)


def check(repo, is_offline):
    state = get_state(repo)
    if not is_offline:
        set_state(repo, state, "")
        if state == "github":
            rerun_refused(repo)
    elif state == "github" and refused_runs(repo):
        set_state(repo, state, "refused")
        rerun_refused(repo)
    elif state != "refused":
        set_state(repo, state, "github")
        move(repo)


def run():
    installed = pages("/installation/repositories", "repositories")
    repos = [repo["full_name"] for repo in installed if repo["private"] and not repo["archived"]]
    errors = set()
    for repo, is_online in look(repos).items():
        try:
            if isinstance(is_online, ApiError):
                raise is_online
            check(repo, not is_online)
        except ApiError as error:
            errors.add(str(error))
    return errors


def main():
    start = time.monotonic()
    try:
        errors = run()
    except ApiError as error:
        errors = {str(error)}
    except Exception:  # A traceback could hold a name.
        errors = {"The check has a bug: run it on your own machine to see the error"}
    time.sleep(max(0, start + RUN_SECONDS - time.monotonic()))
    for error in sorted(errors):
        print(f"::error::{error}")
    print("Done.")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
