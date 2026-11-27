"""Weather forecaster: linear regression trained with gradient descent.

Python port of main.c. Same features, same hyperparameters, same seeded split,
so it reproduces the C program's numbers exactly.

No third-party dependencies - standard library only.
"""

import math

N_FEATURES = 6
L2 = 1e-3          # ridge penalty, keeps weights small on tiny data
EPOCHS = 1000
LR = 0.1
SEED = 12345

FEATURE_NAMES = [
    "temperature",
    "humidity",
    "wind speed",
    "dew point",
    "temp*humidity",
    "humidity*wind",
]

# temp, humidity, wind, next-day temp
TRAIN_DATA = [
    (18.0, 65, 12, 19.0), (19.0, 60, 10, 21.0), (21.0, 55, 8, 22.5),
    (22.5, 50, 9, 23.0), (23.0, 48, 14, 22.0), (22.0, 70, 20, 19.5),
    (19.5, 85, 25, 17.0), (17.0, 90, 22, 16.0), (16.0, 80, 15, 17.5),
    (17.5, 70, 11, 19.0), (19.0, 62, 7, 21.5), (21.5, 52, 6, 24.0),
    (24.0, 45, 5, 25.5), (25.5, 40, 8, 26.0), (26.0, 42, 12, 25.0),
    (25.0, 55, 18, 22.5), (22.5, 75, 24, 20.0), (20.0, 88, 28, 17.5),
]


def dew_point(t, rh):
    """Moisture expressed in a form that behaves linearly with temperature."""
    a, b = 17.27, 237.7
    rh = min(max(rh, 1.0), 100.0)
    g = a * t / (b + t) + math.log(rh / 100.0)
    return b * g / (a - g)


def get_features(temp, hum, wind):
    """Raw features plus hand-made interactions linear regression cannot invent."""
    return [
        temp,
        hum,
        wind,
        dew_point(temp, hum),
        temp * hum / 100.0,
        hum * wind / 100.0,
    ]


def target(row):
    """What we learn: tomorrow minus today."""
    return row[3] - row[0]


class Model:
    def __init__(self):
        self.w = [0.0] * N_FEATURES
        self.bias = 0.0
        self.mean = [0.0] * N_FEATURES
        self.std = [1.0] * N_FEATURES
        self.residual_std = 0.0

    def predict_delta(self, temp, hum, wind):
        """Predicted change in temperature, not the temperature itself."""
        f = get_features(temp, hum, wind)
        y = self.bias
        for j in range(N_FEATURES):
            y += self.w[j] * (f[j] - self.mean[j]) / self.std[j]
        return y

    def forecast(self, temp, hum, wind):
        """Forecast = today's temperature plus the learned change."""
        return temp + self.predict_delta(temp, hum, wind)


def compute_scaling(m, data):
    """Scale each feature to mean 0, std 1 so gradient descent converges quickly."""
    n = len(data)
    for j in range(N_FEATURES):
        total = 0.0
        sumsq = 0.0
        for row in data:
            v = get_features(row[0], row[1], row[2])[j]
            total += v
            sumsq += v * v
        m.mean[j] = total / n
        var = sumsq / n - m.mean[j] * m.mean[j]
        m.std[j] = math.sqrt(var) if var > 0.0 else 1.0
        if m.std[j] < 1e-9:
            m.std[j] = 1.0


def mean_squared_error(m, data):
    total = 0.0
    for row in data:
        err = m.predict_delta(row[0], row[1], row[2]) - target(row)
        total += err * err
    return total / len(data)


