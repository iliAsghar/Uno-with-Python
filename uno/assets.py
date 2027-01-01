"""Optional artwork. Drop PNG files into assets/ and they replace the drawn look."""
from pathlib import Path

from PySide6.QtGui import QPixmap

ASSETS = Path(__file__).resolve().parent.parent / "assets"
_cache = {}


def pixmap(name):
    """QPixmap for assets/<name>.png, or None if there is no such file."""
    if name not in _cache:
        path = ASSETS / f"{name}.png"
        pm = QPixmap(str(path)) if path.exists() else QPixmap()
        _cache[name] = None if pm.isNull() else pm
    return _cache[name]


def button_style(key):
    """Style sheet for assets/buttons/<key>.png (or button.png), '' if neither exists."""
    for name in (key, "button"):
        path = ASSETS / "buttons" / f"{name}.png"
        if path.exists():
            hover = path.with_name(f"{name}_hover.png")
            css = f"QPushButton {{ border-image: url('{path.as_posix()}'); background: transparent; }}"
            if hover.exists():
                css += f"QPushButton:hover {{ border-image: url('{hover.as_posix()}'); }}"
            return css
    return ""