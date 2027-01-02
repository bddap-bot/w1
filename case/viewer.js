import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'

import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'

const $ = selector => document.querySelector(selector)
const area = $('main')
const label = $('output')
label.textContent = 'Enable WebGL 2 to inspect the assembly.'
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
area.append(renderer.domElement)
renderer.toneMapping = THREE.ACESFilmicToneMapping
renderer.toneMappingExposure = .84
renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5))
const scene = new THREE.Scene()
const camera = new THREE.OrthographicCamera(-32, 32, 32, -32, .1, 500)
const controls = new OrbitControls(camera, renderer.domElement)
controls.minZoom = .35
controls.maxZoom = 15
const plane = new THREE.Plane(new THREE.Vector3(-1, 0, 0), 100)
renderer.clippingPlanes = [plane]
// A small linear HDR studio panorama, generated locally without external assets.
function studio() {
  const w = 256, h = w/2
  const pixels = new Float32Array(4*w*h)
  for (let j=0; j<h; j++) for (let i=0; i<w; i++) {
    const u = i/w, v = j/h
    const box = (x,y,a,b) => Math.abs(u-x)<a && Math.abs(v-y)<b
    const key = box(.23,.68,.11,.095) || box(.85,.48,.03,.28)
    const rim = box(.51,.42,.07,.24) || box(.75,.23,.15,.06)
    const light = .19 + .42*v
    pixels.set(key ? [4,3.8,3.5,1] : rim ? [2.1,2.6,3.1,1] : [light,light*1.07,light*1.15,1],4*(j*w+i))
  }
  const map = new THREE.DataTexture(pixels,w,h,THREE.RGBAFormat,THREE.FloatType)
  map.mapping = THREE.EquirectangularReflectionMapping
  map.needsUpdate = true
  return map
}
scene.environment = studio()
scene.environmentIntensity = .68
scene.environmentRotation.y = .47
const sun = new THREE.DirectionalLight(0xfff4de, 1.8)
sun.position.set(-88,-44,85)
scene.add(sun)
const fill = new THREE.DirectionalLight(0xe2efff, 1.4)
fill.position.set(60,-30,-45)
scene.add(fill)

