import { mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'
import assert from 'node:assert/strict'

const { instance: { exports: w } } = await WebAssembly.instantiate(readFileSync(process.argv[2]))
function image(scene = 0) {
  const p = w.frame(36000, scene)
  return new Uint8Array(w.memory.buffer, p, 128 * 128).slice()
}
function check(action, result, state, version, floor, bank) {
  assert.deepEqual([w.act(action), w.state(), w.version(), w.floor(), w.bank()],
                   [result, state, version, floor, bank], 'command ' + action)
}
const qr = image()
assert.ok(qr.some(x => x === 1))
assert.deepEqual(qr, image(3)) // no diagnostics over credentials
check(7, 255, 0, 0, 0, 0) // must enter physical recovery first
check(5, 0, 3, 0, 0, 0)
const locked = image()
assert.notDeepEqual(locked, qr)
check(7, 255, 3, 0, 0, 0)
check(6, 0, 4, 0, 0, 0)
assert.deepEqual(locked, image(1))
check(5, 0, 3, 0, 0, 0)
check(1, 1, 3, 0, 0, 0) // interrupted first install
assert.deepEqual(locked, image())
check(0, 0, 1, 1, 1, 0)
assert.notDeepEqual(qr, image())
assert.deepEqual(image(), image(1)) // trial cannot show confirmed controls
check(4, 0, 2, 1, 1, 0)

const normal = image(1)
assert.notDeepEqual(normal, image())
const top = i => 28 + 20*i // face::sensor_row
const row = (px, i) => px.slice(top(i)*128, (top(i)+14)*128)
const failed = (px, i) => px[top(i)*128 + 116] // the cross reaches the corner, the check does not
const faults = [[2, 3], [3, 2], [4, 4]] // scene, row
for (const [scene, n] of faults) {
  const broken = image(scene)
  for (let i = 0; i < 5; ++i) {
    if (i === n) assert.notDeepEqual(row(broken, i), row(normal, i))
    else assert.deepEqual(row(broken, i), row(normal, i))
    assert.equal(failed(normal, i), 0)
    assert.equal(failed(broken, i), Number(i === n))
    assert.equal(failed(image(5), i), 1)
  }
  if (scene === 3) assert.notDeepEqual(row(broken, n), row(image(5), n))
  else assert.deepEqual(row(broken, n), row(image(5), n))
}
assert.deepEqual(normal, image(1))
assert.deepEqual([w.state(), w.version(), w.floor(), w.bank()], [2,1,1,0])
console.log('Virtual W1 sensor replies, isolated faults and shared bus failure passed')
check(1, 1, 2, 1, 1, 0)
check(2, 2, 2, 1, 1, 0)
check(3, 3, 2, 1, 1, 0)
check(0, 0, 1, 2, 2, 1)
check(5, 0, 2, 1, 2, 0)
check(0, 0, 1, 3, 3, 1)
check(4, 0, 2, 3, 3, 1)
check(6, 0, 4, 0, 3, 0)
assert.notDeepEqual(qr, image())
check(5, 0, 2, 3, 3, 1)
check(6, 0, 4, 0, 3, 0)
check(7, 0, 0, 0, 0, 0)
const fresh = image()
assert.notDeepEqual(qr, fresh)
assert.notDeepEqual(locked, fresh)
check(3, 3, 0, 0, 0, 0)
check(5, 0, 3, 0, 0, 0)
assert.deepEqual(locked, image())
check(0, 0, 1, 1, 1, 0)
console.log('Virtual W1 passed enrollment, A/B trial, rollback, recovery, wipe and owner checks')

// Run against the exact artifact. Chrome's virtual time budget can expire
// before asynchronous Wasm compilation completes on a busy runner.
async function exercise(width) {
  const until = performance.now() + 10000
  while (document.getElementById('controls')?.hidden && performance.now() < until) {
    await new Promise(resolve => setTimeout(resolve, 20))
  }
  const element = id => document.getElementById(id)
  const check = (ok, label) => {
    if (!ok) throw new Error(label)
  }
  const ctx = document.querySelector('canvas').getContext('2d')
  const picture = () => ctx.canvas.toDataURL()
  const fits = () => document.documentElement.scrollWidth <= innerWidth + 1
  check(innerWidth === width && fits() && !element('controls').hidden, 'start '+width)
  const first = picture()
  element('reset').click()
  check(fits() && first !== picture() && element('title').textContent === 'Ready for an update', 'lock')
  element('primary').click()
  check(element('diagnostic').hidden && element('primary').textContent === 'Confirm v1', 'trial')
  element('primary').click()
  check(fits() && !element('diagnostic').hidden && element('version').textContent === 'v1', 'app')
  const select = element('scene')
  for (let i=1; i<=5; i++) {
    select.value = String(i)
    select.dispatchEvent(new Event('change'))
    check(fits() && element('reading').textContent.length > 0, 'reading'+i)
    for (let row=0; row<5; row++) {
      const dark = ctx.getImageData(116, 28+20*row, 1, 1).data[0] < 100
      check(dark === (i===5 || row === [,,3,2,4][i]), 'scene'+i+'row'+row)
    }
  }
  element('recover').click()
  check(fits() && element('diagnostic').hidden && !element('erase').hidden, 'recovery')
  element('reset').click()
  check(select.value === '0' && !element('diagnostic').hidden && element('erase').hidden, 'done')
}

// Speak to a fresh headless browser over inherited pipes only. Use real
// time and an explicit deadline, and size the CSS viewport, not the window.
async function probe(chrome, file, width) {
  const dir = mkdtempSync(join(tmpdir(), 'w1-lab-'))
  const child = spawn(chrome, ['--headless', '--disable-gpu', '--disable-extensions',
    '--disable-background-networking', '--no-first-run', '--no-default-browser-check',
    '--user-data-dir='+dir, '--remote-debugging-pipe', 'about:blank'],
    {stdio:['ignore','ignore','inherit','pipe','pipe']})
  const closed = once(child, 'close')
  const timer = setTimeout(() => child.kill('SIGKILL'), 30000)
  const replies = child.stdio[4].setEncoding('utf8')[Symbol.asyncIterator]()
  let buffer = '', sequence = 0
  async function receive(match) {
    for (;;) {
      const end = buffer.indexOf('\0')
      if (end < 0) {
        const chunk = await replies.next()
        assert(!chunk.done, 'Chrome closed before responding')
        buffer += chunk.value
        continue
      }
      const message = JSON.parse(buffer.slice(0,end))
      buffer = buffer.slice(end+1)
      if (match(message)) {
        assert(!message.error, message.error?.message)
        return message.result
      }
    }
  }
  async function send(method, params = {}, sessionId) {
    const id = ++sequence
    child.stdio[3].write(JSON.stringify({id, method, params, sessionId})+'\0')
    return receive(m => m.id === id)
  }
  try {
    const {targetId} = await send('Target.createTarget', {url:'about:blank'})
    const {sessionId} = await send('Target.attachToTarget', {targetId, flatten:true})
    const page = (method, params) => send(method, params, sessionId)
    await page('Page.enable')
    await page('Emulation.setDeviceMetricsOverride', {width, height:844, deviceScaleFactor:1, mobile:false})
    const {errorText} = await page('Page.navigate', {url:pathToFileURL(file).href})
    assert(!errorText, errorText)
    await receive(m => m.sessionId === sessionId && m.method === 'Page.loadEventFired')
    const result = await page('Runtime.evaluate', {
      expression:'('+exercise.toString()+')('+width+')', awaitPromise:true, returnByValue:true
    })
    assert(!result.exceptionDetails, result.exceptionDetails?.exception?.description)
    console.log('Virtual W1 offline browser controls and display passed at CSS width '+width)
  } finally {
    child.kill()
    await closed
    clearTimeout(timer)
    rmSync(dir, {recursive:true, force:true, maxRetries:3})
  }
}

const chrome = process.env.W1_CHROME || (process.env.GITHUB_ACTIONS === 'true' && 'google-chrome')
if (chrome) {
  for (const width of [390, 1180]) await probe(chrome, process.argv[3], width)
}
