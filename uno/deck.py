import random
from .card import Card


class Deck:

    # TODO: make special cards
    def __init__(self):
        colors = ["red", "green", "blue", "yellow"]
        numbers = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]
        self.cards = []
        for color in colors:
            for number in numbers:
                self.cards.append(Card(color, number))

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