const {meshes, geometry:library, parts, nets, textures} = JSON.parse($('#solids').textContent)
const covers = /^(Lens|Back|.*skin|Optics|Keys|Keeper .*|Cushion .*|Cap .*|Stem .*|Guard|.*bond|Stopper|Strap)$/
const boxes = new Map()
const loader = new THREE.TextureLoader()
function loadMap(png, color) {
  const map = loader.load('data:image/png;base64,' + png, redraw)
  if (color) map.colorSpace = THREE.SRGBColorSpace
  map.anisotropy = Math.min(4,renderer.capabilities.getMaxAnisotropy())
  return map
}
const objects = meshes.map(({name, geometry:key, pose, worn, cable}) => {
  const {points, faces, color, finish, roughness, metalness, opacity, uv} = library[key]
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(points, 3))
  geometry.setIndex(faces)
  geometry.applyMatrix4(new THREE.Matrix4().set(...pose))
  geometry.computeVertexNormals()
  geometry.computeBoundingBox()
  if (!boxes.has(name)) boxes.set(name, new THREE.Box3())
  boxes.get(name).union(geometry.boundingBox)
  const material = new THREE.MeshStandardMaterial({color, flatShading: true, roughness, metalness,
    side: THREE.DoubleSide, transparent: opacity < 1, depthWrite: opacity === 1, opacity})
  if (uv) {
    geometry.setAttribute('uv', new THREE.Float32BufferAttribute(uv,2))
    const {image,metal} = textures[finish]
    material.map = loadMap(image,true)
    if (metal) material.metalnessMap = loadMap(metal,false)
  }
  const mesh = new THREE.Mesh(geometry, material)
  mesh.name = name
  if (opacity < 1) mesh.renderOrder = name === 'Lens' ? 1 : 2
  mesh.userData = {worn, cable, base:color, finish}
  return mesh
})
// Keep the small per-part meshes for precise ray tests. Submit all copper-side
// components of one finish in one draw, even when a net is selected.
const batches = new Map()
for (const part of objects) {
  const side = parts[part.name].side
  if (!side) {
    scene.add(part)
    continue
  }
  // Mounted parts are present in both assemblies and every layer mode.
  if (!part.userData.worn || !part.userData.cable) throw Error('Unfitted part ' + part.name)
  const key = side + '/' + part.userData.finish
  if (!batches.has(key)) batches.set(key, [])
  batches.get(key).push(part)
}
const mounted = []
for (const group of batches.values()) {
  const geometry = mergeGeometries(group.map(m => m.geometry))
  const color = new THREE.BufferAttribute(new Float32Array(geometry.attributes.position.count*3),3)
  geometry.setAttribute('color',color)
  const material = group[0].material.clone()
  material.vertexColors = true
  material.color.set(0xffffff)
  const batch = new THREE.Mesh(geometry,material)
  let start = 0
  for (const part of group) {
    part.userData.paint = tint => {
      const c = new THREE.Color(tint || part.userData.base)
      if (tint) c.multiplyScalar(2.4)
      for (let i = first; i < last; i++) color.setXYZ(i,c.r,c.g,c.b)
      color.needsUpdate = true
    }
    const first = start
    const last = start += part.geometry.attributes.position.count
    part.userData.paint()
  }
  mounted.push({batch, source:group[0]})
  scene.add(batch)
}
const bounds = name => boxes.get(name)
const board = bounds('PCB')
const frame = bounds('Frame')
const span = Math.max(...frame.getSize(new THREE.Vector3()).toArray())
function offset(m) {
  const name = m.name
  if (parts[name].side) return parts[name].side === 'F' ? .14 : -.14
  if (name === 'Strap') return -.76
  if (/^(Cap|Keeper|Cushion|Stem) /.test(name)) return 0
  if (/^(Red|Black|Pack|PH)$/.test(name)) return -.32
  if (/^(Glass|Tail)$/.test(name)) return .32
  const b = bounds(name)
  return b.min.z >= board.max.z ? .54 : b.max.z <= board.min.z ? -.54 : 0
}

function render() { renderer.render(scene, camera) }
let pending = false
function redraw() {
  if (pending) return
  pending = true
  requestAnimationFrame(() => { pending = false; render() })
}
renderer.domElement.addEventListener('webglcontextrestored', render)
function layers() {
  const charging = $('#charge').checked, bare = $('#board').checked
  for (const m of objects) {
    m.visible = bare ? !!parts[m.name].pins || m.name === 'PCB'
      : (charging ? m.userData.cable : m.userData.worn) && !($('#open').checked && covers.test(m.name))
    m.position.z = span * offset(m) * Number($('#spread').value) / 100
  }
  for (const {batch,source} of mounted) batch.position.z = source.position.z
  plane.constant = frame.min.x + (frame.max.x - frame.min.x + 1) * Number($('#cut').value) / 100
  label.textContent = bare ? 'Board' : charging ? 'Charging' : $('#open').checked ? 'Open' : Number($('#spread').value) ? 'Exploded' : 'Closed'
  resize()
}
function resize() {
  const w = Math.max(1, area.clientWidth), h = Math.max(1, area.clientHeight)
  if (canvas.clientWidth !== w || canvas.clientHeight !== h) renderer.setSize(w,h)
  const bare = $('#board').checked
  const spread = $('#spread').value / 100
  const cableReach = frame.getCenter(new THREE.Vector3()).x - bounds('USB').min.x
  const margin = $('#charge').checked ? Math.max(.66, cableReach/span + .06) : .66
  const k = span * Math.max((bare ? .53 : margin + .13*spread)/w,
                            (bare ? .47 : .77 + .23*spread)/h)
  Object.assign(camera, {left:-w*k, right:w*k, top:h*k, bottom:-h*k})
  camera.updateProjectionMatrix()
  render()
}
const buttons = [...document.querySelectorAll('header button')]
function view(i) {
  const exploded = i === 0 && Number($('#spread').value) > 0
  const direction = [exploded ? [55,-120,38] : [60,-75,95],[0,0,100],[0,0,-100],[100,0,0],[0,100,0]][i]
  frame.getCenter(controls.target)
  camera.position.set(...direction).add(controls.target)
  camera.up.set(0, i >= 3 || exploded ? 0 : 1, i >= 3 || exploded ? 1 : 0)
  // OrbitControls reads camera.up only when constructed.
  controls._quat.setFromUnitVectors(camera.up, new THREE.Vector3(0, 1, 0))
  controls._quatInverse.copy(controls._quat).invert()
  camera.zoom = 1
  camera.lookAt(controls.target)
  controls.update()
  buttons.forEach((b,j) => b.setAttribute('aria-pressed', String(i === j)))
  resize()
}

