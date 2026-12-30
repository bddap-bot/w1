import * as T from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'
import { toCreasedNormals } from 'three/addons/utils/BufferGeometryUtils.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { gunzipSync, strFromU8 } from 'fflate'
const $ = (s) => document.getElementById(s),
  el = $('scene'),
  qa = (s) => Array.from(document.querySelectorAll(s))
window.addEventListener('error', (e) => {
  if (!$('wait').hidden)
    $('wait').textContent =
      'This 3D model needs WebGL 2. Open the downloaded file in a current browser.'
})
const data = JSON.parse(
  strFromU8(gunzipSync(Uint8Array.from(atob('___DATA___'), (c) => c.charCodeAt(0)))),
)
const scene = new T.Scene(),
  cam = new T.OrthographicCamera(-45, 45, 45, -45, 0.2, 800),
  renderer = new T.WebGLRenderer({
    alpha: true,
    antialias: true,
    powerPreference: 'low-power',
    preserveDrawingBuffer: true,
  })
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
el.appendChild(renderer.domElement)
let dirty = true
const ctrl = new OrbitControls(cam, renderer.domElement)
ctrl.enablePan = false
ctrl.minZoom = 0.36
ctrl.maxZoom = 8
ctrl.rotateSpeed = 0.76
ctrl.zoomSpeed = 0.84
ctrl.addEventListener('change', () => (dirty = true))
const env = new T.PMREMGenerator(renderer),
  room = new RoomEnvironment()
scene.environment = env.fromScene(room, 0.035).texture
scene.environmentIntensity = 0.23
env.dispose()
room.dispose()
const hemi = new T.HemisphereLight(0xfff9ed, 0xe4eaff, 0.58)
scene.add(hemi)
function light(x, y, z, intensity, c) {
  const l = new T.DirectionalLight(c, intensity)
  l.position.set(x, y, z)
  scene.add(l)
  return l
}
const keyLight = light(-68, 78, 96, 2.0, 0xfff5e8)
light(6, 1, 2, 0.65, 0xcfedff)
light(0, -4, -6, 2.1, 0xfdf8ef)
const softGL = renderer.getContext().getExtension('WEBGL_debug_renderer_info')
const software =
  softGL &&
  /(swiftshader|llvmpipe)/i.test(renderer.getContext().getParameter(softGL.UNMASKED_RENDERER_WEBGL))
renderer.shadowMap.enabled = true
renderer.shadowMap.type = T.PCFSoftShadowMap
renderer.shadowMap.autoUpdate = false
keyLight.castShadow = true
keyLight.shadow.mapSize.set(software ? 768 : 2048, software ? 768 : 2048)
Object.assign(keyLight.shadow.camera, {
  near: 20,
  far: 225,
  left: -55,
  right: 55,
  top: 55,
  bottom: -55,
})
keyLight.shadow.camera.updateProjectionMatrix()
keyLight.shadow.bias = -0.000055
keyLight.shadow.normalBias = 0.055
function shadows() {
  renderer.shadowMap.needsUpdate = true
  dirty = true
}
const M = (color, r = 0.5, m = 0.0, opt = {}) =>
  new T.MeshStandardMaterial({ color, roughness: r, metalness: m, ...opt })
const loader = new T.TextureLoader()
function tex(src) {
  const t = loader.load(src, () => (dirty = true))
  t.colorSpace = T.SRGBColorSpace
  t.anisotropy = 4
  return t
}
function geom(d, smooth = true) {
  const g = new T.BufferGeometry()
  g.setAttribute('position', new T.Float32BufferAttribute(d[0].flat(), 3))
  g.setIndex(d[1].flat())
  g.computeVertexNormals()
  return smooth ? toCreasedNormals(g, 0.63) : g.toNonIndexed()
}
function group(parent = scene) {
  let q = new T.Group()
  parent.add(q)
  return q
}
function put(parent, g, m, x = 0, y = 0, z = 0) {
  let q = new T.Mesh(g, m)
  q.position.set(x, y, z)
  parent.add(q)
  return q
}
function box(p, m, x, y, z, a, b, h, r = 0) {
  return put(p, r ? new RoundedBoxGeometry(a, b, h, 2, r) : new T.BoxGeometry(a, b, h), m, x, y, z)
}
function disk(p, m, x, y, z, r, h) {
  return put(p, new T.CylinderGeometry(r, r, h, 80).rotateX(Math.PI / 2), m, x, y, z)
}
function ring(p, m, x, y, z, r, w) {
  return put(p, new T.TorusGeometry(r, w, 10, 88), m, x, y, z)
}
function panel(p, m, x, y, z, a, b, flip = false) {
  const o = put(p, new T.PlaneGeometry(a, b), m, x, y, z)
  if (flip) o.rotation.y = Math.PI
  return o
}
function canvas(w, h) {
  let c = document.createElement('canvas')
  c.width = w
  c.height = h
  return c.getContext('2d')
}
function label(p, v, x, y, z, w, h, cc = '#262a2b') {
  const cx = canvas(512, 128)
  cx.textAlign = 'center'
  cx.textBaseline = 'middle'
  cx.fillStyle = cc
  cx.font = 'bold 92px monospace'
  cx.fillText(v, 256, 69, 495)
  let t = new T.CanvasTexture(cx.canvas)
  t.colorSpace = T.SRGBColorSpace
  return panel(
    p,
    M(0xffffff, 0.55, 0, { map: t, transparent: true, depthWrite: false }),
    x,
    y,
    z,
    w,
    h,
    true,
  )
}
const main = group(),
  boards = group(),
  mock = group()
