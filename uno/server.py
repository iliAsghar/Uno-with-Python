import json
import queue
import secrets
import socket
import threading
import time

from uno.match import Match
from uno.bot import Bot

ROUND_PAUSE = 6   # seconds the round result stays on screen
BOT_DELAY = 1.1   # seconds between bot turns, so the animations can be followed

class Disconnected(Exception):
    pass


def keep_alive(sock):
    # there is no turn time limit, so let TCP find connections that died silently
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        if hasattr(socket, "SIO_KEEPALIVE_VALS"):  # Windows (milliseconds)
            sock.ioctl(socket.SIO_KEEPALIVE_VALS, (1, 30_000, 5_000))
        else:
            for opt, value in (("TCP_KEEPIDLE", 30), ("TCP_KEEPINTVL", 5),
                               ("TCP_KEEPCNT", 4)):
                if hasattr(socket, opt):
                    sock.setsockopt(socket.IPPROTO_TCP, getattr(socket, opt), value)
    except OSError:
        pass


class Conn:
    # one connected client: a reader thread fills the inbox with its messages
    def __init__(self, sock):
        self.sock = sock
        keep_alive(sock)
        self.reader = sock.makefile("r", encoding="utf-8")
        self.inbox = queue.Queue()
        self.alive = True
        self.name = None
        self.on_lost = None
        self._lock = threading.Lock()

    def send(self, msg):
        if not self.alive:
            return
        data = (json.dumps(msg) + "\n").encode("utf-8")
        try:
            with self._lock:
                self.sock.sendall(data)
        except OSError:
            self.close()
            if self.on_lost:
                self.on_lost(self)

    def close(self):
        if self.alive:
            self.alive = False
            self.inbox.put(None)  # wakes up anyone waiting for a move
        try:
            self.sock.shutdown(socket.SHUT_RDWR)  # makes sure the client notices
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass

    def start(self, on_message, on_lost):
        self.on_message, self.on_lost = on_message, on_lost
        threading.Thread(target=self._read_loop, daemon=True).start()

    def _read_loop(self):
        try:
            for line in self.reader:
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                if isinstance(msg, dict):
                    self.on_message(self, msg)
        except (OSError, ValueError):
            pass
        finally:
            self.close()
            if self.on_lost:
                self.on_lost(self)

    def recv(self):
        # waits as long as the player needs; raises Disconnected if the client is gone
        while True:
            try:
                msg = self.inbox.get(timeout=1)  # short waits keep Ctrl+C working
            except queue.Empty:
                continue
            if msg is None:
                raise Disconnected
            return msg


def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))  # no packet is sent, this only picks the network card
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


