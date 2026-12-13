class Player:
    # Initialize the player with a username and an empty hand
    def __init__(self, username):
        self.username = username
        self.hand = []
        self.called_uno = False

    def __str__(self):
        cards = "\n".join(str(card) for card in self.hand)
        return f"{self.username}'s hand:\n{cards}"

    def add_card(self, card):
        if card is not None:
            self.hand.append(card)
            self.called_uno = False