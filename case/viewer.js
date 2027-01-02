import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'

const $ = selector => document.querySelector(selector)
const area = $('main')
const label = $('output')
label.textContent = 'Enable WebGL 2 to inspect the assembly.'
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
area.append(renderer.domElement)
renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
const scene = new THREE.Scene()
const camera = new THREE.OrthographicCamera(-32, 32, 32, -32, .1, 500)
const controls = new OrbitControls(camera, renderer.domElement)
controls.minZoom = .35
controls.maxZoom = 15
const plane = new THREE.Plane(new THREE.Vector3(-1, 0, 0), 100)
renderer.clippingPlanes = [plane]
scene.add(new THREE.HemisphereLight(0xffffff, 0xd1e9ff, 1.85))
const sun = new THREE.DirectionalLight(0xfff4de, 2.35)
sun.position.set(-45, 70, 95)
scene.add(sun)
const fill = new THREE.DirectionalLight(0xffffff, 1.5)
fill.position.set(60, -30, -45)
scene.add(fill)

const {meshes, geometry:library, parts, nets} = JSON.parse($('#solids').textContent)
const covers = /^(Lens|Back|.*skin|Optics|Keys|Guard|.*bond|Stopper|Strap)$/
const boxes = new Map()
const objects = meshes.map(({name, geometry:key, pose, worn, cable}) => {
  const {points, faces, color, finish} = library[key]
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(points, 3))
  geometry.setIndex(faces)
  geometry.applyMatrix4(new THREE.Matrix4().set(...pose))
  geometry.computeVertexNormals()
  geometry.computeBoundingBox()
  if (!boxes.has(name)) boxes.set(name, new THREE.Box3())
  boxes.get(name).union(geometry.boundingBox)
  const opacity = name === 'Lens' ? .21 : /skin|Keys|Optics/.test(name) ? .46 : 1
  const material = new THREE.MeshStandardMaterial({color, flatShading: true, roughness: .65, side: THREE.DoubleSide,
    transparent: opacity < 1, depthWrite: opacity === 1, opacity})
  const mesh = new THREE.Mesh(geometry, material)
  mesh.name = name
  mesh.userData = {worn, cable}
  scene.add(mesh)
  return mesh
})
const bounds = name => boxes.get(name)
const board = bounds('PCB')
const frame = bounds('Frame')
const span = Math.max(...frame.getSize(new THREE.Vector3()).toArray())
function offset(m) {
  const name = m.name
  if (parts[name].side) return parts[name].side === 'F' ? .14 : -.14
  if (name === 'Strap') return -.76
  if (/^(Red|Black|Pack|PH)$/.test(name)) return -.32
  if (/^(Glass|Tail)$/.test(name)) return .32
  const b = bounds(name)
  return b.min.z >= board.max.z ? .54 : b.max.z <= board.min.z ? -.54 : 0
}

function render() { renderer.render(scene, camera) }
renderer.domElement.addEventListener('webglcontextrestored', render)
function layers() {
  const charging = $('#charge').checked, bare = $('#board').checked
  for (const m of objects) {
    m.visible = bare ? !!parts[m.name].pins || m.name === 'PCB'
      : (charging ? m.userData.cable : m.userData.worn) && !($('#open').checked && covers.test(m.name))
    m.position.z = span * offset(m) * Number($('#spread').value) / 100
  }
  plane.constant = frame.min.x + (frame.max.x - frame.min.x + 1) * Number($('#cut').value) / 100
  label.textContent = bare ? 'Board' : charging ? 'Charging' : $('#open').checked ? 'Open' : 'Closed'
  resize()
}
function resize() {
  const w = Math.max(1, area.clientWidth), h = Math.max(1, area.clientHeight)
  if (canvas.clientWidth !== w || canvas.clientHeight !== h) renderer.setSize(w,h)
  const k = span * ($('#board').checked ? .57 : .79 + .18 * $('#spread').value / 100) / Math.min(w,h)
  Object.assign(camera, {left:-w*k, right:w*k, top:h*k, bottom:-h*k})
  camera.updateProjectionMatrix()
  render()
}
const buttons = [...document.querySelectorAll('header button')]
function view(i) {
  const direction = [[60,-75,95],[0,0,100],[0,0,-100],[100,0,0],[0,100,0]][i]
  frame.getCenter(controls.target)
  camera.position.set(...direction).add(controls.target)
  camera.up.set(0, i >= 3 ? 0 : 1, i >= 3 ? 1 : 0)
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
  $('#peers').textContent = net ? net + ' · ' + [...members].join(', ') : ''
  for (const button of document.querySelectorAll('td button'))
    button.setAttribute('aria-pressed', String(button.textContent === net))
  for (const m of objects)
    m.material.emissive.set(m.name === selected ? 0xeb5200 : members.has(m.name) ? 0x00aecc : 0)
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
function inspect(name) {
  const part = parts[name]
  selected = name
  finder.value = name || ''
  $('aside').hidden = !part
  $('aside').scrollTop = 0
  const list = $('dl'), table = $('table')
  list.replaceChildren()
  table.replaceChildren()
  highlight()
  if (!part) return
  $('#ref').textContent = name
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
$('#close').onclick = e => { e.preventDefault(); inspect() }

const ray = new THREE.Raycaster()
function pick(e) {
  const r = renderer.domElement.getBoundingClientRect()
  const visible = objects.filter(m => m.visible)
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
canvas.addEventListener('pointerup', e => {
  if (down?.pointerId === e.pointerId && Math.hypot(down.clientX-e.clientX,down.clientY-e.clientY) < 6)
    inspect(pick(e))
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
