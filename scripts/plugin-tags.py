"""Tag each plugin version that a merge raised, at the commit that raised it.

A tag is `<plugin>-v<version>` at a commit sha, created with POST git/refs. A tag that already points
at the same sha is skipped; one that points at another sha fails, and nothing is created when any
tag conflicts. Every created tag is read back. Standard library only.

Inputs come from the environment (set by .github/workflows/plugin-tags.yml):
  TAG_SHA      commit to tag (required)
  TAG_PLUGIN   plugin directory name: tag only that plugin's version at TAG_SHA (dispatch)
  TAG_BEFORE   the commit before a push: tag each version it raised (push; all zeros means none before)
  GITHUB_REPOSITORY, GITHUB_TOKEN   needed to create tags; --dry-run needs neither
"""

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ".claude-plugin/plugin.json"
ZERO = "0" * 40
SHA = re.compile(r"[0-9a-f]{40}")  # used with fullmatch: "$" would accept a trailing newline
PLUGIN = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
SEMVER = re.compile(r"\d{1,4}\.\d{1,4}\.\d{1,4}")


class TagError(Exception):
    """A bad input, a conflicting tag, or a failed read-back. Nothing is created after one."""


def check_sha(sha):
    if not isinstance(sha, str) or not SHA.fullmatch(sha):
        raise TagError(f"bad sha: {sha!r}")
    return sha


def tag_name(plugin, version):
    if not isinstance(plugin, str) or not PLUGIN.fullmatch(plugin):
        raise TagError(f"bad plugin name: {plugin!r}")
    if not isinstance(version, str) or not SEMVER.fullmatch(version):
        raise TagError(f"{plugin}: bad version: {version!r}")
    return f"{plugin}-v{version}"


class GitSource:
    """Reads the repository at a commit with plain git (objects must be fetched)."""

    def __init__(self, root=ROOT):
        self.root = root

    def _git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, capture_output=True, text=True)

    def plugins(self, sha):
        listed = self._git("ls-tree", "--name-only", sha, "plugins/")
        if listed.returncode != 0:
            raise TagError(f"{sha[:12]}: not a commit this checkout has")
        return sorted(Path(line).name for line in listed.stdout.splitlines())

    def manifest(self, sha, plugin):
        shown = self._git("show", f"{sha}:plugins/{plugin}/{MANIFEST}")
        return shown.stdout if shown.returncode == 0 else None


def versions(source, sha, names):
    """{plugin: version} for each name that has a manifest at sha."""
    out = {}
    for name in names:
        text = source.manifest(sha, name)
        if text is None:
            continue
        try:
            out[name] = json.loads(text)["version"]
        except (ValueError, KeyError, TypeError):
            raise TagError(f"{name}: {MANIFEST} at {sha[:12]} has no version")
    return out


def plan(source, sha, plugin="", before=""):
    """The tag names to create. A plugin names one dispatch target; otherwise `before` gives a push."""
    check_sha(sha)
    if plugin:
        if not PLUGIN.fullmatch(plugin):
            raise TagError(f"bad plugin name: {plugin!r}")
        now = versions(source, sha, [plugin])
        if plugin not in now:
            raise TagError(f"{plugin}: no {MANIFEST} at {sha[:12]}")
        return [tag_name(name, version) for name, version in now.items()]
    if before == "":
        raise TagError("set TAG_PLUGIN for a dispatch or TAG_BEFORE for a push")
    if before != ZERO:
        check_sha(before)
    now = versions(source, sha, source.plugins(sha))
    old = {} if before == ZERO else versions(source, before, source.plugins(before))
    return [tag_name(name, version) for name, version in sorted(now.items()) if old.get(name) != version]


class GitHubRefs:
    """Tag refs through the REST API: GET git/ref/tags/<tag>, POST git/refs."""

    def __init__(self, repository, token):
        self.repository, self.token = repository, token

    def _call(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(
            f"https://api.github.com/repos/{self.repository}{path}", data=data, method=method,
            headers={"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.status, json.loads(response.read() or b"null")
        except urllib.error.HTTPError as error:
            return error.code, None

    def get(self, tag):
        status, data = self._call("GET", f"/git/ref/tags/{tag}")
        if status == 404:
            return None
        if status != 200 or not data:
            raise TagError(f"{tag}: read failed with HTTP {status}")
        return data["object"]["sha"]

    def create(self, tag, sha):
        status, _ = self._call("POST", "/git/refs", {"ref": f"refs/tags/{tag}", "sha": sha})
        if status != 201:
            raise TagError(f"{tag}: create failed with HTTP {status}")


def apply(tags, sha, refs):
    """Create each tag at sha. Returns [(tag, 'created' | 'skipped')]. A tag on another sha raises before any create."""
    check_sha(sha)
    current = {tag: refs.get(tag) for tag in tags}
    for tag in tags:
        if current[tag] not in (None, sha):
            raise TagError(f"{tag} already points at {current[tag][:12]}, not {sha[:12]}")
    results = []
    for tag in tags:
        if current[tag] == sha:
            results.append((tag, "skipped"))
            continue
        refs.create(tag, sha)
        seen = refs.get(tag)
        if seen != sha:
            raise TagError(f"{tag}: read back {seen!r}, expected {sha}")
        results.append((tag, "created"))
    return results


def main(argv=None, environ=os.environ, source=None, refs=None, out=sys.stdout):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="print the plan; no tag is created and no token is read")
    args = parser.parse_args(argv)
    sha = environ.get("TAG_SHA", "")
    try:
        tags = plan(source or GitSource(), sha, environ.get("TAG_PLUGIN", ""), environ.get("TAG_BEFORE", ""))
        if args.dry_run:
            for tag in tags:
                print(f"{tag} {sha}", file=out)
            return 0
        if refs is None and not (environ.get("GITHUB_REPOSITORY") and environ.get("GITHUB_TOKEN")):
            raise TagError("GITHUB_REPOSITORY and GITHUB_TOKEN are needed to create tags")
        client = refs or GitHubRefs(environ["GITHUB_REPOSITORY"], environ["GITHUB_TOKEN"])
        for tag, state in apply(tags, sha, client):
            print(f"{tag} {sha} {state}", file=out)
    except TagError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
