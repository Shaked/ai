"""Every plugin has one version and a changelog that ends at it. A change to a plugin raises its version above origin/main's and adds the entry; earlier entries are never rewritten."""

import json
from pathlib import Path
import re
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
MANIFESTS = (".claude-plugin/plugin.json", ".codex-plugin/plugin.json")
SEMVER = re.compile(r"^\d{1,4}\.\d{1,4}\.\d{1,4}$")
ROW_KEYS = ("version", "summary", "hosts", "delete")


def semver(text):
    return tuple(int(part) for part in text.split("."))


def version_of(read, plugin):
    """The one version both manifests name, or None."""
    names = set()
    for host in MANIFESTS:
        text = read(f"plugins/{plugin}/{host}")
        names.add(json.loads(text).get("version") if text is not None else None)
    if len(names) != 1:
        return None
    version = names.pop()
    return version if isinstance(version, str) and SEMVER.match(version) else None


def changelog_rows(read, plugin):
    """The rows of changelog.json, oldest first, or None when missing or not valid."""
    text = read(f"plugins/{plugin}/changelog.json")
    data = json.loads(text) if text is not None else None
    rows = data.get("versions") if isinstance(data, dict) else None
    if not isinstance(rows, list) or not rows:
        return None
    previous = None
    for row in rows:
        if not isinstance(row, dict) or any(key not in ROW_KEYS for key in row):
            return None
        version, hosts = row.get("version"), row.get("hosts")
        if not (isinstance(version, str) and SEMVER.match(version)) or not (isinstance(hosts, str) and hosts.strip()):
            return None
        if not isinstance(row.get("summary", ""), str) or not isinstance(row.get("delete", []), list):
            return None
        if previous is not None and semver(version) <= semver(previous):
            return None
        previous = version
    return rows


def problems(plugin, head, base, changed):
    """Problems with one plugin. head and base read a repository path (None when missing); base is None without origin/main."""
    now = version_of(head, plugin)
    if now is None:
        return [f"{plugin}: the manifests need one shared version"]
    rows = changelog_rows(head, plugin)
    if rows is None:
        return [f"{plugin}: changelog.json is missing or not valid"]
    if rows[-1]["version"] != now:
        return [f"{plugin}: changelog.json has no entry for {now}"]
    if base is None:
        return []
    out, before_rows = [], changelog_rows(base, plugin)
    if before_rows and rows[:len(before_rows)] != before_rows:
        out.append(f"{plugin}: changelog.json rewrites an entry already on origin/main")
    before = version_of(base, plugin)
    if changed and before is not None and not semver(now) > semver(before):
        out.append(f"{plugin}: changed, so the version must rise above {before} (now {now})")
    return out


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def repository_reader(ref=None):
    def read(path):
        if ref is None:
            file = ROOT / path
            return file.read_text(encoding="utf-8") if file.is_file() else None
        result = git("show", f"{ref}:{path}")
        return result.stdout if result.returncode == 0 else None
    return read


def changed_plugins(names):
    """Plugins with a change other than their changelog.json, from the working tree against origin/main."""
    out = set()
    for name in names:
        parts = name.split("/")
        if len(parts) >= 3 and parts[0] == "plugins" and parts[2:] != ["changelog.json"]:
            out.add(parts[1])
    return out


class PluginVersionTest(unittest.TestCase):
    def plugins(self):
        return sorted(p.name for p in (ROOT / "plugins").iterdir() if p.is_dir())

    def test_every_plugin_has_one_version_and_a_changelog_ending_at_it(self):
        head = repository_reader()
        for plugin in self.plugins():
            with self.subTest(plugin=plugin):
                self.assertEqual(problems(plugin, head, None, False), [])

    def test_plugins_changed_against_origin_main_bump_and_add_an_entry(self):
        if git("rev-parse", "--verify", "--quiet", "origin/main").returncode != 0:
            self.skipTest("no origin/main to compare with; CI fetches it before the tests")
        names = git("diff", "--name-only", "origin/main", "--", "plugins").stdout.splitlines()
        names += git("ls-files", "--others", "--exclude-standard", "plugins").stdout.splitlines()
        changed = changed_plugins(names)
        head, base = repository_reader(), repository_reader("origin/main")
        failures = []
        for plugin in self.plugins():
            failures += problems(plugin, head, base, plugin in changed)
        self.assertEqual(failures, [])


