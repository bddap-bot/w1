"""Check synthetic QR images against an independent encoder and scanner."""
from pathlib import Path
import random
import subprocess

import cv2
import numpy as np
import qrcode


def verify_symbol(frame, text):
    # The eight format bits along the top right uniquely identify the L mask.
    formats = (0xc4, 0xf3, 0xaa, 0x9d, 0x2f, 0x18, 0x41, 0x76)
    bits = sum(int(frame[38, 14 + 3 * (32 - i)] == 0) << i for i in range(8))
    mask = formats.index(bits)
    code = qrcode.QRCode(version=4, error_correction=qrcode.constants.ERROR_CORRECT_L,
                         border=0, box_size=3, mask_pattern=mask)
    code.add_data(text, optimize=0)
    code.make(fit=False)
    expected = np.full((128, 128), 255, dtype=np.uint8)
    expected[14:113, 14:113] = np.asarray(code.make_image().convert("L"))
    np.testing.assert_array_equal(frame, expected)
    return mask


def main():
    rng = random.Random(9417)
    fixtures = [bytes(32), bytes([255] * 32), bytes(range(32))]
    fixtures.extend(rng.randbytes(32) for _ in range(253))
    raw = subprocess.check_output(
        ["cargo", "run", "--locked", "--quiet", "-p", "w1-bsp", "--example", "scan"],
        cwd=Path(__file__).resolve().parents[1], input=b"".join(fixtures),
    )
    images = np.frombuffer(raw, np.uint8).reshape((256, 2, 128, 128))
    detector = cv2.QRCodeDetector()
    retries = 0
    for i, (seed, pair) in enumerate(zip(fixtures, images)):
        text = "w1d:" + seed.hex()
        masks = {verify_symbol(image, text) for image in pair}
        if len(masks) != 2:
            raise ValueError(f"same mask on retry for fixture {i}")
        result = detector.detectAndDecode(pair[0])[0]
        if not result:
            retries += 1
            result = detector.detectAndDecode(pair[1])[0]
        if result != text:
            raise ValueError(f"scanner failed for fixture {i}")
    print(f"512 reference images matched. OpenCV {cv2.__version__} decoded "
          f"{256-retries} on first render and {retries} on retry.")


if __name__ == "__main__":
    main()
