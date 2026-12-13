// The task-janitor plugin on its own: a copy runs with no path above its root, a broken host config stops a command
// with the key named, and the skill text keeps its two promises (reads by `gh api`, never adds the label `owner`).
import { cpSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { spawnSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from './vitest.mjs'
import { readConfig } from '../../../plugins/task-janitor/skills/task-janitor/scripts/config.mjs'

const PLUGIN = fileURLToPath(new URL('../../../plugins/task-janitor', import.meta.url))
const SKILL = join(PLUGIN, 'skills/task-janitor')
const SNAPSHOT = join(PLUGIN, 'fixtures/janitor/snapshot.json')
const node = (args, opts = {}) => spawnSync(process.execPath, args, { encoding: 'utf8', ...opts })
const env = (dir) => ({ ...process.env, CLAUDE_PROJECT_DIR: dir })
const temp = (name) => mkdtempSync(join(tmpdir(), `task-janitor-${name}-`))
const write = (dir, file, text) => {
  mkdirSync(join(dir, '.claude'), { recursive: true })
  writeFileSync(join(dir, '.claude', file), text)
}

describe('the plugin on its own', () => {
  it('runs from a copy outside the repository and says the reply check is not checked without a replyLint', () => {
    const dir = temp('copy')
    try {
      cpSync(SKILL, join(dir, 'task-janitor'), { recursive: true })
      const out = node([join(dir, 'task-janitor/scripts/janitor.mjs'), 'report', SNAPSHOT], { cwd: dir, env: env(dir) })
      expect(out.status, out.stderr).toBe(0)
      expect(out.stdout).toContain('Reply style: not checked')
    } finally {
      rmSync(dir, { recursive: true, force: true })
    }
  })

  it('each script with no arguments prints its usage and exits 2', () => {
    for (const name of ['janitor', 'session-janitor', 'status-board']) {
      const out = node([join(SKILL, 'scripts', `${name}.mjs`)])
      expect(out.status, name).toBe(2)
      expect(out.stderr, name).toContain('usage:')
    }
  })

  it('a broken host config stops the command with exit 2 and names the file', () => {
    const dir = temp('broken')
    try {
      write(dir, 'task-janitor.json', '{ not json')
      const out = node([join(SKILL, 'scripts/janitor.mjs'), 'report', SNAPSHOT], { cwd: dir, env: env(dir) })
      expect(out.status).toBe(2)
      expect(out.stderr).toContain('not valid JSON')
    } finally {
      rmSync(dir, { recursive: true, force: true })
    }
  })

  it('the shared repo and ownerName come from .claude/stack.json when the janitor file has none', () => {
    const dir = temp('stack')
    try {
      write(dir, 'stack.json', JSON.stringify({ repo: 'o/r', ownerName: 'Sam' }))
      const probe = "import('" + join(SKILL, 'scripts/config.mjs') + "').then((c) => console.log(c.REPO, c.OWNER, c.REPORT_ISSUE))"
      const out = node(['--input-type=module', '-e', probe], { cwd: dir, env: env(dir) })
      expect(out.stdout.trim()).toBe('o/r Sam null')
      write(dir, 'task-janitor.json', JSON.stringify({ repo: 'a/b', reportIssue: 7 }))
      const again = node(['--input-type=module', '-e', probe], { cwd: dir, env: env(dir) })
      expect(again.stdout.trim()).toBe('a/b Sam 7')
    } finally {
      rmSync(dir, { recursive: true, force: true })
    }
  })
})

describe('readConfig', () => {
  const read = (data) => {
    const dir = temp('read')
    try {
      write(dir, 'task-janitor.json', typeof data === 'string' ? data : JSON.stringify(data))
      return readConfig(join(dir, '.claude/task-janitor.json'))
    } finally {
      rmSync(dir, { recursive: true, force: true })
    }
  }

  it('a missing file means no settings', () => {
    expect(readConfig(null)).toEqual({ data: {}, error: null })
  })

  it('names the key of the wrong type', () => {
    expect(read({ reportIssue: 'twelve' }).error).toContain('"reportIssue" must be a whole number')
    expect(read({ replyLint: 4 }).error).toContain('"replyLint" must be a string')
  })

  it('refuses an unknown key and any key that starts with allow', () => {
    expect(read({ colour: 'red' }).error).toContain('unknown key "colour"')
    expect(read({ allowClose: true }).error).toContain('unknown key "allowClose"')
  })

  it('accepts every key of the reference', () => {
    const all = { repo: 'o/r', ownerName: 'Sam', manualTestsIssue: 1, reportIssue: 2, dispatcherIssue: 3, boardIssue: 4, replyLint: 'lint.mjs' }
    expect(read(all).error).toBeNull()
  })
})

describe('the skill text', () => {
  const skill = readFileSync(join(SKILL, 'SKILL.md'), 'utf8')
  const all = [skill, ...['pass1', 'pass2', 'board', 'config'].map((n) => readFileSync(join(SKILL, `references/${n}.md`), 'utf8'))].join('\n')

  it('reads comments with gh api GET calls and names no GitHub MCP tool', () => {
    expect(all).not.toContain('mcp__github__')
    expect(all).toContain('repos/<repo>/issues/<n>/comments')
  })

  it('never tells a session to add the owner label; it posts Blocked on you', () => {
    expect(all).not.toMatch(/with the label `owner`/)
    expect(all).toContain('## Blocked on you')
  })

  it('names no model, and no issue number or repository of a host', () => {
    expect(all).not.toMatch(/\b(?:opus|sonnet|haiku)\b/i)
    expect(all).not.toMatch(/#\d{2,}/)
  })
})
