import json
import queue
import socket
import threading

COLORS = ["red", "green", "blue", "yellow"]


def send(sock, msg):
    sock.sendall((json.dumps(msg) + "\n").encode("utf-8"))


def receive(sock, incoming):
    # runs in its own thread: prints messages right away, queues the requests
    try:
        for line in sock.makefile("r", encoding="utf-8"):
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            kind = msg.get("type")
            if kind in ("log", "notice"):
                print(msg["text"])
            elif kind == "error":
                print("!! " + msg["text"])
            else:
                incoming.put(msg)
    except (OSError, ValueError):
        pass
    finally:
        incoming.put({"type": "closed"})


def ask_color():
    while True:
        c = input("Choose a color (red/green/blue/yellow): ").strip().lower()
        if c in COLORS:
            return c
        print("Invalid color.")


def ask_port():
    while True:
        text = input("Port (Enter = 5000): ").strip()
        if text == "":
            return 5000
        if text.isdecimal() and 1 <= int(text) <= 65535:
            return int(text)
        print("Please enter a number from 1 to 65535.")


def show_hand(view):
    print(f"Your hand ({view['you']}):")
    for i, card in enumerate(view["hand"]):
        print(f"  {i}: {card['text']}")


def show(view):
    print("\n" + "-" * 40)
    print("Others: " + ", ".join(f"{n}: {c} cards" for n, c in view["others"].items()))
    print(f"Top card: {view['top']}   |   Current color: {view['color']}")
    print("Direction: " + ("clockwise" if view["direction"] == 1 else "counter-clockwise"))
    print(f"Your hand ({view['you']}):")
    for i, card in enumerate(view["hand"]):
        note = ""
        if card["playable"]:
            note = "   <- playable"
            if card["illegal_wild4"]:
                note += f" (illegal: you hold a {view['color']} card, others can challenge)"
        print(f"  {i}: {card['text']}{note}")


def do_turn(sock, view):
    show(view)
    hand = view["hand"]
    drawn = view["has_drawn"]
    if drawn:
        prompt = "Pick card number (p = pass): "
    else:
        prompt = "Pick card number (d = draw, c = catch UNO): "
    while True:
        choice = input(prompt).strip().lower()
        if choice == "c" and not drawn:
            send(sock, {"action": "catch"})
            return
        if choice == "d":
            send(sock, {"action": "draw"})
            return
        if choice == "p":
            send(sock, {"action": "pass"})
            return
        if choice.isdecimal() and int(choice) < len(hand):
            i = int(choice)
            card = hand[i]
            if not card["playable"]:
                print("You can't play that card now.")
                continue
            color = ask_color() if card["wild"] else None
            uno = len(hand) == 2 and input("Say UNO? (y/n): ").strip().lower() == "y"
            send(sock, {"action": "play", "index": i, "color": color, "uno": uno})
            return
        print("Invalid choice.")


def do_challenge(sock, msg):
    print("\n" + "-" * 40)
    print(f"{msg['offender']} played Wild Draw Four (color is now {msg['color']}).")
    show_hand(msg["view"])
    while True:
        choice = input("Challenge it? (y = challenge, n = just draw 4, c = catch UNO): ").strip().lower()
        actions = {"y": "challenge", "n": "accept", "c": "catch"}
        if choice in actions:
            send(sock, {"action": actions[choice]})
            return
        print("Invalid choice.")


def do_color(sock, view):
    print()
    show_hand(view)
    send(sock, {"action": "choose_color", "color": ask_color()})


def main():
    host = input("Host address (Enter = 127.0.0.1): ").strip() or "127.0.0.1"
    port = ask_port()
    name = input("Your name : ").strip()

    try:
        sock = socket.create_connection((host, port), timeout=10)
    except OSError as e:
        print(f"Can't connect: {e}")
        return
    sock.settimeout(None)

    incoming = queue.Queue()
    threading.Thread(target=receive, args=(sock, incoming), daemon=True).start()
    send(sock, {"type": "join", "name": name})

    try:
        while True:
            msg = incoming.get()
            kind = msg.get("type")
            if kind == "joined":
                print(f"Joined as {msg['name']}. Waiting for the other players...")
                send(sock, {"action": "ready"})
            elif kind == "turn":
                do_turn(sock, msg["view"])
            elif kind == "challenge":
                do_challenge(sock, msg)
            elif kind == "color":
                do_color(sock, msg["view"])
            elif kind == "round_end" and msg["match_winner"]:
                print("\nThe match is over.")
                break
            elif kind == "closed":
                print("Connection closed.")
                break
    except OSError:
        print("Connection lost.")
    except (KeyboardInterrupt, EOFError):
        print("\nLeaving the game (a bot will take your seat).")
    finally:
        sock.close()


if __name__ == "__main__":
    main()