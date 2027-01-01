import json
import queue
import socket
import threading
import time

from uno.match import Match
from uno.bot import Bot
from main import setup_seats, ask_int

ROUND_PAUSE = 6  # seconds the round result stays on screen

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

    def start(self):
        threading.Thread(target=self._read_loop, daemon=True).start()

    def _read_loop(self):
        try:
            for line in self.reader:
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                if isinstance(msg, dict):
                    self.inbox.put(msg)
        except (OSError, ValueError):
            pass
        finally:
            self.close()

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
    def __init__(self, names, bots):
        self.names = names
        self.bots = bots          # {username: Bot}
        self.conns = {}           # {username: Conn} for the human seats
        self.game = None
        for bot in self.bots.values():
            bot.say = self.log    # bot messages go to every screen
        self.srv = None
        self.stopped = False

    # ---------- output ----------
    def log(self, text):
        print(text)
        for conn in self.conns.values():
            conn.send({"type": "log", "text": text})

    def flush_events(self):
        # short messages that the UI shows in the middle of the table
        events, self.game.events = self.game.events, []
        for text in events:
            for conn in self.conns.values():
                conn.send({"type": "notice", "text": text})

    def view(self, p):
        g = self.game
        s = g.state_for(p)
        s["you"] = p.username
        s["has_drawn"] = g.has_drawn
        s["hand"] = [{
            "text": str(c),
            "wild": c.color is None,
            "playable": g.playable(c) and (not g.has_drawn or c is g.drawn_card),
            "illegal_wild4": c.value == "wild4" and not g.wild4_is_legal(p),
        } for c in p.hand]
        s["seats"] = self.names
        return s

    # ---------- lobby ----------
    def _connected(self):
        return sum(conn.alive for conn in self.conns.values())

    def push(self):
        self.flush_events()
        for p in self.game.players:
            if p.username in self.conns and p.username not in self.bots:
                self.conns[p.username].send({"type": "state", "view": self.view(p)})

    def stop(self):
        self.stopped = True
        for conn in list(self.conns.values()):
            conn.close()

    def open(self, port):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            srv.bind(("0.0.0.0", port))
            srv.listen()
        except OSError:
            srv.close()
            raise
        srv.settimeout(0.5)  # lets stop() interrupt the lobby
        self.srv = srv

    def lobby(self):
        expected = [n for n in self.names if n not in self.bots]
        while self._connected() < len(expected) and not self.stopped:
            try:
                sock, _ = self.srv.accept()
            except socket.timeout:
                continue
            conn = Conn(sock)
            name = self._handshake(conn, expected)
            if name is None:
                conn.close()
                continue
            self.conns[name] = conn
            conn.send({"type": "joined", "name": name})
            conn.start()
            self.log(f"{name} joined ({self._connected()}/{len(expected)})")
        self.srv.close()
        if self.stopped:
            return False
        self.log("Everybody is here, the game starts!")
        return True

    def serve(self):
        if self.lobby():
            self.run()

    def wait_for_players(self, port):
        self.open(port)
        print(f"\nServer address: {local_ip()}   port: {port}")
        print("Humans join with: "
            + ", ".join(n for n in self.names if n not in self.bots))
        self.lobby()

    def _handshake(self, conn, expected):
        conn.sock.settimeout(10)
        try:
            msg = json.loads(conn.reader.readline())
            conn.sock.settimeout(None)
        except (OSError, ValueError):
            return None
        if not isinstance(msg, dict):
            return None
        name = str(msg.get("name", "")).strip()
        if msg.get("type") != "join" or name not in expected:
            conn.send({"type": "error",
                       "text": "Unknown name. Use one of: " + ", ".join(expected)})
            return None
        if name in self.conns and self.conns[name].alive:
            conn.send({"type": "error", "text": "That name already joined"})
            return None
        return name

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
                    conn.send({"type": "log", "text": f"You drew: {card}"})
                    playable = card is not None and g.playable(card)
                    if card is not None:
                        conn.send({"type": "drawn", "card": str(card),
                                   "playable": playable})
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
            time.sleep(0.6)  # so the humans can follow what the bots do
            return
        try:
            self.human_turn(p, self.conns[name])
        except Disconnected:
            self.takeover(name)
            self.bots[name].take_turn(self.game, p)  # finish the unfinished turn

    def turn(self, p):
        self._turn(p)
        self.push()

    # ---------- rounds ----------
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
        match = Match(self.names)
        while match.winner is None and not self.stopped:
            self.game = match.new_round()
            self.log("\n" + "#" * 40)
            self.log(f"Round {match.rounds_played}")
            self.play_round()
            if self.stopped:
                return
            points = match.finish_round()
            self.log(f"{self.game.winner.username} wins the round and scores {points} points!")
            self.show_scores(match)
            for conn in self.conns.values():
                conn.send({"type": "round_end", "winner": self.game.winner.username,
                    "points": points, "scores": match.scores,
                    "match_winner": match.winner})
            if match.winner is None:
                time.sleep(ROUND_PAUSE)
        self.log(f"{match.winner} wins the match!")
        for conn in self.conns.values():
            conn.send({"type": "end"})
            conn.close()

    def show_scores(self, match):
        self.log(f"Scores (first to {match.target} wins):")
        for name, score in sorted(match.scores.items(), key=lambda kv: -kv[1]):
            self.log(f"  {name}: {score}")

def main():
    names, bots = setup_seats()
    port = ask_int("Port (Enter = 5000): ", 1, 65535, 5000)
    server = Server(names, bots)
    server.wait_for_players(port)
    server.run()


if __name__ == "__main__":
    main()