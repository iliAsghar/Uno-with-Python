class Player :
    # Initialize the player with a username and an empty hand
    def __init__(self , username):
        self.username = username
        self.hand = []

    # print the player's hand
    def __str__(self):
        print(f"{self.username}'s hand:")
        for card in self.hand:
            print(f"{card.color} {card.value}")
    
    def add_card(self , card) :
        if card != None :
            self.hand.append(card)