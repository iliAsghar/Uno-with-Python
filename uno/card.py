class Card:
    def __init__(self, color, value):
        self.color = color  # None for wild cards
        self.value = value  # 0-9, "skip", "reverse", "draw2", "wild", "wild4"

    @property
    def points(self):
        # scoring values: numbers = face value, action cards = 20, wild cards = 50
        if isinstance(self.value, int):
            return self.value
        if self.color is None:
            return 50
        return 20

    def __str__(self):
        return f"{self.color or 'wild'} {self.value}"

    def __repr__(self):
        return f"Card({self.color!r}, {self.value!r})"