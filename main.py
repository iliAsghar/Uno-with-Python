import random
from uno.game import Game
from uno.deck import COLORS

game = Game(["A", "B", "C", "D"])
while game.winner is None:
    p = game.players[game.turn]
    for i, card in enumerate(p.hand):
        if game.playable(card):
            if len(p.hand) == 2:
                game.call_uno(p)
            game.play(p, i, random.choice(COLORS))
            print(f"{p.username} plays {card} -> color: {game.current_color}")
            break
    else:
        game.draw(p)
        game.pass_turn(p)
        print(f"{p.username} draws")
print(game.winner.username, "wins!")