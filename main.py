import random
from uno.match import Match
from uno.deck import COLORS

# bot behaviour (tweak these if you want)
BOT_UNO_CHANCE = 0.85        # sometimes the bot forgets to say UNO
BOT_CATCH_CHANCE = 0.7       # chance that a bot notices a forgotten UNO
BOT_CHALLENGE_CHANCE = 0.3   # chance that a bot challenges a Wild Draw Four
BOT_BLUFF_CHANCE = 0.15      # chance that a bot plays Wild Draw Four illegally


def best_color(hand):
    # the bot picks the color it holds the most
    counts = {c: 0 for c in COLORS}
    for card in hand:
        if card.color:
            counts[card.color] += 1
    return max(counts, key=counts.get)


def bot_turn(game, p):
    # 1) maybe catch the last player if they forgot to say UNO
    if game.uno_target is not None and game.uno_target is not p:
        if random.random() < BOT_CATCH_CHANCE:
            try:
                target = game.catch_uno(p)
                print(f"{p.username} catches {target.username}: no UNO! (+2 cards)")
            except ValueError:
                pass

    # 2) a Wild Draw Four was played against this bot
    if game.pending_wild4 is not None:
        offender = game.pending_wild4[0]
        if random.random() < BOT_CHALLENGE_CHANCE:
            print(f"{p.username} challenges {offender.username}!")
            if game.challenge(p):
                print(f"The challenge works! {offender.username} was bluffing and draws 4 cards")
            else:
                print(f"The challenge fails! {p.username} draws 6 cards and loses the turn")
                return
        else:
            game.accept_draw4(p)
            print(f"{p.username} draws 4 cards and loses the turn")
            return

    # 3) normal move
    def try_play():
        for i, card in enumerate(p.hand):
            if game.has_drawn and card is not game.drawn_card:
                continue
            if not game.playable(card):
                continue
            if (card.value == "wild4" and not game.wild4_is_legal(p)
                    and random.random() > BOT_BLUFF_CHANCE):
                continue
            said_uno = False
            if len(p.hand) == 2 and random.random() < BOT_UNO_CHANCE:
                game.call_uno(p)
                said_uno = True
            color = best_color(p.hand) if card.color is None else None
            game.play(p, i, color)
            msg = f"{p.username} plays {card}"
            if card.color is None:
                msg += f" -> color is now {game.current_color}"
            print(msg)
            if said_uno:
                print(f"{p.username} says UNO!")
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
        note = ""
        if ok:
            note = "   <- playable"
            if card.value == "wild4" and not game.wild4_is_legal(p):
                note += f" (illegal: you hold a {game.current_color} card, others can challenge)"
        print(f"  {i}: {card}{note}")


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
    print(f"You caught {target.username}! They draw 2 cards.")


def resolve_wild4(game, p):
    # returns True if the turn is over after the decision
    offender = game.pending_wild4[0]
    print("\n" + "-" * 40)
    print(f"{offender.username} played Wild Draw Four (color is now {game.current_color}).")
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


def play_round(game, human):
    announce_start(game)
    if game.awaiting_color:
        p = game.first_target
        color = ask_color() if p is human else best_color(p.hand)
        game.choose_color(p, color)
        print(f"{p.username} chooses {color}")

    while game.winner is None:
        p = game.players[game.turn]
        if p is human:
            human_turn(game, p)
        else:
            bot_turn(game, p)


def show_scores(match):
    print(f"Scores (first to {match.target} wins):")
    for name, score in sorted(match.scores.items(), key=lambda kv: -kv[1]):
        print(f"  {name}: {score}")


def main():
    name = input("Your name: ").strip() or "You"
    while name in ("Bot1", "Bot2", "Bot3"):
        name += "_"
    seat = input("Your seat (1-4, Enter = 1): ").strip()
    seat = int(seat) - 1 if seat in ("1", "2", "3", "4") else 0

    bots = iter(["Bot1", "Bot2", "Bot3"])
    names = [name if i == seat else next(bots) for i in range(4)]
    match = Match(names)

    while match.winner is None:
        game = match.new_round()
        human = game.players[seat]
        print("\n" + "#" * 40)
        print(f"Round {match.rounds_played}")
        play_round(game, human)

        points = match.finish_round()
        print("\n" + "=" * 40)
        who = "You win" if game.winner is human else f"{game.winner.username} wins"
        print(f"{who} the round and scores {points} points!")
        show_scores(match)

    print("\n" + "=" * 40)
    print("You win the match!" if match.winner == name else f"{match.winner} wins the match!")


if __name__ == "__main__":
    main()