let selected, activeNet
function highlight(net) {
  activeNet = net
  const members = new Set((nets[net] || []).map(end => end.split('.')[0]))
  const others = [...members].filter(ref => ref !== selected)
  const summary = others.length === 1 ? ' → ' + others[0] : others.length ? ' +' + others.length : ''
  $('#ref').textContent = net ? selected + ' · ' + net + summary : selected
  $('#ref').classList.toggle('connected', !!net)
  $('#peers').textContent = net ? net + ' · ' + [...members].join(', ') : ''
  for (const button of document.querySelectorAll('td button'))
    button.setAttribute('aria-pressed', String(button.textContent === net))
  for (const m of objects) {
    const tint = m.name === selected ? 0xff6200 : members.has(m.name) ? 0x00cbe0 : 0
    if (m.userData.paint) {
      m.userData.paint(tint)
      continue
    }
    m.material.emissive.set(tint)
    m.material.color.set(tint ? 0x242424 : m.userData.base)
  }
  render()
}
function add(parent, tag, text) {
  const el = document.createElement(tag)
  el.textContent = text
  parent.append(el)
  return el
}
const finder = $('select')
for (const name of Object.keys(parts).sort((a,b) => a.localeCompare(b,'en',{numeric:true})))
  finder.add(new Option(name, name))
function inspect(name, tapped = false) {
  const part = parts[name]
  selected = name
  finder.value = name || ''
  // Tapping keeps the projection under the pointer. A finder jump can
  // reframe into the space beside the details instead.
  const panel = $('aside')
  if (!tapped || panel.hidden) panel.classList.toggle('overlay', tapped)
  panel.hidden = !part
  panel.scrollTop = 0
  $('#jump').hidden = !part?.pins
  if (part?.pins) $('#jump').textContent = part.pins.length + ' pins ↓'
  const list = $('dl'), table = $('table')
  list.replaceChildren()
  table.replaceChildren()
  highlight()
  if (!part) return
  $('#job').textContent = part.role
  const fields = part.pins ? {Maker:part.maker, MPN:part.mpn, Value:part.value, Package:part.package,
    Mount:(part.side === 'F' ? 'Front' : 'Rear') + ' · ' + part.rotation + '°'}
    : {Envelope:part.dimensions, Thickness:part.thickness}
  for (const [key,value] of Object.entries(fields)) {
    add(list,'dt',key)
    add(list,'dd',value)
  }
  if (!part.pins) return
  add(list,'dt','JLCPCB')
  const link = add(add(list,'dd',''),'a',part.code)
  link.href = 'https://jlcpcb.com/partdetail/' + part.code
  link.target = '_blank'
  link.rel = 'noreferrer'
  const head = table.insertRow()
  for (const title of ['Pad','Pin','Net']) add(head,'th',title)
  for (const [pad,pin,net] of part.pins) {
    const row = table.insertRow()
    add(row,'td',pad)
    add(row,'td',pin)
    if (net === '-') add(row,'td','Open')
    else add(row.insertCell(),'button',net).onclick = () => highlight(net === activeNet ? undefined : net)
  }
}
finder.onchange = () => {
  const name = finder.value
  if (name) {
    $('#board').checked = !!parts[name].pins
    $('#open').checked = !parts[name].pins && !covers.test(name) && name !== 'USB'
    $('#charge').checked = name === 'USB'
    $('#cut').value = 100
    layers()
    if (parts[name].pins) view(parts[name].side === 'F' ? 1 : 2)
    else view(bounds(name).getCenter(new THREE.Vector3()).z < board.min.z ? 2 : 1)
  }
  inspect(name)
}
$('#jump').onclick = e => {
  e.preventDefault()
  const panel = $('aside')
  panel.scrollTop += $('#pins').getBoundingClientRect().top - $('.row').getBoundingClientRect().bottom
}
$('#close').onclick = e => { e.preventDefault(); inspect() }

