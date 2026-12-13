class Discard_pile:
    def __init__(self):
        self.cards = []

    def __str__(self):
        return "\n".join(str(card) for card in self.cards)

    def add_card(self, card):
        self.cards.append(card)

    def get_top(self):
        if self.cards:
            return self.cards[-1]
        return None

    def is_playable(self, card, current_color):
        top = self.get_top()
        return (card.color is None
                or card.color == current_color
                or card.value == top.value)

    def take_all_but_top(self):
        if len(self.cards) <= 1:
            return []
        top = self.cards.pop()
        rest = self.cards
        self.cards = [top]
        return rest