// The few vitest names the janitor tests use, on node:test and node:assert, so they run with `node --test` and no packages.
import assert from 'node:assert/strict'
import { describe, it } from 'node:test'

export { describe, it }

class Matchers {
  constructor(value, message, negate) {
    this.value = value
    this.message = message
    this.negate = negate
  }

  get not() {
    return new Matchers(this.value, this.message, !this.negate)
  }

  check(ok, detail) {
    const failed = this.negate ? ok : !ok
    if (failed) assert.fail(`${this.message ? `${this.message}: ` : ''}${this.negate ? 'did not expect' : 'expected'} ${detail}`)
  }

  toBe(want) {
    this.check(Object.is(this.value, want), `${show(this.value)} to be ${show(want)}`)
  }

  toEqual(want) {
    this.check(equal(this.value, want), `${show(this.value)} to equal ${show(want)}`)
  }

  toMatchObject(want) {
    this.check(subset(this.value, want), `${show(this.value)} to match ${show(want)}`)
  }

  toContain(item) {
    const v = this.value
    const ok = typeof v === 'string' ? v.includes(item) : Array.isArray(v) ? v.some((x) => equal(x, item)) : false
    this.check(ok, `${show(v)} to contain ${show(item)}`)
  }

  toMatch(re) {
    this.check(re.test(this.value), `${show(this.value)} to match ${re}`)
  }

  toHaveLength(n) {
    this.check(this.value?.length === n, `length ${this.value?.length} to be ${n}`)
  }

  toBeNull() {
    this.check(this.value === null, `${show(this.value)} to be null`)
  }

  toBeGreaterThan(n) {
    this.check(this.value > n, `${show(this.value)} to be greater than ${n}`)
  }

  toThrow(want) {
    let thrown = null
    try {
      this.value()
    } catch (error) {
      thrown = error
    }
    const ok = thrown !== null && (want === undefined || (want instanceof RegExp ? want.test(thrown.message) : thrown.message.includes(want)))
    this.check(ok, `the function to throw ${want ?? ''}`)
  }
}

const show = (v) => (typeof v === 'string' ? JSON.stringify(v).slice(0, 400) : (JSON.stringify(v) ?? String(v)).slice(0, 400))
const MATCHER = Symbol('arrayContaining')

function equal(a, b) {
  if (b && b[MATCHER]) return Array.isArray(a) && b.items.every((x) => a.some((y) => equal(y, x)))
  try {
    assert.deepStrictEqual(a, b)
    return true
  } catch {
    return false
  }
}

function subset(a, b) {
  if (b && typeof b === 'object' && !Array.isArray(b) && !b[MATCHER]) {
    return a !== null && typeof a === 'object' && Object.entries(b).every(([k, v]) => subset(a[k], v))
  }
  return equal(a, b)
}

export const expect = (value, message) => new Matchers(value, message, false)
expect.arrayContaining = (items) => ({ [MATCHER]: true, items })
