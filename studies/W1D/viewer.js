import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { gunzipSync, strFromU8 } from 'fflate'

const byId = id => document.getElementById(id)
const surface = byId('surface')
const presets = [...document.querySelectorAll('[data-view]')]
const choices = byId('variant')
const explode = byId('explode')
const toggles = ['hide', 'plug', 'strap', 'battery'].map(byId)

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

  const component = byId('component')
  const spot = byId('spot')
  const locations = {
    'Ambient light': ['front', 'Broadcom APDS-9253-001 · Ambient light, RGB and infrared. Check for reflections from the status LED.'],
    'RGB status': ['front', 'Kingbright RGB LED · Test brightness on the 3 V rail, especially blue and green.'],
    'Mic inlet': ['front', 'A 0.60 mm hole feeds the rear microphone. With the shell fitted, a 0.90 mm gasket bore leads to a 1.20 mm cover vent.'],
    'Flashlight': ['edge', 'Side-facing white LED · 5 mA target. Double-press Key 1 to preview the light. Actual brightness will depend on the window and driver.'],
    'IR receiver': ['edge', 'A side-facing photodiode picks up bursts from a nearby remote or another watch. Test sensitivity in daylight.'],
    'IR transmitter': ['edge', 'A 940 nm emitter points out at 12 o’clock. Its plastic lens extends under the copper-free strip. Range is untested.'],
    'IR demodulator': ['back', 'Vishay VSOP38338 · Captures pulse timing near 38 kHz. Power down between listening sessions.'],
    'SolarBIT': ['front', 'Attach the cell last. Gold lands project 0.60 mm beyond both ends for factory access.'],
    'NFC chip': ['back', 'Abracon AANI-CH-0029 · A soldered coil near reset. Tune and test phone taps with and without the case.'],
    'Sounder allowance': ['back', 'Space for a side-facing sounder. The outlet exits through the edge beside the lower button. Part selection is open.'],
    'Barometer': ['back', 'A short side vent exposes the pressure sensor to air. Keep it away from the wrist.'],
    'SWD and GPIO': ['back', 'The pack leaves both rows exposed for testing on the bench.'],
    'Pack plug': ['back', 'A keyed three-wire connector beside the battery. Lead routing still needs a real pack.'],
    'LCD connector': ['back', 'Connect and latch the LCD before fitting the insulating sheet and battery.'],
    'Accelerometer': ['back', 'Motion sensing needs no front window. The sensor sits beneath the battery support.'],
    'Magnetometer': ['back', 'Calibrate the compass with the battery in place. Check for interference during NFC and charging.'],
  }
  for (const key of Object.keys(locations)) component.add(new Option(key, key))
  let target, lastPress
  const key1 = byId('key1')
  function flashlight(on) {
    const led = watch.getObjectByName('Flashlight phosphor')
    if (led) led.material.emissive.setHex(on ? 0xfff6cd : 0)
    key1.setAttribute('aria-pressed', String(on))
    byId('lampState').textContent = on ? 'Preview on · Double-press to turn off.' : 'Double-press for the flashlight preview.'
    lastPress = undefined
  }
  key1.addEventListener('click', e => {
    if (lastPress === undefined || e.timeStamp-lastPress > 400) {
      lastPress = e.timeStamp
      return
    }
    const on = key1.getAttribute('aria-pressed') !== 'true'
    flashlight(on)
    if (on) {
      component.value = 'Flashlight'
      component.dispatchEvent(new Event('change'))
    } else draw()
  })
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
    if (target) {
      target.geometry.boundingBox.getCenter(projected)
      projected.applyMatrix4(target.matrixWorld).project(camera)
      spot.style.left = (50+50*projected.x)+'%'
      spot.style.top = (50-50*projected.y)+'%'
    }
  }

  function chooseView(view) {
    activeView = view
    presets.forEach(button => button.setAttribute('aria-pressed', button.dataset.view === view))
    const directions = {
      front: [0, 0, 1], back: [0, 0, -1], side: [-1, 0, 0], edge: [0, 1, .0001],
      orbit: +explode.value ? [-.95, .55, .66] : [-.55, .44, 1],
    }
    camera.zoom = 1
    camera.position.set(...directions[view]).normalize().multiplyScalar(450)
    orbit.update()
    draw()
  }

  function updateLayout() {
    const variant = variants[choices.selectedIndex]
    const bare = byId('hide').checked
    const dims = bare && variant.bare ? variant.bare : [variant.width, variant.height, variant.depth]
    for (const [i, dim] of ['width', 'height', 'depth'].entries()) {
      const units = document.createElement('span')
      units.textContent = 'mm'
      byId(dim).replaceChildren(String(+dims[i].toFixed(2)), units)
    }
    byId('strap').disabled = bare
    const fraction = +explode.value / 100
    byId('amount').textContent = explode.value + '%'
    const bounds = new THREE.Box3()
    corners = []
    for (const mesh of watch.children) {
      const { group, offset } = mesh.userData
      mesh.visible = group === 'strap' ? !bare && byId('strap').checked
        : group === 'plug' ? byId('plug').checked
        : group === 'battery' ? !byId('battery').checked
        : !bare || !['case', 'lens'].includes(group)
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
    target = undefined
    component.value = ''
    byId('detail').textContent = ''
    spot.hidden = true
    byId('locate').hidden = !variant.bare
    byId('hide').checked = false
    byId('battery').checked = false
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
    flashlight(false)
    for (const toggle of toggles) {
      const group = toggle.id === 'hide' ? 'case' : toggle.id
      toggle.disabled = !variant.parts.some(part => part.group === group)
    }
    camera.zoom = 1
    updateLayout()
  }

  for (const variant of variants) choices.add(new Option(variant.name, variant.id))
  choices.value = 'D2'
  component.addEventListener('change', () => {
    const key = component.value
    target = key ? watch.getObjectByName(key) : undefined
    spot.hidden = !target
    byId('detail').textContent = key ? locations[key][1] : ''
    if (key && locations[key][0] !== 'edge') byId('hide').checked = true
    byId('battery').checked = ['LCD connector','Accelerometer','Magnetometer','IR demodulator'].includes(key)
    explode.value = 0
    updateLayout()
    chooseView(key ? locations[key][0] : 'orbit')
  })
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
