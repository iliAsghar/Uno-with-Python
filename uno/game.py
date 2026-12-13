from uno.deck import Deck, COLORS
from uno.player import Player
from uno.discard_pile import Discard_pile


class Game:
    def __init__(self, names):
        if len(names) != 4:
            raise ValueError("Need exactly 4 players")
        self.deck = Deck()
        self.deck.shuffle()
        self.players = [Player(name) for name in names]
        self.discard = Discard_pile()
        for p in self.players:
            for _ in range(7):
                p.add_card(self.deck.draw())

        # start with a number card to keep the first turn simple
        first = self.deck.draw()
        while not isinstance(first.value, int):
            self.deck.cards.insert(0, first)
            first = self.deck.draw()
        self.discard.add_card(first)

        self.current_color = first.color
        self.turn = 0
        self.direction = 1  # 1 or -1
        self.has_drawn = False
        self.drawn_card = None
        self.winner = None

    # ---------- helpers ----------
    def _next_index(self, steps=1):
        return (self.turn + steps * self.direction) % len(self.players)

    def _end_turn(self, steps=1):
        self.turn = self._next_index(steps)
        self.has_drawn = False
        self.drawn_card = None

    def _check_turn(self, player):
        if self.winner is not None:
            raise ValueError("Game is over")
        if player is not self.players[self.turn]:
            raise ValueError("Not your turn")

    def playable(self, card):
        return self.discard.is_playable(card, self.current_color)

    def draw_card(self):
        if not self.deck.cards:
            self.deck.cards = self.discard.take_all_but_top()
            self.deck.shuffle()
        return self.deck.draw()

    def _give_cards(self, player, count):
        for _ in range(count):
            player.add_card(self.draw_card())

    # ---------- moves ----------
    def play(self, player, index, chosen_color=None):
        self._check_turn(player)
        if not 0 <= index < len(player.hand):
            raise ValueError("Invalid card number")
        card = player.hand[index]
        if self.has_drawn and card is not self.drawn_card:
            raise ValueError("You can only play the card you just drew")
        if not self.playable(card):
            raise ValueError("Card does not match")
        if card.color is None and chosen_color not in COLORS:
            raise ValueError("Choose a color")

        player.hand.pop(index)
        self.discard.add_card(card)
        self.current_color = card.color or chosen_color

        if not player.hand:
            self.winner = player
        elif len(player.hand) == 1 and not player.called_uno:
            self._give_cards(player, 2)  # forgot to call UNO

        if card.value == "skip":
            self._end_turn(2)
        elif card.value == "reverse":
            self.direction *= -1
            self._end_turn()
        elif card.value in ("draw2", "wild4"):
            victim = self.players[self._next_index()]
            self._give_cards(victim, 2 if card.value == "draw2" else 4)
            self._end_turn(2)
        else:
            self._end_turn()

    def draw(self, player):
        self._check_turn(player)
        if self.has_drawn:
            raise ValueError("You already drew a card")
        card = self.draw_card()
        player.add_card(card)
        self.has_drawn = True
        self.drawn_card = card

    def pass_turn(self, player):
        self._check_turn(player)
        if not self.has_drawn:
            raise ValueError("Draw a card first")
        self._end_turn()

    def call_uno(self, player):
        self._check_turn(player)
        if len(player.hand) != 2:
            raise ValueError("You can call UNO only with 2 cards")
        player.called_uno = True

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
            "winner": self.winner.username if self.winner else None,
        }