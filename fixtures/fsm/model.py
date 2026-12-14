class Model:
    def __init__(self):
        self.prefix = 0

    def step(self, RST, IN):
        match = 0
        if RST:
            self.prefix = 0
        elif self.prefix == 0:
            self.prefix = IN
        elif self.prefix == 1:
            self.prefix = 1 if IN else 2
        elif self.prefix == 2:
            self.prefix = 1 if IN else 3
        elif self.prefix == 3:
            self.prefix = 4 if IN else 0
        elif IN:
            self.prefix = 1
            match = 1
        else:
            self.prefix = 2
        return {"MATCH": match}
