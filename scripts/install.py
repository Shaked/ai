"""Build a local marketplace from the public checkout and use native installers."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import grok_stack
from stack_bundle import assemble

ROOT = Path(__file__).resolve().parents[1]
MARKET = "shaked-plugins"
DATA = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / MARKET
CATALOGS = {"claude": ".claude-plugin/marketplace.json", "codex": ".agents/plugins/marketplace.json"}


def plugin(runtime, *args):
    return subprocess.check_output([runtime, "plugin", *args], text=True, stdin=subprocess.DEVNULL, timeout=180)


def managed_elsewhere(runtime, stack):
    listing = json.loads(plugin(runtime, "list", "--json"))
    ids = ([row["id"] for row in listing] if runtime == "claude" else
           [row["pluginId"] for row in listing["installed"]])
    return any(item.startswith(stack + "@") and item.split("@")[1] not in (MARKET, "synced") for item in ids)


def register(runtime, directory):
    listing = json.loads(plugin(runtime, "marketplace", "list", "--json"))
    records = listing if runtime == "claude" else listing["marketplaces"]
    previous = next((item for item in records if item["name"] == MARKET), None)
    if previous:
        path = previous["installLocation" if runtime == "claude" else "root"]
        if Path(path).resolve() == directory.resolve():
            if runtime == "claude":
                plugin(runtime, "marketplace", "update", MARKET)
            return
        origin = (previous.get("repo") or previous.get("url") if runtime == "claude" else
                  previous["marketplaceSource"]["source"])
        if origin not in ("Shaked/ai", "https://github.com/Shaked/ai.git", "https://github.com/Shaked/ai"):
            raise ValueError(f"Leaving unrelated {MARKET} at {path} untouched")
        if runtime == "codex":
            plugin(runtime, "marketplace", "remove", MARKET)
            try:
                plugin(runtime, "marketplace", "add", directory)
            except subprocess.SubprocessError:
                plugin(runtime, "marketplace", "add", origin)
                raise
            return
    plugin(runtime, "marketplace", "add", directory)


def build(runtime, stack, skip, revision):
    directory = DATA / runtime
    directory.mkdir(parents=True, exist_ok=True)
    catalog = CATALOGS.get(runtime, CATALOGS["claude"])
    market = json.loads((ROOT / catalog).read_text())
    entries = market["plugins"]
    local = [item["name"] for item in entries if (ROOT / "plugins" / item["name"]).is_dir()]
    release = directory / "packages" / revision
    if not release.exists():
        release.parent.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=directory) as scratch:
            staging = Path(scratch) / "packages"
            shutil.copytree(ROOT / "plugins", staging, ignore=shutil.ignore_patterns("__pycache__"))
            root = staging / stack
            members = [(root, "")] + [(staging / name, "") for name in local if name not in (stack, skip)]
            assemble(root, members, runtime)
            manifest = root / ("plugin.json" if runtime == "grok" else f".{runtime}-plugin/plugin.json")
            data = json.loads(manifest.read_text())
            data["version"] = data["version"].split("+")[0] + "+stack." + revision[:16]
            manifest.write_text(json.dumps(data, indent=2) + "\n")
            staging.rename(release)
    if runtime == "grok":
        return release / stack
    for item in entries:
        if item["name"] in local:
            path = f"./packages/{revision}/{item['name']}"
            if runtime == "claude":
                item["source"] = path
            else:
                item["source"]["path"] = path
    target = directory / catalog
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=target.parent, delete=False) as stream:
        json.dump(market, stream, indent=2)
    os.replace(stream.name, target)
    return [item["name"] for item in entries if item["name"] != skip]


def install(runtime, stack, skip, revision):
    if runtime == "grok":
        root = build(runtime, stack, skip, revision)
        grok_stack.guide(root, DATA / runtime)
        if shutil.which(runtime):
            grok_stack.install(root)
        return
    if not shutil.which(runtime):
        return
    if managed_elsewhere(runtime, stack):
        print(f"{runtime}: leaving {stack} with its existing marketplace")
        return
    names = build(runtime, stack, skip, revision)
    register(runtime, DATA / runtime)
    failed = []
    for name in sorted(names, key=lambda item: item == stack if runtime == "claude" else item != stack):
        selector = f"{name}@{MARKET}"
        try:
            if runtime == "claude":
                plugin(runtime, "install", "--scope", "user", selector)
                plugin(runtime, "update", "--scope", "user", selector)
            else:
                plugin(runtime, "add", selector)
        except subprocess.SubprocessError as error:
            print(f"{runtime}: {error}", file=sys.stderr)
            failed.append(name)
    if failed:
        raise ValueError(f"Plugin installation failed for {', '.join(failed)}")
    print(f"{runtime}: installed {stack}@{MARKET}")


def main(stack, skip):
    revision = subprocess.check_output(["git", "-C", ROOT, "rev-parse", "HEAD"], text=True).strip()
    failed = False
    for runtime in (*CATALOGS, "grok"):
        try:
            install(runtime, stack, skip, revision)
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            print(f"{runtime}: {error}", file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
