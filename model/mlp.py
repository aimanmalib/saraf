"""Small MLP: float training with plain SGD (stdlib), quantisation to integers, integer inference.

Integer inference is the reference the Solidity contract must match bit for bit (ADR 0003):
    a_j = (sum_i W[j][i] * x_i) >> frac_bits  +  b_j      (>> floors, as Solidity's signed shift)
    hidden layers apply ReLU; the last layer gives logits; tier = argmax, lowest index wins ties.
"""
import math
import random


def shapes(layers):
    return [(layers[i + 1], layers[i]) for i in range(len(layers) - 1)]


def init(layers, seed, scale):
    rng = random.Random(seed)
    net = []
    for rows, cols in shapes(layers):
        bound = scale * math.sqrt(6 / (rows + cols))
        net.append(([[rng.uniform(-bound, bound) for _ in range(cols)] for _ in range(rows)], [0.0] * rows))
    return net


def forward(net, x):
    acts = [x]
    for li, (w, b) in enumerate(net):
        z = [sum(wj[i] * acts[-1][i] for i in range(len(wj))) + bj for wj, bj in zip(w, b)]
        acts.append(z if li == len(net) - 1 else [v if v > 0 else 0.0 for v in z])
    return acts


def softmax(z):
    m = max(z)
    e = [math.exp(v - m) for v in z]
    s = sum(e)
    return [v / s for v in e]


def train(layers, xs, ys, seed, tcfg, class_weight=None):
    """Deterministic SGD on softmax cross-entropy. Same seed + same data = same weights."""
    net = init(layers, seed, tcfg["hidden_init_scale"])
    rng = random.Random(seed + 1)
    order = list(range(len(xs)))
    lr, clip = tcfg["learning_rate"], tcfg["weight_clip"]
    cw = class_weight or [1.0] * layers[-1]
    for _ in range(tcfg["epochs"]):
        rng.shuffle(order)
        for n in order:
            acts = forward(net, xs[n])
            p = softmax(acts[-1])
            delta = [(p[k] - (1.0 if k == ys[n] else 0.0)) * cw[ys[n]] for k in range(len(p))]
            for li in range(len(net) - 1, -1, -1):
                w, b = net[li]
                prev = acts[li]
                back = [sum(w[j][i] * delta[j] for j in range(len(w))) for i in range(len(prev))] if li else None
                for j, wj in enumerate(w):
                    g = lr * delta[j]
                    b[j] -= g
                    for i in range(len(wj)):
                        wj[i] = max(-clip, min(clip, wj[i] - g * prev[i]))
                if li:
                    delta = [back[i] if prev[i] > 0 else 0.0 for i in range(len(prev))]
        lr *= tcfg["lr_decay"]
    return net


def predict_float(net, x):
    z = forward(net, x)[-1]
    return z.index(max(z))


def quantize(net, frac_bits):
    """Flatten to the canonical order W1, b1, W2, b2 ... as round-half-even integers."""
    one = 1 << frac_bits
    params = []
    for w, b in net:
        params += [round(v * one) for row in w for v in row]
        params += [round(v * one) for v in b]
    return params


def unflatten(layers, params):
    net, k = [], 0
    for rows, cols in shapes(layers):
        w = [params[k + r * cols : k + (r + 1) * cols] for r in range(rows)]
        k += rows * cols
        net.append((w, params[k : k + rows]))
        k += rows
    return net


def infer_int(layers, frac_bits, params, x, trace=False):
    """Integer reference inference. Returns (logits, tier) or (logits, tier, hidden) with trace."""
    acts = list(x)
    hidden = []
    net = unflatten(layers, params)
    for li, (w, b) in enumerate(net):
        z = [(sum(wj[i] * acts[i] for i in range(len(wj))) >> frac_bits) + bj for wj, bj in zip(w, b)]
        acts = z if li == len(net) - 1 else [v if v > 0 else 0 for v in z]
        if li < len(net) - 1:
            hidden.append(acts)
    tier = acts.index(max(acts))
    return (acts, tier, hidden) if trace else (acts, tier)
