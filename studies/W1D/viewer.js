import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { gunzipSync, strFromU8 } from 'fflate'

const byId = id => document.getElementById(id)
const surface = byId('surface')
const presets = [...document.querySelectorAll('[data-view]')]
const explode = byId('explode')
const toggles = ['hide', 'plug', 'strap', 'battery'].map(byId)

function showError(error) {
  console.error(error)
  const status = byId('status')
  status.textContent = 'Could not display the watch. Reload the page in a WebGL 2 browser with graphics acceleration enabled.'
  status.hidden = false
}

function start() {
  const bytes = Uint8Array.from(atob(byId('cad').textContent), c => c.charCodeAt(0))
  const model = JSON.parse(strFromU8(gunzipSync(bytes)))
  byId('cad').remove()
  const { fit, circuit, modes } = JSON.parse(byId('facts').textContent)
  byId('revision').textContent = model.name
  byId('description').textContent = model.description
  const scene = new THREE.Scene()
  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, .1, 1200)
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  renderer.setPixelRatio(Math.min(2, devicePixelRatio))
  const canvas = renderer.domElement
  const status = byId('status')
  canvas.setAttribute('aria-label', 'Interactive 3D watch assembly')
  canvas.setAttribute('aria-describedby', 'hint')
  surface.append(canvas)
  // Three restores its own GL resources. Rebuild the GPU-only room texture here.
  let lighting
  function lightRoom() {
    const pmrem = new THREE.PMREMGenerator(renderer)
    const room = new RoomEnvironment()
    try {
      lighting = pmrem.fromScene(room, .04)
      scene.environment = lighting.texture
    } finally {
      room.dispose()
      pmrem.dispose()
    }
  }
  scene.environmentIntensity = .48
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
  const glassOpacity = .105
  const watch = new THREE.Group()
  scene.add(watch)
  let exploded = false, activeView = 'orbit', corners = []
  const projected = new THREE.Vector3()

  const component = byId('component')
  const catalog = {
    'LCD module': ['front', 'Sharp LS013B7DH03 · Always-visible 128 × 128 monochrome display. The active area measures 23.04 mm square.'],
    'SolarBIT': ['front', 'ANYSOLAR KXOB25-05X3F · Supplements USB-C charging. The end pads allow access for soldering.'],
    'Board': ['front', 'Six-layer board, 45.9 × 31.4 × 0.8 mm with 0.8 mm corner radii. The radio sits at six o’clock, opposite the three optical devices.'],
    'Ambient light': ['front', 'Vishay VEML3328 · Clear, RGB and infrared. Check for reflections from the status LED.'],
    'RGB status': ['front', 'Kingbright RGB LED · Test brightness on the 3 V rail, especially blue and green.'],
    'Mic inlet': ['front', 'A 0.60 mm hole feeds the rear microphone. With the shell fitted, a 0.90 mm gasket bore leads to a 1.20 mm cover vent.'],
    'Flashlight': ['edge', 'OSRAM CUW Y3SH.B2 · Current limited by 680 Ω. Double-press Key 1 to preview the light.'],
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
    'Sounder allowance': ['back', 'PUI SMTB-0940-T-3V-R · The sounder faces the back and vents above the highest button. Check the opening and volume on a real assembly.'],
    'Barometer': ['back', 'ST LPS22HBTR · A short vent at twelve o’clock exposes the pressure sensor to air. Keep it away from the wrist.'],
    'SWD and GPIO': ['back', 'The pack leaves both rows exposed for testing on the bench.'],
    'Pack plug': ['back', 'J3 · Four-pin JST SUH. Pins 1 and 3 carry the isolated thermistor. Pins 2 and 4 carry protected pack positive and negative. Verify the factory crimp and polarity before mating.'],
    'Pack leads': ['back', 'The four leads turn back to the pack with pin 1 nearest twelve at the pack edge. Check the 1.85 mm minimum bend radius, strain relief and plug removal on a dummy pack.'],
    'LCD connector': ['back', 'Connect and latch the LCD before fitting the insulating sheet and battery.'],
    'Accelerometer': ['back', 'U7 · ST LIS3DH. With twelve up and the rear facing you, look for the pin 1 dot at upper left. The dot indicates orientation only.'],
    'Magnetometer': ['back', 'Calibrate the compass with the battery in place. Check for interference during NFC and charging.'],
    'Frame': ['orbit', 'Removable shell, 48.7 × 34.2 mm. Raised keys bring the overall width to 49.3 mm. The wider top and right borders make room for the rear piezo sounder.'],
    'Clear cover': ['front', 'Protects the display, solar strip and flex. The round vent lets sound reach the microphone.'],
    'Caseback': ['back', 'Rear cover over the battery and strap tabs. Retention and sealing still need testing.'],
    'Key 1': ['keys', 'Upper right button. Double-press to toggle the flashlight in the proposed watch app.'],
    'Key 2': ['keys', 'Middle right button for app input.'],
    'Key 3': ['keys', 'Lower right button for app input.'],
    'Reset': ['side', 'Guarded upper left control for recovery when an app stops responding.'],
    'Mic gasket': ['front', 'Seals the front sound path between the cover and board.'],
    'ALS bypass': ['front', 'Local capacitor for the ambient light sensor.'],
    'Edge pads': ['layers', 'Adhesive strips support the display glass along two edges.'],
    'Solar end lands': ['front', 'Exposed solder pads at both ends of the solar panel.'],
    'Folded tail': ['back', 'Flexible cable connecting the display to the back of the board.'],
    'Stiffener': ['back', 'Reinforces the end of the display cable inside the connector.'],
    'USB-C plug': ['side', 'Removable charging cable plug.'],
    'Solar coil': ['back', 'Inductor for the solar energy converter.'],
    'Power coil': ['back', 'Inductor for the 3 V buck-boost converter.'],
    'Charge switch': ['back', 'TI TPS2553DRVR-1 · Interrupts a sustained charging overload until input power cycles.'],
    'Watch crystal': ['back', 'Y1 · NDK NX1610SA · 32.768 kHz. Times the watch, display inversion and recovery gestures. Verify startup on the assembled board.'],
    'USB reservoir': ['back', 'C13 · KEMET T520A · 47 µF at the charger input. Positive end toward twelve.'],
    'USB protection': ['back', 'Protects the charging input against excess voltage and reverse current.'],
    'Microphone clock buffer': ['front', 'Drives the microphone clock from the switched sensor supply.'],
    'Clock buffer bypass': ['front', 'Provides local charge to the microphone clock buffer.'],
    'Clock input bias': ['front', 'Holds the microphone clock low while its driver is idle.'],
    'Microphone and IR buffer': ['front', 'Conditions microphone data and the infrared receiver output.'],
    'Data buffer bypass': ['front', 'Provides local charge for both Schmitt-trigger channels.'],
    'Microphone data bias': ['front', 'Pulls the microphone data input low when the sensor rail is off.'],
    'IR input bias': ['front', 'Defines the input level when the IR receiver is off.'],
    'Microphone data resistor': ['front', 'Limits current between the microphone buffer and the processor.'],
    'IR data resistor': ['front', 'Limits current between the IR buffer and the processor.'],
    'IR supply switch': ['back', 'TPS22918 · Powers the infrared receiver on demand.'],
    'IR switch bypass': ['back', 'Provides local charge at the IR supply switch input.'],
    'IR ramp capacitor': ['back', 'Sets the turn-on ramp of the receiver supply.'],
    'IR enable bias': ['back', 'Keeps the IR receiver disabled until requested.'],
    'Supervisor': ['back', 'Holds the main supply off when battery voltage is too low.'],
    'Supervisor bypass': ['back', 'C17 supplies the battery monitor during rapid voltage changes.'],
    'Supervisor delay': ['back', 'C18 sets the delay before enabling the converter after battery recovery.'],
    'V3 reservoir': ['back', 'C21 · 100 µF nominal. Supports the 3 V rail during load changes. Actual capacitance under bias needs measurement.'],
    'Microphone bypass': ['back', 'C37 · 100 nF C0G. Filters the microphone supply. Check clearance to the microphone after reflow.'],
    'NFC tuning': ['back', 'Capacitors for tuning the NFC antenna.'],
    'Bonded supports': ['layers', 'Five posts support the insulation above the electronics.'],
    'Pack adhesive': ['layers', 'Two adhesive strips retain the battery on the insulating sheet.'],
    'Insulation': ['layers', 'Separates the battery pouch from the rear components.'],
    'Band end': ['back', 'The T-shaped end slides into a pocket under the back cover.'],
  }
  const belongsTo = {
    'Clock artwork': 'LCD module', 'Active area': 'LCD module', 'Edge foil': 'LCD module',
    'Cells': 'SolarBIT', 'Cell fingers': 'SolarBIT', 'Bus bars': 'SolarBIT',
    'W1 mark': 'Board', 'Light aperture': 'Ambient light', 'Flashlight phosphor': 'Flashlight',
    'RGB die 0': 'RGB status', 'RGB die 1': 'RGB status', 'RGB die 2': 'RGB status',
    'U7 orientation dot': 'Accelerometer',
    'IR lens': 'IR transmitter', 'Module shield': 'Raytac module', 'BLE antenna zone': 'Raytac module',
    'USB-C contact carrier': 'USB-C shell', 'USB-C retention': 'USB-C shell',
    'Pack tape': '150 mAh allowance', 'Cable relief': 'USB-C plug',
  }
  const entry = name => catalog[name.replace(/ (stem|body)$/, '').replace(/^Band end .*/, 'Band end')] || ['orbit', '']
  const title = name => ({ 'Band end 1': 'Strap tab, 12 o’clock', 'Band end -1': 'Strap tab, 6 o’clock' })[name] || name
  const relatedChecks = {
    'Board': /^board_mm|^Mic through board|^Bonded supports contact|^Edge pads contact/,
    'LCD module': /^Active rectangle|^Edge pads contact|^active_mm2|^face_percent|border|panel gap/,
    'SolarBIT': /^solar |border|panel gap/i,
    'Folded tail': /^nominal bend|^J1 insertion|^Flex /,
    'LCD connector': /^J1 insertion/,
    'Pack plug': /^Pack (lead|plug|strain)|^plug to|^lead /,
    'Pack leads': /^Pack (lead|plug|strain)|^lead |^strain relief/,
    'Raytac module': / RF /,
    'Microphone': /^mic /i,
    'Mic inlet': /^mic /i,
    'Mic gasket': /^Mic through|^mic diameters/,
    'Clear cover': /^Mic through cover|^mic diameters/,
    'Sounder allowance': /^sounder/i,
    'NFC chip': /^NFC land/,
    'SWD and GPIO': /^Rear test access/,
    '150 mAh allowance': /^Pack growth|^Pack lead|^Pack adhesive contact/,
    'Insulation': /^Bonded supports contact|^Pack adhesive contact/,
    'USB-C shell': /^Plug insertion/,
    'USB-C plug': /^Plug insertion/,
    'Frame': /border|panel gap|^minimum edge window web|^window offsets/,
  }
  const budgetParts = {
    'LCD': 'LCD module', 'cover': 'Clear cover', 'lens': 'Clear cover', 'frame': 'Frame', 'strap boss': 'Frame',
    'sounder': 'Sounder allowance', 'pack': '150 mAh allowance', 'back': 'Caseback', 'solar': 'SolarBIT', 'mic': 'Microphone', 'PCB': 'Board', 'gasket': 'Mic gasket',
  }
  let selected, lit = false, lastPress
  const key1 = byId('key1')
  function flashlight(on) {
    lit = on
    paint()
    key1.setAttribute('aria-pressed', String(on))
    byId('lampState').textContent = on ? 'Preview on · Double-press to turn off.' : 'Double-press for the flashlight preview.'
    lastPress = undefined
  }
  key1.addEventListener('click', e => {
    if (lastPress === undefined || e.timeStamp-lastPress > 400) {
      lastPress = e.timeStamp
      return
    }
    flashlight(!lit)
    if (lit) {
      component.value = 'Flashlight'
      component.dispatchEvent(new Event('change'))
    } else draw()
  })
  // A selection changes the layout and camera together. Present their final state once.
  let frame = null, lost = false
  const size = new THREE.Vector2()
  function draw() {
    if (frame === null && !lost && !document.hidden) frame = requestAnimationFrame(render)
  }
  function render() {
    frame = null
    if (lost || !corners.length || renderer.getContext().isContextLost()) return
    const width = surface.clientWidth, height = surface.clientHeight
    if (!width || !height) return
    renderer.getSize(size)
    if (size.x !== width || size.y !== height) renderer.setSize(width, height, false)
    try {
      if (!lighting) lightRoom()
      fitCamera(width / height)
      renderer.render(scene, camera)
      if (!renderer.getContext().isContextLost()) status.hidden = true
    } catch (error) {
      if (!renderer.getContext().isContextLost()) showError(error)
    }
  }
  function fitCamera(aspect) {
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
  }

  function chooseView(view) {
    activeView = view
    presets.forEach(button => button.setAttribute('aria-pressed', button.dataset.view === view))
    const directions = {
      front: [0, 0, 1], back: [0, 0, -1], side: [-1, 0, 0], edge: [0, 1, .0001], keys: [.95, .3, .5], layers: [-1, .7, -.5],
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
      transparent: glass, opacity: glass ? glassOpacity : 1, depthWrite: !glass,
    })
    const mesh = new THREE.Mesh(geometry, material)
    mesh.name = part.name
    mesh.userData = { group, color, offset: part.explode || 0 }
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
    catalog[name][1] += ' ' + note
  }
  const depth = antenna.max.y - antenna.min.y
  const band = new THREE.BoxGeometry(pcb.max.x-pcb.min.x, depth, pcb.max.z-pcb.min.z+.04)
  band.translate((pcb.max.x+pcb.min.x)/2, (antenna.max.y+antenna.min.y)/2, (pcb.max.z+pcb.min.z)/2)
  guide(band, '#c4ee90', 'BLE keepout', +depth.toFixed(2) + ' mm · no copper')

  for (const name of model.parts.map(part => part.name).filter(name => !belongsTo[name]).sort())
    component.add(new Option(title(name), name))

  const highlight = new THREE.Color(0xff2f7d)
  const membersOf = mesh => mesh ? watch.children.filter(m => m === mesh || belongsTo[m.name] === mesh.name) : []
  function paint() {
    const members = membersOf(selected)
    for (const mesh of watch.children) {
      const { material, name } = mesh
      const highlighted = members.includes(mesh)
      const lamp = lit && name === 'Flashlight phosphor'
      material.color.set(mesh.userData.color)
      if (highlighted) material.color.lerp(highlight, .85)
      material.emissive.set(lamp ? 0xfff6cd : highlighted ? highlight : 0)
      material.emissiveIntensity = lamp ? 1 : .35
      if (mesh.userData.group === 'lens') material.opacity = highlighted ? .4 : glassOpacity
    }
  }

  const round = n => String(+n.toFixed(3))
  const triple = v => v.toArray().map(round).join(' × ') + ' mm'
  function measure(geometry) {
    const at = geometry.getAttribute('position'), index = geometry.index
    const [a, b, c, normal] = Array.from({ length: 4 }, () => new THREE.Vector3())
    let volume = 0, area = 0
    for (let i = 0; i < index.count; i += 3) {
      a.fromBufferAttribute(at, index.getX(i))
      b.fromBufferAttribute(at, index.getX(i + 1))
      c.fromBufferAttribute(at, index.getX(i + 2))
      volume += a.dot(normal.crossVectors(b, c)) / 6
      area += normal.crossVectors(b.sub(a), c.sub(a)).length() / 2
    }
    return { volume: Math.abs(volume), area }
  }

  function table(caption, rows, className = '') {
    if (!rows.length) return []
    const element = document.createElement('table')
    element.className = className
    element.createCaption().textContent = caption
    const body = element.createTBody()
    for (const row of rows) {
      const line = body.insertRow()
      row.forEach((text, i) => {
        const cell = document.createElement(i ? 'td' : 'th')
        if (!i) cell.scope = 'row'
        cell.append(text)
        line.append(cell)
      })
    }
    return [element]
  }

  function checkRow([check, value]) {
    const [, label, unit] = check.replaceAll('_', ' ').match(/^(.*?)( mm2?| percent)?$/)
    const text = Array.isArray(value) ? value.join(', ')
      : typeof value === 'object' ? Object.entries(value).map(([k, v]) => `${k} ${v}`).join(', ') : String(value)
    return [label, text + ({ ' mm': ' mm', ' mm2': ' mm²', ' percent': '%' }[unit] || '')]
  }
  function fitResults(name) {
    const { 'nominal gaps mm': gaps, ...checks } = fit
    return [
      ...Object.entries(gaps).filter(([pair]) => pair.split(' to ').includes(name))
        .map(([pair, gap]) => ['Gap to ' + pair.split(' to ').find(other => other !== name), gap + ' mm']),
      ...Object.entries(checks).filter(([check]) => check.startsWith(name + ' ') || relatedChecks[name]?.test(check))
        .map(checkRow),
    ]
  }

  const terminals = {}
  for (const [ref, { nets }] of Object.entries(circuit))
    for (const [pad, net] of Object.entries(nets)) if (net !== '-') (terminals[net] ||= []).push(`${ref}.${pad}`)
  function wiring(ref, pad) {
    const net = circuit[ref].nets[pad]
    if (net === '-') return ['open', '']
    const others = terminals[net].filter(terminal => terminal !== `${ref}.${pad}`)
    return [net, others.length > 6 ? `${others.length} terminals` : others.join(', ')]
  }
  function pinout(ref, { pins }) {
    const rows = Object.entries(pins).map(([pad, pin]) =>
      [pad, ref === 'U1' && modes[pad] !== 'nc' ? `${pin} · ${modes[pad].replaceAll('_', ' ')}` : pin, ...wiring(ref, pad)])
    const fold = document.createElement('details')
    fold.open = rows.length <= 16
    const summary = document.createElement('summary')
    summary.textContent = `${rows.length} pads`
    fold.append(summary, ...table('Pad · pin · net · connects to', rows, 'pins'))
    return fold
  }

  function select(mesh) {
    selected = mesh
    paint()
    component.value = mesh?.name || ''
    byId('part').hidden = !mesh
    byId('part-name').textContent = mesh ? title(mesh.name) : ''
    if (!mesh) return
    const { name, geometry } = mesh
    const { group, offset, color } = mesh.userData
    const { min, max } = geometry.boundingBox
    const { volume, area } = measure(geometry)
    const span = axis => `${round(min[axis])} to ${round(max[axis])} mm`
    const swatch = document.createElement('i')
    swatch.style.background = color
    const colorCell = document.createElement('span')
    colorCell.append(swatch, color)
    const electrical = Object.entries(circuit)
      .filter(([ref, part]) => part.cad === name || name === 'SWD and GPIO' && ref.startsWith('TP'))
    byId('part-note').textContent = entry(name)[1]
    byId('part-facts').replaceChildren(
      ...table('Model', [
        ...electrical.length === 1 ? [['Reference', electrical[0][0]], ['Value', electrical[0][1].value]] : [],
        ['CAD name', name],
        ['Group', group],
        ['Size', triple(geometry.boundingBox.getSize(new THREE.Vector3()))],
        ['X', span('x')], ['Y', span('y')], ['Z', span('z')],
        ['Center', geometry.boundingBox.getCenter(new THREE.Vector3()).toArray().map(round).join(', ') + ' mm'],
        ['Volume', volume.toFixed(2) + ' mm³'],
        ['Surface', area.toFixed(2) + ' mm²'],
        ['Color', colorCell],
        ['Exploded shift', offset + ' mm'],
        ['Mesh', `${geometry.index.count / 3} triangles`],
        ['Source', electrical.length ? 'fit.py, electrical/design.py' : 'fit.py'],
      ]),
      ...table('Includes', membersOf(mesh).filter(m => m !== mesh)
        .map(m => [m.name, triple(m.geometry.boundingBox.getSize(new THREE.Vector3()))])),
      ...table('Fit checks', fitResults(name)),
      ...table('Clearance · nominal · after allowances', Object.entries(fit.enclosure.budgets_mm)
        .filter(([gap]) => gap.split(/ to | with /).some(end => budgetParts[end] === name))
        .map(([gap, { nominal, remaining }]) => [gap, nominal + ' mm', remaining + ' mm'])),
      ...electrical.length > 1
        ? table('Contacts', electrical.map(([ref]) => [ref, ...wiring(ref, '1')]), 'pins')
        : electrical.map(([ref, part]) => pinout(ref, part)),
    )
    byId('panel').scrollTop = 0
  }

  const ray = new THREE.Raycaster()
  const pointer = new THREE.Vector2()
  let press
  function partAt(e) {
    const { left, top, width, height } = canvas.getBoundingClientRect()
    if (lost || !width || !height) return
    if (frame !== null) {
      fitCamera(width / height)
      watch.updateMatrixWorld()
    }
    pointer.set(2*(e.clientX-left)/width - 1, 1 - 2*(e.clientY-top)/height)
    ray.setFromCamera(pointer, camera)
    const hits = ray.intersectObjects(watch.children.filter(mesh => mesh.visible), false)
    const hit = (hits.find(h => h.object.userData.group !== 'lens') || hits[0])?.object
    return hit && watch.getObjectByName(belongsTo[hit.name] || hit.name)
  }
  const strayed = e => Math.hypot(press.clientX-e.clientX, press.clientY-e.clientY) > 6

  canvas.addEventListener('pointerdown', e => {
    press = e.isPrimary && e.button === 0 ? e : undefined
  })
  canvas.addEventListener('pointermove', e => {
    if (!e.buttons) return
    if (press && strayed(e)) press = undefined
    if (activeView !== 'orbit') {
      activeView = 'orbit'
      presets.forEach(button => button.setAttribute('aria-pressed', button.dataset.view === activeView))
    }
  })
  canvas.addEventListener('pointerup', e => {
    if (press && !strayed(e)) {
      select(partAt(e))
      draw()
    }
    press = undefined
  })
  canvas.addEventListener('pointercancel', () => { press = undefined })

  component.addEventListener('change', () => {
    const key = component.value
    const mesh = key ? watch.getObjectByName(key) : undefined
    const group = mesh?.userData.group
    const view = key ? entry(key)[0] : 'orbit'
    select(mesh)
    const cased = ['case', 'lens', 'strap'].includes(group)
    if (cased) byId('hide').checked = false
    else if (key && view !== 'edge') byId('hide').checked = true
    byId('strap').checked = group === 'strap'
    byId('plug').checked = group === 'plug'
    byId('battery').checked = view === 'back' && !cased && group !== 'battery'
    exploded = view === 'layers' && !overlay.visible
    explode.value = exploded ? 100 : 0
    updateLayout()
    chooseView(view)
  })
  toggles.forEach(toggle => toggle.addEventListener('change', updateLayout))
  presets.forEach(button => button.addEventListener('click', () => chooseView(button.dataset.view)))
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
        part: selected, view: activeView,
        position: camera.position.clone(), zoom: camera.zoom,
      }
      select()
      byId('hide').checked = byId('battery').checked = true
      byId('plug').checked = byId('strap').checked = false
      explode.value = 0
      chooseView('back')
    } else {
      toggles.forEach((t, i) => { t.checked = saved.layers[i] })
      explode.value = saved.fraction
      select(saved.part)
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
  canvas.addEventListener('webglcontextlost', event => {
    event.preventDefault()
    lost = true
    press = undefined
    if (frame !== null) cancelAnimationFrame(frame)
    frame = null
    lighting?.dispose()
    lighting = scene.environment = null
    status.textContent = 'Graphics paused. Waiting for the browser to restore the 3D view…'
    status.hidden = false
  })
  canvas.addEventListener('webglcontextrestored', () => {
    lost = false
    draw()
  })
  window.addEventListener('pageshow', draw)
  document.addEventListener('visibilitychange', draw)
  new ResizeObserver(draw).observe(surface)
  chooseView('orbit')
  updateLayout()
  setOptics(location.hash === '#optics')
}

try {
  start()
} catch (error) {
  showError(error)
}
