import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

DIRECTORY = Path(__file__).resolve().parent
BINARY = DIRECTORY / "node_modules/.bin/promptfoo"
PROMPT_LABELS = ("Baseline", "With skill")


def collect(cases, instructions, context, models, cli_names):
    if not BINARY.is_file():
        raise RuntimeError("Install Promptfoo from the checkout with npm ci --prefix evals")

    config = {
        "description": "Plugin format checks",
        "sharing": False,
        "prompts": [
            {"label": PROMPT_LABELS[0], "raw": f"{context}\n\n{{{{ request }}}}"},
            {"label": PROMPT_LABELS[1], "raw": f"{context}\n\n{instructions}\n\n{{{{ request }}}}"},
        ],
        "providers": [
            {
                "id": f"file://{DIRECTORY / 'promptfoo_provider.py'}:{cli_names[provider]}",
                "label": provider,
                "config": {"model": model, "pythonExecutable": sys.executable},
            }
            for provider, model in models.items()
        ],
        "tests": [
            {
                "description": case["id"],
                "vars": {"request": case["prompt"]},
                "assert": [case["format_assertion"]] if "format_assertion" in case else [],
            }
            for case in cases
        ],
    }
    state = DIRECTORY / ".promptfoo"
    state.mkdir(exist_ok=True)
    env = os.environ.copy()
    env.update({
        "PROMPTFOO_CONFIG_DIR": str(state),
        "PROMPTFOO_DISABLE_TELEMETRY": "1",
        "PROMPTFOO_DISABLE_UPDATE": "1",
        "PROMPTFOO_DISABLE_SHARING": "1",
        "PROMPTFOO_DISABLE_REMOTE_GENERATION": "true",
        "PROMPTFOO_SELF_HOSTED": "true",
        "PYTHONPATH": str(DIRECTORY),
    })
    with tempfile.TemporaryDirectory(prefix="plugin-format-") as directory:
        config_file = Path(directory) / "suite.json"
        export = Path(directory) / "results.jsonl"
        config_file.write_text(json.dumps(config))
        process = subprocess.run(
            [
                str(BINARY), "eval", "-c", str(config_file), "--no-cache", "--no-progress-bar",
                "--no-table", "-o", str(export),
            ],
            cwd=directory, env=env,
        )
        if process.returncode not in (0, 100) or not export.is_file():
            raise RuntimeError(f"Promptfoo failed with exit status {process.returncode}")
        return read_results(export, cases, models)


def read_results(export, cases, models):
    collected = {}
    expected = {
        (index, provider, variant)
        for index in range(len(cases))
        for provider in models
        for variant in (0, 1)
    }
    for line in export.read_text().splitlines():
        row = json.loads(line)
        index = row["testIdx"]
        variant = PROMPT_LABELS.index(row["prompt"]["label"])
        provider = row["provider"]["label"]
        key = (index, provider, variant)
        if key not in expected or key in collected:
            raise ValueError(f"Unexpected Promptfoo result row {key}")
        response = row.get("response") or {}
        output = response.get("output")
        if response.get("error") or not isinstance(output, str) or not output.strip():
            reason = response.get("error") or row.get("error") or "empty response"
            raise RuntimeError(f"Promptfoo {cases[index]['id']} ({provider}): {reason}")
        entry = {"answer": output}
        if "format_assertion" in cases[index]:
            grade = row.get("gradingResult") or {}
            if type(grade.get("pass")) is not bool:
                raise ValueError(f"Missing Promptfoo grade for {cases[index]['id']}")
            entry["format"] = {"passed": grade["pass"], "reason": grade.get("reason")}
        collected[key] = entry
    if collected.keys() != expected:
        raise ValueError(f"Missing {len(expected - collected.keys())} Promptfoo result rows")
    return [
        {(provider, bool(variant)): collected[index, provider, variant]
         for provider in models for variant in (0, 1)}
        for index in range(len(cases))
    ]
