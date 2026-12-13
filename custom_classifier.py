import csv
from pathlib import Path

import numpy as np
from sklearn.neighbors import KNeighborsClassifier


class CustomGestureClassifier:
    """Rozpoznaje gesty wlasne metoda k najblizszych sasiadow (k-NN).

    Probki nagrane przez record_gesture.py sa wczytywane z pliku CSV przy starcie,
    wiec "trening" to samo wczytanie danych - trwa ulamek sekundy.
    """

    def __init__(self, data_path: Path, n_neighbors: int, max_distance: float, min_agreement: float):
        self.max_distance = max_distance    # dalej niz to = "to nie jest zaden gest wlasny"
        self.min_agreement = min_agreement  # jaka czesc sasiadow musi wskazac ten sam gest
        self._model = None
        self._labels = np.array([])

        if not data_path.exists():
            return
        with data_path.open(newline="", encoding="utf-8") as f:
            rows = [row for row in csv.reader(f) if row]
        if not rows:
            return

        X = np.array([[float(v) for v in row[1:]] for row in rows], dtype=np.float32)
        self._labels = np.array([row[0] for row in rows])
        k = min(n_neighbors, len(X))  # k nie moze byc wiekszy niz liczba probek
        self._model = KNeighborsClassifier(n_neighbors=k).fit(X, self._labels)

    @property
    def gesture_names(self) -> list[str]:
        return sorted(set(self._labels.tolist()))

    def predict(self, features: np.ndarray) -> tuple[str | None, float, float | None]:
        """Zwraca (nazwa gestu albo None, zgodnosc sasiadow 0..1, srednia odleglosc)."""
        if self._model is None:
            return None, 0.0, None

        distances, indices = self._model.kneighbors(features.reshape(1, -1))
        neighbor_labels = self._labels[indices[0]]
        names, counts = np.unique(neighbor_labels, return_counts=True)
        best = names[np.argmax(counts)]
        agreement = counts.max() / len(neighbor_labels)
        mean_distance = float(distances[0][neighbor_labels == best].mean())

        if mean_distance > self.max_distance or agreement < self.min_agreement:
            return None, agreement, mean_distance
        return str(best), agreement, mean_distance