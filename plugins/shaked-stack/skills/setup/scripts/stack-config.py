"""Stack config: init | check | render-rule. Stdlib only, no network. Run with python3 -I."""

import argparse
import json
import os
import re
import sys

KEYS = ("repo", "ownerLogin", "ownerName", "footer", "roles", "tiers", "telegram")
ROLES = {"poll": "small", "child": "medium", "validator": "high", "planner": "planner"}
TIERS = {
    "small": {"claude": "haiku", "codex": "Luna"},
    "medium": {"claude": "sonnet", "codex": "Terra"},
    "high": {"claude": "opus", "codex": "Sol"},
    "planner": {"claude": "fable", "codex": "inherit-parent"},
}
WORD = re.compile(r"^[A-Za-z0-9-]+$")


def defaults(args):
    return {
        "repo": args.repo, "ownerLogin": args.owner_login, "ownerName": args.owner_name,
        "footer": args.footer, "roles": dict(ROLES),
        "tiers": {k: dict(v) for k, v in TIERS.items()}, "telegram": {"enabled": False},
    }


def init(args):
    if os.path.exists(args.path):
        try:
            have = json.load(open(args.path))
        except (OSError, ValueError):
            have = {}
        missing = [k for k in KEYS if not isinstance(have, dict) or k not in have]
        print(f"ERR:exists {args.path}; not overwritten; missing keys: {', '.join(missing) or 'none'}")
        return 1
    os.makedirs(os.path.dirname(os.path.abspath(args.path)), exist_ok=True)
    with open(args.path, "x") as f:
        json.dump(defaults(args), f, indent=2)
        f.write("\n")
    print(f"wrote {args.path}")
    return 0


def load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f"ERR:config unreadable ({type(e).__name__})")
        return None


def allow_keys(node):
    if isinstance(node, dict):
        for k, v in node.items():
            if str(k).lower().startswith("allow"):
                yield k
            yield from allow_keys(v)
    elif isinstance(node, list):
        for v in node:
            yield from allow_keys(v)


def problems(cfg):
    if not isinstance(cfg, dict):
        return ["config"]
    out = [k for k in cfg if k not in KEYS] + list(allow_keys(cfg))
    out += [k for k in KEYS if k not in cfg]
    roles, tiers = cfg.get("roles"), cfg.get("tiers")
    if not isinstance(roles, dict) or not isinstance(tiers, dict):
        return out + ["roles/tiers"]
    for r, t in roles.items():
        if not isinstance(t, str) or not WORD.match(t):
            out.append(f"roles.{r}")
        elif t not in tiers:
            out.append(f"roles.{r}->{t}")
    for t, spec in tiers.items():
        if not isinstance(spec, dict):
            out.append(f"tiers.{t}")
            continue
        for rt, name in spec.items():
            if not isinstance(name, str) or not WORD.match(name):
                out.append(f"tiers.{t}.{rt}")
    return out


def check(args):
    cfg = load(args.path)
    if cfg is None:
        return 1
    bad = problems(cfg)
    for b in dict.fromkeys(bad):
        print(f"ERR:config {b}")
    if not bad:
        print("ok")
    return 1 if bad else 0


def render(args):
    cfg = load(args.path)
    if cfg is None:
        return 1
    if problems(cfg):
        print("ERR:config invalid; run check")
        return 1
    print("# Stack models\n")
    print("Skills name roles only. This file maps roles to models; the host's own model rule wins.\n")
    for role in sorted(cfg["roles"]):
        spec = cfg["tiers"][cfg["roles"][role]]
        print(f"{role}: {spec.get('claude', 'inherit-parent')} (Claude Code), "
              f"{spec.get('codex', 'inherit-parent')} (Codex)")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, fn in (("init", init), ("check", check), ("render-rule", render)):
        s = sub.add_parser(name)
        s.add_argument("--path", default=".claude/stack.json")
        s.set_defaults(fn=fn)
        if name == "init":
            s.add_argument("--repo", default="")
            s.add_argument("--owner-login", default="")
            s.add_argument("--owner-name", default="")
            s.add_argument("--footer", default="")
        if name == "render-rule":
            s.add_argument("--runtime", choices=("claude", "codex"), default="claude")
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
