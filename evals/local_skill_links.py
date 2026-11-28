import re

LOCAL_SKILL_LINK = re.compile(
    r"^ {0,3}\[[^\]]+\]\((\.\./skills/([A-Za-z0-9-]+)/SKILL\.md)\)[ \t]*$"
)
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)")


def visible_markdown(text):
    visible = []
    fence_character = None
    fence_length = 0
    in_comment = False
    for line in text.splitlines():
        if in_comment:
            in_comment = "-->" not in line
            continue
        fence = FENCE.match(line)
        if fence:
            marker = fence.group(1)
            if fence_character is None:
                fence_character = marker[0]
                fence_length = len(marker)
            elif marker[0] == fence_character and len(marker) >= fence_length and not line[fence.end():].strip():
                fence_character = None
                fence_length = 0
            continue
        if fence_character is not None:
            continue
        prose = INLINE_CODE.sub("", line)
        if "<!--" in prose:
            in_comment = "-->" not in prose.rsplit("<!--", 1)[-1]
            continue
        visible.append(line)
    return "\n".join(visible)


def linked_skill_instructions(component_path, component_kind, body):
    if component_kind != "commands":
        return []
    skills_root = component_path.parent.parent.resolve() / "skills"
    instructions = []
    for line in visible_markdown(body).splitlines():
        match = LOCAL_SKILL_LINK.fullmatch(line)
        if not match:
            continue
        relative_path, name = match.groups()
        skill_path = (component_path.parent / relative_path).resolve()
        if skill_path != skills_root / name / "SKILL.md":
            raise ValueError(f"{component_path}: invalid local skill link: {relative_path}")
        if not skill_path.is_file():
            raise ValueError(f"{component_path}: linked skill does not exist: {relative_path}")
        skill_text = skill_path.read_text()
        header, separator, skill_body = skill_text.removeprefix("---\n").partition("\n---\n")
        if not skill_text.startswith("---\n") or not separator or not skill_body.strip():
            raise ValueError(f"{skill_path}: expected frontmatter and a nonempty body")
        if f"name: {name}" not in header.splitlines():
            raise ValueError(f"{skill_path}: skill name must match the link")
        instructions.append(skill_text)
    return instructions
