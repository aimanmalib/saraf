"""Back test on held-out SYNTHETIC episodes: static fee tiers against the neural fee policy.

Every policy sees the same seeds and the same number of clock ticks; the fee then changes which
trades happen (noise traders trade less when the fee is high). A tier decision takes effect latency_events swaps later, standing in for the
reactive round trip. LP result = LP value minus buy-and-hold value at the final external price.
"""
from .features import FeatureState, Spec
from .mlp import infer_int
from .policy import Hysteresis
from .sim import Market


class Delayed:
    """Fee policy wrapper: decide(event, regime) -> tier, applied after `latency` more swaps."""

    def __init__(self, decide, initial_tier, latency):
        self.decide = decide
        self.current = initial_tier
        self.queue = []
        self.latency = latency
        self.changes = 0

    def __call__(self, event, regime):
        self.queue = [(n - 1, t) for n, t in self.queue]
        while self.queue and self.queue[0][0] <= 0:
            tier = self.queue.pop(0)[1]
            self.changes += tier != self.current
            self.current = tier
        want = self.decide(event, regime)
        if want is not None:
            if self.latency == 0:
                self.changes += want != self.current
                self.current = want
            else:
                self.queue.append((self.latency, want))
        return self.current


def neural_decider(cfg, model):
    spec, state = Spec(cfg), None
    hyst = Hysteresis(cfg["fees"]["initial_tier"], cfg["hysteresis"]["confirm_events"])
    state = FeatureState(spec)

    def decide(event, _regime):
        _, tier = infer_int(model["layers"], model["frac_bits"], model["params"], state.update(event))
        return hyst.observe(tier)

    return decide


def oracle_decider(cfg):
    hyst = Hysteresis(cfg["fees"]["initial_tier"], cfg["hysteresis"]["confirm_events"])
    return lambda _event, regime: hyst.observe(regime)


def run_policy(cfg, seeds, make_decider, start_tier=None):
    s = cfg["simulator"]
    init_tier = cfg["fees"]["initial_tier"] if start_tier is None else start_tier
    totals = {"lp_vs_hold_bps": 0.0, "noise_fees": 0.0, "noise_volume": 0.0, "fee_changes": 0}
    r0, r1 = int(cfg["pool"]["initial_reserve0"]), int(cfg["pool"]["initial_reserve1"])
    for seed in seeds:
        policy = Delayed(make_decider(), init_tier, s["backtest_latency_events"])
        m = Market(cfg, seed, policy)
        m.pool.fee_bps = m.tiers[init_tier]
        for _ in range(s["events_per_episode"]):
            m.tick()
        totals["lp_vs_hold_bps"] += m.lp_vs_hold_bps(r0, r1)
        totals["noise_fees"] += m.noise_fees
        totals["noise_volume"] += m.noise_volume
        totals["fee_changes"] += policy.changes
    n = len(seeds)
    return {
        "lp_vs_hold_bps": round(totals["lp_vs_hold_bps"] / n, 3),
        "noise_fee_bps_paid": round(totals["noise_fees"] / max(totals["noise_volume"], 1) * 10_000, 3),
        "noise_volume_per_episode": round(totals["noise_volume"] / n / 1e18, 3),
        "fee_changes_per_episode": round(totals["fee_changes"] / n, 2),
    }


def backtest(cfg, model, seeds):
    tiers = cfg["fees"]["tiers"]
    out = {}
    for idx, t in enumerate(tiers):
        out[f"static_{t['name']}_{t['fee_bps']}bps"] = run_policy(cfg, seeds, lambda i=idx: (lambda e, r: i), idx)
    out["neural"] = run_policy(cfg, seeds, lambda: neural_decider(cfg, model))
    out["regime_labels"] = run_policy(cfg, seeds, lambda: oracle_decider(cfg))
    return out
