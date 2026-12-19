from uno.game import Game


class Match:
    # several rounds until someone reaches the target score
    def __init__(self, names, target=500):
        if len(set(names)) != len(names):
            raise ValueError("Player names must be different")
        self.names = list(names)
        self.target = target
        self.scores = {name: 0 for name in names}
        self.rounds_played = 0
        self.game = None
        self.winner = None  # name of the match winner
        self._scored = True

    def new_round(self):
        if self.winner is not None:
            raise ValueError("Match is over")
        first = self.rounds_played % len(self.names)  # the starting player rotates
        self.game = Game(self.names, first)
        self.rounds_played += 1
        self._scored = False
        return self.game

    def finish_round(self):
        # call once when the round is over; returns the points the winner got
        if self.game is None or self.game.winner is None:
            raise ValueError("Round is not over")
        if self._scored:
            raise ValueError("Round already scored")
        self._scored = True
        name = self.game.winner.username
        points = self.game.round_points()
        self.scores[name] += points
        if self.scores[name] >= self.target:
            self.winner = name
        return points