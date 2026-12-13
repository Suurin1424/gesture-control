"""Nagrywanie probek gestu wlasnego.

Uzycie:
    python record_gesture.py NAZWA             - dopisuje probki gestu NAZWA
    python record_gesture.py NAZWA --replace   - usuwa stare probki NAZWA i nagrywa od nowa

Spacja - start/stop nagrywania, q - wyjscie (probki zapisuja sie przy wyjsciu).
"""
import argparse
import csv
import time
from pathlib import Path

import cv2
import mediapipe as mp

from features import landmarks_to_features
from main import BASE_DIR, create_recognizer, load_config

WINDOW = "Nagrywanie gestu"
FONT = cv2.FONT_HERSHEY_SIMPLEX


def read_rows(path: Path) -> list[list[str]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return [row for row in csv.reader(f) if row]


def write_rows(path: Path, rows: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Nagrywanie gestu wlasnego")
    parser.add_argument("name", help="nazwa gestu, np. OK (bez spacji)")
    parser.add_argument("--replace", action="store_true", help="usun wczesniejsze probki tego gestu")
    args = parser.parse_args()

    config = load_config()
    custom = config["custom"]
    data_path = BASE_DIR / custom["data_path"]
    target = custom["samples_per_gesture"]

    rows = read_rows(data_path)
    if args.replace:
        rows = [row for row in rows if row[0] != args.name]
    existing = sum(1 for row in rows if row[0] == args.name)

    cam = config["camera"]
    cap = cv2.VideoCapture(cam["index"])
    if not cap.isOpened():
        raise RuntimeError(f"Nie udalo sie otworzyc kamery (indeks {cam['index']}).")
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, cam["width"])
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cam["height"])

    new_rows = []
    recording = False
    last_ts = -1
    with create_recognizer() as recognizer:
        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    print("Brak klatki z kamery.")
                    break
                frame = cv2.flip(frame, 1)
                h, w = frame.shape[:2]

                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                ts = max(int(time.perf_counter() * 1000), last_ts + 1)
                last_ts = ts
                result = recognizer.recognize_for_video(mp_image, ts)
                landmarks = result.hand_landmarks[0] if result.hand_landmarks else None

                if recording and landmarks is not None:
                    features = landmarks_to_features(landmarks, w / h)
                    new_rows.append([args.name] + [f"{v:.5f}" for v in features])
                    if len(new_rows) >= target:
                        recording = False
                        print(f"Nagrano {len(new_rows)} probek.")

                preview = cv2.resize(frame, (640, int(640 * h / w)))
                if landmarks is not None:
                    ph, pw = preview.shape[:2]
                    for lm in landmarks:
                        cv2.circle(preview, (int(lm.x * pw), int(lm.y * ph)), 3, (0, 255, 0), -1)
                color = (0, 0, 255) if recording else (255, 255, 255)
                status = "NAGRYWANIE" if recording else "Spacja = start/stop, q = zapisz i wyjdz"
                cv2.putText(preview, f"Gest: {args.name}", (10, 30), FONT, 0.8, (0, 255, 255), 2)
                cv2.putText(preview, status, (10, 60), FONT, 0.6, color, 2)
                cv2.putText(preview, f"Probki: {existing + len(new_rows)} (nowe: {len(new_rows)}/{target})",
                            (10, 90), FONT, 0.6, (255, 255, 255), 2)
                if recording and landmarks is None:
                    cv2.putText(preview, "Brak dloni - probki nie sa zapisywane", (10, 120),
                                FONT, 0.6, (0, 165, 255), 2)

                cv2.imshow(WINDOW, preview)
                key = cv2.waitKey(1) & 0xFF
                if key == ord(" "):
                    recording = not recording
                if key == ord("q") or cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                    break
        finally:
            cap.release()
            cv2.destroyAllWindows()

    write_rows(data_path, rows + new_rows)
    print(f"Zapisano {len(new_rows)} nowych probek gestu '{args.name}' do {data_path}.")


if __name__ == "__main__":
    main()