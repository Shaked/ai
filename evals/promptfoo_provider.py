import subprocess

from run import complete


def answer(provider, prompt, options):
    context, _, request = prompt.partition("\n\n")
    try:
        return {"output": complete(provider, options["config"]["model"], context, request)}
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
        return {"error": str(error)}


def codex(prompt, options, _context):
    return answer("openai", prompt, options)


def claude(prompt, options, _context):
    return answer("anthropic", prompt, options)
