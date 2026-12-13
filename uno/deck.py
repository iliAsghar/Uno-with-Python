import random
from .card import Card

COLORS = ["red", "green", "blue", "yellow"]


class Deck:
    def __init__(self):
        self.cards = []
        for color in COLORS:
            self.cards.append(Card(color, 0))
            for value in [*range(1, 10), "skip", "reverse", "draw2"]:
                self.cards.append(Card(color, value))
                self.cards.append(Card(color, value))
        for _ in range(4):
            self.cards.append(Card(None, "wild"))
            self.cards.append(Card(None, "wild4"))

    def __str__(self):
        return "\n".join(str(card) for card in self.cards)

    def __len__(self):
        return len(self.cards)

    def shuffle(self):
        random.shuffle(self.cards)

    def draw(self):
        if self.cards:
            return self.cards.pop()
        return None