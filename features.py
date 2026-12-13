import numpy as np

WRIST = 0       # indeks nadgarstka w 21 punktach dloni MediaPipe
MIDDLE_MCP = 9  # nasada palca srodkowego - wyznacza rozmiar dloni


def landmarks_to_features(landmarks, aspect: float) -> np.ndarray:
    """Zamienia 21 punktow dloni na wektor 42 liczb niezalezny od polozenia i rozmiaru dloni.

    aspect = szerokosc / wysokosc obrazu. MediaPipe normalizuje x do szerokosci,
    a y do wysokosci, wiec przy obrazie 16:9 bez tej poprawki dlon bylaby "scisnieta".
    """
    pts = np.array([[lm.x * aspect, lm.y] for lm in landmarks], dtype=np.float32)
    pts -= pts[WRIST]                        # polozenie: nadgarstek w punkcie (0, 0)
    scale = float(np.linalg.norm(pts[MIDDLE_MCP]))
    if scale > 1e-6:
        pts /= scale                         # rozmiar: odleglosc nadgarstek-nasada = 1
    return pts.flatten()