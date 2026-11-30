import random
from card import Card

class Deck:

    # Initialize the deck with all possible cards
    def __init__(self):
        colors = ["red", "green", "blue" , "yellow"]
        numbers = [0 , 1 , 2 , 3 , 4 , 5 , 6 , 7 , 8 , 9]
        self.cards = []
        for color in colors:
            for number in numbers:
                card = Card(color, number)
                self.cards.append(card)
    
    # print the deck (simple code)
    def __str__(self):
        for card in self.cards:
            print(f"{card.color} {card.value}")
        
    def shuffle(self) :
        random.shuffle(self.cards)

    def draw(self) :
        if len(self.cards) > 0 :
            return self.cards.pop()
        else:
            # reshuffle discard pile into deck if deck is empty
            return None

# test the Deck class

deck = Deck()
deck.__str__()
deck.shuffle()
print("##############")
deck.__str__()
for _ in range(50):
    card = deck.draw()
    if card:
        print(f"Drew card: {card.color} {card.value}")
    else:
        print("No more cards to draw.")