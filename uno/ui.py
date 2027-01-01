import json
import math
import sys

from PySide6.QtCore import (QElapsedTimer, QObject, QPointF, QProcess, QRect, QRectF, Qt,
                            QTimer, QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QRadialGradient
from PySide6.QtNetwork import QTcpSocket
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFormLayout, QHBoxLayout, QLineEdit, QListWidget,
    QLabel, QMessageBox, QPushButton, QSpinBox, QStackedWidget, QVBoxLayout, QWidget)

import threading

from uno import assets
from uno.card_art import COLORS, card_pixmap
from uno.server import Server, local_ip

CW, CH = 84, 124
PLACES = ["1st", "2nd", "3rd", "4th"]
STYLE = """
/* Modern, colorful UNO palette: deep indigo with vivid card-inspired accents. */
QWidget {
    color: #f7f7ff;
    font-family: "Segoe UI", "Noto Sans", sans-serif;
    font-size: 14px;
    background: transparent;
}
QStackedWidget, QWidget#appPage {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #11152f, stop:0.48 #20245a, stop:1 #351d50);
}
QPushButton {
    color: #ffffff;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 rgba(75, 91, 190, 220), stop:1 rgba(133, 62, 160, 220));
    border: 1px solid rgba(190, 195, 255, 150);
    border-bottom: 3px solid rgba(12, 14, 43, 180);
    border-radius: 14px;
    padding: 11px 20px;
    min-height: 20px;
    font-size: 14px;
    font-weight: 700;
}
QPushButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #5268e8, stop:1 #b34bc5);
    border: 1px solid #d9d7ff;
}
QPushButton:pressed {
    background: #343d9c;
    padding-top: 12px;
}
QPushButton:focus { border: 2px solid #ffe066; }
QLineEdit, QSpinBox, QComboBox, QListWidget {
    color: #fbfaff;
    background-color: rgba(13, 17, 48, 205);
    border: 1px solid rgba(151, 164, 255, 125);
    border-radius: 11px;
    padding: 9px 11px;
    selection-background-color: #596be8;
    selection-color: white;
}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {
    border: 1px solid #ffcf5a;
    background-color: rgba(24, 28, 76, 235);
}
QComboBox::drop-down { border: 0; width: 24px; }
QComboBox QAbstractItemView {
    color: #fbfaff; background: #25275d;
    selection-background-color: #596be8; border: 1px solid #7d85df;
}
QListWidget {
    background-color: rgba(13, 17, 48, 205);
    border: 1px solid rgba(151, 164, 255, 110);
    padding: 10px;
}
QListWidget::item { padding: 7px 5px; border-bottom: 1px solid rgba(190, 190, 255, 35); }
QLabel { color: #f7f7ff; }
"""


def button(text, fn, key="", style=""):
    b = QPushButton(text)
    b.clicked.connect(lambda _=False: fn())
    b.setCursor(Qt.PointingHandCursor)
    css = assets.button_style(key) or (f"QPushButton {{ {style} }}" if style else "")
    if css:
        b.setStyleSheet(css)
    return b


class Link(QObject):
    """One connection to the server (one local human)."""
    message = Signal(object)
    closed = Signal()

    def __init__(self, host, port, name, token=""):
        super().__init__()
        self.name, self.joined, self.dead = name, False, False
        self.sock = QTcpSocket(self)
        self.sock.connected.connect(
            lambda: self.send({"type": "join", "name": name, "token": token}))
        self.sock.readyRead.connect(self._read)
        self.sock.disconnected.connect(self._close)
        self.sock.errorOccurred.connect(lambda _: self._close())
        self.host, self.port = host, port

    def open(self):
        self.sock.connectToHost(self.host, self.port)

    def send(self, msg):
        self.sock.write((json.dumps(msg) + "\n").encode("utf-8"))

    def _read(self):
        while self.sock.canReadLine():
            try:
                msg = json.loads(bytes(self.sock.readLine().data()))
            except ValueError:
                continue
            self.message.emit(msg)

    def _close(self):
        if not self.dead:
            self.dead = True
            self.closed.emit()


def ease(t):
    return 1 - (1 - t) ** 3


def write(p, rect, text, size=15, color="#fffaf0", align=Qt.AlignCenter):
    font = QFont()
    font.setPixelSize(size)
    font.setBold(True)
    p.setFont(font)
    p.setPen(QColor(color))
    p.drawText(rect, align | Qt.TextWordWrap, text)


