from uno.match import Match
from uno.deck import COLORS
from uno.bot import Bot


def show(game, p):
    s = game.state_for(p)
    print("\n" + "-" * 40)
    print("Others: " + ", ".join(f"{n}: {c} cards" for n, c in s["others"].items()))
    print(f"Top card: {s['top']}   |   Current color: {s['color']}")
    print("Direction: " + ("clockwise" if s["direction"] == 1 else "counter-clockwise"))
    print(f"Your hand ({p.username}):")
    for i, card in enumerate(p.hand):
        ok = game.playable(card) and (not game.has_drawn or card is game.drawn_card)
        note = ""
        if ok:
            note = "   <- playable"
            if card.value == "wild4" and not game.wild4_is_legal(p):
                note += f" (illegal: you hold a {game.current_color} card, others can challenge)"
        print(f"  {i}: {card}{note}")


def show_hand(p):
    print(f"Your hand ({p.username}):")
    for i, card in enumerate(p.hand):
        print(f"  {i}: {card}")


def ask_color():
    while True:
        c = input("Choose a color (red/green/blue/yellow): ").strip().lower()
        if c in COLORS:
            return c
        print("Invalid color.")


def try_catch(game, p):
    try:
        target = game.catch_uno(p)
    except ValueError as e:
        print(e)
        return
    print(f"{p.username} caught {target.username}! They draw 2 cards.")


def resolve_wild4(game, p):
    # returns True if the turn is over after the decision
    offender = game.pending_wild4[0]
    print("\n" + "-" * 40)
    print(f"{offender.username} played Wild Draw Four (color is now {game.current_color}).")
    show_hand(p)
    while True:
        choice = input("Challenge it? (y = challenge, n = just draw 4, c = catch UNO): ").strip().lower()
        if choice == "c":
            try_catch(game, p)
        elif choice == "n":
            game.accept_draw4(p)
            print("You draw 4 cards and lose the turn.")
            return True
        elif choice == "y":
            if game.challenge(p):
                print(f"The challenge works! {offender.username} was bluffing and draws 4 cards.")
                return False
            print("The challenge fails! You draw 6 cards and lose the turn.")
            return True
        else:
            print("Invalid choice.")


def human_turn(game, p):
    if game.pending_wild4 is not None:
        if resolve_wild4(game, p):
            return

    while True:
        show(game, p)
        if game.has_drawn:
            prompt = "Pick card number (p = pass): "
        else:
            prompt = "Pick card number (d = draw, c = catch UNO): "
        choice = input(prompt).strip().lower()

        if choice == "c" and not game.has_drawn:
            try_catch(game, p)
            continue

        if choice == "d":
            try:
                game.draw(p)
            except ValueError as e:
                print(e)
                continue
            print(f"You drew: {game.drawn_card}")
            if game.drawn_card is None or not game.playable(game.drawn_card):
                print("You can't play it, turn passes.")
                game.pass_turn(p)
                return
            print("You can play it right away (or pass).")
            continue

        if choice == "p":
            try:
                game.pass_turn(p)
                return
            except ValueError as e:
                print(e)
                continue

        if not (choice.isdecimal() and int(choice) < len(p.hand)):
            print("Invalid choice.")
            continue

        i = int(choice)
        card = p.hand[i]
        if game.has_drawn and card is not game.drawn_card:
            print("You can only play the card you just drew.")
            continue
        if not game.playable(card):
            print("That card doesn't match.")
            continue

        color = ask_color() if card.color is None else None
        if len(p.hand) == 2:
            if input("Say UNO? (y/n): ").strip().lower() == "y":
                game.call_uno(p)
        game.play(p, i, color)
        print(f"You play {card}")
        return


