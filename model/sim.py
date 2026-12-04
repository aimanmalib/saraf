"""Seeded SYNTHETIC market: a constant-product pool traded by noise traders and arbitrageurs.

Nothing here is real market data. A hidden regime (calm / normal / toxic) drives the external price
volatility, the time between swaps and how much of the flow is informed arbitrage. The regime index is
the label the model learns and equals the fee tier index. Pool maths matches SarafPool (integer, fee in bps).
"""
import math
import random

BPS = 10_000


class Pool:
    def __init__(self, r0, r1, fee_bps):
        self.r0, self.r1, self.fee_bps = r0, r1, fee_bps
        self.fees0 = self.fees1 = 0

    def swap(self, amount_in, zero_for_one):
        """V2-style swap; the whole input (fee included) stays in the pool, as in SarafPool."""
        r_in, r_out = (self.r0, self.r1) if zero_for_one else (self.r1, self.r0)
        with_fee = amount_in * (BPS - self.fee_bps)
        out = with_fee * r_out // (r_in * BPS + with_fee)
        if out <= 0 or out >= r_out:
            return 0
        fee = amount_in * self.fee_bps // BPS
        if zero_for_one:
            self.r0, self.r1, self.fees0 = self.r0 + amount_in, self.r1 - out, self.fees0 + fee
        else:
            self.r1, self.r0, self.fees1 = self.r1 + amount_in, self.r0 - out, self.fees1 + fee
        return out

    def price(self):
        return self.r1 / self.r0


def arb_trade(pool, ext):
    """Input that moves the pool's fee-adjusted marginal price to the external price, or None."""
    g = (BPS - pool.fee_bps) / BPS
    k = pool.r0 * pool.r1
    d1 = (math.sqrt(g * k * ext) - pool.r1) / g  # token1 in, buys token0 (pool price too low)
    if d1 >= 1:
        return int(d1), False
    d0 = (math.sqrt(g * k / ext) - pool.r0) / g  # token0 in, buys token1 (pool price too high)
    if d0 >= 1:
        return int(d0), True
    return None


class Market:
    """One episode. step() returns (event, regime) for each swap that happens."""

    def __init__(self, cfg, seed, fee_policy=None):
        self.s = cfg["simulator"]
        self.tiers = [t["fee_bps"] for t in cfg["fees"]["tiers"]]
        pc = cfg["pool"]
        self.pool = Pool(int(pc["initial_reserve0"]), int(pc["initial_reserve1"]),
                         self.tiers[cfg["fees"]["initial_tier"]])
        self.rng = random.Random(seed)
        self.ext = self.pool.price()
        self.regime = self.rng.randrange(len(self.s["regimes"]))
        self.ts = 1_700_000_000
        self.fee_policy = fee_policy
        self.noise_volume = 0
        self.noise_fees = 0

    def _advance_regime(self):
        if self.rng.random() >= self.s["stay_prob"]:
            weights = self.s["next_regime"][self.regime]
            self.regime = self.rng.choices(range(len(weights)), weights=weights)[0]

    def _move_external(self):
        g = self.regime
        shock = self.rng.gauss(0, self.s["ext_sigma"][g])
        if self.rng.random() < self.s["jump_prob"][g]:
            shock += self.rng.choice((-1, 1)) * self.s["jump_size"]
        self.ext *= math.exp(shock)

    def _noise(self):
        fee = self.pool.fee_bps
        if self.rng.random() >= max(0.0, 1 - fee / self.s["noise_fee_cap_bps"]):
            return None
        zfo = self.rng.random() < 0.5
        frac = self.s["noise_size"][self.regime] * self.rng.lognormvariate(0, 0.6)
        amount = int((self.pool.r0 if zfo else self.pool.r1) * frac)
        value_in_token1 = amount * (self.ext if zfo else 1)
        self.noise_volume += value_in_token1
        self.noise_fees += value_in_token1 * fee / BPS
        return amount, zfo

    def tick(self):
        """One clock tick: the regime and external price move; a swap may or may not happen.

        Returns (event, regime) or None when nobody trades (noise traders priced out by the fee).
        """
        self._advance_regime()
        self.ts += max(1, round(self.rng.expovariate(1 / self.s["mean_gap_s"][self.regime])))
        self._move_external()
        trade = None
        if self.rng.random() < self.s["arb_share"][self.regime]:
            trade = arb_trade(self.pool, self.ext)
        if trade is None:
            trade = self._noise()
        if trade is None or trade[0] <= 0 or self.pool.swap(*trade) == 0:
            return None
        event = (self.pool.r0, self.pool.r1, trade[0], trade[1], self.ts)
        if self.fee_policy is not None:
            self.pool.fee_bps = self.tiers[self.fee_policy(event, self.regime)]
        return event, self.regime

    def step(self):
        """Advance to the next swap. Returns (event, regime)."""
        while True:
            row = self.tick()
            if row is not None:
                return row

    def lp_vs_hold_bps(self, r0_start, r1_start):
        """LP value minus buy-and-hold value at the external price, in bps of the hold value."""
        lp = self.pool.r0 * self.ext + self.pool.r1
        hold = r0_start * self.ext + r1_start
        return (lp - hold) / hold * BPS


def episode(cfg, seed, fee_policy=None, n=None):
    m = Market(cfg, seed, fee_policy)
    n = n or cfg["simulator"]["events_per_episode"]
    rows = [m.step() for _ in range(n)]
    return m, rows
