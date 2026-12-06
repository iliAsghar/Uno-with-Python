import random
from .card import Card

class Deck:

    # TODO: make special cards
    def __init__(self):
        colors = ["red", "green", "blue" , "yellow"]
        numbers = [0 , 1 , 2 , 3 , 4 , 5 , 6 , 7 , 8 , 9]
        self.cards = []
        for color in colors:
            for number in numbers:
                card = Card(color, number)
                self.cards.append(card)
    
    
    def __str__(self):
        for card in self.cards:
            print(f"{card.color} {card.value}")
        
    def shuffle(self) :
        random.shuffle(self.cards)

    def draw(self) :
        if len(self.cards) > 0 :
            return self.cards.pop()
        else:
            return None