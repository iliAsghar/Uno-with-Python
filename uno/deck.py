from uno.card import Card

class Deck:
    def __init__(self):
        color = ["red", "green", "blue" , "yello"]
        numbers = [0 , 1 , 2 , 3 , 4 , 5 , 6 , 7 , 8 , 9]
        self.cards = [f"{color} {num}" for color in color for num in numbers]
        
        
        for c in self.cards :
            print(c.__str__())
