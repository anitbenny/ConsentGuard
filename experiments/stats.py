import numpy as np


def boot_ci(values, stat=np.median, n=10000, seed=1):
    values = np.asarray(values, dtype=float)
    if not len(values) or not np.isfinite(values).all():
        raise ValueError("confidence interval requires finite observations")
    rng = np.random.default_rng(seed)
    samples = [stat(rng.choice(values, len(values), replace=True)) for _ in range(n)]
    return tuple(float(x) for x in np.percentile(samples, [2.5, 97.5]))
