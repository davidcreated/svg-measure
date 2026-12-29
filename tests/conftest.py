import os

import pytest

from svg_measure._chrome import find_chrome

ON_CI = bool(os.environ.get("CI"))

needs_chrome = pytest.mark.skipif(find_chrome() is None and not ON_CI,
                                  reason="Chrome or Chromium is not installed")


def svg(body, width=200, height=200):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}">{body}</svg>')