const shell = group(main),
  glass = group(main),
  lcd = group(main),
  board = group(main),
  smd = group(main),
  cell = group(main),
  aerial = group(main),
  lid = group(main)
const metal = M(0xc7cbca, 0.27, 0.85),
  dark = M(0x202526, 0.58),
  gold = M(0xe2b35a, 0.33, 0.64),
  ceramic = M(0x99754c),
  white = M(0xe9e7da),
  plastic = M(0x174958, 0.54, 0.06),
  edge = M(0x1a424b, 0.59, 0.04)
const lensMat = M(0xb3e0ee, 0.16, 0.38, { opacity: 0.066, transparent: true, depthWrite: false })
put(shell, geom(data.Shell), plastic)
put(lid, geom(data.Back), edge)
put(glass, geom(data.Lens), lensMat)
for (let x of [-24.3, 24.3])
  for (let y of [-21.45, 24.35]) {
    disk(lid, metal, x, y, -8.61, 1.52, 0.86)
    disk(lid, metal, x, y, -6.01, 0.77, 4.55)
    for (let r of [0, Math.PI / 2])
      box(lid, dark, x, y, -9.06, 1.87, 0.38, 0.08).rotation.z = r + 0.35
  }
const bg = geom(data.Board),
  sg = geom(data.Small)
const edges = M(0x97885c, 0.65)
function laminate(p, i) {
  const g = (i > 1 ? sg : bg).clone()
  const uv = [],
    a = g.attributes.position,
    n = g.attributes.normal,
    w = i < 2 ? 48 : 44,
    h = i < 2 ? 45 : 42,
    y0 = i < 2 ? 1.5 : 3
  let idx = -1,
    begin = 0
  g.clearGroups()
  for (let j = 0; j < a.count; j++) {
    let side = n.getZ(j) > 0.995 ? 0 : n.getZ(j) < -0.995 ? 1 : 2
    uv.push(0.5 + ((side === 1 ? -1 : 1) * a.getX(j)) / w, 0.5 + (a.getY(j) - y0) / h)
    if (j % 3 === 0 && side !== idx) {
      if (idx !== -1) g.addGroup(begin, j - begin, idx)
      begin = j
      idx = side
    }
  }
  g.addGroup(begin, a.count - begin, idx)
  g.setAttribute('uv', new T.Float32BufferAttribute(uv, 2))
  const surf = (k) => M(0xffffff, 0.56, 0.075, { map: tex(data[k + i]) })
  return put(p, g, [surf('B'), surf('F'), edges])
}
const pcbViews = [0, 1, 2, 3].map((i) => laminate(boards, i))
board.add(pcbViews[0].clone())
const inkColors = ['#29363c', '#067b5b', '#efb048', '#efe9d4']
inkColors.forEach((col, i) => {
  put(mock, geom(data.print[i]), M(col, 0.62, 0.01), 0, 0, -9.3)
  $('colors').insertAdjacentHTML(
    'beforeend',
    '<div><b class=sw style="background:' +
      col +
      '"></b>' +
      ['Graphite · case and digits', 'Pine · PCB', 'Brass · traces', 'Ivory · display'][i] +
      '</div>',
  )
})
box(lcd, M(0x464d49), 0, -5.4, 0.95, 26.6, 30.3, 0.7, 0.15)
box(lcd, M(0xacb2a5), 0, -3.32, 1.302, 24.54, 24.54, 0.062)
const flex = M(0xc88425, 0.36, 0.44)
for (let j = 1; j < data.flex.length; j++) {
  let [y, z] = data.flex[j - 1],
    [yy, zz] = data.flex[j]
  const o = box(
    lcd,
    flex,
    0,
    -(y + yy) / 2,
    (z + zz) / 2,
    9.48,
    Math.hypot(yy - y, zz - z) + 0.007,
    0.109,
  )
  o.rotation.x = Math.atan2(zz - z, y - yy)
}
const face = canvas(128, 128),
  display = new T.CanvasTexture(face.canvas)