def train(data, val, epochs=EPOCHS, lr=LR, verbose=False):
    m = Model()
    compute_scaling(m, data)
    m.w = [0.0] * N_FEATURES
    m.bias = 0.0

    best_val = math.inf
    best_w = [0.0] * N_FEATURES
    best_b = 0.0
    every = epochs // 5 if epochs // 5 > 0 else 1

    for e in range(epochs):
        grad_w = [0.0] * N_FEATURES
        grad_b = 0.0

        for row in data:
            err = m.predict_delta(row[0], row[1], row[2]) - target(row)
            f = get_features(row[0], row[1], row[2])
            for j in range(N_FEATURES):
                grad_w[j] += err * (f[j] - m.mean[j]) / m.std[j]
            grad_b += err

        n = len(data)
        for j in range(N_FEATURES):
            m.w[j] -= lr * (grad_w[j] / n + L2 * m.w[j])
        m.bias -= lr * grad_b / n

        # Early stopping: keep the weights that generalise best, not the last ones.
        if val:
            v = mean_squared_error(m, val)
            if v < best_val:
                best_val = v
                best_b = m.bias
                best_w = list(m.w)

        if verbose and e % every == 0:
            print(f"  epoch {e:4d}   train MSE = {mean_squared_error(m, data):.4f}")

    if val and best_val < math.inf:
        m.bias = best_b
        m.w = best_w
        if verbose:
            print(f"  restored best weights (validation MSE = {best_val:.4f})")

    # Error bar comes from held-out residuals, not training ones.
    ref = val if val else data
    se = 0.0
    for row in ref:
        err = m.predict_delta(row[0], row[1], row[2]) - target(row)
        se += err * err
    m.residual_std = math.sqrt(se / len(ref))
    return m


def evaluate(m, data, name):
    """MAE, RMSE and skill vs persistence (the "tomorrow = today" baseline)."""
    se = 0.0
    ae = 0.0
    base = 0.0
    for row in data:
        p = m.forecast(row[0], row[1], row[2])
        e = p - row[3]
        se += e * e
        ae += abs(e)
        base += (row[3] - row[0]) ** 2
    skill = 100.0 * (1.0 - se / base) if base > 1e-12 else 0.0
    return {
        "name": name,
        "mae": ae / len(data),
        "rmse": math.sqrt(se / len(data)),
        "skill": skill,
    }


def shuffled(data, seed=SEED):
    """Deterministic LCG shuffle, matching the C implementation."""
    idx = list(range(len(data)))
    s = seed
    for i in range(len(idx) - 1, 0, -1):
        s = (s * 1103515245 + 12345) & 0xFFFFFFFF
        j = (s >> 16) % (i + 1)
        idx[i], idx[j] = idx[j], idx[i]
    return [data[i] for i in idx]


def build(n_val=4):
    """Shuffle, split, train. Returns (model, train_rows, val_rows)."""
    rows = shuffled(TRAIN_DATA)
    n_train = len(rows) - n_val
    train_rows = rows[:n_train]
    val_rows = rows[n_train:]
    model = train(train_rows, val_rows)
    return model, train_rows, val_rows


def main():
    model, train_rows, val_rows = build()

    print("=== Weather Forecaster (linear regression) ===")
    print(f"Training on {len(train_rows)} days, validating on {len(val_rows)} held-out days...")

    print("\nLearned weights (scaled inputs, predicting the change)")
    for name, w in zip(FEATURE_NAMES, model.w):
        print(f"  {name:<16} {w:+7.3f}")
    print(f"  {'bias':<16} {model.bias:+7.3f}")

    print("\nAccuracy")
    print(f"  {'set':<12} {'MAE':>6} {'RMSE':>8} {'skill':>11}")
    for rows, name in ((train_rows, "train"), (val_rows, "validation")):
        r = evaluate(model, rows, name)
        print(f"  {r['name']:<12} {r['mae']:6.2f} {r['rmse']:8.2f} {r['skill']:+10.1f}%")

    print("\nForecast (95% band from validation residuals)")
    print(f"  {'today':<33}{'tomorrow'}")
    band = 1.96 * model.residual_std
    for t, h, w in ((23.0, 50.0, 10.0), (18.0, 85.0, 26.0)):
        print(f"  {t:5.1f} C  {h:3.0f}% RH  {w:2.0f} km/h   ->   "
              f"{model.forecast(t, h, w):5.1f} C  +/- {band:.1f} C")


if __name__ == "__main__":
    main()
