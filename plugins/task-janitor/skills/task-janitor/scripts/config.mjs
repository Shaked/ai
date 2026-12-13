// Host settings for the task-janitor scripts: `.claude/task-janitor.json` at the host root, plus the shared keys
// `repo` and `ownerName` of `.claude/stack.json` when the first file does not set them.
// A missing file or key means the default. Node 20, no dependencies.
import { existsSync, readFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'

export const CONFIG_FILE = '.claude/task-janitor.json'
export const STACK_FILE = '.claude/stack.json'
const NUMBERS = ['manualTestsIssue', 'reportIssue', 'dispatcherIssue', 'boardIssue']
const KNOWN = ['repo', 'ownerName', 'replyLint', ...NUMBERS]

/** Looks for the config from the project folder ($CLAUDE_PROJECT_DIR, else the working folder) up to the file system root. */
export function findConfig(start = process.env.CLAUDE_PROJECT_DIR || process.cwd()) {
  let dir = resolve(start)
  for (;;) {
    if (existsSync(join(dir, CONFIG_FILE)) || existsSync(join(dir, STACK_FILE))) return { root: dir, file: join(dir, CONFIG_FILE), stack: join(dir, STACK_FILE) }
    const up = dirname(dir)
    if (up === dir) return { root: resolve(start), file: null, stack: null }
    dir = up
  }
}

function readJson(file) {
  try {
    const data = JSON.parse(readFileSync(file, 'utf8'))
    if (typeof data !== 'object' || data === null || Array.isArray(data)) return { data: {}, error: `${file}: must be a JSON object` }
    return { data, error: null }
  } catch (err) {
    if (err.code === 'ENOENT') return { data: {}, error: null }
    return { data: {}, error: `${file}: not valid JSON (${err.message})` }
  }
}

/** Reads the janitor file. Returns { data, error }: error names the problem (a broken file, an unknown key, a key of the wrong type). */
export function readConfig(file) {
  if (!file) return { data: {}, error: null }
  const { data, error } = readJson(file)
  if (error) return { data: {}, error }
  for (const key of Object.keys(data)) {
    if (!KNOWN.includes(key) || key.toLowerCase().startsWith('allow')) return { data, error: `${file}: unknown key "${key}"` }
  }
  for (const key of NUMBERS) {
    if (data[key] !== undefined && !Number.isInteger(data[key])) return { data, error: `${file}: "${key}" must be a whole number` }
  }
  for (const key of ['repo', 'ownerName', 'replyLint']) {
    if (data[key] !== undefined && typeof data[key] !== 'string') return { data, error: `${file}: "${key}" must be a string` }
  }
  return { data, error: null }
}

const found = findConfig()
const loaded = readConfig(found.file)
const stack = found.stack ? readJson(found.stack) : { data: {}, error: null }
const data = loaded.data
const shared = stack.data

export const PROJECT_ROOT = found.root
export const CONFIG_ERROR = loaded.error || stack.error

const text = (key) => [data[key], shared[key]].find((v) => typeof v === 'string' && v) || ''
/** The repository, `owner/name`. Empty when the config has none: the fetch then needs a `repo` argument. */
export const REPO = text('repo')
/** The owner's name, used in findings and patterns. The default is a neutral phrase. */
export const OWNER = text('ownerName') || 'the owner'
/** Issue numbers the janitor names in its output; null when the host does not set them. */
export const MANUAL_TESTS_ISSUE = Number.isInteger(data.manualTestsIssue) ? data.manualTestsIssue : null
export const REPORT_ISSUE = Number.isInteger(data.reportIssue) ? data.reportIssue : null
export const DISPATCHER_ISSUE = Number.isInteger(data.dispatcherIssue) ? data.dispatcherIssue : null
/** The dispatcher's standing board: its `board-state` line and "Running now" table name the running issues. Null: the janitor reads no board and never allows a close. */
export const BOARD_ISSUE = Number.isInteger(data.boardIssue) ? data.boardIssue : null
/** A reply lint module of the host (a path from the project root exporting `lint(text, options)`), or null: the reply check is then not run. */
export const REPLY_LINT = typeof data.replyLint === 'string' && data.replyLint ? resolve(PROJECT_ROOT, data.replyLint) : null

export const escapeRegExp = (s) => String(s).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
