import json
import sys
import threading

from PySide6.QtCore import QObject, QPointF, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QRadialGradient, QShortcut, QKeySequence
from PySide6.QtNetwork import QTcpSocket
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFormLayout, QHBoxLayout, QLineEdit, QListWidget,
    QLabel, QMessageBox, QPushButton, QSpinBox, QStackedWidget, QVBoxLayout, QWidget)

from uno.bot import Bot
from uno.card_art import COLORS, card_pixmap
from uno.server import Server, local_ip

CW, CH = 84, 124
PLACES = ["1st", "2nd", "3rd", "4th"]
BANNER_MS = 3000  # how long a message stays on the table
BANNER_H, BANNER_STEP = 36, 40  # height of a message and distance between two
ERROR_COLOR = "#ff8a80"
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


def button(text, fn, style=""):
    b = QPushButton(text)
    b.clicked.connect(lambda _=False: fn())
    if style:
        b.setStyleSheet(style)
    return b


class Link(QObject):
    """One connection to the server (one local human)."""
    message = Signal(object)
    closed = Signal()

    def __init__(self, host, port, name):
        super().__init__()
        self.name, self.joined, self.dead = name, False, False
        self.sock = QTcpSocket(self)
        self.sock.connected.connect(
            lambda: self.send({"type": "join", "name": name}))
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


