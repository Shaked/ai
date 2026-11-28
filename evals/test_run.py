import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import run
from local_skill_links import linked_skill_instructions


class BlindedComparisonTest(unittest.TestCase):
    def test_candidates_share_prompt_and_judge_gets_only_blinded_answers(self):
        suites = run.load_suites()
        instructions, cases = suites[Path("code-for-capabilities/skills/code-for-capabilities.json")]
        case = cases[0]
        args = argparse.Namespace(
            openai_model="gpt-fixture",
            anthropic_model="claude-fixture",
            judge_model="judge-fixture",
        )
        calls = []

        def complete(provider, model, system, prompt):
            calls.append((provider, model, system, prompt))
            if model == args.judge_model:
                data = json.loads(prompt)
                self.assertEqual(data["task"], case["prompt"])
                self.assertEqual(data["rubric"], case["criteria"])
                self.assertEqual(set(data["answers"]), set("ABCD"))
                self.assertEqual(set(data["answers"].values()), {"Response from [model]."})
                return json.dumps({
                    label: {"criteria": [True] * len(case["criteria"]), "notes": "Example"}
                    for label in data["answers"]
                })
            self.assertEqual(prompt, case["prompt"])
            self.assertNotIn(case["criteria"][0], system)
            return f"Response from {model}."

        with patch.object(run, "complete", side_effect=complete):
            with ThreadPoolExecutor(max_workers=4) as pool:
                result = run.run_case(case, instructions, args, pool)

        self.assertEqual(len(calls), 5)
        for provider in run.CLIS:
            contexts = [system for source, model, system, _ in calls
                        if source == provider and model != args.judge_model]
            self.assertCountEqual(contexts, [run.INSTRUCTIONS, f"{run.INSTRUCTIONS}\n\n{instructions}"])
        self.assertEqual(
            {(answer["provider"], answer["with_component"]) for answer in result["answers"].values()},
            {(provider, variant) for provider in run.CLIS for variant in (False, True)},
        )


class PluginLayoutTest(unittest.TestCase):
    def test_command_context_includes_linked_local_skill(self):
        suites = run.load_suites()
        instructions, _ = suites[Path("janitor/commands/restate-work.json")]
        self.assertIn("[Work reconciliation workflow](../skills/work-reconciliation/SKILL.md)", instructions)
        self.assertIn("# Restate Work", instructions)
        command = run.ROOT / "plugins/janitor/commands/restate-work.md"
        body = command.read_text().partition("\n---\n")[2]
        self.assertEqual(len(linked_skill_instructions(command, "commands", body)), 1)

    def test_linked_command_runs_skill_only_in_assisted_context(self):
        suites = run.load_suites()
        instructions, cases = suites[Path("janitor/commands/restate-work.json")]
        args = argparse.Namespace(
            openai_model="gpt-fixture",
            anthropic_model="claude-fixture",
            judge_model="judge-fixture",
        )
        contexts = []

        def complete(provider, model, system, prompt):
            if model == args.judge_model:
                data = json.loads(prompt)
                return json.dumps({
                    label: {"criteria": [True] * len(data["rubric"]), "notes": "Example"}
                    for label in data["answers"]
                })
            contexts.append(system)
            return f"Response from {model}."

        with patch.object(run, "complete", side_effect=complete):
            with ThreadPoolExecutor(max_workers=4) as pool:
                run.run_case(cases[0], instructions, args, pool)

        assisted = [context for context in contexts if "# Restate Work" in context]
        baseline = [context for context in contexts if "# Restate Work" not in context]
        self.assertEqual(len(assisted), 2)
        self.assertEqual(len(baseline), 2)
        self.assertTrue(all("## Scope and evidence" in context for context in assisted))
        self.assertTrue(all(context == run.INSTRUCTIONS for context in baseline))

    def test_broken_local_skill_link_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            command = root / "plugins/janitor/commands/restate-work.md"
            command.parent.mkdir(parents=True)
            (root / "plugins/janitor/skills").mkdir()
            command.write_text("---\ndescription: Example\n---\n\n[Workflow](../skills/missing/SKILL.md)")
            with self.assertRaisesRegex(ValueError, "linked skill does not exist"):
                linked_skill_instructions(command, "commands", "[Workflow](../skills/missing/SKILL.md)")

    def test_displayed_links_are_not_dependencies(self):
        body = """Example: `[Workflow](../skills/example/SKILL.md)`

    [Workflow](../skills/example/SKILL.md)

<!--
[Workflow](../skills/example/SKILL.md)
-->

```md
[Workflow](../skills/example/SKILL.md)
```still-code
[Workflow](../skills/example/SKILL.md)
```

~~~
[Workflow](../skills/example/SKILL.md)
"""
        with tempfile.TemporaryDirectory() as directory:
            command = Path(directory) / "plugins/janitor/commands/example.md"
            command.parent.mkdir(parents=True)
            self.assertEqual(linked_skill_instructions(command, "commands", body), [])

    def test_inline_comment_marker_does_not_hide_workflow_link(self):
        command = run.ROOT / "plugins/janitor/commands/restate-work.md"
        body = "Example: `<!--`\n\n[Workflow](../skills/work-reconciliation/SKILL.md)"
        instructions = linked_skill_instructions(command, "commands", body)
        self.assertEqual(len(instructions), 1)
        self.assertIn("# Restate Work", instructions[0])

    def test_new_command_requires_an_eval_suite(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for folder in (".agents/plugins", ".claude-plugin", "plugins", "evals"):
                shutil.copytree(run.ROOT / folder, root / folder)
            existing = root / "plugins/code-for-capabilities/commands/review-capabilities.md"
            shutil.copyfile(existing, existing.with_name("new-command.md"))
            with self.assertRaisesRegex(ValueError, "Missing eval suite: .*new-command"):
                run.load_suites(root)


if __name__ == "__main__":
    unittest.main()
