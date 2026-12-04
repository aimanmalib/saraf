"""Hysteresis between the model's per-swap tier and the fee the pool actually charges.

Mirrors the reactive contract: a callback is sent only after the model picks the same new tier on
confirm_events consecutive swaps; picking the current tier clears any pending candidate.
"""


class Hysteresis:
    def __init__(self, initial_tier, confirm_events):
        self.tier = initial_tier
        self.confirm = confirm_events
        self.candidate = initial_tier
        self.count = 0

    def observe(self, tier):
        """Returns the new tier when a callback would fire, else None."""
        if tier == self.tier:
            self.candidate, self.count = self.tier, 0
            return None
        if tier == self.candidate:
            self.count += 1
        else:
            self.candidate, self.count = tier, 1
        if self.count >= self.confirm:
            self.tier, self.count = tier, 0
            return tier
        return None
