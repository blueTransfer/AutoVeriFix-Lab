class Model:
    def __init__(self):
        self.state = 0

    def step(self, RST, IN):
        if RST:
            self.state = 0
            return {'MATCH': 0}

        s = self.state
        MATCH = 1 if s == 4 and IN == 1 else 0

        if s == 0:
            ns = 1 if IN == 1 else 0
        elif s == 1:
            ns = 2 if IN == 0 else 1
        elif s == 2:
            ns = 3 if IN == 0 else 1
        elif s == 3:
            ns = 0 if IN == 0 else 4
        elif s == 4:
            ns = 2 if IN == 0 else 1
        else:
            ns = 0

        self.state = ns
        return {'MATCH': MATCH}