display.colorSpace = T.SRGBColorSpace
display.magFilter = T.NearestFilter
display.minFilter = T.LinearFilter
panel(lcd, M(0xffffff, 0.65, 0.05, { map: display }), 0, -3.32, 1.343, 23.04, 23.04)
const qr = new Image()
qr.onload = () => {
  stamp = ''
  dirty = true
}
qr.src = data.QR
// Component bodies follow the original BOM with illustrative package details.
const dims = {
  U2: [2.1, 2.3, 1.1],
  U3: [2.1, 2.3, 1.1],
  U4: [3, 3, 1],
  U5: [2, 2, 1],
  U6: [2, 2, 1],
  U7: [2, 2, 0.7],
  M1: [2.65, 3.5, 1.1],
  D1: [2, 1.3, 0.6],
  Y1: [3.2, 1.5, 1],
}
for (let [ref, val, fp, side, xx, yy] of data.bom) {
  let x = 11 - Number(xx),
    y = -Number(yy)
  if (/^[CR]/.test(ref)) {
    let [a, b, h] =
      ref === 'C3' ? [3.2, 1.6, 1.8] : fp.includes('0603') ? [1.6, 0.8, 1] : [1, 0.5, 0.55]
    let rot = 'C4 C5 C8 C11 C12 C16 C17 C18'.split(' ').includes(ref)
    let q = group(smd)
    q.position.set(x, y, -0.8 - h / 2)
    if (rot) q.rotation.z = Math.PI / 2
    box(q, ref[0] === 'R' ? dark : ceramic, 0, 0, 0, a * 0.76, b * 0.98, h * 0.96)
    for (let sign of [-1, 1]) box(q, metal, sign * a * 0.409, 0, 0, 0.182 * a, b, h)
  } else if (ref.startsWith('SW')) {
    box(smd, dark, x, y, -1.62, 3.5, 4.7, 1.64, 0.16)
    box(smd, metal, x, y, -2.43, 3.3, 4.55, 0.09)
    box(smd, M(0x715d43), x + Math.sign(x) * 2.25, y, -1.63, 1.05, 2.6, 1.15, 0.12)
  } else if (dims[ref]) {
    let [a, b, h] = dims[ref]
    box(
      smd,
      { M1: metal, Y1: metal, D1: white, U7: dark }[ref] || dark,
      x,
      y,
      -0.8 - h / 2,
      a,
      b,
      h,
      0.09,
    )
    if (ref == 'U6') disk(smd, metal, x, y, -1.81, 0.34, 0.036)
    if (ref == 'U7') box(smd, M(0x42596a, 0.14, 0.52), x, y, -1.51, 1.4, 0.98, 0.04)
    if (ref.startsWith('U')) disk(smd, white, x + a * 0.32, y + b * 0.32, -0.81 - h, 0.12, 0.03)
  }
}
box(smd, M(0x11383b), 11, 15.5, -1.18, 10.5, 15.5, 0.74, 0.1)
for (let j = 0; j < 12; j++)
  for (let s of [-1, 1]) box(smd, gold, 11 + s * 5.1, 8.6 + j * 0.9, -1.22, 0.37, 0.44, 0.82)
