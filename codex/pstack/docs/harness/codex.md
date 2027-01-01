# pstack in Codex

This adapter translates pstack's Cursor vocabulary for Codex. Read it before
following a pstack skill or delegate brief. Apply it wherever the upstream
instructions use Cursor-specific tools, models, or paths. System, developer,
user, and repository instructions still take precedence.

## Tools and skills

Use the tools actually exposed in the current Codex session. Read files with
the shell tool and search with `rg`. Treat a reference to `/name` as a reference
to `skills/name/SKILL.md` in this installed pstack package. Read that file and
follow it. Resolve relative supporting files from the skill's own directory.
Tell the user the skill name available in their Codex skill picker, not a
Claude Code slash command. If names collide, use this plugin's qualified name.

Map Cursor `AskQuestion` to an available Codex user-input tool when its mode
allows it. Otherwise ask in chat. Use a plan tool for a todo list when available,
or keep a short list in the conversation. Do not invent tool names or fields.

## Delegation and models

Map Cursor `Task` to Codex's available agent tools only when delegation is
authorized and those tools exist. Use their current schemas. In a session
without agent tools, perform independent steps sequentially and disclose the
missing parallel review. Do not launch Claude Code as a substitute.

`poteto-agent` and `comment-sicko` are instruction files in `agents/`, not
registered Codex agent types. Read the named file, give its absolute path to
the delegate, and include this adapter and the upstream `worker.md` instruction
when required. Use a supported general agent type. Do not pass Cursor's
`subagent_type`, `environment`, `readonly`, `cloud_base_branch`,
`run_in_background`, or `file_attachments` fields to a Codex tool.
Put read-only constraints, file paths, and branch requirements in the brief.
A read-only brief alone does not enforce a sandbox. Use an available read-only
sandbox when supported and inspect the diff afterward.

Default to the parent model. Never pass Cursor model slugs, such as Claude or
Gemini names, to Codex. When the user requests a model override, choose only
one exposed by the current agent tool and follow its context-inheritance rules.
If a requested model is unavailable, state that fact. Repeated calls to one
model do not constitute a review by different model vendors.

## Configuration and paths

Read `$CODEX_HOME/pstack-models.md` if it exists, with `~/.codex` as the default
Codex configuration directory. This is the replacement for the upstream
`~/.cursor/rules/pstack-models.mdc`. Codex does not automatically load this file.
This adapter requests the read. For `setup-pstack`, list only models exposed by
the current session, default every role to `inherit-parent`, and write the
user's selected roles to that Markdown file. Do not edit global AGENTS.md,
change the session model, or write Cursor/Claude configuration.

For new project skills, use `.agents/skills/`. For personal skills, use
`~/.agents/skills/`. This plugin is installed in the native Codex plugin cache.
Use the absolute package path from the current skill, never a guessed Cursor
plugin directory. Use the bundled docs and supporting scripts when present.
Use Codex's available chat-history tools for recall, scoped to the requested
project. If history is unavailable, say so rather than reading Cursor history.

## Features with no direct equivalent

Cursor Automations, Bugbot launch/configuration, Cursor cloud-agent dashboards,
and custom persistent Cursor modes are not provided by this adapter. Existing
Bugbot comments can still be read through GitHub. Use the GitHub connector or
`gh` for GitHub operations and plain `git` for local source control.

For an unsupported optional step, explain what was skipped. If a required
outcome depends on it, report that outcome as incomplete. Do not claim success
for a skipped check. Do not start recurring jobs or external services merely
because a skill mentions them. Skills that need separate software or plugins
retain those prerequisites and must report them when absent.
