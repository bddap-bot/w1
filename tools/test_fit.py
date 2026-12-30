"""Optional browser regression for the built Fit Lab. See studies/W1D/README.md."""
import argparse
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright


def probe(browser, file, passes, parts):
    page = browser.new_page(viewport={'width': 1160, 'height': 790})
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('console', lambda msg: print(msg.text) if 'Context' in msg.text else None)
    page.goto(file.resolve().as_uri())
    canvas = page.locator('#surface canvas')
    canvas.wait_for()
    status = page.locator('#status')
    status.wait_for(state='hidden')
    print(canvas.evaluate("""canvas => {
        const gl = canvas.getContext('webgl2')
        const info = gl.getExtension('WEBGL_debug_renderer_info')
        window.loss = gl.getExtension('WEBGL_lose_context')
        return info && gl.getParameter(info.UNMASKED_RENDERER_WEBGL)
    }"""), flush=True)

    def picture():
        # Compare the presented canvas. WebGL is free to discard its drawing buffer.
        page.evaluate('() => new Promise(ok => requestAnimationFrame(() => requestAnimationFrame(ok)))')
        capture = page.screenshot(clip=canvas.bounding_box())
        return Image.open(BytesIO(capture)).convert('RGB')

    def compare(expected, actual, name):
        assert expected.size == actual.size, (name, expected.size, actual.size)
        diff = ImageChops.difference(expected, actual)
        # The translucent canvas overlays a dithered CSS gradient. Chromium
        # can round one channel up or down by one on an unchanged frame.
        peak = max(high for _,high in diff.getextrema())
        if peak > 1:
            folder = Path('dist/fit-mismatch')
            folder.mkdir(exist_ok=True, parents=True)
            expected.save(folder/'expected.png')
            actual.save(folder/'actual.png')
            diff.save(folder/'difference.png')
            raise AssertionError((name, 'max RGB delta', peak, 'bounds', diff.getbbox(), folder))

    def restore():
        page.evaluate('loss.loseContext()')
        status.wait_for()
        assert 'paused' in status.inner_text()
        page.evaluate('loss.restoreContext()')
        status.wait_for(state='hidden')

    baseline = {}
    names = page.locator('#component option').evaluate_all('opts => opts.map(o => o.value).filter(Boolean)') if parts else []
    for number in range(passes):
        for name in ['orbit', 'front', 'back', 'edge', *names]:
            if name in names:
                page.locator('#component').select_option(name)
            else:
                page.locator(f'[data-view="{name}"]').evaluate('button => button.click()')
            current = picture()
            compare(baseline.setdefault(name, current), current, (number, name))
        print(f'Pass {number+1} checked {len(baseline)} views', flush=True)
        if names:
            page.locator('#component').select_option('')
            page.locator('#hide').evaluate('toggle => { if (toggle.checked) toggle.click() }')
    assert len({baseline[name].tobytes() for name in ['orbit', 'front', 'back', 'edge']}) == 4
    page.locator('#component').select_option('IR receiver')
    selected = picture()
    restore()
    assert page.locator('#component').input_value() == 'IR receiver'
    compare(selected, picture(), 'selected part after restore')
    page.locator('#show-optics').click()
    optics = picture()
    assert optics != selected
    restore()
    assert page.locator('#paths').is_visible()
    compare(optics, picture(), 'optical overlay after restore')
    assert not errors, errors
    print('Recovered the selection and the optical overlay after two forced losses.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file', type=Path, nargs='?', default=Path('dist/W1D/W1D-Fit-Lab.html'))
    parser.add_argument('--chromium')
    parser.add_argument('--headed', action='store_true')
    parser.add_argument('--angle', choices=['gl', 'vulkan', 'swiftshader'])
    parser.add_argument('--parts', action='store_true')
    parser.add_argument('--passes', type=int, default=2)
    args = parser.parse_args()
    flags = ['--use-gl=angle', f'--use-angle={args.angle}'] if args.angle else []
    if args.angle == 'swiftshader':
        flags.append('--enable-unsafe-swiftshader')
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not args.headed, executable_path=args.chromium, args=flags)
        try:
            probe(browser, args.file, args.passes, args.parts)
        finally:
            browser.close()
