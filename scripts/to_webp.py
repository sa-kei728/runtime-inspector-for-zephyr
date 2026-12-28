#!/usr/bin/env python3
"""Turn a picture into a WebP without any loss, for the pictures of the help.

Usage: python3 scripts/to_webp.py < picture.png > picture.webp

web/screenshots.mjs runs it. Chromium can write such a file too, but one that is about three times as large.
"""

import io
import sys


def main() -> int:
    try:
        from PIL import Image
    except ImportError:
        print(
            "Pillow is missing. The Python environment of Zephyr has it: ~/zephyrproject/.venv/bin/python",
            file=sys.stderr,
        )
        return 1
    picture = Image.open(sys.stdin.buffer).convert("RGB")
    result = io.BytesIO()
    picture.save(result, "WEBP", lossless=True, quality=100, method=6, icc_profile=None)
    sys.stdout.buffer.write(result.getvalue())
    return 0


if __name__ == "__main__":
    sys.exit(main())
