"""Assemble the selected Shaked skills in an unpublished staging directory."""

import json
import re
import shutil


def copy_resources(source, target):
    excluded = {"skills", "commands", "hooks", "agents", "plugin.json", "changelog.json", "hooks.json"}
    for entry in source.iterdir():
        if entry.name.startswith(".") or entry.name in excluded:
            continue
        destination = target / entry.name
        if entry.is_dir():
            for item in entry.rglob("*"):
                path = target / item.relative_to(source)
                if item.is_file() and path.exists():
                    raise ValueError(f"Conflicting support file: {path}")
            shutil.copytree(entry, destination, dirs_exist_ok=True)
        elif entry.is_file():
            if destination.exists() or entry.name in {"skill-index.json", "SKILLS.md"}:
                raise ValueError(f"Conflicting support file: {destination}")
            shutil.copy2(entry, destination)


def write_skill(path, name, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    front, separator, body = text.removeprefix("---\n").partition("\n---\n")
    if not separator or not text.startswith("---\n"):
        raise ValueError(f"Missing frontmatter for {name}")
    fields = re.sub(r"^name: .*\n?", "", front, flags=re.M)
    path.write_text(f"---\nname: {name}\n{fields}\n---\n{body}")


def add_skill(root, source, name, runtime):
    slug = name.replace(":", "-")
    if runtime == "claude" and ":" in name:
        internal = root / "internal" / slug
        shutil.copytree(source.parent, internal)
        command = root / "commands" / (name.replace(":", "/") + ".md")
        command.parent.mkdir(parents=True, exist_ok=True)
        header = source.read_text().split("---\n", 2)[1]
        fields = re.sub(r"^name: .*\n", "", header, flags=re.M)
        command.write_text(f"---\n{fields}---\nRead and follow "
                           f"`${{CLAUDE_PLUGIN_ROOT}}/internal/{slug}/SKILL.md` for $ARGUMENTS.\n")
        return command
    destination = root / "skills" / slug / "SKILL.md"
    shutil.copytree(source.parent, destination.parent)
    if runtime == "grok" or ":" in name:
        write_skill(destination, native_name(runtime, name), source.read_text())
    return destination


def native_name(runtime, name):
    return f"shaked-stack-{name}".replace(":", "-") if runtime == "grok" else name


def add_command(root, source, name, runtime):
    if runtime == "claude":
        command = root / "commands" / (name.replace(":", "/") + ".md")
        command.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, command)
        return command
    destination = root / "skills" / name.replace(":", "-") / "SKILL.md"
    text = source.read_text().replace("$ARGUMENTS", "the scope in the user's request")
    write_skill(destination, native_name(runtime, name), text)
    if runtime == "codex":
        metadata = destination.parent / "agents/openai.yaml"
        metadata.parent.mkdir()
        metadata.write_text("policy:\n  allow_implicit_invocation: false\n")
    return destination


def assemble(root, members, runtime):
    index = {}
    slugs = set()
    for source, prefix in members:
        if source != root:
            copy_resources(source, root)
        for pattern, add in (("skills/*/SKILL.md", add_skill), ("commands/*.md", add_command)):
            for path in sorted(source.glob(pattern)):
                name = prefix + (path.parent.name if add == add_skill else path.stem)
                slug = name.replace(":", "-")
                if slug in slugs or not re.fullmatch("[a-z0-9-]+", slug):
                    raise ValueError(f"Invalid or duplicate stack entry: {name}")
                slugs.add(slug)
                if source != root or (add == add_command and runtime != "claude"):
                    entry = add(root, path, name, runtime)
                else:
                    entry = path
                    if runtime == "grok":
                        write_skill(entry, native_name(runtime, name), entry.read_text())
                index[f"shaked-stack:{name}"] = str(entry.relative_to(root))
    if "shaked-stack:setup" not in index:
        raise ValueError("Stack is missing setup")
    (root / "skill-index.json").write_text(json.dumps(index, indent=2, sort_keys=True) + "\n")
    native = "codex" if runtime == "grok" else runtime
    path = root / f".{native}-plugin/plugin.json"
    manifest = json.loads(path.read_text())
    manifest["description"] = "Shaked Stack skills for repository setup, engineering, reviews and operations."
    target = root / "plugin.json" if runtime == "grok" else path
    target.write_text(json.dumps(manifest, indent=2) + "\n")
    if runtime == "grok":
        (root / "SKILLS.md").write_text(
            "# Shaked Stack\n\nWhen asked for a skill by name, open its linked file. "
            "Resolve the file to its physical path before running its scripts. Follow its instructions. "
            "Ask before taking any action that requires approval. "
            "If a required tool or permission is missing, say which step is blocked.\n\n"
            + "".join(f"- [{name}]({path})\n" for name, path in sorted(index.items())))
    return index
