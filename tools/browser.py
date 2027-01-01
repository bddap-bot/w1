"""Exercise the offline viewer in Chromium, including its removable layers."""
from pathlib import Path
import subprocess
import sys
import tempfile

source = Path('dist/pages/case/viewer.html').read_text()
source = source.replace('<script>', """<script>
window.viewerErrors = []
function fail(e) {
  viewerErrors.push(e.message || e.reason)
  if (document.body) document.body.removeAttribute('data-passed')
}
addEventListener('error', fail)
addEventListener('unhandledrejection', fail)
</script><script>""", 1)
test = """
<script>
const find = s => document.querySelector(s)
function expect(value) { if (!value) throw Error('viewer check failed') }
function change(id, value) {
  const before = canvas.toDataURL()
  const control = find('#'+id)
  if (control.type === 'range') control.value = value
  else control.checked = value
  control.dispatchEvent(new Event('input'))
  expect(canvas.toDataURL() !== before)
}
const canvas = find('canvas')
expect(canvas && canvas.width > 100 && find('output').textContent === 'Closed')
const buttons = [...document.querySelectorAll('button')]
expect(buttons.map(b => b.textContent).join() === 'Orbit,Face,Rear,Keys,Ports')
for (const button of [...buttons.slice(1), buttons[0]]) {
  const before = canvas.toDataURL()
  button.click()
  expect(canvas.toDataURL() !== before)
  expect(button.getAttribute('aria-pressed') === 'true')
}
change('open', true)
expect(find('output').textContent === 'Open')
change('charge', true)
expect(find('output').textContent === 'Charging')
change('spread', 75)
change('cut', 50)
setTimeout(() => {
  expect(viewerErrors.length === 0)
  document.body.setAttribute('data-passed', 'yes')
}, 0)
</script>
"""
with tempfile.TemporaryDirectory() as d:
    path = Path(d)/'test.html'
    path.write_text(source.replace('</html>', test+'</html>'))
    dom = subprocess.check_output([*sys.argv[1:], '--headless', '--enable-unsafe-swiftshader',
                                   '--host-resolver-rules=MAP * ~NOTFOUND', '--disable-background-networking',
                                   '--virtual-time-budget=500',
                                   '--use-gl=angle', '--use-angle=swiftshader', '--user-data-dir='+d,
                                   '--dump-dom', path.as_uri()], text=True, timeout=90)
    assert '<body data-passed="yes">' in dom
    print('Viewer passed camera, cover, cable, spread and section controls')
