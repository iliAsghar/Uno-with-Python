from card import Card

# TODO: add some more methods
class Discard_pile:
    def __init__(self):
        self.cards = []

    def __str__(self):
        for card in self.cards:
            print(f"{card.color} {card.value}")
        
    def add_card(self, card):
        self.cards.append(card)

    # add get_top()