const ray = new THREE.Raycaster()
function pick(e) {
  const r = renderer.domElement.getBoundingClientRect()
  const visible = objects.filter(m => m.visible)
  for (const m of visible) m.updateMatrixWorld()
  const x = 2*(e.clientX-r.left)/r.width-1, y = 1-2*(e.clientY-r.top)/r.height
  function first(x,y) {
    ray.setFromCamera({x,y},camera)
    return ray.intersectObjects(visible,false).find(h => plane.distanceToPoint(h.point) >= 0)?.object
  }
  const hit = first(x,y)
  if (hit && hit.name !== 'PCB') return hit.name
  // Snap gaps to a nearby component only if its centre is actually visible.
  let best = 19, name = hit?.name
  for (const m of visible) {
    if (!parts[m.name].pins) continue
    const c = bounds(m.name).getCenter(new THREE.Vector3()).add(m.position).project(camera)
    const distance = Math.hypot((x-c.x)*r.width, (y-c.y)*r.height)/2
    if (distance < best && first(c.x,c.y)?.name === m.name) {
      best = distance
      name = m.name
    }
  }
  return name
}
let down
const canvas = renderer.domElement
canvas.addEventListener('pointerdown', e => { down = e.isPrimary ? e : null })
canvas.addEventListener('pointercancel', () => { down = null })
function withinTap(e) {
  const slop = e.pointerType === 'touch' ? 15 : 6
  return down?.pointerId === e.pointerId && Math.hypot(down.clientX-e.clientX,down.clientY-e.clientY) < slop
}
// Keep small movements out of OrbitControls until a drag is established.
canvas.addEventListener('pointermove', e => {
  if (withinTap(e)) e.stopImmediatePropagation()
  else if (down?.pointerId === e.pointerId) down = null
}, true)
canvas.addEventListener('pointerup', e => {
  if (withinTap(e)) inspect(pick(e), true)
  down = null
})
buttons.forEach((b,i) => b.onclick = () => view(i))
document.querySelectorAll('input').forEach(input => input.oninput = () => {
  if (input.id === 'board' && input.checked) $('#open').checked = $('#charge').checked = false
  if (input.id === 'open' || input.id === 'charge') $('#board').checked = false
  layers()
})
controls.addEventListener('change', render)
new ResizeObserver(resize).observe(area)
const preset = new URLSearchParams(location.search).get('view')?.toLowerCase()
$('#board').checked = preset === 'board' || preset === 'board-rear'
if (preset === 'exploded') $('#spread').value = 85
view(preset === 'board' ? 1 : preset === 'board-rear' ? 2 :
  Math.max(0,buttons.findIndex(b => b.textContent.toLowerCase() === preset)))
layers()
