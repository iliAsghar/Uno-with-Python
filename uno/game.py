from uno.deck import Deck
from uno.player import Player
from uno.discard_pile import Discard_pile


class Game:
    def __init__(self, name="You"):
        self.deck = Deck()
        self.deck.shuffle()
        self.players = [Player(name), Player("Bot")]
        self.discard = Discard_pile()
        for p in self.players:
            for _ in range(7):
                p.add_card(self.deck.draw())
        self.discard.add_card(self.deck.draw())
        self.turn = 0

    # TODO Update for special cards
    def playable(self, card):
        return self.discard.is_playable(card)

    def draw_card(self):
        # when the deck is empty, refill it from the discard pile
        if not self.deck.cards:
            self.deck.cards = self.discard.take_all_but_top()
            self.deck.shuffle()
        return self.deck.draw()

    def play_card(self, player, card):
        # move the card from the player's hand to the discard pile
        player.hand.remove(card)
        self.discard.add_card(card)

    def human_turn(self, p):
        top = self.discard.get_top()
        print(f"\nTop card: {top.color} {top.value}")
        for i, c in enumerate(p.hand):
            print(f"{i}: {c.color} {c.value}")
        while True:
            choice = input("Pick card number (d = draw): ").strip()
            if choice == "d":
                card = self.draw_card()
                if card is None:
                    print("No cards left to draw.")
                else:
                    p.add_card(card)
                return
            if choice.isdigit() and int(choice) < len(p.hand):
                card = p.hand[int(choice)]
                if self.playable(card):
                    self.play_card(p, card)
                    return
            print("Invalid choice.")

    def bot_turn(self, p):
        for card in p.hand:
            if self.playable(card):
                self.play_card(p, card)
                print(f"\nBot plays {card.color} {card.value}")
                return
        card = self.draw_card()
        if card is None:
            print("\nBot can't draw, no cards left")
        else:
            p.add_card(card)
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