class Table(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.hits = []  # (rect, hand index or "deck")
        self.setMinimumSize(760, 560)

    def mousePressEvent(self, event):
        for rect, what in reversed(self.hits):
            if rect.contains(event.position().toPoint()):
                self.win.clicked(what)
                return

    def text(self, p, rect, text, size=15, color="#fffaf0"):
        font = QFont()
        font.setPixelSize(size)
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor(color))
        p.drawText(rect, Qt.AlignCenter | Qt.TextWordWrap, text)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h, win = self.width(), self.height(), self.win
        self.hits = []
        board = QRect(60, 60, w - 120, h - 180)
        glow = QRadialGradient(board.center(), max(board.width(), board.height()) * 0.68)
        glow.setColorAt(0.0, QColor(43, 91, 145, 245))
        glow.setColorAt(0.58, QColor(35, 57, 119, 238))
        glow.setColorAt(1.0, QColor(25, 27, 72, 225))
        p.setBrush(glow)
        p.setPen(QColor(100, 224, 255, 105))
        p.drawEllipse(board)
        p.setPen(QColor(255, 92, 143, 95))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(board.adjusted(9, 9, -9, -9))
        p.setPen(QColor(255, 210, 91, 45))
        p.drawEllipse(board.adjusted(18, 18, -18, -18))

        if win.drawn:
            self.paint_drawn(p)
            self.paint_banners(p, 16)
        elif win.result:
            self.paint_results(p)
            self.paint_banners(p, 16)
        elif win.view is None or win.cover:
            self.text(p, self.rect().adjusted(60, 60, -60, -60), win.headline(), 26)
            self.paint_banners(p, 16)
        else:
            self.paint_game(p)
            # the messages end above the cards in the middle
            piles_top = h // 2 - 50 - CH // 2
            count = len(win.banners)
            self.paint_banners(p, max(4, piles_top - 8 - count * BANNER_STEP))

    def paint_results(self, p):
        """Draw a polished end-of-round / match results panel."""
        w, h, win = self.width(), self.height(), self.win
        result = win.result or {}
        ranking = (win.view or {}).get("ranking", [])
        scores = result.get("scores", {})
        winner = result.get("match_winner") or result.get("winner") or ""
        is_match = bool(result.get("match_winner"))

        panel_w = min(700, w - 70)
        panel_h = min(470, h - 70)
        panel = QRect((w - panel_w) // 2, (h - panel_h) // 2, panel_w, panel_h)
        p.setPen(QColor(190, 225, 207, 95))
        p.setBrush(QColor(13, 17, 48, 235))
        p.drawRoundedRect(panel, 24, 24)
        p.setPen(QColor(111, 220, 255, 210))
        p.drawRoundedRect(panel.adjusted(7, 7, -7, -7), 19, 19)

        title = "MATCH COMPLETE" if is_match else "ROUND RESULTS"
        self.text(p, QRect(panel.left() + 25, panel.top() + 22, panel.width() - 50, 34),
                  title, 17, "#ffe066")
        self.text(p, QRect(panel.left() + 30, panel.top() + 62, panel.width() - 60, 48),
                  f"🏆  {winner} wins!" if winner else "Results", 27, "#f5f2e8")
        if not is_match and result.get("points") is not None:
            self.text(p, QRect(panel.left() + 30, panel.top() + 111, panel.width() - 60, 25),
                      f"Round points: +{result['points']}", 14, "#b9d9ca")

        table_top = panel.top() + 157
        left = panel.left() + 35
        right = panel.right() - 35
        row_h = min(47, max(34, (panel.bottom() - table_top - 55) // 5))
        col_rank = QRect(left, table_top, 85, row_h)
        col_name = QRect(left + 85, table_top, max(160, panel.width() - 300), row_h)
        col_score = QRect(right - 135, table_top, 135, row_h)
        p.setPen(QColor(206, 226, 215, 100))
        p.setBrush(QColor(59, 72, 151, 205))
        p.drawRoundedRect(QRect(left, table_top, right - left, row_h), 9, 9)
        self.text(p, col_rank, "RANK", 12, "#d8e8df")
        self.text(p, col_name, "PLAYER", 12, "#d8e8df")
        self.text(p, col_score, "SCORE", 12, "#d8e8df")

        ordered = ranking[:] if ranking else list(scores.keys())
        if winner and winner not in ordered:
            ordered.insert(0, winner)
        for index, name in enumerate(ordered[:4]):
            y = table_top + row_h + 7 + index * (row_h + 5)
            rect = QRect(left, y, right - left, row_h)
            if index == 0:
                fill = QColor(111, 76, 155, 150)
                accent = "#ffe066"
            else:
                fill = QColor(226, 245, 235, 17)
                accent = "#edf5f1"
            p.setPen(QColor(195, 220, 205, 45))
            p.setBrush(fill)
            p.drawRoundedRect(rect, 8, 8)
            place = ["1ST", "2ND", "3RD", "4TH"][index]
            self.text(p, QRect(left, y, 85, row_h), place, 13, accent)
            self.text(p, QRect(left + 85, y, max(160, panel.width() - 300), row_h),
                      str(name), 14, accent)
            score = scores.get(name, "—")
            self.text(p, QRect(right - 135, y, 135, row_h), str(score), 14, accent)

        self.text(p, QRect(panel.left() + 25, panel.bottom() - 42, panel.width() - 50, 25),
                  "Press ENTER / SPACE / ESC to continue", 12, "#ffe066")

    def paint_drawn(self, p):
        w, h, drawn = self.width(), self.height(), self.win.drawn
        cw, ch = CW * 3 // 2, CH * 3 // 2
        top = h // 2 - ch // 2
        self.text(p, QRect(0, top - 46, w, 30), f"{drawn['name']}, you drew:", 22)
        p.drawPixmap((w - cw) // 2, top, card_pixmap(drawn["card"], cw, ch))
        hint = ("You can play it now (or pass)." if drawn["playable"]
                else "You can't play it, your turn passes.")
        self.text(p, QRect(0, top + ch + 14, w, 30), hint, 18, "#f2b701")

    def paint_banners(self, p, y):
        w = self.width()
        bw = min(520, w - 80)
        for text, color in self.win.banners:
            rect = QRect((w - bw) // 2, y, bw, BANNER_H)
            p.setPen(QColor(color))
            p.setBrush(QColor(15, 30, 28, 230))
            p.drawRoundedRect(rect, 10, 10)
            self.text(p, rect.adjusted(8, 0, -8, 0), text, 16, color)
            y += BANNER_STEP

    def paint_game(self, p):
        w, h, win = self.width(), self.height(), self.win
        view = win.view
        me, seats = view["you"], view["seats"]
        ranking = view["ranking"]
        counts = {**view["others"], me: len(view["hand"])}
        start = seats.index(me)
        order = [seats[(start + i) % 4] for i in range(4)]
        spots = [(order[1], 90, h // 2 - 60), (order[2], w // 2, 70),
                 (order[3], w - 90, h // 2 - 60)]
        for name, x, y in spots:
            n = counts[name]
            step = min(14, 110 / max(1, n - 1))
            left = x - (44 + step * (n - 1)) / 2
            for i in range(n):
                p.drawPixmap(int(left + i * step), y - 32, card_pixmap("back", 44, 64))
            if name in ranking:
                label = f"★ {name}: {PLACES[ranking.index(name)]} place"
                color = "#f2b701"
            else:
                mark = "▶ " if view["turn"] == name else ""
                label = f"{mark}{name}: {n}"
                color = "#f2b701" if mark else "#fffaf0"
            self.text(p, QRect(x - 90, y + 36, 180, 24), label, color=color)

        cx, cy = w // 2, h // 2 - 50
        deck = QRect(cx - CW - 14, cy - CH // 2, CW, CH)
        p.drawPixmap(deck.topLeft(), card_pixmap("back", CW, CH))
        self.hits.append((deck, "deck"))
        p.drawPixmap(cx + 14, cy - CH // 2, card_pixmap(view["top"], CW, CH))

        color = view["color"]
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(COLORS.get(color, "#1c1c28")))
        p.drawEllipse(QPointF(cx + CW + 40, cy), 16, 16)
        arrow = "↻ clockwise" if view["direction"] == 1 else "↺ counter-clockwise"
        self.text(p, QRect(cx - 200, cy + CH // 2 + 6, 400, 24),
                  f"{arrow}   Color: {color or 'not chosen'}")

        hand = view["hand"]
        n = len(hand)
        step = min(CW + 6, (w - 40 - CW) / max(1, n - 1))
        left = (w - (CW + step * (n - 1))) / 2
        turn = win.pending is not None and win.pending["type"] == "turn"
        for i, card in enumerate(hand):
            playable = turn and card["playable"] and not win.hidden()
            rect = QRect(int(left + i * step), h - CH - (30 if playable else 10), CW, CH)
            face = "back" if win.hidden() else card["text"]
            p.drawPixmap(rect.topLeft(), card_pixmap(face, CW, CH))
            self.hits.append((rect, i))
        if me in ranking:
            label = f"★ {me}: {PLACES[ranking.index(me)]} place"
            color = "#f2b701"
        else:
            mine = "▶ " if view["turn"] == me else ""
            label = f"{mine}{me}"
            color = "#f2b701" if mine else "#fffaf0"
        self.text(p, QRect(0, h - CH - 62, w, 24), label, color=color)


class Window(QStackedWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("UNO  ·  Tabletop")
        self.setMinimumSize(900, 620)
        self.links, self.server = [], None
        self.lang = "en"
        self.reset()
        self.build_pages()
        # Keep the results screen visible until the player dismisses it.
        for key in ("Return", "Enter", "Space", "Escape"):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(self.dismiss_results)

    def tr(self, key):
        fa = {
            "New game": "بازی جدید", "Join a game": "ورود به بازی", "Quit": "خروج",
            "Your name": "نام شما", "Bot": "ربات",
            "Human on this computer": "بازیکن روی همین دستگاه",
            "Human over network": "بازیکن از طریق شبکه", "Port": "درگاه",
            "Start game": "شروع بازی", "Back": "بازگشت",
            "Host address": "آدرس میزبان", "Your name (as the host set it)": "نام شما (مطابق نام میزبان)",
            "Join": "ورود", "Leave game": "ترک بازی", "UNO · Tabletop": "اونو · رومیزی",
            "Choose language": "انتخاب زبان", "Created by": "سازندگان",
            "Give every seat a different name.": "برای هر جایگاه یک نام متفاوت انتخاب کنید.",
            "Challenge": "اعتراض", "Draw 4": "کشیدن ۴ کارت", "Catch UNO": "گرفتن اونو",
            "Draw": "کشیدن کارت", "Pass": "رد کردن", "Cancel": "لغو",
            "Show my cards": "نمایش کارت‌های من", "OK": "باشه",
            "Back to menu": "بازگشت به منو", "Clockwise": "ساعت‌گرد",
        }
        return fa.get(key, key) if self.lang == "fa" else key

    def build_pages(self):
        while self.count():
            page = self.widget(0)
            self.removeWidget(page)
            page.deleteLater()
        for page in (self.menu_page(), self.new_page(), self.join_page(), self.game_page()):
            self.addWidget(page)
        self.setCurrentIndex(0)

    def set_language(self, value):
        self.lang = "fa" if value == "فارسی" else "en"
        direction = Qt.RightToLeft if self.lang == "fa" else Qt.LeftToRight
        self.setLayoutDirection(direction)
        self.build_pages()

    def reset(self):
        self.view = self.pending = self.actor = self.result = None
        self.queued_view = None
        self.wild = self.drawn = None
        self.uno = self.cover = self.revealed = self.ended = False
        self.notice = self.lobby_text = ""
        self.banners = []  # [text, color]

    # ---------- pages ----------
    def centered(self, *items):
        page, col = QWidget(), QVBoxLayout()
        page.setObjectName("appPage")
        col.setContentsMargins(34, 30, 34, 30)
        col.setSpacing(15)
        col.addStretch()
        for item in items:
            if isinstance(item, QWidget):
                col.addWidget(item)
            else:
                col.addLayout(item)
        col.addStretch()
        row = QHBoxLayout(page)
        row.addStretch()
        col.setSpacing(16)
        row.addLayout(col)
        row.addStretch()
        return page

    def menu_page(self):
        title = QLabel("UNO")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 58px; font-weight: 900; letter-spacing: 5px; color: #ffe066;")

        credits = QLabel("Amirreza Abbasi Nasab  ·  Ali Haghshenas")
        credits.setAlignment(Qt.AlignCenter)
        credits.setStyleSheet("font-size: 12px; color: rgba(224,228,255,205); padding: 4px;")

        language_label = QLabel(self.tr("Choose language"))
        language_label.setStyleSheet("color: #c6dcd2; font-size: 12px;")
        language = QComboBox()
        language.addItems(["English", "فارسی"])
        language.setCurrentIndex(1 if self.lang == "fa" else 0)
        language.currentTextChanged.connect(self.set_language)
        language_row = QHBoxLayout()
        language_row.addStretch()
        language_row.addWidget(language_label)
        language_row.addWidget(language)
        language_row.addStretch()

        return self.centered(
            title, credits, language_row,
            button(self.tr("New game"), lambda: self.setCurrentIndex(1)),
            button(self.tr("Join a game"), lambda: self.setCurrentIndex(2)),
            button(self.tr("Quit"), self.close))

    def new_page(self):
        form = QFormLayout()
        form.setContentsMargins(26, 22, 26, 22)
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(13)
        self.host_name = QLineEdit("Host")
        form.addRow(self.tr("Your name"), self.host_name)
        self.seats = []
        for i in range(2, 5):
            kind, name = QComboBox(), QLineEdit(f"Player{i}")
            kind.addItems([self.tr("Bot"), self.tr("Human on this computer"), self.tr("Human over network")])
            name.setEnabled(False)
            kind.currentIndexChanged.connect(
                lambda k, n=name: n.setEnabled(k != 0))
            row = QHBoxLayout()
            row.addWidget(kind)
            row.addWidget(name)
            form.addRow((f"جایگاه {i}" if self.lang == "fa" else f"Seat {i}"), row)
            self.seats.append((kind, name))
        self.host_port = QSpinBox(minimum=1, maximum=65535, value=5000)
        form.addRow(self.tr("Port"), self.host_port)
        return self.centered(form, button(self.tr("Start game"), self.start_game),
                             button(self.tr("Back"), lambda: self.setCurrentIndex(0)))

    def join_page(self):
        form = QFormLayout()
        form.setContentsMargins(26, 22, 26, 22)
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(15)
        self.address = QLineEdit("127.0.0.1")
        self.port = QSpinBox(minimum=1, maximum=65535, value=5000)
        self.join_name = QLineEdit()
        form.addRow(self.tr("Host address"), self.address)
        form.addRow(self.tr("Port"), self.port)
        form.addRow(self.tr("Your name (as the host set it)"), self.join_name)
        return self.centered(form, button(self.tr("Join"), self.join_game),
                             button(self.tr("Back"), lambda: self.setCurrentIndex(0)))

    def game_page(self):
        page = QWidget()
        page.setObjectName("appPage")
        self.table = Table(self)
        self.log_list = QListWidget()
        self.log_list.setWordWrap(True)
        self.log_list.setFixedWidth(270)
        self.log_list.setMinimumWidth(230)
        self.actions = QHBoxLayout()
        left = QVBoxLayout()
        left.addWidget(self.table, 1)
        left.addLayout(self.actions)
        side = QVBoxLayout()
        side.setContentsMargins(10, 12, 14, 12)
        side.setSpacing(12)
        side.addWidget(self.log_list)
        side.addWidget(button(self.tr("Leave game"), self.leave))
        row = QHBoxLayout(page)
        row.setContentsMargins(16, 14, 16, 14)
        row.setSpacing(14)
        row.addLayout(left, 1)
        row.addLayout(side)
        return page

    # ---------- starting ----------
    def start_game(self):
        names = [self.host_name.text().strip()]
        local, bots, remote = [names[0]], {}, []
        for i, (kind, edit) in enumerate(self.seats):
            k = kind.currentIndex()
            name = f"Bot{i + 1}" if k == 0 else edit.text().strip()
            names.append(name)
            if k == 0:
                bots[name] = Bot()
            elif k == 1:
                local.append(name)
            else:
                remote.append(name)
        if not all(names) or len(set(names)) != 4:
            QMessageBox.warning(self, "UNO", self.tr("Give every seat a different name."))
            return
        port = self.host_port.value()
        server = Server(names, bots)
        try:
            server.open(port)
        except OSError as e:
            QMessageBox.warning(self, "UNO", f"Can't use port {port}: {e}")
            return
        self.server = server
        threading.Thread(target=server.serve, daemon=True).start()
        info = "Starting..."
        if remote:
            info = (f"Waiting for: {', '.join(remote)}\n"
                    f"Address: {local_ip()}   Port: {port}")
        self.connect_players("127.0.0.1", port, local, info)

    def join_game(self):
        name = self.join_name.text().strip()
        if name:
            self.connect_players(self.address.text().strip(), self.port.value(),
                                 [name], "Connecting...")

    def connect_players(self, host, port, names, info):
        self.reset()
        self.lobby_text = info
        self.log_list.clear()
        self.links = [Link(host, port, n) for n in names]
        self.setCurrentIndex(3)
        self.refresh()
        for link in self.links:
            link.message.connect(lambda m, l=link: self.on_message(l, m))
            link.closed.connect(lambda l=link: self.on_closed(l))
            link.open()

    def dismiss_results(self):
        if not self.result:
            return
        if self.result.get("match_winner"):
            self.leave()
            return
        self.result = None
        if self.queued_view is not None:
            self.view = self.queued_view
            self.queued_view = None
        self.refresh()

    def leave(self):
        links, self.links = self.links, []
        for link in links:
            link.sock.abort()
            link.deleteLater()
        if self.server:
            self.server.stop()
            self.server = None
        self.reset()
        self.setCurrentIndex(0)

    def closeEvent(self, event):
        self.leave()
        event.accept()

    # ---------- messages ----------
    def log(self, text):
        self.log_list.addItem(text)
        self.log_list.scrollToBottom()

    def banner(self, text, color="#f2b701"):
        item = [text, color]
        self.banners = (self.banners + [item])[-4:]
        QTimer.singleShot(BANNER_MS, lambda: self.drop_banner(item))
        self.table.update()

    def drop_banner(self, item):
        self.banners = [b for b in self.banners if b is not item]
        self.table.update()

    def on_message(self, link, m):
        if link not in self.links:
            return
        kind = m.get("type")
        hot_seat = len(self.links) > 1
        first = next((l for l in self.links if not l.dead), None)
        if kind == "log":
            private = m["text"].startswith("You drew")
            if (private and not hot_seat) or (not private and link is first):
                self.log(m["text"])
            return
        if kind == "notice":
            if link is first:  # every link gets it, show it once
                self.banner(m["text"])
            return
        if kind == "error":
            self.notice = m["text"]
            self.log("! " + m["text"])
            self.banner(m["text"], ERROR_COLOR)
        elif kind == "drawn":
            if hot_seat:
                self.drawn = {"name": link.name, "card": m["card"],
                              "playable": m["playable"]}
        elif kind == "joined":
            link.joined = True
        elif kind == "state":
            if self.result:
                # The server may already send the next state. Hold it behind
                # the results screen until the user presses a dismissal key.
                self.queued_view = m["view"]
                return
            if self.pending:
                return
            self.view, self.revealed = m["view"], False
        elif kind in ("turn", "challenge", "color"):
            same = self.revealed and self.view and self.view["you"] == link.name
            self.actor, self.pending, self.view = link, m, m["view"]
            self.cover = hot_seat and not same
            self.uno, self.wild = False, None
        elif kind == "round_end":
            self.result, self.pending = m, None
        elif kind == "end":
            self.ended = True
        self.refresh()

    def on_closed(self, link):
        if link not in self.links or self.ended:
            return
        if not link.joined or all(l.dead for l in self.links):
            text = self.notice or "Connection closed."
            self.leave()
            QMessageBox.warning(self, "UNO", text)
            return
        if self.actor is link:
            self.pending, self.cover = None, False
        self.log(f"{link.name} disconnected.")
        self.banner(f"{link.name} disconnected.", ERROR_COLOR)
        self.refresh()

    # ---------- actions ----------
    def hidden(self):
        return len(self.links) > 1 and (self.cover or not self.revealed)

    def headline(self):
        r = self.result
        if r:
            ranking = self.view["ranking"] if self.view else []
            places = "\n".join(f"{PLACES[i]}: {n}" for i, n in enumerate(ranking))
            scores = "   ".join(f"{n}: {s}" for n, s in r["scores"].items())
            top = (f"{r['match_winner']} wins the match!" if r["match_winner"]
                   else f"{r['winner']} wins the round (+{r['points']})")
            return f"{top}\n\n{places}\n\nScores\n{scores}"
        if self.cover:
            return f"Pass the computer to {self.actor.name}"
        return self.lobby_text

    def send(self, msg):
        self.actor.send(msg)
        self.pending, self.wild, self.notice = None, None, ""
        self.refresh()

    def play(self, index, color=None):
        self.send({"type": "action", "action": "play", "index": index,
                   "color": color, "uno": self.uno})

    def clicked(self, what):
        if (self.drawn or not self.pending or self.pending["type"] != "turn"
                or self.hidden()):
            return
        if what == "deck":
            if not self.view["has_drawn"]:
                self.send({"action": "draw"})
            return
        card = self.view["hand"][what]
        if not card["playable"]:
            self.banner("You can't play that card now.", ERROR_COLOR)
            return
        if card["wild"]:
            self.wild = what
            if card["illegal_wild4"]:
                self.log("This +4 is a bluff: you can be challenged.")
                self.banner("This +4 is a bluff: you can be challenged.")
            self.refresh()
        else:
            self.play(what)

    def close_drawn(self):
        self.drawn = None
        self.refresh()

    def reveal(self):
        self.cover, self.revealed = False, True
        self.refresh()

    def toggle_uno(self):
        self.uno = not self.uno
        self.refresh()

    def cancel_wild(self):
        self.wild = None
        self.refresh()

    def color_buttons(self, fn):
        return [button(c.title(), lambda c=c: fn(c),
                       f"background: {COLORS[c]}; color: white;")
                for c in ["red", "green", "blue", "yellow"]]

    def refresh(self):
        while self.actions.count():
            item = self.actions.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        kind = self.pending["type"] if self.pending else None
        items = []
        act = lambda a: lambda: self.send({"action": a})
        if self.drawn:
            items = [button(self.tr("OK"), self.close_drawn)]
        elif self.result:
            if self.result["match_winner"]:
                items = [button(self.tr("Back to menu"), self.leave)]
        elif self.cover:
            items = [button(self.tr("Show my cards"), self.reveal)]
        elif self.wild is not None:
            items = self.color_buttons(lambda c: self.play(self.wild, c))
            items.append(button(self.tr("Cancel"), self.cancel_wild))
        elif kind == "color":
            items = self.color_buttons(
                lambda c: self.send({"action": "choose_color", "color": c}))
        elif kind == "challenge":
            self.log_once(f"{self.pending['offender']} played +4. Challenge?")
            items = [button(self.tr("Challenge"), act("challenge")),
                     button(self.tr("Draw 4"), act("accept")),
                     button(self.tr("Catch UNO"), act("catch"))]
        elif kind == "turn":
            if self.view["has_drawn"]:
                items = [button(self.tr("Pass"), act("pass"))]
            else:
                items = [button(self.tr("Draw"), act("draw")),
                         button(self.tr("Catch UNO"), act("catch"))]
            if len(self.view["hand"]) == 2:
                items.append(button("UNO! ✓" if self.uno else "UNO!", self.toggle_uno))
        self.actions.addStretch()
        for item in items:
            self.actions.addWidget(item)
        self.actions.addStretch()
        self.table.update()

    def log_once(self, text):
        last = self.log_list.item(self.log_list.count() - 1)
        if not last or last.text() != text:
            self.log(text)


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    window = Window()
    window.resize(1180, 760)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()