def draw_card(p, face, center, w, h, angle=0.0):
    p.save()
    p.translate(center)
    p.rotate(angle)
    # rendered large and scaled down, so movement and rotation stay sharp
    p.drawPixmap(QRectF(-w / 2, -h / 2, w, h), card_pixmap(face, CW * 2, CH * 2),
                 QRectF(0, 0, CW * 2, CH * 2))
    p.restore()


def background(p, widget, name):
    art = assets.pixmap(name)
    if art:
        p.drawPixmap(widget.rect(), art)


class Animated(QWidget):
    """Repaints about 60 times a second, only while visible."""
    def __init__(self):
        super().__init__()
        self.clock = QElapsedTimer()
        self.clock.start()
        self.last = 0.0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)

    def showEvent(self, _):
        self.timer.start(16)

    def hideEvent(self, _):
        self.timer.stop()

    def tick(self):
        """Returns (now, smoothing factor), independent of the frame rate."""
        now = self.clock.elapsed() / 1000
        k = 1 - math.exp(-14 * min(0.1, now - self.last))
        self.last = now
        return now, k


class Fan(Animated):
    """Three cards held like a hand, on the main menu."""
    def paintEvent(self, _):
        now, _k = self.tick()
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        h = min(self.height() * 0.55, self.width() * 0.62, 420)
        w = h * CW / CH
        pivot = QPointF(self.width() / 2, self.height() / 2 + h * 1.1)
        enter = ease(min(1.0, now / 0.9))
        for i, face in enumerate(["red 7", "wild wild4", "blue reverse"]):
            p.save()
            p.translate(pivot)
            p.rotate((i - 1) * 19 * enter + math.sin(now * 1.3 + i) * 1.2)
            lift = math.sin(now * 1.7 + i * 2) * 6
            draw_card(p, face, QPointF(0, -h * 1.1 + lift), w, h)
            p.restore()


class MenuPage(QWidget):
    def paintEvent(self, _):
        p = QPainter(self)
        background(p, self, "menu_bg")


