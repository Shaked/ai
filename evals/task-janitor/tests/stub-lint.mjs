// A small stand-in for a host's reply lint, for the tests only. The janitor calls `lint(text, options)` and reads
// `rule` from each finding. These rules are the ones the tests need; they are not a copy of any host lint.
export const HEADINGS = ['TL;DR', 'What you need to do', 'Waiting for', 'Blocked on you', 'Done']
const FILLER = /\b(?:seamless|seamlessly|leverage|robust)\b/i
const EMOJI = /\p{Extended_Pictographic}/u
const LOOSE = /^\s*\**(?:Done|Blocked on you|Waiting for|Not done)\**:/m

export function lint(text, options = {}) {
  const findings = []
  const add = (rule) => findings.push({ rule })
  if (LOOSE.test(text)) add('loose-label')
  if (/\bis blocked\b/i.test(text)) add('blocked')
  if (FILLER.test(text)) add('slop')
  if (EMOJI.test(text)) add('emoji')
  if (options.template) {
    const at = HEADINGS.map((h) => text.indexOf(`\n## ${h}\n`) + 1 || text.indexOf(`## ${h}\n`) + 1)
    if (at.some((n, i) => n === 0 || (i > 0 && n < at[i - 1]))) add('headings')
  }
  return findings
}
