class Card:
    def __init__(self, color, value):
        self.color = color  # None for wild cards
        self.value = value  # 0-9, "skip", "reverse", "draw2", "wild", "wild4"

    def __str__(self):
        return f"{self.color or 'wild'} {self.value}"

    def __repr__(self):
        return f"Card({self.color!r}, {self.value!r})"