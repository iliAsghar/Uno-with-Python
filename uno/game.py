from uno.deck import Deck
from uno.player import Player


class Game:
    def __init__(self, name="You"):
        self.deck = Deck()
        self.deck.shuffle()
        self.players = [Player(name), Player("Bot")]
        # TODO Use discard_pile class
        self.discard = []
        for p in self.players:
            for _ in range(7):
                p.add_card(self.deck.draw())
        self.discard.append(self.deck.draw())
        self.turn = 0

    # TODO move this function to discard_pile()
    def top(self):
        return self.discard[-1]

    # TODO Update for special cards
    def playable(self, card):
        t = self.top()
        return card.color == t.color or card.value == t.value

    # TODO: update for discard_pile Class
    def draw_card(self):
        if not self.deck.cards:
            top = self.discard.pop()
            self.deck.cards, self.discard = self.discard, [top]
            self.deck.shuffle()
        return self.deck.draw()

    def human_turn(self, p):
        print(f"\nTop card: {self.top().color} {self.top().value}")
        for i, c in enumerate(p.hand):
            print(f"{i}: {c.color} {c.value}")
        while True:
            choice = input("Pick card number (d = draw): ").strip()
            if choice == "d":
                p.add_card(self.draw_card())
                return
            if choice.isdigit() and int(choice) < len(p.hand):
                card = p.hand[int(choice)]
                if self.playable(card):
                    p.hand.remove(card)
                    self.discard.append(card)
                    return
            print("Invalid choice.")

    def bot_turn(self, p):
        for card in p.hand:
            if self.playable(card):
                p.hand.remove(card)
                self.discard.append(card)
                print(f"\nBot plays {card.color} {card.value}")
                return
        p.add_card(self.draw_card())
        print("\nBot draws a card")

    def play(self):
        while True:
            p = self.players[self.turn]
            if self.turn == 0:
                self.human_turn(p)
            else:
                self.bot_turn(p)
            if not p.hand:
                print(f"\n{p.username} wins!")
                break
            self.turn = 1 - self.turn


if __name__ == "__main__":
    Game().play()