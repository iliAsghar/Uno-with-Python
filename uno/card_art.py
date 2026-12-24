from pathlib import Path

from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap

IMAGE_DIR = Path(__file__).resolve().parent.parent / "assets" / "cards"
COLORS = {"red": "#d7263d", "green": "#2e933c", "blue": "#1b6ca8",
          "yellow": "#f2b701", "wild": "#1c1c28"}
LABELS = {"skip": "⊘", "reverse": "⇄", "draw2": "+2", "wild": "★", "wild4": "+4"}
_cache = {}


def card_pixmap(text, w, h):
    """text is like 'red 5', 'wild wild4' or 'back'."""
    key = (text, w, h)
    if key not in _cache:
        path = IMAGE_DIR / (text.replace(" ", "_") + ".png")
        image = QPixmap(str(path)) if path.exists() else QPixmap()
        if image.isNull():
            _cache[key] = _draw(text, w, h)
        else:
            _cache[key] = image.scaled(w, h, Qt.IgnoreAspectRatio,
                                       Qt.SmoothTransformation)
    return _cache[key]


def _draw(text, w, h):
    pm = QPixmap(w, h)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    color, _, value = text.partition(" ")
    p.setPen(QPen(QColor("#fffaf0"), max(2, w // 18)))
    p.setBrush(QColor(COLORS.get(color, "#1c1c28")))
    p.drawRoundedRect(QRectF(2, 2, w - 4, h - 4), w / 8, w / 8)

    p.setPen(Qt.NoPen)
    if color == "wild":
        oval = QRectF(w * .14, h * .2, w * .72, h * .6)
        for i, name in enumerate(["red", "blue", "yellow", "green"]):
            p.setBrush(QColor(COLORS[name]))
            p.drawPie(oval, i * 90 * 16, 90 * 16)
    elif color != "back":
        p.setBrush(QColor(255, 250, 240, 45))
        p.drawEllipse(QRectF(w * .12, h * .18, w * .76, h * .64))

    label = "UNO" if color == "back" else LABELS.get(value, value)
    size = w // 4 if color == "back" else int(w * .42)
    font = QFont()
    font.setBold(True)
    font.setPixelSize(max(8, size))
    p.setFont(font)
    p.setPen(QColor("#f2b701" if color == "back" else "#ffffff"))
    p.drawText(pm.rect(), Qt.AlignCenter, label)
    p.end()
    return pm