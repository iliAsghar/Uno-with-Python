from uno.deck import Deck, COLORS
from uno.player import Player
from uno.discard_pile import Discard_pile


class Game:
    def __init__(self, names, first=0):
        if len(names) != 4:
            raise ValueError("Need exactly 4 players")
        self.deck = Deck()
        self.deck.shuffle()
        self.players = [Player(name) for name in names]
        self.discard = Discard_pile()
        for p in self.players:
            for _ in range(7):
                p.add_card(self.deck.draw())

        # flip the first card; a wild draw four is put back and we draw again
        first_card = self.deck.draw()
        while first_card.value == "wild4":
            self.deck.cards.insert(0, first_card)
            first_card = self.deck.draw()
        self.discard.add_card(first_card)

        self.current_color = first_card.color
        self.turn = first % len(self.players)  # the player who starts
        self.direction = 1  # 1 or -1
        self.has_drawn = False
        self.drawn_card = None
        self.winner = None           # set only when the whole round is over
        self.ranking = []            # players in finishing order (1st, 2nd, ...)
        self.first_points = 0        # points of the player who went out first

        self.uno_target = None       # player who can be caught for forgetting UNO
        self.pending_wild4 = None    # (offender, was_legal) while a challenge is open
        self.awaiting_color = False  # True if the first card is a wild
        self.first_effect = None     # "skip", "reverse", "draw2" or "wild"
        self.first_target = None     # player affected by the first card
        self._apply_first_card(first_card)

    # ---------- helpers ----------
    def _next_index(self, steps=1):
        # players with no cards are out of the round and are not counted
        i = self.turn
        for _ in range(steps):
            i = (i + self.direction) % len(self.players)
            while not self.players[i].hand:
                i = (i + self.direction) % len(self.players)
        return i

    def _end_turn(self, steps=1):
        self.turn = self._next_index(steps)
        self.has_drawn = False
        self.drawn_card = None

    def _check_turn(self, player):
        if self.winner is not None:
            raise ValueError("Game is over")
        if player is not self.players[self.turn]:
            raise ValueError("Not your turn")

    def _check_move(self, player):
        # for normal moves: nothing else may be waiting to be resolved
        self._check_turn(player)
        if self.awaiting_color:
            raise ValueError("Choose a color first")
        if self.pending_wild4 is not None:
            raise ValueError("Resolve the Wild Draw Four first")

    def _apply_first_card(self, card):
        n = len(self.players)
        if card.value == "skip":
            self.first_effect = "skip"
            self.first_target = self.players[self.turn]
            self._end_turn()
        elif card.value == "reverse":
            self.first_effect = "reverse"
            self.direction = -1
            self.turn = (self.turn - 1) % n  # the dealer starts, going the other way
        elif card.value == "draw2":
            self.first_effect = "draw2"
            self.first_target = self.players[self.turn]
            self._give_cards(self.first_target, 2)
            self._end_turn()
        elif card.value == "wild":
            self.first_effect = "wild"
            self.first_target = self.players[self.turn]
            self.current_color = None
            self.awaiting_color = True

    def playable(self, card):
        return self.discard.is_playable(card, self.current_color)

    def wild4_is_legal(self, player):
        # a wild draw four is only legal if you hold no card of the current color
        return not any(c.color == self.current_color for c in player.hand)

    def draw_card(self):
        if not self.deck.cards:
            self.deck.cards = self.discard.take_all_but_top()
            self.deck.shuffle()
        return self.deck.draw()

    def _give_cards(self, player, count):
        for _ in range(count):
            player.add_card(self.draw_card())

    # ---------- moves ----------
    def choose_color(self, player, color):
        # only needed when the first card on the table is a wild
        self._check_turn(player)
        if not self.awaiting_color:
            raise ValueError("No color to choose")
        if color not in COLORS:
            raise ValueError("Invalid color")
        self.current_color = color
        self.awaiting_color = False

    def play(self, player, index, chosen_color=None):
        self._check_move(player)
        if not 0 <= index < len(player.hand):
            raise ValueError("Invalid card number")
        card = player.hand[index]
        if self.has_drawn and card is not self.drawn_card:
            raise ValueError("You can only play the card you just drew")
        if not self.playable(card):
            raise ValueError("Card does not match")
        if card.color is None and chosen_color not in COLORS:
            raise ValueError("Choose a color")

        # must be checked before the current color changes
        wild4_legal = card.value == "wild4" and self.wild4_is_legal(player)

        self.uno_target = None  # a new move closes the chance to catch the last player
        player.hand.pop(index)
        self.discard.add_card(card)
        self.current_color = card.color or chosen_color

        finished = not player.hand
        if finished:
            self.ranking.append(player)
        elif len(player.hand) == 1 and not player.called_uno:
            self.uno_target = player  # can be caught until the next move

        if card.value == "skip":
            self._end_turn(2)
        elif card.value == "reverse":
            self.direction *= -1
            # with two players left, reverse works like skip
            two_left = sum(bool(p.hand) for p in self.players) == 2
            self._end_turn(2 if two_left and not finished else 1)
        elif card.value == "draw2":
            self._give_cards(self.players[self._next_index()], 2)
            self._end_turn(2)
        elif card.value == "wild4":
            if finished:
                # last card: no challenge possible, the next player just draws
                self._give_cards(self.players[self._next_index()], 4)
                self._end_turn(2)
            else:
                # the next player may challenge before drawing
                self.pending_wild4 = (player, wild4_legal)
                self._end_turn()
        else:
            self._end_turn()

        if finished:
            self._after_finish()

    def _after_finish(self):
        # the first player out fixes the round points
        if len(self.ranking) == 1:
            self.first_points = sum(card.points
                                    for p in self.players for card in p.hand)
        # only one player still has cards: that player is last, the round is over
        left = [p for p in self.players if p.hand]
        if len(left) == 1:
            self.ranking.append(left[0])
            self.winner = self.ranking[0]

    def draw(self, player):
        self._check_move(player)
        if self.has_drawn:
            raise ValueError("You already drew a card")
        self.uno_target = None
        card = self.draw_card()
        player.add_card(card)
        self.has_drawn = True
        self.drawn_card = card

    def pass_turn(self, player):
        self._check_move(player)
        if not self.has_drawn:
            raise ValueError("Draw a card first")
        self._end_turn()

    def call_uno(self, player):
        self._check_move(player)
        if len(player.hand) != 2:
            raise ValueError("You can call UNO only with 2 cards")
        player.called_uno = True

    def catch_uno(self, catcher):
        # catch the last player if they have one card and did not say UNO
        if self.winner is not None:
            raise ValueError("Game is over")
        target = self.uno_target
        if (target is None or target is catcher
                or len(target.hand) != 1 or target.called_uno):
            raise ValueError("Nobody to catch")
        self._give_cards(target, 2)
        self.uno_target = None
        return target

    def challenge(self, player):
        # returns True if the challenge works (the offender was bluffing)
        self._check_turn(player)
        if self.pending_wild4 is None:
            raise ValueError("Nothing to challenge")
        offender, legal = self.pending_wild4
        self.pending_wild4 = None
        self.uno_target = None
        if legal:
            self._give_cards(player, 6)  # 4 + 2 penalty, and the turn is lost
            self._end_turn()
            return False
        self._give_cards(offender, 4)  # the challenger keeps the turn
        return True

    def accept_draw4(self, player):
        # no challenge: draw 4 cards and lose the turn
        self._check_turn(player)
        if self.pending_wild4 is None:
            raise ValueError("Nothing to accept")
        self.pending_wild4 = None
        self.uno_target = None
        self._give_cards(player, 4)
        self._end_turn()

    # ---------- scoring ----------
    def round_points(self):
        # points of the first player: the other hands at the moment they went out
        if self.winner is None:
            raise ValueError("Round is not over")
        return self.first_points

    # ---------- view ----------
    def state_for(self, player):
        return {
            "hand": [str(c) for c in player.hand],
            "others": {p.username: len(p.hand)
                       for p in self.players if p is not player},
            "top": str(self.discard.get_top()),
            "color": self.current_color,
            "turn": self.players[self.turn].username,
            "direction": self.direction,
            "pending_challenge": self.pending_wild4 is not None,
            "awaiting_color": self.awaiting_color,
            "winner": self.winner.username if self.winner else None,
            "ranking": [p.username for p in self.ranking],
        }