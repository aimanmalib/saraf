"""Labelled datasets from the SYNTHETIC simulator: integer features + regime labels."""
import random

from .features import FeatureState, Spec
from .sim import Market

TRAIN_OFFSET = 1_000_000
TEST_OFFSET = 2_000_000


def seeds(cfg, split):
    s = cfg["simulator"]
    base = cfg["model"]["sim_seed"] * 10_000
    if split == "train":
        return [base + TRAIN_OFFSET + i for i in range(s["train_episodes"])]
    return [base + TEST_OFFSET + i for i in range(s["test_episodes"])]


def episode_rows(cfg, seed, n=None):
    """Features and labels for one episode under a static fee tier picked from the seed.

    Training on every static tier keeps the model honest about the fee it will itself set.
    """
    tiers = len(cfg["fees"]["tiers"])
    tier = random.Random(seed).randrange(tiers)
    m = Market(cfg, seed, lambda e, r: tier)
    m.pool.fee_bps = m.tiers[tier]
    state = FeatureState(Spec(cfg))
    events, xs, ys = [], [], []
    for _ in range(n or cfg["simulator"]["events_per_episode"]):
        event, regime = m.step()
        events.append(event)
        xs.append(state.update(event))
        ys.append(regime)
    return events, xs, ys


def dataset(cfg, split):
    xs, ys = [], []
    for seed in seeds(cfg, split):
        _, x, y = episode_rows(cfg, seed)
        xs += x
        ys += y
    return xs, ys


def balanced_weights(ys, classes):
    counts = [max(1, ys.count(k)) for k in range(classes)]
    return [len(ys) / (classes * c) for c in counts]
