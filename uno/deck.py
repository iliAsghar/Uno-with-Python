from uno.card import Card

class Deck:
    def __init__(self):
        color = ["red", "green", "blue" , "yello"]
        numbers = [0 , 1 , 2 , 3 , 4 , 5 , 6 , 7 , 8 , 9]
        self.cards = [f"{color} {numbers}" for color in color for numbers in numbers ]
        
import random
def shuffle(self) :
        random.shuffle(self.cards)

def draw(self) :
        if len(self.cards) > 0 :
            return self.cards.pop()
        return None
        for c in self.cards :
            print(c.__str__())