class Server:
    # 4 seats; each is None or {"kind": "human"/"bot", "name", "conn", "ready"}
    def __init__(self):
        self.seats = [None] * 4
        self.spectators = []
        self.conns, self.bots = {}, {}  # of the running match
        self.game = None
        self.in_game = self.stopped = False
        self.round = 0
        self.token = secrets.token_hex(8)  # whoever joins with it is the host
        self.host = None
        self.lock = threading.RLock()
        self.start_event = threading.Event()
        self.srv = None

    # ---------- network ----------
    def open(self, port):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            srv.bind(("0.0.0.0", port))
            srv.listen()
        except OSError:
            srv.close()
            raise
        srv.settimeout(0.5)
        self.srv = srv

    def _accept(self):
        while not self.stopped:
            try:
                sock, _ = self.srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._welcome, args=(sock,), daemon=True).start()
        self.srv.close()

    def _welcome(self, sock):
        conn = Conn(sock)
        try:
            sock.settimeout(10)
            msg = json.loads(conn.reader.readline())
            sock.settimeout(None)
            name = str(msg.get("name", "")).strip()[:16] or "Player"
        except (OSError, ValueError, AttributeError):
            conn.close()
            return
        with self.lock:
            conn.name = self._unique(name)
            if msg.get("token") == self.token:
                self.host = conn
            free = None if self.in_game else next(
                (i for i, s in enumerate(self.seats) if s is None), None)
            if free is None:
                self.spectators.append(conn)
            else:
                self.seats[free] = {"kind": "human", "name": conn.name,
                                    "conn": conn, "ready": False}
            conn.send({"type": "joined", "name": conn.name, "host": conn is self.host})
            self.send_lobby()
            if self.in_game and self.game:
                conn.send({"type": "state", "view": self.view(None)})
        conn.start(self._message, self._lost)

    def _unique(self, name):
        taken = {s["name"] for s in self.seats if s}
        taken |= {c.name for c in self.spectators} | set(self.conns)
        new, n = name, 2
        while new in taken:
            new, n = f"{name}{n}", n + 1
        return new

    def _everyone(self):
        seated = [s["conn"] for s in self.seats if s and s["conn"]]
        return list({*seated, *self.spectators, *self.conns.values()})

    def send_lobby(self):
        seats = [s and {k: s[k] for k in ("kind", "name", "ready")} for s in self.seats]
        for c in self._everyone():
            c.send({"type": "lobby", "seats": seats, "in_game": self.in_game,
                    "spectators": [x.name for x in self.spectators if x.alive],
                    "you": c.name, "host": c is self.host})

    def _message(self, conn, msg):
        if msg.get("action") in ("ready", "add_bot", "remove", "sit", "start"):
            with self.lock:
                if not self.in_game:
                    self._lobby_action(conn, msg)
                    self.send_lobby()
        else:
            conn.inbox.put(msg)

    def _lobby_action(self, conn, msg):
        act, i = msg["action"], msg.get("seat")
        valid = type(i) is int and 0 <= i < 4
        mine = next((k for k, s in enumerate(self.seats) if s and s["conn"] is conn), None)
        if act == "ready" and mine is not None:
            self.seats[mine]["ready"] = not self.seats[mine]["ready"]
        elif act == "sit" and valid and mine is None and self.seats[i] is None:
            self.spectators.remove(conn)
            self.seats[i] = {"kind": "human", "name": conn.name, "conn": conn, "ready": False}
        elif conn is not self.host:
            return
        elif act == "add_bot" and valid and self.seats[i] is None:
            n = 1
            while any(s and s["name"] == f"Bot{n}" for s in self.seats):
                n += 1
            self.seats[i] = {"kind": "bot", "name": self._unique(f"Bot{n}"),
                             "conn": None, "ready": True}
        elif act == "remove" and valid and self.seats[i]:
            old = self.seats[i]["conn"]
            if old is not self.host:
                self.seats[i] = None
                if old:
                    self.spectators.append(old)
        elif act == "start" and self.can_start():
            self.in_game = True
            self.start_event.set()

    def can_start(self):
        # the host does not need to press ready
        return all(s and (s["ready"] or s["conn"] is self.host) for s in self.seats)

    def _lost(self, conn):
        with self.lock:
            if conn in self.spectators:
                self.spectators.remove(conn)
            if not self.in_game:
                self.seats = [None if s and s["conn"] is conn else s for s in self.seats]
            if conn is self.host:
                self.stop()
            elif not self.stopped:
                self.send_lobby()

    def stop(self):
        self.stopped = True
        self.start_event.set()
        for conn in self._everyone():
            conn.close()

    def serve(self):
        threading.Thread(target=self._accept, daemon=True).start()
        while not self.stopped:
            self.start_event.wait()
            self.start_event.clear()
            if not self.stopped:
                self.run()

    # ---------- output ----------
    def log(self, text):
        print(text)
        for conn in self._everyone():
            conn.send({"type": "log", "text": text})

    def flush_events(self):
        events, self.game.events = self.game.events, []
        for text in events:
            for conn in self._everyone():
                conn.send({"type": "notice", "text": text})

    def view(self, p):
        # p is None for spectators: they see no cards
        g = self.game
        s = g.state_for(p or g.players[0])
        s["counts"] = {q.username: len(q.hand) for q in g.players}
        s["you"] = p.username if p else None
        s["has_drawn"] = g.has_drawn
        s["round"] = self.round
        s["seats"] = [q.username for q in g.players]
        s["hand"] = [] if p is None else [{
            "text": str(c),
            "wild": c.color is None,
            "playable": g.playable(c) and (not g.has_drawn or c is g.drawn_card),
            "illegal_wild4": c.value == "wild4" and not g.wild4_is_legal(p),
        } for c in p.hand]
        return s

    def push(self):
        self.flush_events()
        players = {p.username: p for p in self.game.players}
        for conn in self._everyone():
            p = players.get(conn.name) if self.conns.get(conn.name) is conn else None
            conn.send({"type": "state", "view": self.view(p)})

    # ---------- disconnects ----------
    def takeover(self, name):
        if name in self.bots:
            return
        self.bots[name] = Bot(say=self.log)
        self.conns[name].close()
        self.log(f"{name} disconnected, a bot takes over.")

    def _gone(self, name):
        return name not in self.bots and not self.conns[name].alive

    # ---------- turns ----------
    def try_catch(self, p, conn):
        try:
            target = self.game.catch_uno(p)
        except ValueError as e:
            conn.send({"type": "error", "text": str(e)})
            return
        self.log(f"{p.username} caught {target.username}! They draw 2 cards.")
        self.flush_events()

    def human_turn(self, p, conn):
        g = self.game
        name = p.username

        if g.pending_wild4 is not None:
            offender = g.pending_wild4[0]
            while True:
                conn.send({"type": "challenge", "offender": offender.username,
                           "color": g.current_color, "view": self.view(p)})
                act = conn.recv().get("action")
                if act == "catch":
                    self.try_catch(p, conn)
                elif act == "accept":
                    g.accept_draw4(p)
                    self.log(f"{name} draws 4 cards and loses the turn")
                    return
                elif act == "challenge":
                    self.log(f"{name} challenges {offender.username}!")
                    if g.challenge(p):
                        self.log(f"The challenge works! {offender.username} "
                                 f"was bluffing and draws 4 cards")
                        break  # the challenger keeps the turn
                    self.log(f"The challenge fails! {name} draws 6 cards and loses the turn")
                    return
                else:
                    conn.send({"type": "error", "text": "Invalid choice."})

        while True:
            self.flush_events()
            conn.send({"type": "turn", "view": self.view(p)})
            msg = conn.recv()
            act = msg.get("action")
            try:
                if act == "catch" and not g.has_drawn:
                    self.try_catch(p, conn)
                elif act == "draw":
                    g.draw(p)
                    card = g.drawn_card
                    self.log(f"{name} draws a card")
                    self.push()
                    conn.send({"type": "log", "text": f"You drew: {card}"})
                    playable = card is not None and g.playable(card)
                    if not playable:
                        conn.send({"type": "log",
                                   "text": "You can't play it, turn passes."})
                        g.pass_turn(p)
                        return
                    conn.send({"type": "log",
                               "text": "You can play it right away (or pass)."})
                elif act == "pass":
                    g.pass_turn(p)
                    self.log(f"{name} passes")
                    return
                elif act == "play":
                    self._play(p, msg)
                    return
                else:
                    raise ValueError("Invalid choice.")
            except ValueError as e:
                conn.send({"type": "error", "text": str(e)})

    def _play(self, p, msg):
        g = self.game
        i = msg.get("index")
        if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < len(p.hand):
            raise ValueError("Invalid card number")
        card = p.hand[i]
        said_uno = bool(msg.get("uno")) and len(p.hand) == 2
        previous = p.called_uno
        if said_uno:
            g.call_uno(p)
        try:
            g.play(p, i, msg.get("color"))
        except ValueError:
            p.called_uno = previous  # a rejected move must not leave a free UNO
            raise
        text = f"{p.username} plays {card}"
        if card.color is None:
            text += f" -> color is now {g.current_color}"
        self.log(text)
        if said_uno:
            self.log(f"{p.username} says UNO!")

    def _turn(self, p):
        name = p.username
        if self._gone(name):
            self.takeover(name)
        if name in self.bots:
            self.bots[name].take_turn(self.game, p)
            time.sleep(BOT_DELAY)  # so the humans can follow what the bots do
            return
        try:
            self.human_turn(p, self.conns[name])
        except Disconnected:
            self.takeover(name)
            self.bots[name].take_turn(self.game, p)  # finish the unfinished turn

    def turn(self, p):
        self._turn(p)
        self.push()

    def announce_start(self):
        g = self.game
        self.log(f"Top card: {g.discard.get_top()}")
        target = g.first_target.username if g.first_target else None
        if g.first_effect == "skip":
            self.log(f"First card is Skip: {target} is skipped.")
        elif g.first_effect == "reverse":
            self.log("First card is Reverse: the direction is reversed.")
        elif g.first_effect == "draw2":
            self.log(f"First card is Draw Two: {target} draws 2 cards and is skipped.")
        elif g.first_effect == "wild":
            self.log(f"First card is Wild: {target} chooses the color.")
        self.log(f"{g.players[g.turn].username} starts.")

    def first_color(self, p):
        g = self.game
        name = p.username
        if self._gone(name):
            self.takeover(name)
        if name not in self.bots:
            conn = self.conns[name]
            try:
                while True:
                    conn.send({"type": "color", "view": self.view(p)})
                    msg = conn.recv()
                    try:
                        if msg.get("action") != "choose_color":
                            raise ValueError("Choose a color first")
                        g.choose_color(p, msg.get("color"))
                        self.log(f"{name} chooses {g.current_color}")
                        return
                    except ValueError as e:
                        conn.send({"type": "error", "text": str(e)})
            except Disconnected:
                self.takeover(name)
        g.choose_color(p, self.bots[name].choose_color(p.hand))
        self.log(f"{name} chooses {g.current_color}")

    def play_round(self):
        g = self.game
        self.announce_start()
        self.push()
        if g.awaiting_color:
            self.first_color(g.first_target)
        while g.winner is None and not self.stopped:
            self.turn(g.players[g.turn])

    def run(self):
        with self.lock:
            names = [s["name"] for s in self.seats]
            self.conns = {s["name"]: s["conn"] for s in self.seats if s["conn"]}
            self.bots = {s["name"]: Bot(say=self.log) for s in self.seats if not s["conn"]}
        match = Match(names)
        while match.winner is None and not self.stopped:
            self.game, self.round = match.new_round(), match.rounds_played
            self.log(f"--- Round {self.round} ---")
            self.play_round()
            if self.stopped:
                return
            points = match.finish_round()
            winner = self.game.winner.username
            self.log(f"{winner} wins the round and scores {points} points!")
            for conn in self._everyone():
                conn.send({"type": "round_end", "winner": winner, "points": points,
                           "scores": match.scores, "match_winner": match.winner,
                           "ranking": [p.username for p in self.game.ranking]})
            if match.winner is None:
                time.sleep(ROUND_PAUSE)
        with self.lock:  # back to the lobby
            self.in_game, self.game, self.conns, self.bots = False, None, {}, {}
            self.seats = [s if s and (s["conn"] is None or s["conn"].alive) else None
                          for s in self.seats]
            for s in self.seats:
                if s:
                    s["ready"] = s["kind"] == "bot"
            self.send_lobby()


def main():
    # headless host: bots fill the seats you ask for, starts when 4 are ready
    port = int(input("Port (Enter = 5000): ") or 5000)
    bots = max(0, min(4, int(input("Bots (0-4, Enter = 0): ") or 0)))
    server = Server()
    for i in range(bots):
        server.seats[i] = {"kind": "bot", "name": f"Bot{i + 1}", "conn": None, "ready": True}
    server.open(port)
    print(f"Server address: {local_ip()}   port: {port}")

    def auto_start():
        while not server.stopped:
            with server.lock:
                if not server.in_game and server.can_start() and any(
                        s["conn"] for s in server.seats):
                    server.in_game = True
                    server.start_event.set()
            time.sleep(1)

    threading.Thread(target=auto_start, daemon=True).start()
    try:
        server.serve()
    except KeyboardInterrupt:
        server.stop()


if __name__ == "__main__":
    main()