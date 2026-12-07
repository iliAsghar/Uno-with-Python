class Discard_pile:
    def __init__(self):
        self.cards = []

    def __str__(self):
        return "\n".join(f"{card.color} {card.value}" for card in self.cards)

    def add_card(self, card):
        if card is not None:
            self.cards.append(card)

    def get_top(self):
        if self.cards:
            return self.cards[-1]
        return None

    def is_playable(self, card):
        # a card can be played if it matches the top card by color or value
        top = self.get_top()
        if top is None:
            return True
        return card.color == top.color or card.value == top.value

    def take_all_but_top(self):
        # keep the top card, give back all the others (used to refill the deck)
        if len(self.cards) <= 1:
            return []
        top = self.cards.pop()
        rest = self.cards
        self.cards = [top]
        return rest