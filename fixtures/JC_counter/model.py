class Model:
    def __init__(self):
        self.q = 0

    def step(self, rst_n):
        if not rst_n:
            self.q = 0
        elif self.q & 1:
            high = 0
            shifted = self.q >> 1
            self.q = shifted | high
        else:
            self.q = (1 << 63) | (self.q >> 1)
        return {"Q": self.q}