box(smd, metal, 11, 13.8, -2.2, 10, 11.75, 1.4, 0.33)
box(smd, M(0xeaddbe), 11, 21.75, -1.99, 5.9, 1.8, 0.87, 0.12)
label(smd, 'RAYTAC', 11, 15.5, -2.91, 7.45, 1.65)
label(smd, 'MDBT50Q', 11, 13.6, -2.91, 6.2, 1.12)
label(smd, 'nRF52840', 11, 12, -2.91, 6.5, 1.08)
box(smd, dark, 12.9, -14.7, -1.73, 9, 9, 1.86, 0.35)
disk(smd, M(0x333838), 12.9, -14.7, -2.67, 3.55, 0.09)
disk(smd, M(0x101214), 12.9, -14.7, -2.73, 1.1, 0.06)
box(smd, white, 0, 19.5, -2.39, 5, 4, 3.18, 0.1)
box(smd, dark, 0, 19.5, -3.99, 3.9, 2.65, 0.07)
for (let x of [-0.5, 0.5]) box(smd, gold, x, 19.5, -4.04, 0.25, 0.72, 0.07)
box(smd, white, 0, -17.05, -1.78, 10.1, 5.6, 1.96, 0.2)
box(smd, dark, 0, -18.28, -2.67, 8.68, 2.15, 0.34, 0.13)
for (let i = 0; i < 10; i++) box(smd, gold, i * 0.5 - 2.25, -15.55, -2.79, 0.21, 1.9, 0.085)
box(smd, dark, -9.8, 3.3, -1.45, 16, 21.6, 1.3, 0.58)
box(smd, dark, -9.8, 3.3, -1.3, 8, 28.4, 1, 0.35)
for (let s of [-1, 1]) {
  box(smd, dark, -9.8, 3.3 + 11.7 * s, -3.63, 6.4, 2.35, 4.95, 0.45)
  box(smd, metal, -9.8, 3.3 + 10.16 * s, -4.41, 3.2, 0.62, 3.55, 0.18)
}
disk(cell, metal, -9.8, 3.3, -4.2, 10, 3.2)
ring(cell, metal, -9.8, 3.3, -5.81, 9.48, 0.11)
ring(cell, M(0x474f53, 0.4, 0.55), -9.8, 3.3, -5.81, 8.92, 0.072)
label(cell, '+', -9.8, 7.75, -5.83, 4, 3.8)
label(cell, 'CR2032', -9.8, 4, -5.83, 12, 2.77)
label(cell, '3V', -9.8, 1.2, -5.83, 4, 1.6)
label(cell, 'LITHIUM', -9.8, -1.15, -5.83, 7, 1.24)
box(aerial, M(0x423e35), -10, 3, -7.146, 15, 15, 0.23, 0.09)
for (let i = 0; i < 7; i++) {
  const r = 7.03 - i * 0.48
  for (let s of [-1, 1]) {
    box(aerial, flex, -10 + s * r, 3, -7.278, 0.27, 2 * r + 0.25, 0.034)
    box(aerial, flex, -10, 3 + s * r, -7.278, 2 * r, 0.27, 0.034)
  }
}
scene.traverse((o) => {
  if (o.isMesh) {
    o.castShadow = o.material !== lensMat
    o.receiveShadow = true
  }
})
const groups = [glass, shell, lcd, board, smd, cell, aerial, lid],
  offsets = [38, 23, 11, 0, 0, -13, -23, -35]
const labels = [
  'Cover lens',
  'Frame & lugs',
  'Memory LCD & flex',
  'Printed circuit board',
  'SMD components',
  'CR2032',
  'NFC antenna',
  'Back & screws',
]
const swatches = [
  '#b6d2d9',
  '#3d7683',
  '#c9d2ba',
  '#138357',
  '#868f98',
  '#c3c7c5',
  '#dc9d54',
  '#234955',
]
for (let i = 0; i < groups.length; i++) {
  const b = document.createElement('button')
  b.innerHTML = '<i class=sw style="background:' + swatches[i] + '"></i>' + labels[i]
  b.setAttribute('aria-pressed', true)
  b.onclick = () => {
    groups[i].visible = !groups[i].visible
    b.setAttribute('aria-pressed', groups[i].visible)
    shadows()
  }
  $('layers').appendChild(b)
}
let mode = 0,
  screen = 0,
  variant = 0,
  stamp = '',
  running = false,
  elapsed = 0,
  since = 0
