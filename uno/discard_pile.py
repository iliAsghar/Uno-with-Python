class Discard_pile:
    def __init__(self):
        self.cards = []

    def __str__(self):
        return "\n".join(f"{card.color} {card.value}" for card in self.cards)

    def add_card(self, card):
        self.cards.append(card)

    def get_top(self):
        if self.cards:
            return self.cards[-1]
        return None

    def take_all_but_top(self):
        if len(self.cards) <= 1:
            return []
        top = self.cards.pop()
        rest = self.cards
        self.cards = [top]
        return rest