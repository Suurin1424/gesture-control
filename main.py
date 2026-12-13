import json
import os
import time
from pathlib import Path

import cv2
import mediapipe as mp

from actions import KeyboardActions
from custom_classifier import CustomGestureClassifier
from features import landmarks_to_features
from gesture_filter import GestureFilter
from overlay import draw_overlay
from swipe import SwipeDetector
from window_profiles import ProfileSelector, load_profiles

BASE_DIR = Path(__file__).parent
MODEL_PATH = BASE_DIR / "models" / "gesture_recognizer.task"
CONFIG_PATH = BASE_DIR / "config.json"
WINDOW = "Sterowanie gestami"


def load_config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def create_recognizer():
    options = mp.tasks.vision.GestureRecognizerOptions(
        # Wczytujemy model w Pythonie: MediaPipe na Windows nie otwiera sciezek z polskimi znakami
        base_options=mp.tasks.BaseOptions(model_asset_buffer=MODEL_PATH.read_bytes()),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,
        num_hands=1,
    )
    return mp.tasks.vision.GestureRecognizer.create_from_options(options)


def top_gesture(result) -> tuple[str | None, float]:
    """Najbardziej prawdopodobny gest pierwszej wykrytej dloni."""
    if not result.gestures:
        return None, 0.0
    best = result.gestures[0][0]
    return best.category_name, best.score


def main() -> None:
    config = load_config()
    gesture_filter = GestureFilter(
        stable_frames=config["stable_frames"],
        release_frames=config["release_frames"],
        min_score=config["min_score"],
    )
    profiles, default_profile = load_profiles(config)
    # Osobny zestaw klawiszy dla kazdego profilu; walidacja wszystkich od razu przy starcie.
    actions_by_profile = {name: KeyboardActions(p["mappings"]) for name, p in profiles.items()}
    # Okna wlasnego programu (podglad, okno startowe = proces nadrzedny) nie zmieniaja profilu.
    selector = ProfileSelector(profiles, default_profile, ignore_pids={os.getpid(), os.getppid()})
    print(f"Profile: {', '.join(profiles)} (domyslny: {default_profile})")
    swipe_detector = SwipeDetector(**config["swipe"])

    custom_cfg = config["custom"]
    custom = CustomGestureClassifier(
        data_path=BASE_DIR / custom_cfg["data_path"],
        n_neighbors=custom_cfg["n_neighbors"],
        max_distance=custom_cfg["max_distance"],
        min_agreement=custom_cfg["min_agreement"],
    )
    print(f"Gesty wlasne: {custom.gesture_names or 'brak'}")

    # Gest pauzy wlacza i wylacza wykonywanie akcji. Nie moze miec jednoczesnie klawisza.
    pause_gesture = config.get("pause_gesture")
    for name, profile in profiles.items():
        if pause_gesture and pause_gesture in profile["mappings"]:
            raise ValueError(f"Gest pauzy '{pause_gesture}' nie moze miec klawisza (profil {name}).")
    paused = False

    cam = config["camera"]
    cap = cv2.VideoCapture(cam["index"])
    if not cap.isOpened():
        raise RuntimeError(f"Nie udalo sie otworzyc kamery (indeks {cam['index']}).")
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, cam["width"])
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cam["height"])

    # Kamera moze nie obslugiwac zadanej rozdzielczosci i wybrac najblizsza - sprawdzamy, co dostalismy.
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"Rozdzielczosc kamery: {width}x{height}")

    last_ts = -1
    last_action = "-"
    last_action_t = None
    active_profile = None

    preview_size = (640, int(640 * height / width))  # (szerokosc, wysokosc) - kolejnosc dla cv2.resize
    cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(WINDOW, 480, int(480 * height / width))
    cv2.setWindowProperty(WINDOW, cv2.WND_PROP_TOPMOST, 1)

    with create_recognizer() as recognizer:
        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    print("Brak klatki z kamery.")
                    break
                frame = cv2.flip(frame, 1)

                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                ts = max(int(time.perf_counter() * 1000), last_ts + 1)
                last_ts = ts
                t = ts / 1000
                result = recognizer.recognize_for_video(mp_image, ts)

                profile = selector.update(t)
                if profile != active_profile:
                    active_profile = profile
                    actions = actions_by_profile[profile]
                    mapped = set(profiles[profile]["mappings"])
                    if pause_gesture:
                        mapped.add(pause_gesture)  # pasek postepu takze dla gestu pauzy
                    print(f"Profil: {profile}", flush=True)

                landmarks = result.hand_landmarks[0] if result.hand_landmarks else None
                gesture, score = top_gesture(result)

                # Gest wlasny ma pierwszenstwo, jesli klasyfikator jest go pewien.
                custom_distance = None
                if landmarks is not None:
                    h, w = frame.shape[:2]
                    features = landmarks_to_features(landmarks, w / h)
                    custom_name, custom_score, custom_distance = custom.predict(features)
                    if custom_name is not None:
                        gesture, score = custom_name, custom_score

                fired = gesture_filter.update(gesture, score)
                if fired is not None and fired == pause_gesture:
                    paused = not paused
                    last_action = "Pauza" if paused else "Wznowiono"
                    last_action_t = t
                    print(f"Akcja: {last_action}")
                elif fired is not None and not paused and actions.execute(fired):
                    last_action, last_action_t = fired, t
                    print(f"Akcja: {fired}")

                # W pauzie nie sledzimy ruchu - gestykulacja nie moze przewinac slajdu.
                if not paused:
                    swipe = swipe_detector.update(landmarks, gesture, t)
                    if swipe is not None and actions.execute(swipe):
                        last_action, last_action_t = swipe, t
                        print(f"Akcja: {swipe}")

                preview = cv2.resize(frame, preview_size)
                draw_overlay(preview, landmarks, gesture, score, mapped, gesture_filter,
                             swipe_detector, t, last_action, last_action_t, paused, pause_gesture)
                if custom_distance is not None:
                    cv2.putText(preview, f"Odl. od gestu wlasnego: {custom_distance:.2f}",
                                (10, 90), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
                # putText nie obsluguje polskich znakow - zamieniamy je na lacinskie odpowiedniki
                profile_ascii = profile.translate(str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ"))
                cv2.putText(preview, f"Profil: {profile_ascii}", (10, 110),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)

                cv2.imshow(WINDOW, preview)
                key = cv2.waitKey(1) & 0xFF
                if key == ord("q") or cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                    break
        finally:
            cap.release()
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()