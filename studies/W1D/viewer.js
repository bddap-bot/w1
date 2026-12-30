import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { gunzipSync, strFromU8 } from 'fflate'

const byId = id => document.getElementById(id)
const surface = byId('surface')
const presets = [...document.querySelectorAll('[data-view]')]
const explode = byId('explode')
const toggles = ['hide', 'plug', 'strap', 'battery'].map(byId)

function start() {
  const bytes = Uint8Array.from(atob(byId('cad').textContent), c => c.charCodeAt(0))
  const model = JSON.parse(strFromU8(gunzipSync(bytes)))
  byId('cad').remove()
  byId('revision').textContent = model.name
  byId('description').textContent = model.description
  const scene = new THREE.Scene()
  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, .1, 1200)
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  renderer.setPixelRatio(Math.min(2, devicePixelRatio))
  const canvas = renderer.domElement
  canvas.style.filter = 'drop-shadow(0 13px 15px #02090c80)'
  canvas.setAttribute('aria-label', 'Interactive 3D watch assembly')
  canvas.setAttribute('aria-describedby', 'hint')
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
    'LCD module': ['front', 'Sharp LS013B7DH03 · Always-visible 128 × 128 monochrome display. The active area measures 23.04 mm square.'],
    'SolarBIT': ['front', 'ANYSOLAR KXOB25-05X3F · Supplements USB-C charging. The end pads allow access for soldering.'],
    'Board': ['front', 'Four-layer board. The radio sits at six o’clock, opposite the three optical devices.'],
    'Ambient light': ['front', 'Broadcom APDS-9253-001 · Ambient light, RGB and infrared. Check for reflections from the status LED.'],
    'RGB status': ['front', 'Kingbright RGB LED · Test brightness on the 3 V rail, especially blue and green.'],
    'Mic inlet': ['front', 'A 0.60 mm hole feeds the rear microphone. With the shell fitted, a 0.90 mm gasket bore leads to a 1.20 mm cover vent.'],
    'Flashlight': ['edge', 'OSRAM CUW Y3SH.B2 · 5 mA target. Double-press Key 1 to preview the light.'],
    'IR receiver': ['edge', 'Vishay VEMD2023SLX01 · Side-facing photodiode. Check range in sunlight.'],
    'IR transmitter': ['edge', 'Vishay VSMY14940 · 940 nm TV remote and watch link. Range is untested.'],
    'IR demodulator': ['back', 'Vishay VSOP38338 · Captures pulse timing near 38 kHz. Power down between listening sessions.'],
    'Raytac module': ['back', 'The nRF52840 runs watch apps and communicates with a phone or computer over Bluetooth LE.'],
    'USB-C shell': ['side', 'GCT USB4135-GF-A · Charging input for a 5 V cable. Firmware uploads use Bluetooth.'],
    '150 mAh allowance': ['back', 'Space reserved for a protected lithium polymer battery with a temperature sensor. Final pack selection is open.'],
    'Microphone': ['back', 'SPH0641LU4H-1 · PDM microphone. Its bottom port faces a hole through the board toward the front of the watch.'],
    'Harvester': ['back', 'e-peas AEM13920 · Charges the pack from the solar panel or USB-C and monitors battery temperature.'],
    'Buck boost': ['back', 'TI TPS63900 · Regulates the 3 V supply as the battery voltage changes.'],
    'NFC chip': ['back', 'Abracon AANI-CH-0029 · A soldered coil near reset. Tune and test phone taps with and without the case.'],
    'Sounder allowance': ['back', 'Space for a side-facing sounder. The outlet exits through the edge above the upper button. Part selection is open.'],
    'Barometer': ['back', 'A short vent at twelve o’clock exposes the pressure sensor to air. Keep it away from the wrist.'],
    'SWD and GPIO': ['back', 'The pack leaves both rows exposed for testing on the bench.'],
    'Pack plug': ['back', 'A keyed three-wire connector beside the battery. Lead routing still needs a real pack.'],
    'LCD connector': ['back', 'Connect and latch the LCD before fitting the insulating sheet and battery.'],
    'Accelerometer': ['back', 'Motion sensing needs no front window. The sensor sits beneath the battery support.'],
    'Magnetometer': ['back', 'Calibrate the compass with the battery in place. Check for interference during NFC and charging.'],
  }
  for (const key of Object.keys(locations)) component.add(new Option(key, key))
  const belongsTo = {
    'Clock artwork': 'LCD module', 'Active area': 'LCD module', 'Edge foil': 'LCD module',
    'Cells': 'SolarBIT', 'Cell fingers': 'SolarBIT', 'Bus bars': 'SolarBIT',
    'W1 mark': 'Board', 'Light aperture': 'Ambient light', 'Flashlight phosphor': 'Flashlight',
    'RGB die 0': 'RGB status', 'RGB die 1': 'RGB status', 'RGB die 2': 'RGB status',
    'IR lens': 'IR transmitter', 'Module shield': 'Raytac module', 'BLE antenna zone': 'Raytac module',
    'USB-C contact carrier': 'USB-C shell', 'USB-C retention': 'USB-C shell',
    'Pack tape': '150 mAh allowance',
  }
  const notes = {
    'Frame': 'Removable shell with openings for the buttons, USB-C, sensors, light and sound.',
    'Clear cover': 'Protects the display, solar strip and flex. The round vent lets sound reach the microphone.',
    'Caseback': 'Rear cover over the battery and strap tabs. Retention and sealing still need testing.',
    'Key 1': 'Upper right button. Double-press to toggle the flashlight in the proposed watch app.',
    'Key 2': 'Middle right button for app input.',
    'Key 3': 'Lower right button for app input.',
    'Reset': 'Guarded upper left control for recovery when an app stops responding.',
    'Mic gasket': 'Seals the front sound path between the cover and board.',
    'ALS bypass': 'Local capacitor for the ambient light sensor.',
    'Edge pads': 'Adhesive strips support the display glass along two edges.',
    'Solar end lands': 'Exposed solder pads at both ends of the solar panel.',
    'Folded tail': 'Flexible cable connecting the display to the back of the board.',
    'Stiffener': 'Reinforces the end of the display cable inside the connector.',
    'Cable relief': 'Clearance for the molded end of the charging cable.',
    'USB-C plug': 'Removable charging cable plug.',
    'Solar coil': 'Inductor for the solar energy converter.',
    'Power coil': 'Inductor for the 3 V buck-boost converter.',
    'USB protection': 'Protects the charging input against excess voltage and reverse current.',
    'Decoupling': 'Space for capacitors that support the supply during load changes.',
    'Supervisor': 'Holds the main supply off when battery voltage is too low.',
    'Passives': 'Space reserved for small power circuit components.',
    'NFC tuning': 'Capacitors for tuning the NFC antenna.',
    'Bonded supports': 'Five posts support the insulation above the electronics.',
    'Pack adhesive': 'Two adhesive strips retain the battery on the insulating sheet.',
    'Insulation': 'Separates the battery pouch from the rear components.',
  }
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
    dismiss()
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
    spot.hidden = !target?.visible
    if (!spot.hidden) {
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

  const overlay = new THREE.Group()
  overlay.visible = false
  scene.add(overlay)

  function updateLayout() {
    const bare = byId('hide').checked
    const dims = bare ? model.bare : [model.width, model.height, model.depth]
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
    function include(box) {
      bounds.union(box)
      for (const x of [box.min.x, box.max.x])
        for (const y of [box.min.y, box.max.y])
          for (const z of [box.min.z, box.max.z])
            corners.push(new THREE.Vector3(x, y, z))
    }
    for (const mesh of watch.children) {
      const { group, offset } = mesh.userData
      mesh.visible = group === 'strap' ? !bare && byId('strap').checked
        : group === 'plug' ? byId('plug').checked
        : group === 'battery' ? !byId('battery').checked
        : !bare || !['case', 'lens'].includes(group)
      if (!mesh.visible) continue
      mesh.position.z = offset * fraction
      include(mesh.geometry.boundingBox.clone().translate(mesh.position))
    }
    if (overlay.visible) {
      for (const guide of overlay.children) if (guide.isMesh) include(guide.geometry.boundingBox)
    }
    const center = bounds.getCenter(new THREE.Vector3())
    watch.position.copy(center).negate()
    overlay.position.copy(watch.position)
    corners.forEach(p => p.sub(center))
    draw()
  }

  for (const part of model.parts) {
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

  // Guides are separate from the watch so they never obscure part picking.
  const optics = byId('show-optics')
  const pcb = watch.getObjectByName('Board').geometry.boundingBox
  const antenna = watch.getObjectByName('BLE antenna zone').geometry.boundingBox
  function guide(geometry, color, name, note) {
    geometry.computeBoundingBox()
    overlay.add(new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({
      color, transparent: true, opacity: .34, depthWrite: false, side: THREE.DoubleSide,
    })))
    const edges = new THREE.EdgesGeometry(geometry, 16)
    overlay.add(new THREE.LineSegments(edges, new THREE.LineBasicMaterial({ color })))
    const item = document.createElement('li')
    item.style.setProperty('--swatch', color)
    const value = document.createElement('span')
    value.textContent = note
    item.append(name, value)
    byId('legend').append(item)
  }

  const colors = {'Flashlight': '#ffe387', 'IR receiver': '#78ebff', 'IR transmitter': '#ff99bd'}
  for (const { name, origin, angle } of model.optics) {
    const length = 5.5
    const radius = length*Math.tan(THREE.MathUtils.degToRad(angle))
    const cone = new THREE.ConeGeometry(radius, length, 48)
    cone.rotateX(Math.PI).translate(origin[0], origin[1]+length/2, origin[2])
    const gap = pcb.max.y-origin[1]
    const note = +Math.abs(gap).toFixed(3) + ' mm ' + (gap < 0 ? 'past' : 'inset') + ' · ±' + angle + '°'
    guide(cone, colors[name], name, note)
    locations[name][1] += ' ' + note
  }
  const depth = antenna.max.y - antenna.min.y
  const band = new THREE.BoxGeometry(pcb.max.x-pcb.min.x, depth, pcb.max.z-pcb.min.z+.04)
  band.translate((pcb.max.x+pcb.min.x)/2, (antenna.max.y+antenna.min.y)/2, (pcb.max.z+pcb.min.z)/2)
  guide(band, '#c4ee90', 'BLE keepout', +depth.toFixed(2) + ' mm · no copper')

  const info = byId('part-info')
  const ray = new THREE.Raycaster()
  const pointer = new THREE.Vector2()
  let hovered, tap, queued
  function dismiss() {
    cancelAnimationFrame(queued)
    hovered = undefined
    info.hidden = true
  }

  function inspect(e) {
    const { left, top, width, height } = canvas.getBoundingClientRect()
    const x = e.clientX - left, y = e.clientY - top
    pointer.set(2*x/width - 1, 1 - 2*y/height)
    ray.setFromCamera(pointer, camera)
    const hits = ray.intersectObjects(watch.children.filter(mesh => mesh.visible), false)
    const hit = hits.find(h => h.object.userData.group !== 'lens') || hits[0]
    if (!hit) return dismiss()
    const part = belongsTo[hit.object.name]
    const mesh = part ? watch.getObjectByName(part) : hit.object
    if (hovered !== mesh) {
      hovered = mesh
      const name = mesh.name
      const bounds = mesh.geometry.boundingBox.clone()
      if (name === 'IR transmitter') bounds.union(watch.getObjectByName('IR lens').geometry.boundingBox)
      const size = bounds.getSize(new THREE.Vector3()).toArray().map(n => +n.toFixed(3))
      byId('part-name').textContent = mesh.userData.group === 'strap' ? 'Strap tab' : name
      byId('part-note').textContent = mesh.userData.group === 'strap'
        ? 'The T-shaped end slides into a pocket under the back cover.'
        : locations[name]?.[1] || notes[name.replace(/ (stem|body)$/, '')] || ''
      byId('part-size').textContent = name === 'Mic inlet' ? 'Model · Ø 0.60 mm' : 'Model · ' + size.join(' × ') + ' mm'
      info.hidden = false
    }
    const margin = e.pointerType === 'touch' ? 32 : 16
    const w = info.offsetWidth, h = info.offsetHeight
    const dx = x + margin + w < width ? x + margin : x - margin - w
    const dy = y > h + margin ? y - margin - h : y + margin
    info.style.left = Math.max(8, Math.min(dx, width - w - 8)) + 'px'
    info.style.top = Math.max(8, Math.min(dy, height - h - 8)) + 'px'
  }

  canvas.addEventListener('pointerdown', e => {
    dismiss()
    tap = e.isPrimary && e.pointerType === 'touch' ? e : undefined
  })
  canvas.addEventListener('pointermove', e => {
    if (e.buttons) {
      if (tap && Math.hypot(tap.clientX-e.clientX, tap.clientY-e.clientY) > 6) tap = undefined
      if (activeView !== 'orbit') {
        activeView = 'orbit'
        presets.forEach(button => button.setAttribute('aria-pressed', button.dataset.view === activeView))
      }
    } else if (e.pointerType !== 'touch') {
      cancelAnimationFrame(queued)
      queued = requestAnimationFrame(() => inspect(e))
    }
  })
  canvas.addEventListener('pointerup', e => {
    if (e.pointerId === tap?.pointerId) inspect(e)
    tap = undefined
  })
  canvas.addEventListener('pointercancel', () => { tap = undefined })
  canvas.addEventListener('pointerleave', e => { if (e.pointerType !== 'touch') dismiss() })
  document.addEventListener('pointerdown', e => { if (e.target !== canvas) dismiss() })
  document.addEventListener('keydown', e => { if (e.key === 'Escape') dismiss() })
  window.addEventListener('blur', dismiss)

  component.addEventListener('change', () => {
    const key = component.value
    target = key ? watch.getObjectByName(key) : undefined
    byId('detail').textContent = key ? locations[key][1] : ''
    if (key && locations[key][0] !== 'edge') byId('hide').checked = true
    byId('battery').checked = ['LCD connector','Accelerometer','Magnetometer','IR demodulator',
      'Raytac module', 'Harvester', 'Buck boost', 'Microphone'].includes(key)
    explode.value = 0
    updateLayout()
    chooseView(key ? locations[key][0] : 'orbit')
  })
  toggles.forEach(toggle => toggle.addEventListener('change', updateLayout))
  presets.forEach(button => button.addEventListener('click', () => chooseView(button.dataset.view)))
  let exploded = false
  explode.addEventListener('input', () => {
    if (+explode.value > 0 && !exploded && activeView !== 'side') chooseView('orbit')
    exploded = +explode.value > 0
    updateLayout()
  })
  let saved
  function setOptics(enabled) {
    if (enabled === overlay.visible) return
    overlay.visible = enabled
    optics.setAttribute('aria-pressed', enabled)
    byId('paths').hidden = !enabled
    explode.disabled = enabled
    if (enabled) {
      saved = {
        layers: toggles.map(t => t.checked), fraction: explode.value,
        part: component.value, view: activeView,
        position: camera.position.clone(), zoom: camera.zoom,
      }
      component.value = ''
      target = undefined
      byId('detail').textContent = ''
      byId('hide').checked = byId('battery').checked = true
      byId('plug').checked = byId('strap').checked = false
      explode.value = 0
      chooseView('back')
    } else {
      toggles.forEach((t, i) => { t.checked = saved.layers[i] })
      explode.value = saved.fraction
      component.value = saved.part
      target = saved.part ? watch.getObjectByName(saved.part) : undefined
      byId('detail').textContent = saved.part ? locations[saved.part][1] : ''
      chooseView(saved.view)
      camera.position.copy(saved.position)
      camera.zoom = saved.zoom
      orbit.update()
    }
    exploded = +explode.value > 0
    updateLayout()
  }
  optics.addEventListener('click', () => {
    setOptics(!overlay.visible)
    history.replaceState(null, '', overlay.visible ? '#optics' : location.href.split('#')[0])
  })
  window.addEventListener('hashchange', () => setOptics(location.hash === '#optics'))
  orbit.addEventListener('change', draw)
  function resize() {
    renderer.setSize(surface.clientWidth, surface.clientHeight, false)
    draw()
  }
  new ResizeObserver(resize).observe(surface)
  resize()
  chooseView('orbit')
  updateLayout()
  setOptics(location.hash === '#optics')
  byId('status').remove()
}

try {
  start()
} catch (error) {
  console.error(error)
  byId('status').textContent = 'Could not open this 3D model. Use a WebGL 2 browser with graphics acceleration enabled.'
}
