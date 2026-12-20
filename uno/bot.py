import random
from uno.deck import COLORS


class Bot:
    # the brain of one bot seat; tweak the chances if you want
    def __init__(self, uno_chance=0.85, catch_chance=0.7,
                 challenge_chance=0.3, bluff_chance=0.15, say=print):
        self.uno_chance = uno_chance            # sometimes the bot forgets to say UNO
        self.catch_chance = catch_chance        # chance to notice a forgotten UNO
        self.challenge_chance = challenge_chance  # chance to challenge a Wild Draw Four
        self.bluff_chance = bluff_chance        # chance to play Wild Draw Four illegally
        self.say = say                          # where the messages go

    def choose_color(self, hand):
        # pick the color the bot holds the most
        counts = {c: 0 for c in COLORS}
        for card in hand:
            if card.color:
                counts[card.color] += 1
        return max(counts, key=counts.get)

    def take_turn(self, game, p):
        self._maybe_catch(game, p)
        if game.pending_wild4 is not None:
            if self._resolve_wild4(game, p):
                return  # the turn is over
        if self._try_play(game, p):
            return
        # a bot that takes over in the middle of a turn may have drawn already
        if not game.has_drawn:
            game.draw(p)
            self.say(f"{p.username} draws a card")
            if self._try_play(game, p):
                return
        game.pass_turn(p)

    # ---------- steps ----------
    def _maybe_catch(self, game, p):
        if game.uno_target is not None and game.uno_target is not p:
            if random.random() < self.catch_chance:
                try:
                    target = game.catch_uno(p)
                    self.say(f"{p.username} catches {target.username}: no UNO! (+2 cards)")
                except ValueError:
                    pass

    def _resolve_wild4(self, game, p):
        # returns True if the turn is over after the decision
        offender = game.pending_wild4[0]
        if random.random() < self.challenge_chance:
            self.say(f"{p.username} challenges {offender.username}!")
            if game.challenge(p):
                self.say(f"The challenge works! {offender.username} was bluffing and draws 4 cards")
                return False
            self.say(f"The challenge fails! {p.username} draws 6 cards and loses the turn")
            return True
        game.accept_draw4(p)
        self.say(f"{p.username} draws 4 cards and loses the turn")
        return True

    def _try_play(self, game, p):
        for i, card in enumerate(p.hand):
            if game.has_drawn and card is not game.drawn_card:
                continue
            if not game.playable(card):
                continue
            if (card.value == "wild4" and not game.wild4_is_legal(p)
                    and random.random() > self.bluff_chance):
                continue
            said_uno = False
            if len(p.hand) == 2 and random.random() < self.uno_chance:
                game.call_uno(p)
                said_uno = True
            color = self.choose_color(p.hand) if card.color is None else None
            game.play(p, i, color)
            msg = f"{p.username} plays {card}"
            if card.color is None:
                msg += f" -> color is now {game.current_color}"
            self.say(msg)
            if said_uno:
                self.say(f"{p.username} says UNO!")
            return True
        return False