def announce_start(game):
    print(f"\nTop card: {game.discard.get_top()}")
    effect = game.first_effect
    target = game.first_target.username if game.first_target else None
    if effect == "skip":
        print(f"First card is Skip: {target} is skipped.")
    elif effect == "reverse":
        print("First card is Reverse: the direction is reversed.")
    elif effect == "draw2":
        print(f"First card is Draw Two: {target} draws 2 cards and is skipped.")
    elif effect == "wild":
        print(f"First card is Wild: {target} chooses the color.")
    print(f"{game.players[game.turn].username} starts.")


def play_round(game, bots):
    # bots: {username: Bot}; every player not in it is a human
    hot_seat = len(game.players) - len(bots) > 1
    ready = None  # the human who is already at the keyboard

    def human_ready(p):
        nonlocal ready
        if hot_seat and ready is not p:
            input(f"\n>>> {p.username}, it's your turn. Press Enter when only you are looking at the screen...")
        ready = p

    announce_start(game)
    if game.awaiting_color:
        p = game.first_target
        if p.username in bots:
            color = bots[p.username].choose_color(p.hand)
        else:
            human_ready(p)
            show_hand(p)
            color = ask_color()
        game.choose_color(p, color)
        print(f"{p.username} chooses {color}")

    while game.winner is None:
        p = game.players[game.turn]
        if p.username in bots:
            bots[p.username].take_turn(game, p)
        else:
            human_ready(p)
            human_turn(game, p)
            if hot_seat:
                input("Press Enter to hide your hand...")
                print("\n" * 50)  # hide this hand from the next player
                ready = None


def show_scores(match):
    print(f"Scores (first to {match.target} wins):")
    for name, score in sorted(match.scores.items(), key=lambda kv: -kv[1]):
        print(f"  {name}: {score}")


def unique(name, taken):
    while name in taken:
        name += "_"
    return name


def ask_int(prompt, low, high, default):
    # keeps asking until the answer is a whole number between low and high
    while True:
        text = input(prompt).strip()
        if text == "":
            return default
        if text.isdecimal() and low <= int(text) <= high:
            return int(text)
        print(f"Please enter a number from {low} to {high}.")


def setup_seats():
    # returns (names by seat, {bot name: Bot}); the host is always human
    # any mix works: 1-4 humans, the other seats are bots
    host = input("Your name (you are the host): ").strip() or "You"
    humans = ask_int("How many humans in total, including you? (1-4, Enter = 1): ", 1, 4, 1)
    seat = ask_int("Your seat (1-4, Enter = 1): ", 1, 4, 1) - 1

    names = [None] * 4
    names[seat] = host
    taken = {host}
    is_bot = [False] * 4

    humans_left = humans - 1                  # humans still to place besides the host
    seats_left = [i for i in range(4) if i != seat]

    for n, i in enumerate(seats_left):
        remaining = len(seats_left) - n       # seats not decided yet, including this one
        if humans_left == 0:
            human = False                     # all humans are placed, the rest are bots
        elif humans_left == remaining:
            human = True                      # every remaining seat must be human
        else:
            kind = input(f"Seat {i + 1}: human or bot? (h/b, Enter = b): ").strip().lower()
            human = kind == "h"

        if human:
            name = input(f"Name for seat {i + 1}: ").strip() or f"Player{i + 1}"
            name = unique(name, taken)
            names[i] = name
            taken.add(name)
            humans_left -= 1
        else:
            is_bot[i] = True

    bots = {}
    count = 0
    for i in range(4):
        if is_bot[i]:
            count += 1
            name = unique(f"Bot{count}", taken)
            names[i] = name
            taken.add(name)
            bots[name] = Bot()
    return names, bots


def main():
    names, bots = setup_seats()
    match = Match(names)

    while match.winner is None:
        game = match.new_round()
        print("\n" + "#" * 40)
        print(f"Round {match.rounds_played}")
        play_round(game, bots)

        points = match.finish_round()
        print("\n" + "=" * 40)
        print(f"{game.winner.username} wins the round and scores {points} points!")
        show_scores(match)

    print("\n" + "=" * 40)
    print(f"{match.winner} wins the match!")


if __name__ == "__main__":
    main()