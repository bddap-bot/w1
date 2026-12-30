import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { gunzipSync, strFromU8 } from 'fflate'

const byId = id => document.getElementById(id)
const surface = byId('surface')
const presets = [...document.querySelectorAll('[data-view]')]
const choices = byId('variant')
const explode = byId('explode')
const toggles = ['hide', 'plug', 'strap'].map(byId)

byId('compare').addEventListener('click', () => byId('chart').showModal())
function start() {
  const bytes = Uint8Array.from(atob(byId('cad').textContent), c => c.charCodeAt(0))
  const { variants } = JSON.parse(strFromU8(gunzipSync(bytes)))
  byId('cad').remove()
  const scene = new THREE.Scene()
  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, .1, 1200)
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  renderer.setPixelRatio(Math.min(2, devicePixelRatio))
  const canvas = renderer.domElement
  canvas.style.filter = 'drop-shadow(0 13px 15px #02090c80)'
  canvas.setAttribute('aria-label', 'Interactive 3D watch assembly')
  surface.append(canvas)
  const pmrem = new THREE.PMREMGenerator(renderer)
  const room = new RoomEnvironment()
  scene.environment = pmrem.fromScene(room, .04).texture
  scene.environmentIntensity = .48
  room.dispose()
  pmrem.dispose()
  const key = new THREE.DirectionalLight(0xfff8e8, 1.65)
  key.position.set(-4, 7, 5)
  const rim = new THREE.DirectionalLight(0xb7e3ff, 1.5)
  rim.position.set(5, 1, -4)
  scene.add(key, rim, new THREE.HemisphereLight(0xf4fcff, 0x9caab0, .72))

  const orbit = new OrbitControls(camera, canvas)
  orbit.enablePan = false
  orbit.minZoom = .5
  orbit.maxZoom = 6
  orbit.rotateSpeed = .68
  const watch = new THREE.Group()
  scene.add(watch)
  let activeView = 'orbit', corners = []
  const projected = new THREE.Vector3()

  function draw() {
    if (!corners.length) return
    const aspect = surface.clientWidth / surface.clientHeight
    camera.updateMatrixWorld()
    let half = 0
    for (const point of corners) {
      projected.copy(point).applyMatrix4(camera.matrixWorldInverse)
      half = Math.max(half, Math.abs(projected.y), Math.abs(projected.x) / aspect)
    }
    half *= 1.22
    camera.left = -half * aspect
    camera.right = half * aspect
    camera.bottom = -half
    camera.top = half
    camera.updateProjectionMatrix()
    renderer.render(scene, camera)
  }

  function chooseView(view) {
    activeView = view
    presets.forEach(button => button.setAttribute('aria-pressed', button.dataset.view === view))
    const directions = {
      front: [0, 0, 1], back: [0, 0, -1], side: [-1, 0, 0],
      orbit: +explode.value ? [-.95, .55, .66] : [-.55, .44, 1],
    }
    camera.zoom = 1
    camera.position.set(...directions[view]).normalize().multiplyScalar(450)
    orbit.update()
    draw()
  }

  function updateLayout() {
    const fraction = +explode.value / 100
    byId('amount').textContent = explode.value + '%'
    const bounds = new THREE.Box3()
    corners = []
    for (const mesh of watch.children) {
      const { group, offset } = mesh.userData
      mesh.visible = group === 'strap' || group === 'plug' ? byId(group).checked
        : !byId('hide').checked || !['case', 'lens'].includes(group)
      if (!mesh.visible) continue
      mesh.position.z = offset * fraction
      const box = mesh.geometry.boundingBox.clone().translate(mesh.position)
      bounds.union(box)
      for (const x of [box.min.x, box.max.x])
        for (const y of [box.min.y, box.max.y])
          for (const z of [box.min.z, box.max.z])
            corners.push(new THREE.Vector3(x, y, z))
    }
    const center = bounds.getCenter(new THREE.Vector3())
    watch.position.copy(center).negate()
    corners.forEach(p => p.sub(center))
    draw()
  }

  function loadVariant() {
    const variant = variants[choices.selectedIndex]
    byId('description').textContent = variant.description
    for (const dim of ['width', 'height', 'depth']) {
      const units = document.createElement('span')
      units.textContent = 'mm'
      byId(dim).replaceChildren(String(+Number(variant[dim]).toFixed(2)), units)
    }
    for (const mesh of watch.children) {
      mesh.geometry.dispose()
      mesh.material.dispose()
    }
    watch.clear()
    for (const part of variant.parts) {
      const { color, group } = part
      const glass = group === 'lens'
      const metal = ['port', 'radio', 'controls', 'mount'].includes(group)
      const geometry = new THREE.BufferGeometry()
      geometry.setAttribute('position', new THREE.Float32BufferAttribute(part.vertices.flat(), 3))
      geometry.setIndex(part.faces.flat())
      geometry.computeBoundingBox()
      geometry.computeVertexNormals()
      const material = new THREE.MeshStandardMaterial({
        color, metalness: metal ? .55 : .06, flatShading: true, side: THREE.DoubleSide,
        roughness: glass ? .13 : group === 'solar' ? .26 : metal ? .34 : .56,
        transparent: glass, opacity: glass ? .105 : 1, depthWrite: !glass,
      })
      const mesh = new THREE.Mesh(geometry, material)
      mesh.name = part.name
      mesh.userData = { group, offset: part.explode || 0 }
      watch.add(mesh)
    }
    for (const toggle of toggles) {
      const group = toggle.id === 'hide' ? 'case' : toggle.id
      toggle.disabled = !variant.parts.some(part => part.group === group)
    }
    camera.zoom = 1
    updateLayout()
  }

  for (const variant of variants) choices.add(new Option(variant.name, variant.id))
  choices.value = 'D3'
  choices.addEventListener('change', loadVariant)
  toggles.forEach(toggle => toggle.addEventListener('change', updateLayout))
  presets.forEach(button => button.addEventListener('click', () => chooseView(button.dataset.view)))
  let exploded = false
  explode.addEventListener('input', () => {
    if (+explode.value > 0 && !exploded && activeView !== 'side') chooseView('orbit')
    exploded = +explode.value > 0
    updateLayout()
  })
  orbit.addEventListener('change', draw)
  canvas.addEventListener('pointermove', e => {
    if (!e.buttons || activeView === 'orbit') return
    activeView = 'orbit'
    presets.forEach(button => button.setAttribute('aria-pressed', button.dataset.view === activeView))
  })
  function resize() {
    renderer.setSize(surface.clientWidth, surface.clientHeight, false)
    draw()
  }
  new ResizeObserver(resize).observe(surface)
  resize()
  chooseView('orbit')
  loadVariant()
  byId('status').remove()
}

try {
  start()
} catch (error) {
  console.error(error)
  byId('status').textContent = 'Could not open this 3D model. Use a WebGL 2 browser with graphics acceleration enabled.'
}
