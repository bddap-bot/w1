import { readFileSync } from 'node:fs'
import assert from 'node:assert/strict'

const { instance: { exports: w } } = await WebAssembly.instantiate(readFileSync(process.argv[2]))
function image() {
  const p = w.frame(36000)
  return new Uint8Array(w.memory.buffer, p, 128 * 128).slice()
}
function check(action, result, state, version, floor, bank) {
  assert.deepEqual([w.act(action), w.state(), w.version(), w.floor(), w.bank()],
                   [result, state, version, floor, bank], 'command ' + action)
}
const qr = image()
assert.ok(qr.some(x => x === 1))
check(0, 0, 1, 1, 1, 0)
assert.notDeepEqual(qr, image())
check(4, 0, 2, 1, 1, 0)
check(1, 1, 2, 1, 1, 0)
check(2, 2, 2, 1, 1, 0)
check(3, 3, 2, 1, 1, 0)
check(0, 0, 1, 2, 2, 1)
check(5, 0, 2, 1, 2, 0)
check(0, 0, 1, 3, 3, 1)
check(4, 0, 2, 3, 3, 1)
check(6, 0, 0, 0, 3, 0)
assert.notDeepEqual(qr, image())
check(5, 0, 2, 3, 3, 1)
check(6, 0, 0, 0, 3, 0)
check(7, 0, 0, 0, 0, 0)
assert.notDeepEqual(qr, image())
check(3, 3, 0, 0, 0, 0)
check(0, 0, 1, 1, 1, 0)
console.log('Virtual W1 passed enrollment, A/B trial, rollback, recovery, wipe and owner checks')
