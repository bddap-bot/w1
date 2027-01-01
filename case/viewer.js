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

const covers = /^(Lens|Back|.*skin|Optics|Keys|Guard|.*bond|Stopper)$/
const objects = JSON.parse($('#solids').textContent).map(({name, color, points, faces, worn, cable}) => {
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(points, 3))
  geometry.setIndex(faces)
  geometry.computeVertexNormals()
  geometry.computeBoundingBox()
  const film = /skin|Keys|Optics/.test(name)
  const opacity = name === 'Lens' ? .21 : film ? .46 : 1
  const material = new THREE.MeshStandardMaterial({color, roughness: .65, side: THREE.DoubleSide,
    transparent: opacity < 1, depthWrite: opacity === 1, opacity})
  const mesh = new THREE.Mesh(geometry, material)
  mesh.name = name
  mesh.userData = {worn, cable}
  const b = geometry.boundingBox
  mesh.userData.shift = /^Lens|bond|skin|Filter|SF2/.test(name) ? (b.min.z > 0 ? 28 : b.max.z < -6 ? -25 : 0)
    : name === 'Back' ? -28 : /^(Red|Black|Pack|PH)$/.test(name) ? -14
    : /^(Glass|Tail)$/.test(name) ? 16 : b.min.z >= 0 ? 7 : b.max.z <= -.79 ? -6 : 0
  scene.add(mesh)
  return mesh
})

function render() {renderer.render(scene, camera)}
renderer.domElement.addEventListener('webglcontextrestored', render)
function layers() {
  const charging = $('#charge').checked
  for (const m of objects) {
    m.visible = (charging ? m.userData.cable : m.userData.worn) &&
      !($('#open').checked && covers.test(m.name))
    m.position.z = m.userData.shift * Number($('#spread').value) / 100
  }
  plane.constant = Number($('#cut').value) * .68 - 20
  label.textContent = charging ? 'Charging' : $('#open').checked ? 'Open' : 'Closed'
  render()
}
function resize() {
  const w = Math.max(1, area.clientWidth), h = Math.max(1, area.clientHeight)
  renderer.setSize(w,h)
  const k = 33 / Math.min(w,h)
  Object.assign(camera, {left:-w*k, right:w*k, top:h*k, bottom:-h*k})
  camera.updateProjectionMatrix()
  render()
}
const buttons = [...document.querySelectorAll('button')]
function view(i) {
  const direction = [[60,-75,95],[0,0,100],[0,0,-100],[100,0,0],[0,100,0]][i]
  controls.target.set(22,17,-2)
  camera.position.set(...direction).add(controls.target)
  camera.up.set(0, i >= 3 ? 0 : 1, i >= 3 ? 1 : 0)
  camera.zoom = 1
  camera.lookAt(controls.target)
  controls.update()
  buttons.forEach((b,j) => b.setAttribute('aria-pressed', String(i === j)))
  resize()
}
const ray = new THREE.Raycaster()
renderer.domElement.addEventListener('click', e => {
  const r = renderer.domElement.getBoundingClientRect()
  ray.setFromCamera({x:2*(e.clientX-r.left)/r.width-1, y:1-2*(e.clientY-r.top)/r.height}, camera)
  const hit = ray.intersectObjects(objects).find(h => h.object.visible && plane.distanceToPoint(h.point) >= 0)
  if (hit) label.textContent = hit.object.name
})
buttons.forEach((b,i) => b.onclick = () => view(i))
document.querySelectorAll('input').forEach(input => input.oninput = layers)
controls.addEventListener('change', render)
new ResizeObserver(resize).observe(area)
view(0)
layers()