class Table(Animated):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setMinimumSize(620, 540)
        self.setMouseTracking(True)
        self.reset()

    def reset(self):
        self.view = None
        self.cards = {}    # hand card key -> [x, y] on screen
        self.flights = []  # [face, start, end, start time]
        self.hits = []
        self.mouse = QPointF(-1, -1)

    # ---------- positions ----------
    def piles(self):
        cx, cy = self.width() / 2, self.height() / 2 - 50
        return QPointF(cx - 58, cy), QPointF(cx + 56, cy)

    def spot(self, name):
        v, w, h = self.view, self.width(), self.height()
        seats = v["seats"]
        start = seats.index(v["you"]) if v["you"] in seats else 0
        k = (seats.index(name) - start) % 4
        return [QPointF(w / 2, h - 80), QPointF(100, h / 2 - 50),
                QPointF(w / 2, 70), QPointF(w - 100, h / 2 - 50)][k]

    def set_view(self, view):
        """Compare with the last view and start the matching card flights."""
        old, self.view = self.view, view
        now = self.clock.elapsed() / 1000
        deck, pile = self.piles()
        if old is None or old["round"] != view["round"] or old["you"] != view["you"]:
            self.cards, self.flights = {}, []
            for i in range(20):  # the deal
                name = view["seats"][i % 4]
                if name != view["you"]:
                    self.flights.append(["back", deck, self.spot(name), now + i * 0.05])
            return
        played = old["top"] != view["top"]
        for name, n in view["counts"].items():
            before = old["counts"][name]
            if n < before:
                played = True
            if n > before and name != view["you"]:
                for i in range(min(n - before, 6)):
                    self.flights.append(["back", deck, self.spot(name), now + i * 0.12])
        if played:
            self.flights.append([view["top"], self.spot(old["turn"]), pile, now])

    # ---------- input ----------
    def mouseMoveEvent(self, e):
        self.mouse = e.position()
        over = any(r.contains(self.mouse) for r, _ in self.hits)
        self.setCursor(Qt.PointingHandCursor if over else Qt.ArrowCursor)

    def leaveEvent(self, _):
        self.mouse = QPointF(-1, -1)

    def mousePressEvent(self, e):
        for rect, what in reversed(self.hits):
            if rect.contains(e.position()):
                self.win.clicked(what)
                return

    # ---------- painting ----------
    def paintEvent(self, _):
        now, k = self.tick()
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        background(p, self, "table_bg")
        w, h = self.width(), self.height()
        self.hits = []
        if not assets.pixmap("table_bg"):
            board = QRectF(40, 30, w - 80, h - 130)
            glow = QRadialGradient(board.center(), board.width() * 0.6)
            glow.setColorAt(0, QColor(43, 91, 145, 245))
            glow.setColorAt(1, QColor(25, 27, 72, 225))
            p.setBrush(glow)
            p.setPen(QPen(QColor(100, 224, 255, 110), 2))
            p.drawEllipse(board)
        if self.view:
            self.paint_game(p, now, k)
        self.paint_banners(p, now)
        if self.win.result:
            self.paint_results(p, now)

    def paint_game(self, p, now, k):
        v, w, h = self.view, self.width(), self.height()
        me, ranking = v["you"], v["ranking"]
        deck, pile = self.piles()

        for name in v["seats"]:
            pos = self.spot(name)
            n = v["counts"][name]
            active = v["turn"] == name
            if active:
                a = int(60 + 40 * math.sin(now * 4))
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 210, 91, a))
                p.drawEllipse(pos, 85, 55)
            if name != me:
                step = min(14, 110 / max(1, n - 1))
                for i in range(n):
                    x = pos.x() - step * (n - 1) / 2 + i * step
                    draw_card(p, "back", QPointF(x, pos.y()), 44, 64)
                label = (f"★ {name}: {PLACES[ranking.index(name)]}" if name in ranking
                         else f"{name}: {n}")
                write(p, QRectF(pos.x() - 90, pos.y() + 36, 180, 24), label,
                      color="#f2b701" if active else "#fffaf0")

        draw_card(p, "back", deck, CW, CH)
        self.hits.append((QRectF(deck.x() - CW / 2, deck.y() - CH / 2, CW, CH), "deck"))
        top = v["top"]
        if any(f[2] == pile for f in self.flights):
            top = getattr(self, "shown_top", None)
        else:
            self.shown_top = top
        if top:
            draw_card(p, top, pile, CW, CH)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(COLORS.get(v["color"], "#1c1c28")))
        p.drawEllipse(QPointF(pile.x() + 72, pile.y()), 16, 16)
        arrow = "↻ clockwise" if v["direction"] == 1 else "↺ counter-clockwise"
        write(p, QRectF(w / 2 - 200, deck.y() + CH / 2 + 8, 400, 24),
              f"{arrow}   Color: {v['color'] or 'not chosen'}")

        hand = v["hand"]
        if me is None:
            write(p, QRectF(0, h - 60, w, 24), "Spectating", 18, "#ffe066")
        else:
            n = len(hand)
            step = min(CW + 6, (w - 30 - CW) / max(1, n - 1))
            left = (w - step * (n - 1)) / 2
            turn = self.win.pending is not None and self.win.pending["type"] == "turn"
            # the topmost card under the mouse
            hover = None
            for i in range(n):
                if QRectF(left + i * step - CW / 2, h - CH - 36, CW, CH + 36).contains(self.mouse):
                    hover = i
            seen, cards = {}, {}
            for i, card in enumerate(hand):
                text = card["text"]
                seen[text] = seen.get(text, 0) + 1
                key = (text, seen[text])
                playable = turn and card["playable"]
                tx = left + i * step
                ty = h - CH / 2 - 8 - (18 if playable else 0) - (20 if i == hover else 0)
                x, y = self.cards.get(key, (deck.x(), deck.y()))
                x, y = x + (tx - x) * k, y + (ty - y) * k
                cards[key] = [x, y]
                draw_card(p, text, QPointF(x, y), CW, CH)
                if turn and not playable:
                    p.setBrush(QColor(10, 10, 30, 90))
                    p.setPen(Qt.NoPen)
                    p.drawRoundedRect(QRectF(x - CW / 2, y - CH / 2, CW, CH), 10, 10)
                self.hits.append((QRectF(x - CW / 2, y - CH / 2, CW, CH), i))
            self.cards = cards
            label = (f"★ {me}: {PLACES[ranking.index(me)]}" if me in ranking
                     else ("▶ Your turn" if v["turn"] == me else me))
            write(p, QRectF(0, h - CH - 74, w, 24), label,
                  color="#f2b701" if v["turn"] == me else "#fffaf0")

        alive = []
        for face, a, b, start in self.flights:
            t = (now - start) / 0.45
            if t < 1:
                alive.append([face, a, b, start])
                if t > 0:
                    e = ease(t)
                    pos = a + (b - a) * e
                    pos.setY(pos.y() - math.sin(math.pi * e) * 40)
                    draw_card(p, face, pos, CW, CH, (1 - e) * 25)
        self.flights = alive

    def paint_banners(self, p, now):
        w = self.width()
        bw = min(520, w - 80)
        self.win.banners = [b for b in self.win.banners if now - b[2] < 3]
        for i, (text, color, born) in enumerate(self.win.banners):
            age = now - born
            p.setOpacity(max(0.0, min(1.0, age / 0.2, (3 - age) / 0.4)))
            rect = QRectF((w - bw) / 2, 130 + i * 40, bw, 36)
            p.setPen(QColor(color))
            p.setBrush(QColor(15, 20, 48, 235))
            p.drawRoundedRect(rect, 10, 10)
            write(p, rect, text, 16, color)
        p.setOpacity(1)

    def paint_results(self, p, now):
        r = self.win.result
        t = ease(min(1.0, (now - self.win.result_time) / 0.4))
        p.setOpacity(t)
        p.fillRect(self.rect(), QColor(5, 8, 25, 160))
        panel = QRectF(self.width() / 2 - 230, self.height() / 2 - 170 + (1 - t) * 40, 460, 340)
        p.setPen(QPen(QColor(111, 220, 255, 210), 2))
        p.setBrush(QColor(13, 17, 48, 245))
        p.drawRoundedRect(panel, 22, 22)
        title = (f"{r['match_winner']} wins the match!" if r["match_winner"]
                 else f"{r['winner']} wins the round (+{r['points']})")
        x, y = panel.x(), panel.y()
        write(p, QRectF(x + 20, y + 25, 420, 60), title, 24, "#ffe066")
        for i, name in enumerate(r["ranking"]):
            row = QRectF(x + 40, y + 105 + i * 48, 380, 40)
            write(p, row, f"{PLACES[i]}   {name}", 18, align=Qt.AlignLeft | Qt.AlignVCenter)
            write(p, row, str(r["scores"][name]), 18, align=Qt.AlignRight | Qt.AlignVCenter)
        p.setOpacity(1)


