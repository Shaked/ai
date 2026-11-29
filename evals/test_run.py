import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
import io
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

    def test_focused_run_uses_only_the_selected_runtime(self):
        suite = "templated-responses/skills/templated-responses"
        _, cases = run.load_suites()[Path(f"{suite}.json")]
        for provider, runtime in run.CLIS.items():
            with self.subTest(runtime=runtime), tempfile.TemporaryDirectory() as directory:
                output = Path(directory) / "results.json"
                judge_model = "sonnet" if runtime == "claude" else "gpt-6-sol"
                argv = [
                    "run.py", "--runtime", runtime, "--suite", suite,
                    "--openai-model", "gpt-fixture", "--anthropic-model", "claude-fixture",
                    "--output", str(output),
                ]

                def complete(source, model, system, prompt):
                    self.assertEqual(source, provider)
                    if model == judge_model:
                        data = json.loads(prompt)
                        self.assertEqual(set(data["answers"]), {"A", "B"})
                        return json.dumps({
                            label: {"criteria": [True] * len(data["rubric"]), "notes": "Example"}
                            for label in data["answers"]
                        })
                    return "Response."

                with (
                    patch("sys.argv", argv),
                    patch.object(run, "complete", side_effect=complete),
                    patch.object(run.shutil, "which", side_effect=lambda cli: cli if cli == runtime else None),
                    redirect_stdout(io.StringIO()),
                ):
                    self.assertEqual(run.main(), 0)

                results = json.loads(output.read_text())["results"]
                self.assertEqual([result["case"]["id"] for result in results], [case["id"] for case in cases])
                self.assertEqual({result["suite"] for result in results}, {suite})
                for result in results:
                    self.assertEqual(
                        {(answer["provider"], answer["with_component"]) for answer in result["answers"].values()},
                        {(provider, False), (provider, True)},
                    )


class PluginLayoutTest(unittest.TestCase):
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
