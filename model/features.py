"""Market features computed from SwapObserved events, in fixed point (ADR 0003).

An event is (reserve0, reserve1, amount_in, zero_for_one, timestamp) with reserves read AFTER the swap,
exactly what SarafPool emits and the reactive contract receives. FeatureState is the incremental
form the contract implements; batch_features recomputes every row from the full history and must agree.
"""
from .fixed import clamp, tdiv


class Spec:
    def __init__(self, cfg):
        f = cfg["features"]
        self.frac_bits = cfg["model"]["frac_bits"]
        self.one = 1 << self.frac_bits
        self.price_shift = f["price_shift"]
        self.return_mult = f["return_mult"]
        self.ema_shift = f["ema_shift"]
        self.size_mult = f["size_mult"]
        self.dt_cap = f["dt_cap_s"]
        self.streak_cap = f["streak_cap"]
        self.lim = f["clamp"] * self.one
        self.n = len(f["names"])

    def price(self, r0, r1):
        return (r1 << self.price_shift) // r0

    def ret(self, p, p_prev):
        return clamp(tdiv((p - p_prev) * self.one * self.return_mult, p_prev), -self.lim, self.lim)

    def size(self, amount_in, r0, r1, zero_for_one):
        r_in = r0 if zero_for_one else r1
        return min(amount_in * self.size_mult * self.one // r_in, self.lim)

    def gap(self, dt):
        return min(dt, self.dt_cap) * self.one // self.dt_cap

    def streak(self, s, zero_for_one):
        v = s * self.one // self.streak_cap
        return v if zero_for_one else -v


class FeatureState:
    """Per-pool running state; update() returns the feature vector for the new event."""

    def __init__(self, spec):
        self.spec = spec
        self.count = 0
        self.last_price = 0
        self.ema = 0
        self.last_ts = 0
        self.last_dir = False
        self.streak = 0

    def update(self, event):
        r0, r1, amount_in, zfo, ts = event
        s = self.spec
        p = s.price(r0, r1)
        r = s.ret(p, self.last_price) if self.count else 0
        self.ema += (abs(r) - self.ema) >> s.ema_shift
        dt = ts - self.last_ts if self.count else s.dt_cap
        self.streak = min(self.streak + 1, s.streak_cap) if self.count and zfo == self.last_dir else 1
        x = [r, self.ema, s.size(amount_in, r0, r1, zfo), s.gap(dt), s.streak(self.streak, zfo)]
        self.count += 1
        self.last_price, self.last_ts, self.last_dir = p, ts, zfo
        return x


def batch_features(spec, events):
    """Recompute every row from the whole history (no running state carried between rows)."""
    rows = []
    for i, (r0, r1, amount_in, zfo, ts) in enumerate(events):
        if i == 0:
            r, dt = 0, spec.dt_cap
        else:
            p0 = spec.price(events[i - 1][0], events[i - 1][1])
            r, dt = spec.ret(spec.price(r0, r1), p0), ts - events[i - 1][4]
        ema = 0
        for j in range(i + 1):
            rj = 0 if j == 0 else spec.ret(spec.price(events[j][0], events[j][1]),
                                           spec.price(events[j - 1][0], events[j - 1][1]))
            ema += (abs(rj) - ema) >> spec.ema_shift
        run = 1
        while run < spec.streak_cap and i - run >= 0 and events[i - run][3] == zfo:
            run += 1
        rows.append([r, ema, spec.size(amount_in, r0, r1, zfo), spec.gap(dt), spec.streak(run, zfo)])
    return rows