class Fade(QWidget):
    """A picture of the old page that fades away over the new one."""
    def __init__(self, parent, picture):
        super().__init__(parent)
        self.picture, self.alpha = picture, 1.0
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(parent.rect())
        anim = QVariantAnimation(self, startValue=1.0, endValue=0.0, duration=260)
        anim.valueChanged.connect(self.step)
        anim.finished.connect(self.deleteLater)
        anim.start()
        self.show()
        self.raise_()

    def step(self, value):
        self.alpha = value
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setOpacity(self.alpha)
        p.drawPixmap(0, 0, self.picture)


class Window(QStackedWidget):
    MENU, HOST, JOIN, LOBBY, GAME = range(5)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("UNO")
        self.setMinimumSize(900, 620)
        self.link = self.server = None
        self.procs = []
        self.lang = "en"
        self.reset()
        self.build_pages()

    def tr(self, key):
        fa = {"Host game": "بازی جدید", "Join a game": "ورود به بازی", "Quit": "خروج",
              "Your name": "نام شما", "Port": "درگاه", "Back": "بازگشت",
              "Create lobby": "ساخت اتاق", "Host address": "آدرس میزبان", "Join": "ورود",
              "Leave": "ترک بازی", "Start game": "شروع بازی", "Ready": "آماده",
              "Add bot": "افزودن ربات", "Add local player": "بازیکن روی همین دستگاه",
              "Remove": "حذف", "Sit here": "نشستن", "Empty seat": "جای خالی",
              "Spectators": "تماشاگران", "Draw": "کشیدن کارت", "Pass": "رد کردن",
              "Catch UNO": "گرفتن اونو", "Challenge": "اعتراض", "Draw 4": "کشیدن ۴ کارت",
              "Cancel": "لغو", "Continue": "ادامه", "Lobby": "اتاق انتظار"}
        return fa.get(key, key) if self.lang == "fa" else key

    def go(self, index):
        if index == self.currentIndex():
            return
        picture = self.grab() if self.isVisible() else None
        self.setCurrentIndex(index)
        if picture:
            Fade(self, picture)

    def build_pages(self):
        while self.count():
            page = self.widget(0)
            self.removeWidget(page)
            page.deleteLater()
        for page in (self.menu_page(), self.host_page(), self.join_page(),
                     self.lobby_page(), self.game_page()):
            self.addWidget(page)
        self.setCurrentIndex(self.MENU)

    def set_language(self, value):
        self.lang = "fa" if value == "فارسی" else "en"
        self.setLayoutDirection(Qt.RightToLeft if self.lang == "fa" else Qt.LeftToRight)
        QTimer.singleShot(0, self.build_pages)  # not while the combo box is in use

    def reset(self):
        self.view = self.pending = self.result = self.wild = None
        self.uno = self.in_game = False
        self.result_time = 0.0
        self.banners = []  # [text, color, time]

    # ---------- pages ----------
    def menu_page(self):
        page = MenuPage()
        page.setObjectName("appPage")
        left = QVBoxLayout()
        left.setSpacing(16)
        left.addStretch()
        title = QLabel("UNO")
        title.setStyleSheet("font-size: 96px; font-weight: 900; color: #ffe066;")
        logo = assets.pixmap("logo")
        if logo:
            title.setPixmap(logo.scaledToWidth(300, Qt.SmoothTransformation))
        left.addWidget(title)
        for text, fn, key in (("Host game", lambda: self.go(self.HOST), "host"),
                              ("Join a game", lambda: self.go(self.JOIN), "join"),
                              ("Quit", self.close, "quit")):
            b = button(self.tr(text), fn, key)
            b.setFixedWidth(300)
            left.addWidget(b)
        language = QComboBox()
        language.addItems(["English", "فارسی"])
        language.setCurrentIndex(1 if self.lang == "fa" else 0)
        language.currentTextChanged.connect(self.set_language)
        language.setFixedWidth(300)
        left.addWidget(language)
        left.addStretch()
        credits = QLabel("Amirreza Abbasi Nasab  ·  Ali Haghshenas")
        credits.setStyleSheet("font-size: 12px; color: rgba(224,228,255,190);")
        left.addWidget(credits)
        row = QHBoxLayout(page)
        row.setContentsMargins(60, 30, 30, 24)
        row.addLayout(left)
        row.addWidget(Fan(), 1)
        return page

    def centered(self, *widgets):
        page = QWidget()
        page.setObjectName("appPage")
        col = QVBoxLayout()
        col.setSpacing(14)
        col.addStretch()
        for item in widgets:
            col.addWidget(item) if isinstance(item, QWidget) else col.addLayout(item)
        col.addStretch()
        row = QHBoxLayout(page)
        row.addStretch()
        row.addLayout(col)
        row.addStretch()
        return page

    def host_page(self):
        form = QFormLayout()
        self.host_name = QLineEdit("Host")
        self.host_port = QSpinBox(minimum=1, maximum=65535, value=5000)
        form.addRow(self.tr("Your name"), self.host_name)
        form.addRow(self.tr("Port"), self.host_port)
        return self.centered(form, button(self.tr("Create lobby"), self.host_game, "start"),
                             button(self.tr("Back"), lambda: self.go(self.MENU), "back"))

    def join_page(self):
        form = QFormLayout()
        self.address = QLineEdit("127.0.0.1")
        self.port = QSpinBox(minimum=1, maximum=65535, value=5000)
        self.join_name = QLineEdit("Player")
        form.addRow(self.tr("Host address"), self.address)
        form.addRow(self.tr("Port"), self.port)
        form.addRow(self.tr("Your name"), self.join_name)
        join = lambda: self.connect_to(self.address.text().strip(), self.port.value(),
                                       self.join_name.text().strip())
        return self.centered(form, button(self.tr("Join"), join, "join"),
                             button(self.tr("Back"), lambda: self.go(self.MENU), "back"))

    def lobby_page(self):
        title = QLabel(self.tr("Lobby"))
        title.setStyleSheet("font-size: 34px; font-weight: 900; color: #ffe066;")
        self.lobby_info = QLabel()
        self.seat_box = QVBoxLayout()
        self.watchers = QLabel()
        self.lobby_buttons = QHBoxLayout()
        page = self.centered(title, self.lobby_info, self.seat_box, self.watchers,
                             self.lobby_buttons,
                             button(self.tr("Leave"), self.leave, "leave"))
        page.setMinimumWidth(620)
        return page

    def game_page(self):
        page = QWidget()
        page.setObjectName("appPage")
        self.table = Table(self)
        self.log_list = QListWidget()
        self.log_list.setWordWrap(True)
        self.log_list.setFixedWidth(240)
        self.actions = QHBoxLayout()
        bar = QWidget()
        bar.setFixedHeight(60)  # the table must not jump when buttons change
        bar.setLayout(self.actions)
        left = QVBoxLayout()
        left.addWidget(self.table, 1)
        left.addWidget(bar)
        side = QVBoxLayout()
        side.addWidget(self.log_list)
        side.addWidget(button(self.tr("Leave"), self.leave, "leave"))
        row = QHBoxLayout(page)
        row.addLayout(left, 1)
        row.addLayout(side)
        return page

    # ---------- connecting ----------
    def host_game(self):
        server, port = Server(), self.host_port.value()
        try:
            server.open(port)
        except OSError as e:
            QMessageBox.warning(self, "UNO", f"Can't use port {port}: {e}")
            return
        self.server = server
        threading.Thread(target=server.serve, daemon=True).start()
        self.connect_to("127.0.0.1", port, self.host_name.text().strip(), server.token)

    def connect_to(self, host, port, name, token=""):
        if not name:
            return
        self.reset()
        self.table.reset()
        self.log_list.clear()
        self.port_used = port
        link = self.link = Link(host, port, name, token)
        link.message.connect(lambda m: self.on_message(link, m))
        link.closed.connect(lambda: self.on_closed(link))
        self.lobby_info.setText("Connecting...")
        self.clear(self.seat_box)
        self.clear(self.lobby_buttons)
        self.go(self.LOBBY)
        link.open()

    def add_local(self):
        """A player on this computer gets a window of their own."""
        n = len(self.procs) + 2
        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.ForwardedChannels)
        proc.setWorkingDirectory(str(assets.ASSETS.parent))
        proc.start(sys.executable, ["-m", "uno.ui", "--join", "127.0.0.1",
                                    str(self.port_used), f"Player{n}"])
        self.procs.append(proc)

    def leave(self):
        link, self.link = self.link, None
        if link:
            link.sock.abort()
            link.deleteLater()
        if self.server:
            self.server.stop()
            self.server = None
        self.reset()
        self.go(self.MENU)

    def closeEvent(self, event):
        self.leave()
        for proc in self.procs:
            proc.terminate()
            proc.waitForFinished(500)
        event.accept()

    # ---------- messages ----------
    def log(self, text):
        self.log_list.addItem(text)
        self.log_list.scrollToBottom()

    def banner(self, text, color="#f2b701"):
        now = self.table.clock.elapsed() / 1000
        self.banners = (self.banners + [[text, color, now]])[-3:]

    def on_message(self, link, m):
        if link is not self.link:
            return
        kind = m.get("type")
        if kind == "joined":
            self.setWindowTitle(f"UNO  ·  {m['name']}")
        elif kind == "lobby":
            self.show_lobby(m)
        elif kind == "log":
            self.log(m["text"])
        elif kind == "notice":
            self.banner(m["text"])
        elif kind == "error":
            self.banner(m["text"], "#ff8a80")
        elif kind == "round_end":
            self.result, self.pending, self.wild = m, None, None
            self.result_time = self.table.clock.elapsed() / 1000
            self.refresh()
        elif kind in ("state", "turn", "challenge", "color"):
            if kind == "state":
                self.pending = self.wild = None
                if self.result and m["view"]["round"] != self.view["round"]:
                    self.result = None
            else:
                self.pending, self.uno = m, False
            self.view = m["view"]
            self.go(self.GAME)
            self.table.set_view(self.view)
            self.refresh()

    def on_closed(self, link):
        if link is self.link:
            self.leave()
            QMessageBox.warning(self, "UNO", "Connection closed.")

    def clear(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
            elif item.layout():
                self.clear(item.layout())

    def command(self, action, seat=None):
        self.link.send({"action": action, "seat": seat})

    def show_lobby(self, m):
        self.clear(self.seat_box)
        self.clear(self.lobby_buttons)
        host, you = m["host"], m["you"]
        watching = you in m["spectators"]
        self.lobby_info.setText(
            f"Others join at {local_ip()}   port {self.port_used}" if host
            else ("You are spectating." if watching else "Press Ready when you are set."))
        for i, s in enumerate(m["seats"]):
            row = QHBoxLayout()
            text = self.tr("Empty seat") if not s else (
                f"{s['name']}   {'(bot)' if s['kind'] == 'bot' else ''}"
                f"   {'✔ ' + self.tr('Ready') if s['ready'] else ''}")
            label = QLabel(f"{i + 1}.  {text}")
            label.setMinimumWidth(300)
            row.addWidget(label, 1)
            if not s and host:
                row.addWidget(button(self.tr("Add bot"),
                                     lambda i=i: self.command("add_bot", i)))
            if not s and watching:
                row.addWidget(button(self.tr("Sit here"), lambda i=i: self.command("sit", i)))
            if s and host and s["name"] != you:
                row.addWidget(button(self.tr("Remove"), lambda i=i: self.command("remove", i)))
            self.seat_box.addLayout(row)
        self.watchers.setText(f"{self.tr('Spectators')}: {', '.join(m['spectators']) or '-'}")
        if host:
            self.lobby_buttons.addWidget(
                button(self.tr("Add local player"), self.add_local, "local"))
            start = button(self.tr("Start game"), lambda: self.command("start"), "start")
            start.setEnabled(all(s and (s["ready"] or s["name"] == you) for s in m["seats"]))
            self.lobby_buttons.addWidget(start)
        elif not watching:
            self.lobby_buttons.addWidget(
                button(self.tr("Ready"), lambda: self.command("ready"), "ready"))
        # stay on the final results until Continue is pressed
        if not m["in_game"] and not self.result:
            self.go(self.LOBBY)

    # ---------- actions ----------
    def send(self, msg):
        self.link.send(msg)
        self.pending = self.wild = None
        self.refresh()

    def play(self, index, color=None):
        self.send({"action": "play", "index": index, "color": color, "uno": self.uno})

    def clicked(self, what):
        if self.result or not self.pending or self.pending["type"] != "turn":
            return
        if what == "deck":
            if not self.view["has_drawn"]:
                self.send({"action": "draw"})
            return
        card = self.view["hand"][what]
        if not card["playable"]:
            self.banner("You can't play that card now.", "#ff8a80")
        elif card["wild"]:
            self.wild = what
            if card["illegal_wild4"]:
                self.banner("This +4 is a bluff: you can be challenged.")
            self.refresh()
        else:
            self.play(what)

    def toggle_uno(self):
        self.uno = not self.uno
        self.refresh()

    def cancel_wild(self):
        self.wild = None
        self.refresh()

    def dismiss_results(self):
        final, self.result = self.result["match_winner"], None
        if final:
            self.view = None
            self.table.reset()
            self.go(self.LOBBY)
        self.refresh()

    def color_buttons(self, fn):
        return [button(c.title(), lambda c=c: fn(c), c, f"background: {COLORS[c]};")
                for c in ["red", "green", "blue", "yellow"]]

    def refresh(self):
        self.clear(self.actions)
        kind = self.pending["type"] if self.pending else None
        act = lambda a: lambda: self.send({"action": a})
        items = []
        if self.result:
            items = [button(self.tr("Continue"), self.dismiss_results, "continue")]
        elif self.wild is not None:
            items = self.color_buttons(lambda c: self.play(self.wild, c))
            items.append(button(self.tr("Cancel"), self.cancel_wild, "back"))
        elif kind == "color":
            items = self.color_buttons(
                lambda c: self.send({"action": "choose_color", "color": c}))
        elif kind == "challenge":
            self.banner(f"{self.pending['offender']} played +4. Challenge?")
            items = [button(self.tr("Challenge"), act("challenge"), "challenge"),
                     button(self.tr("Draw 4"), act("accept"), "accept"),
                     button(self.tr("Catch UNO"), act("catch"), "catch")]
        elif kind == "turn":
            if self.view["has_drawn"]:
                items = [button(self.tr("Pass"), act("pass"), "pass")]
            else:
                items = [button(self.tr("Draw"), act("draw"), "draw"),
                         button(self.tr("Catch UNO"), act("catch"), "catch")]
            if len(self.view["hand"]) == 2:
                items.append(button("UNO! ✓" if self.uno else "UNO!", self.toggle_uno, "uno"))
        self.actions.addStretch()
        for item in items:
            self.actions.addWidget(item)
        self.actions.addStretch()


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    window = Window()
    window.resize(1180, 760)
    window.show()
    args = sys.argv[1:]
    if len(args) == 4 and args[0] == "--join":
        window.connect_to(args[1], int(args[2]), args[3])
    sys.exit(app.exec())


if __name__ == "__main__":
    main()