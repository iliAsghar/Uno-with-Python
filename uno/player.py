class Player:
    # Initialize the player with a username and an empty hand
    def __init__(self, username):
        self.username = username
        self.hand = []

    # return the player's hand as text
    def __str__(self):
        lines = [f"{self.username}'s hand:"]
        for card in self.hand:
            lines.append(str(card))
        return "\n".join(lines)

    def add_card(self, card):
        if card is not None:
            self.hand.append(card)