class RulesTest(unittest.TestCase):
    """The rules on fixtures: a changed plugin, a changelog-only change, a rewrite, and hostile rows."""

    BASE = {
        "plugins/p/.claude-plugin/plugin.json": '{"name": "p", "version": "0.1.0"}',
        "plugins/p/.codex-plugin/plugin.json": '{"name": "p", "version": "0.1.0"}',
        "plugins/p/changelog.json": '{"versions": [{"version": "0.1.0", "summary": "s", "hosts": "nothing to do"}]}',
    }

    def reader(self, files):
        return lambda path: files.get(path)

    def with_version(self, version, rows=None):
        files = dict(self.BASE)
        for host in MANIFESTS:
            files[f"plugins/p/{host}"] = json.dumps({"name": "p", "version": version})
        if rows is not None:
            files["plugins/p/changelog.json"] = json.dumps({"versions": rows})
        return files

    ROW1 = {"version": "0.1.0", "summary": "s", "hosts": "nothing to do"}
    ROW2 = {"version": "0.2.0", "summary": "s", "hosts": "run x"}

    def test_unchanged_plugin_needs_nothing(self):
        files = self.BASE
        self.assertEqual(problems("p", self.reader(files), self.reader(files), False), [])

    def test_changed_plugin_must_bump_and_add_the_entry(self):
        base = self.reader(self.BASE)
        same = self.reader(self.with_version("0.1.0"))
        self.assertIn("must rise", problems("p", same, base, True)[0])
        bumped_no_entry = self.reader(self.with_version("0.2.0"))
        self.assertIn("no entry for 0.2.0", problems("p", bumped_no_entry, base, True)[0])

    def test_bump_with_entry_passes(self):
        base = self.reader(self.BASE)
        head = self.reader(self.with_version("0.2.0", [self.ROW1, self.ROW2]))
        self.assertEqual(problems("p", head, base, True), [])

    def test_changelog_only_change_needs_no_bump(self):
        base = self.reader(self.BASE)
        head = self.reader(self.with_version("0.1.0", [self.ROW1]))
        self.assertEqual(problems("p", head, base, False), [])
        self.assertTrue(changed_plugins(["plugins/p/changelog.json"]) == set())

    def test_earlier_entries_are_never_rewritten(self):
        base = self.reader(self.BASE)
        rewritten = dict(self.ROW1, hosts="run something else")
        head = self.reader(self.with_version("0.2.0", [rewritten, self.ROW2]))
        self.assertIn("rewrites", problems("p", head, base, True)[0])

    def test_hostile_rows_are_refused(self):
        base = self.reader(self.BASE)
        for bad in (
            [dict(self.ROW1, hosts="")],
            [dict(self.ROW1, hosts=None)],
            [dict(self.ROW1, extra="x")],
            [dict(self.ROW1, version="0.1")],
            [self.ROW2, self.ROW1],
            [{"version": "0.1.0", "summary": 3, "hosts": "nothing to do"}],
            [],
        ):
            with self.subTest(row=repr(bad)[:40]):
                head = self.reader(self.with_version("0.1.0", bad))
                self.assertIn("changelog.json is missing or not valid", problems("p", head, base, False)[0])

    def test_manifests_must_agree(self):
        files = self.with_version("0.2.0", [self.ROW1, self.ROW2])
        files["plugins/p/.codex-plugin/plugin.json"] = '{"name": "p", "version": "0.3.0"}'
        self.assertIn("one shared version", problems("p", self.reader(files), None, False)[0])

    def test_changed_plugins_ignore_changelog_only_files(self):
        self.assertEqual(changed_plugins(["plugins/p/changelog.json", "plugins/q/skills/x/SKILL.md"]), {"q"})
        self.assertEqual(changed_plugins(["evals/p/skills/x.json"]), set())


if __name__ == "__main__":
    unittest.main()
