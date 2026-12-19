import random
from uno.game import Game
from uno.deck import COLORS


def best_color(hand):
    # the bot picks the color it holds the most
    counts = {c: 0 for c in COLORS}
    for card in hand:
        if card.color:
            counts[card.color] += 1
    return max(counts, key=counts.get)


def bot_turn(game, p):
    def try_play():
        for i, card in enumerate(p.hand):
            if game.has_drawn and card is not game.drawn_card:
                continue
            if game.playable(card):
                if len(p.hand) == 2:
                    game.call_uno(p)
                color = best_color(p.hand) if card.color is None else None
                game.play(p, i, color)
                msg = f"{p.username} plays {card}"
                if card.color is None:
                    msg += f" -> color is now {game.current_color}"
                print(msg)
                return True
        return False

    if try_play():
        return
    game.draw(p)
    print(f"{p.username} draws a card")
    if not try_play():
        game.pass_turn(p)


def show(game, p):
    s = game.state_for(p)
    print("\n" + "-" * 40)
    print("Others: " + ", ".join(f"{n}: {c} cards" for n, c in s["others"].items()))
    print(f"Top card: {s['top']}   |   Current color: {s['color']}")
    print("Direction: " + ("clockwise" if s["direction"] == 1 else "counter-clockwise"))
    print("Your hand:")
    for i, card in enumerate(p.hand):
        ok = game.playable(card) and (not game.has_drawn or card is game.drawn_card)
        print(f"  {i}: {card}" + ("   <- playable" if ok else ""))


def ask_color():
    while True:
        c = input("Choose a color (red/green/blue/yellow): ").strip().lower()
        if c in COLORS:
            return c
        print("Invalid color.")


def human_turn(game, p):
    while True:
        show(game, p)
        if game.has_drawn:
            prompt = "Pick card number (p = pass): "
        else:
            prompt = "Pick card number (d = draw): "
        choice = input(prompt).strip().lower()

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
            continue

        if choice == "p":
            try:
                game.pass_turn(p)
                return
            except ValueError as e:
                print(e)
                continue

        if not (choice.isdigit() and int(choice) < len(p.hand)):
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


def main():
    name = input("Your name: ").strip() or "You"
    seat = input("Your seat (1-4, Enter = 1): ").strip()
    seat = int(seat) - 1 if seat in ("1", "2", "3", "4") else 0

    bots = iter(["Bot1", "Bot2", "Bot3"])
    names = [name if i == seat else next(bots) for i in range(4)]
    game = Game(names)
    human = game.players[seat]

    print(f"\nStart! Top card: {game.discard.get_top()}")
    while game.winner is None:
        p = game.players[game.turn]
        if p is human:
            human_turn(game, p)
        else:
            bot_turn(game, p)
    print("\n" + "=" * 40)
    print("You win!" if game.winner is human else f"{game.winner.username} wins!")


if __name__ == "__main__":
    main()