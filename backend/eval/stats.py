"""Tiny dependency-free statistics: Spearman correlation and a seeded bootstrap interval."""

import random


def _ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        average = (i + j) / 2 + 1  # ties share the mean rank
        for k in range(i, j + 1):
            ranks[order[k]] = average
        i = j + 1
    return ranks


def pearson(x: list[float], y: list[float]) -> float:
    n = len(x)
    mx, my = sum(x) / n, sum(y) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(x, y, strict=True))
    vx = sum((a - mx) ** 2 for a in x)
    vy = sum((b - my) ** 2 for b in y)
    return cov / ((vx * vy) ** 0.5) if vx and vy else 0.0


def spearman(x: list[float], y: list[float]) -> float:
    return pearson(_ranks(x), _ranks(y))


def bootstrap_ci(x: list[float], y: list[float], runs: int = 2000, seed: int = 7) -> tuple[float, float]:
    rng = random.Random(seed)
    n = len(x)
    estimates = []
    for _ in range(runs):
        idx = [rng.randrange(n) for _ in range(n)]
        estimates.append(spearman([x[i] for i in idx], [y[i] for i in idx]))
    estimates.sort()
    return estimates[int(0.025 * runs)], estimates[int(0.975 * runs) - 1]


def paired_bootstrap_gain(
    target: list[float], a: list[float], b: list[float], runs: int = 2000, seed: int = 11
) -> float:
    """Share of bootstrap resamples where rho(b, target) > rho(a, target)."""
    rng = random.Random(seed)
    n = len(target)
    wins = 0
    for _ in range(runs):
        idx = [rng.randrange(n) for _ in range(n)]
        t = [target[i] for i in idx]
        wins += spearman([b[i] for i in idx], t) > spearman([a[i] for i in idx], t)
    return wins / runs
