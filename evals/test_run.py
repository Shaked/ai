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
        scenarios = [("openai", True), ("anthropic", True), ("openai", False)]
        for provider, format_passes in scenarios:
            runtime = run.CLIS[provider]
            with self.subTest(runtime=runtime, format_passes=format_passes), tempfile.TemporaryDirectory() as directory:
                output = Path(directory) / "results.json"
                judge_model = "sonnet" if runtime == "claude" else "gpt-6-sol"
                argv = [
                    "run.py", "--runtime", runtime, "--suite", suite,
                    "--openai-model", "gpt-fixture", "--anthropic-model", "claude-fixture",
                    "--output", str(output),
                ]

                def complete(source, model, system, prompt):
                    self.assertEqual(source, provider)
                    self.assertEqual(model, judge_model)
                    data = json.loads(prompt)
                    self.assertEqual(set(data["answers"]), {"A", "B"})
                    self.assertEqual(set(data["answers"].values()), {"Baseline response.", "Skill response."})
                    return json.dumps({
                        label: {"criteria": [True] * len(data["rubric"]), "notes": "Example"}
                        for label in data["answers"]
                    })

                def collect(loaded_cases, instructions, context, models, cli_names):
                    self.assertEqual(loaded_cases, cases)
                    self.assertEqual(list(models), [provider])
                    return [
                        {
                            (provider, False): {"answer": "Baseline response.", "format": {"passed": False}},
                            (provider, True): {"answer": "Skill response.", "format": {"passed": format_passes}},
                        }
                        for _ in loaded_cases
                    ]

                with (
                    patch("sys.argv", argv),
                    patch.object(run, "complete", side_effect=complete),
                    patch.object(run.promptfoo_runner, "collect", side_effect=collect),
                    patch.object(run.shutil, "which", side_effect=lambda cli: cli if cli == runtime else None),
                    redirect_stdout(io.StringIO()),
                ):
                    self.assertEqual(run.main(), 0 if format_passes else 1)

                results = json.loads(output.read_text())["results"]
                self.assertEqual([result["case"]["id"] for result in results], [case["id"] for case in cases])
                self.assertEqual({result["suite"] for result in results}, {suite})
                for result in results:
                    self.assertEqual(
                        {(answer["provider"], answer["with_component"]) for answer in result["answers"].values()},
                        {(provider, False), (provider, True)},
                    )


class PromptfooExportTest(unittest.TestCase):
    def test_reads_failed_checks_and_rejects_missing_rows(self):
        cases = [{"id": "format", "format_assertion": {"type": "regex", "value": "fixture"}}]
        models = {"openai": "fixture", "anthropic": "fixture"}
        rows = [
            {
                "testIdx": 0,
                "promptIdx": 2 * index + variant,
                "prompt": {"label": run.promptfoo_runner.PROMPT_LABELS[variant]},
                "provider": {"label": provider},
                "response": {"output": f"Answer {variant}"},
                "gradingResult": {"pass": bool(variant), "reason": "Format check"},
            }
            for index, provider in enumerate(models)
            for variant in (0, 1)
        ]
        with tempfile.TemporaryDirectory() as directory:
            export = Path(directory) / "rows.jsonl"
            export.write_text("\n".join(map(json.dumps, rows)) + "\n")
            result, = run.promptfoo_runner.read_results(export, cases, models)
            self.assertFalse(result["openai", False]["format"]["passed"])
            self.assertTrue(result["anthropic", True]["format"]["passed"])
            export.write_text("\n".join(map(json.dumps, rows[:-1])) + "\n")
            with self.assertRaisesRegex(ValueError, "Missing 1 Promptfoo result rows"):
                run.promptfoo_runner.read_results(export, cases, models)


class PluginLayoutTest(unittest.TestCase):
    def test_new_command_requires_an_eval_suite(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for folder in (".agents/plugins", ".claude-plugin", "plugins", "evals"):
                shutil.copytree(
                    run.ROOT / folder, root / folder,
                    ignore=shutil.ignore_patterns("node_modules", ".promptfoo", "__pycache__"),
                )
            dependency = root / "evals/node_modules/example/package.json"
            dependency.parent.mkdir(parents=True)
            dependency.write_text("{}")
            self.assertTrue(run.load_suites(root))
            existing = root / "plugins/code-for-capabilities/commands/review-capabilities.md"
            shutil.copyfile(existing, existing.with_name("new-command.md"))
            with self.assertRaisesRegex(ValueError, "Missing eval suite: .*new-command"):
                run.load_suites(root)


if __name__ == "__main__":
    unittest.main()