function pressed(attr, k) {
  qa('[data-' + attr + ']').forEach((b) =>
    b.setAttribute('aria-pressed', Number(b.dataset[attr]) === k),
  )
}
function showAll() {
  groups.forEach((o) => (o.visible = true))
  qa('#layers button').forEach((b) => b.setAttribute('aria-pressed', true))
  shadows()
}
$('all').onclick = showAll
$('inside').onclick = () => {
  change(0)
  orient('back')
  for (let i of [6, 7]) qa('#layers button')[i].click()
}
function updateFace() {
  const now = new Date(),
    t = elapsed + (running ? performance.now() - since : 0)
  let key = screen === 0 ? Math.floor(+now / 1000) : screen === 1 ? 's' + Math.floor(t / 100) : 'QR'
  if (key === stamp) return
  stamp = key
  const c = face,
    black = '#172320',
    paper = '#d2d7bd'
  c.fillStyle = paper
  c.fillRect(0, 0, 128, 128)
  c.fillStyle = c.strokeStyle = black
  c.textAlign = 'center'
  const text = (s, x, y, size) => {
    c.font = 'bold ' + size + 'px monospace'
    c.fillText(s, x, y, 124)
  }
  const pad = (n) => ('0' + n).slice(-2)
  if (screen === 0) {
    c.lineWidth = 3
    c.lineJoin = 'round'
    c.beginPath()
    ;[
      [6, 44],
      [28, 23],
      [42, 37],
      [68, 11],
      [101, 44],
      [122, 44],
      [6, 44],
    ].forEach(([x, y]) => c.lineTo(x, y))
    c.stroke()
    c.beginPath()
    c.arc(102, 19, 8, 0, Math.PI * 2)
    c.fill()
    text(pad(now.getHours()) + ':' + pad(now.getMinutes()), 64, 84, 40)
    c.fillRect(6, 92, 116, 2)
    text(
      now
        .toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: '2-digit' })
        .toUpperCase(),
      64,
      111,
      13,
    )
    c.fillRect(6, 119, Math.ceil(((now.getSeconds() + 1) * 116) / 60), 3)
  } else if (screen === 1) {
    text(running ? 'RUNNING' : 'STOPWATCH', 64, 24, 16)
    c.fillRect(5, 34, 118, 2)
    text(pad(Math.floor(t / 60000) % 100) + ':' + pad(Math.floor(t / 1000) % 60), 64, 80, 39)
    text('.' + (Math.floor(t / 100) % 10), 64, 108, 24)
  } else if (qr.complete && qr.naturalWidth) {
    c.drawImage(qr, 0, 0)
    let im = c.getImageData(0, 0, 128, 128)
    for (let i = 0; i < im.data.length; i += 4)
      im.data.set(im.data[i] ? [210, 215, 189] : [19, 30, 28], i)
    c.putImageData(im, 0, 0)
  }
  display.needsUpdate = true
  dirty = true
}
function changeScreen(n) {
  screen = n
  pressed('screen', n)
  $('timer').hidden = n !== 1
  $('help').textContent = [
    'Local time · browser demo',
    'Runs in this viewer, independent of firmware.',
    'Public test pattern. No real credentials.',
  ][n]
  if (!lcd.visible) qa('#layers button')[2].click()
  stamp = ''
  updateFace()
}
$('run').onclick = () => {
  if (running) elapsed += performance.now() - since
  else since = performance.now()
  running = !running
  stamp = ''
  $('run').textContent = running ? 'Pause' : 'Start'
}
$('zero').onclick = () => {
  elapsed = 0
  running = false
  $('run').textContent = 'Start'
  stamp = ''
}
function stats(s) {
  $('stats').innerHTML = s
    .map(([a, b]) => '<div><dt>' + a + '</dt><dd>' + b + '</dd></div>')
    .join('')
}
function routing() {
  const small = variant > 1,
    two = variant % 2
  pcbViews.forEach((o, i) => (o.visible = i === variant))
  pressed('size', +small)
  pressed('count', two)
  $('heading').textContent = [
    'Rev C',
    'Rev C · two layers',
    'Compact · four layers',
    'Compact · two layers',
  ][variant]
  $('intro').textContent = small
    ? 'Tighter placement with the same 54 parts and GPIO map. Requires a new case.'
    : 'Original Rev C component locations. The visible side faces the display.'
  stats([
    ['PCB', small ? '44 × 42 mm' : '48 × 45 mm'],
    ['Stack', two ? '2 layers' : '4 layers'],
    ['Through vias', [161, 168, 154, 152][variant]],
    ['Board area', small ? '−14.4%' : 'Baseline'],
  ])
  $('notes').textContent = [
    'The ground layer gives clock traces a reference plane. Most routes on this side are under the LCD.',
    'Moving signals to the outside frees two layers but cuts across ground fill. Check both clock return paths.',
    'A 2 × 4 pad block and relocated components shorten the routing. The microphone needs a new sound path.',
    'The smallest two-layer trial passes layout rules. The microphone clock crosses gaps in the ground fill.',
  ][variant]
  ctrl.target.set(0, small ? 3 : 1.5, -0.4)
  ctrl.update()
  shadows()
}
function resize() {
  let w = el.clientWidth,
    h = el.clientHeight,
    a = w / h
  renderer.setSize(w, h, false)
  let dim = mode == 1 ? 112 : mode == 2 ? 74 : 88
  let k = Math.max(dim / (1 - Math.min(0.37, (innerWidth <= 740 ? 88 : 89) / h)), (dim / a) * 1.04)
  cam.top = k / 2
  cam.bottom = -k / 2
  cam.right = (k * a) / 2
  cam.left = -cam.right
  cam.updateProjectionMatrix()
  dirty = true
}
function separate() {
  const n = +$('spread').value
  groups.forEach((o, i) => (o.position.z = mode === 1 ? (offsets[i] * n) / 100 : 0))
  $('pct').textContent = n + '%'
  shadows()
}
$('spread').oninput = separate
function orient(d) {
  let v =
    d === 'face'
      ? [0, 0, 1]
      : d === 'back'
        ? [0, 0, -1]
        : mode === 1
          ? [1.13, -0.65, -0.53]
          : mode === 2
            ? [0, 0, 1]
            : [0.4, -0.58, 1.12]
  ctrl.target.set(
    0,
    mode === 2 ? (variant > 1 ? 3 : 1.5) : 1.25,
    mode === 2 ? -0.4 : mode === 1 ? 0 : -2.5,
  )
  cam.position.copy(new T.Vector3(...v).normalize().multiplyScalar(175)).add(ctrl.target)
  cam.zoom = 1
  cam.updateProjectionMatrix()
  ctrl.update()
  shadows()
}
function change(n) {
  mode = n
  pressed('mode', n)
  main.visible = n < 2
  boards.visible = n === 2
  mock.visible = n === 3
  $('assembly').hidden = n >= 2
  $('pcb').hidden = n !== 2
  $('print').hidden = n !== 3
  $('spacer').hidden = n !== 1
  $('num').textContent = [
    '01   /   Assembly',
    '02   /   Layer stack',
    '03   /   Board studies',
    '04   /   Physical mockup',
  ][n]
  $('heading').textContent = ['W1 development watch', 'Inside the W1', '', 'Four-color model'][n]
  $('intro').textContent = [
    'A memory LCD framed by exposed green solder mask. Rotate to inspect the side ports and screw back.',
    'Adjust separation or hide layers. Select Inside for an open-back view.',
    '',
    'Life-size appearance study. The view uses the four meshes in the printable 3MF.',
  ][n]
  stats(
    n === 3
      ? [
          ['Scale', '1 : 1'],
          ['Lug to lug', '62.7 mm'],
          ['Height', '12.6 mm'],
        ]
      : [
          ['Body', '54 × 51.5 mm'],
          ['Thickness', '12.6 mm'],
          ['Display', '128 × 128'],
        ],
  )
  if (n === 2) routing()
  if (n === 1 || n === 0) showAll()
  separate()
  resize()
  orient()
  $('shade').style.opacity = n === 1 ? 0.25 : 1
  document.querySelector('aside').scrollTop = 0
}
for (let a of ['mode', 'screen', 'size', 'count'])
  qa('[data-' + a + ']').forEach(
    (b) =>
      (b.onclick = () => {
        let n = +b.dataset[a]
        if (a === 'mode') change(n)
        else if (a === 'screen') changeScreen(n)
        else {
          variant = a === 'size' ? 2 * n + (variant % 2) : 2 * Math.floor(variant / 2) + n
          routing()
        }
      }),
  )
$('iso').onclick = () => orient()
$('front').onclick = () => orient('face')
$('back').onclick = () => orient('back')
function zoom(k) {
  cam.zoom = T.MathUtils.clamp(cam.zoom * k, 0.36, 8)
  cam.updateProjectionMatrix()
  dirty = true
}
$('more').onclick = () => zoom(1.22)
$('less').onclick = () => zoom(1 / 1.22)
new ResizeObserver(resize).observe(el)
change(0)
changeScreen(0)
let last = 0
function frame() {
  if (mode < 2 && (!software || screen !== 1 || performance.now() - last > 195 || !running)) {
    updateFace()
    last = performance.now()
  }
  if (dirty) {
    renderer.render(scene, cam)
    dirty = false
    $('wait').hidden = true
  }
  requestAnimationFrame(frame)
}
frame()
