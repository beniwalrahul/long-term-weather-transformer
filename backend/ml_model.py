import math
import numpy as np
import torch
from torch import nn
from sklearn.preprocessing import StandardScaler

torch.set_num_threads(2)

FEATURES = [
    "temperature_2m_mean",
    "temperature_2m_min",
    "temperature_2m_max",
    "precipitation_sum",
    "relative_humidity_2m_mean",
    "wind_speed_10m_mean",
]

SEQ_LEN = 14
HISTORY_DAYS = 900
EPOCHS = 18


class WeatherTransformer(nn.Module):
    def __init__(self, n_features):
        super().__init__()
        d_model = 64
        self.input_projection = nn.Linear(n_features, d_model)
        self.positional = nn.Parameter(torch.zeros(1, SEQ_LEN, d_model))
        layer = nn.TransformerEncoderLayer(
            d_model=d_model,
            nhead=4,
            dim_feedforward=128,
            dropout=0.10,
            batch_first=True,
            activation="gelu",
        )
        self.encoder = nn.TransformerEncoder(layer, num_layers=2)
        self.norm = nn.LayerNorm(d_model)
        self.head = nn.Sequential(
            nn.Linear(d_model, 64),
            nn.GELU(),
            nn.Linear(64, n_features),
        )

    def forward(self, x):
        x = self.input_projection(x) + self.positional[:, :x.size(1)]
        x = self.encoder(x)
        x = self.norm(x[:, -1])
        return self.head(x)


def _make_sequences(values, seq_len):
    X, y = [], []
    for i in range(len(values) - seq_len):
        X.append(values[i:i + seq_len])
        y.append(values[i + seq_len])
    return np.asarray(X, dtype=np.float32), np.asarray(y, dtype=np.float32)


def transformer_forecast(history_rows, horizon=14):
    """
    Trains a compact Transformer on daily weather and recursively predicts
    the next `horizon` days. This is intentionally a small educational model,
    not a replacement for operational numerical weather prediction.
    """
    clean_rows = []
    for row in history_rows:
        try:
            values_row = [float(row.get(k, 0.0)) for k in FEATURES]
            if all(np.isfinite(values_row)):
                clean_rows.append(values_row)
        except (TypeError, ValueError):
            continue

    values = np.asarray(clean_rows, dtype=np.float32)
    if len(values) < SEQ_LEN + 20:
        raise ValueError(
            f"Not enough clean historical observations for Transformer training: {len(values)}"
        )

    scaler = StandardScaler()
    scaled = scaler.fit_transform(values)
    X, y = _make_sequences(scaled, SEQ_LEN)

    # Keep training light enough for a laptop/demo environment.
    X_t = torch.tensor(X)
    y_t = torch.tensor(y)

    model = WeatherTransformer(len(FEATURES))
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.002, weight_decay=1e-4)
    loss_fn = nn.HuberLoss()

    model.train()
    for _ in range(EPOCHS):
        optimizer.zero_grad()
        pred = model(X_t)
        loss = loss_fn(pred, y_t)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()

    model.eval()
    window = scaled[-SEQ_LEN:].copy()
    predictions = []

    with torch.no_grad():
        for _ in range(horizon):
            x = torch.tensor(window[-SEQ_LEN:], dtype=torch.float32).unsqueeze(0)
            pred = model(x).squeeze(0).numpy()
            predictions.append(pred)
            window = np.vstack([window, pred])

    raw = scaler.inverse_transform(np.asarray(predictions))
    raw[:, 3] = np.maximum(raw[:, 3], 0)
    raw[:, 4] = np.clip(raw[:, 4], 0, 100)
    raw[:, 5] = np.maximum(raw[:, 5], 0)

    return [
        {FEATURES[j]: float(raw[i, j]) for j in range(len(FEATURES))}
        for i in range(horizon)
    ]
