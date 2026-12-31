"""Smoke-test the actual offline board inspector in an installed Chromium."""
from pathlib import Path
import shutil
import subprocess
import tempfile


PROBE = """
<script>
window.onhashchange = null
function check(condition, name) {
  if (!condition) throw Error(name)
}
function openPart(ref, code) {
  $('component').value = ref
  $('component').onchange()
  select()
  check(inspecting && selected===ref && info.textContent.includes(code), ref)
  const side=features[ref].layer
  check([...scene.querySelectorAll('.pad')].every(p=>features[p.dataset.hit].layer===side), 'wrong face')
  check(!scene.querySelector('.track,.via'), 'copper overlay')
}
try {
  check(Object.keys(assembly).length===139, 'assembly count')
  check($('component').value==='U17' && !inspecting, 'initial hash')
  $('assembly').click()
  select()
  check(mirror===-1 && location.hash==='#assembly/U17', 'rear view')
  check(info.textContent.includes('TPS2553DRVR-1') && info.textContent.includes('CJZ'), 'U17 variant')
  openPart('C15','GRM188Z71A106KA73D')
  const nearby=info.querySelector('.review:not(.placement) a[href="#assembly/U4"]')
  // The 1.00 mm maximum C15 body overhangs the 0.90 mm lands.
  check(nearby && nearby.textContent.includes('0.120 / 1.00'),
        'C15 to U4 spacing '+(nearby?.textContent||'missing link'))
  nearby.click()
  select()
  check(selected==='U4' && info.querySelector('a[href="#assembly/C15"]'), 'reciprocal spacing link')
  openPart('J2','Package outside the spacing table')
  const neighbor=info.querySelector('.placement a')
  check(neighbor && neighbor.textContent.includes('µm'), 'placement neighbor')
  neighbor.click()
  select()
  check(selected===spacing.placement.nearest.J2.other,'nearest part link')
  openPart('TVS1','ESD441DPLR')
  check(spacing.placement.contacts.length===0 && spacing.placement.checked.body>5000 &&
        spacing.placement.checked.pad>30000, 'placement coverage')
  openPart('R20','ERA2AEB1332X')
  openPart('J1','LCD cable · fabrication hold')
  check(cable.insertion_mm===1.30 && Math.abs(cable.sections.Stiffener.box_mm[2]-6.255)<1e-5 &&
        cable.front['LCD module'].gap_mm>0, 'insertion sweep')
  check(underCable.length===13 && ['U13','U14','U15'].every(k=>underCable.includes(k)),'LCD path review')
  check(scene.querySelectorAll('.cable').length===2 &&
        scene.querySelectorAll('.conflict').length===underCable.length,'LCD path overlay')
  const hit=info.querySelector('.flex a[href="#assembly/U14"]')
  check(hit && hit.textContent.includes('0.350 mm'), 'stiffener height')
  hit.click()
  select()
  check(selected==='U14' && info.querySelector('.flex a[href="#assembly/J1"]'), 'cable return')
  openPart('C5','Order code unresolved')
  openPart('TP1','Bare test contact')
  openPart('U7','LIS3DH')
  const land=scene.querySelector('.first.lit').getBoundingClientRect()
  const body=scene.querySelector('.body.lit').getBoundingClientRect()
  check(land.width>0 && body.height>0 && land.right<body.left+body.width/2 &&
        land.bottom<body.top+body.height/2, 'rear U7 pad 1 must be upper left')
  openPart('PV1','Positive at twelve')
  check(!scene.querySelector('.cable,.conflict'), 'rear conflict on front face')
  check(mirror===1 && $('front').getAttribute('aria-pressed')==='true', 'front view')
  $('rear').click()
  select()
  check(mirror===-1 && !selected && info.textContent.includes('Rear assembly'), 'flip')
  $('net').value='V3'
  $('net').onchange()
  select()
  check(!inspecting && selected==='V3' && scene.querySelector('.track.lit'), 'resume routing')
  document.body.dataset.audit = 'passed'
  document.body.replaceChildren('Board inspection passed')
} catch (error) {
  document.body.replaceChildren('Inspection failed at '+error)
}
</script>
"""


def main():
    browser = shutil.which('google-chrome') or shutil.which('chromium')
    if not browser:
        print('Skipping board browser checks. Install Chromium or Google Chrome to run them.')
        return
    page = Path('dist/pages/board/index.html').read_text()
    assert page.count('</html>') == 1
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        probe = folder/'probe.html'
        probe.write_text(page.replace('</html>', PROBE+'</html>'))
        result = subprocess.run([browser, '--headless', '--disable-gpu', '--no-first-run',
                                 '--disable-background-networking', '--disable-sync',
                                 f'--user-data-dir={folder}/profile', '--dump-dom', probe.as_uri()+'#U17'],
                                capture_output=True, text=True, timeout=60)
        if result.returncode or '<body data-audit="passed">Board inspection passed' not in result.stdout:
            raise RuntimeError((result.returncode, result.stderr[-800:], result.stdout[-400:]))
    print('Chromium verified spacing links, assembly codes, face isolation, rear U7 pin 1 and net navigation.')


if __name__ == '__main__':
    main()
