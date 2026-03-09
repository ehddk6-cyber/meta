from __future__ import annotations

import sys
from pathlib import Path


def _ensure_src_on_path() -> None:
    root = Path(__file__).resolve().parent
    src = root / "src"
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))


def main() -> None:
    _ensure_src_on_path()
    try:
        from mpa_f5.streamlit_app import main as app_main
    except ImportError:
        # Backward compatibility for older editable installs.
        from mpa_f4.streamlit_app import main as app_main

    app_main()


if __name__ == "__main__":
    main()
