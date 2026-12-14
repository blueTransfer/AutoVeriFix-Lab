class Model:
    def step(self, a, b, cin):
        total = a + b + cin
        if total > 255:
            carry = 1
            low = total - 256
        else:
            carry = 0
            low = total
        return {"sum": low, "cout": carry}
