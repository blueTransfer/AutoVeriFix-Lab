class Model:
    def __init__(self):
        self.q = 0

    def step(self, rst, en, up):
        if rst:
            self.q = 0
        elif en:
            if up:
                if self.q < 3:
                    self.q = self.q + 1
                else:
                    self.q = 3
            else:
                if self.q > 0:
                    self.q = self.q - 1
                else:
                    self.q = 0
        else:
            self.q = self.q
        return {'q': self.q}
