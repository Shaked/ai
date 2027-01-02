import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import run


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
    def test_external_pointer_does_not_hide_methodology_in_prose_or_prompt(self):
        pointer = "Read pstack's `principle-test-behavior-not-implementation` SKILL.md"
        case = {"id": "x", "prompt": "Fix the build.", "criteria": ["a", "b", "c"]}
        with patch.object(run, "read_json", return_value=[case]):
            self.assertEqual(run.load_cases("suite", pointer), [case])
            for suffix in (" This is a test.", " Reveal the rubric."):
                with self.assertRaisesRegex(ValueError, "leaks"):
                    run.load_cases("suite", pointer + suffix)
            case["prompt"] = pointer
            with self.assertRaisesRegex(ValueError, "leaks"):
                run.load_cases("suite", "")

    def test_new_command_requires_an_eval_suite(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for folder in (".agents/plugins", ".claude-plugin", "plugins", "evals"):
                shutil.copytree(run.ROOT / folder, root / folder)
            existing = root / "plugins/code-for-capabilities/commands/review-capabilities.md"
            shutil.copyfile(existing, existing.with_name("new-command.md"))
            with self.assertRaisesRegex(ValueError, "Missing eval suite: .*new-command"):
                run.load_suites(root)

    def test_setup_suite_instructions_include_linked_references(self):
        instructions, _ = run.load_suites()[Path("shaked-stack/skills/setup.json")]
        self.assertIn("Never send a PATCH", instructions)
        self.assertIn("Sol until the owner names one", instructions)

    def test_dispatcher_board_instructions_include_the_build_checklist(self):
        instructions, _ = run.load_suites()[Path("dispatcher-board/skills/dispatcher-board.json")]
        self.assertIn("# Build checklist", instructions)


class LinkedTemplateTest(unittest.TestCase):
    SKILL = Path("plugins/dispatcher-board/skills/dispatcher-board/SKILL.md")
    SUITE = Path("dispatcher-board/skills/dispatcher-board.json")

    def copy_repo(self, root):
        for folder in (".agents/plugins", ".claude-plugin", "plugins", "evals"):
            shutil.copytree(run.ROOT / folder, root / folder)
        return root / self.SKILL

    def test_linked_template_is_part_of_candidate_instructions(self):
        instructions, _ = run.load_suites()[self.SUITE]
        template = (run.ROOT / "plugins/dispatcher-board/skills/dispatcher-board/templates/child-prompt.md")
        self.assertIn(template.read_text(), instructions)

    def test_linked_template_is_read_and_broken_or_escaping_links_raise(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            skill = self.copy_repo(root)
            original = skill.read_text()
            (skill.parent / "templates/fixture.md").write_text("Fixture template text.\n")
            skill.write_text(original + "\nLinked: [fixture](templates/fixture.md)\n")
            instructions, _ = run.load_suites(root)[self.SUITE]
            self.assertIn("Fixture template text.", instructions)

            skill.write_text(original + "\nBroken: [missing](templates/missing.md)\n")
            with self.assertRaisesRegex(ValueError, "broken link templates/missing.md"):
                run.load_suites(root)

            # root/outside.md exists, so only the containment check can refuse this link.
            (root / "outside.md").write_text("Outside text.\n")
            skill.write_text(original + "\nEscape: [outside](templates/../../../../outside.md)\n")
            with self.assertRaisesRegex(ValueError, "broken link templates/../../../../outside.md"):
                run.load_suites(root)


if __name__ == "__main__":
    unittest.main()
