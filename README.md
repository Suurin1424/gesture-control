# Sterowanie gestami (gesture-control)

Aplikacja na Windows do sterowania programami gestami dłoni przed kamerą internetową,
np. przełączania slajdów w prezentacji. Rozpoznawanie dłoni i gestów: MediaPipe
Gesture Recognizer; gesty własne: klasyfikator k-NN na punktach dłoni (scikit-learn).

Projekt na kurs „Interakcja człowiek–komputer” (Politechnika Wrocławska).
Autorzy: Gabriel Szczepański, Dawid Wołyński.

## Wymagania

- Windows 10/11 z kamerą internetową
- Python **3.12** (MediaPipe nie ma gotowych pakietów dla najnowszych wersji Pythona)

## Instalacja

```powershell
git clone https://github.com/Suurin1424/gesture-control.git
cd gesture-control
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Jeśli PowerShell blokuje aktywację: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## Uruchomienie

- **Dwuklik na `Start.bat`** – okno startowe (Start / Stop, konfiguracja, aktywny profil, komunikaty).
- albo z terminala (z aktywnym `.venv`): `python launcher.py` lub bezpośrednio `python main.py`.

Po starcie kliknij w okno sterowanego programu (np. prezentację) – klawisze trafiają do aktywnego okna.
Małe okno podglądu kamery jest zawsze na wierzchu; kolor ramki pokazuje stan:
szary – brak dłoni, pomarańczowy – dłoń przy krawędzi, zielony – gotowe, niebieski – wykonano akcję,
czerwony – pauza.

## Gesty

| Gest | Typ | Domyślna akcja (profil PowerPoint) |
|---|---|---|
| Machnięcie otwartą dłonią w prawo / w lewo | dynamiczny | następny / poprzedni slajd |
| Pięść (`Closed_Fist`) | gotowy | czarny ekran / powrót (`B`) |
| `Trzy` (trzy palce w górę) | własny | pierwszy slajd (`Home`) |
| `Rock` (wskazujący i mały palec) | własny | koniec pokazu (`Esc`) |
| `OK` | własny | pauza / wznowienie rozpoznawania (wszystkie profile) |

Gotowe gesty MediaPipe: `Closed_Fist`, `Open_Palm`, `Pointing_Up`, `Thumb_Up`, `Thumb_Down`,
`Victory`, `ILoveYou`. `Open_Palm` jest warunkiem machnięcia, dlatego domyślnie nie ma klawisza.

## Profile

Każdy profil ma własne przypisania klawiszy i włącza się automatycznie, gdy aktywne jest okno
pasującego programu (nazwa `.exe`, np. `POWERPNT.EXE`) albo okno z fragmentem tytułu
(np. `.pdf` dla PDF-a w przeglądarce). Gdy nic nie pasuje, działa profil **Domyślny**.
Profile tworzy się i edytuje w konfiguratorze (przycisk „Konfiguracja” w oknie startowym
albo `python config_gui.py`).

## Gesty własne

1. W konfiguratorze: **Nagraj nowy gest** (albo `python record_gesture.py NAZWA`).
2. Pokaż gest, wciśnij **spację** i przez ok. 7 s trzymaj go, lekko przesuwając, zbliżając
   i obracając dłoń. Po 200 próbkach nagrywanie kończy się samo; **q** zapisuje.
3. Przypisz gestowi klawisz i kliknij **Zapisz**.

Gest najlepiej nagrać tą ręką, którą będzie się go pokazywać. Próbki są w `data/custom_gestures.csv`;
`--replace` nagrywa gest od nowa.

## Konfiguracja (`config.json`)

| Klucz | Znaczenie |
|---|---|
| `min_score` | minimalna pewność gestu gotowego (0–1) |
| `stable_frames` | ile klatek trzeba trzymać gest, zanim zadziała |
| `release_frames` | ile klatek przerwy, zanim ten sam gest zadziała ponownie |
| `pause_gesture` | gest włączający/wyłączający pauzę |
| `profiles`, `default_profile` | profile i przypisania gest → klawisz |
| `swipe.*` | czułość machnięcia (czas, dystans, kierunek, przerwa po wykryciu) |
| `camera.*` | numer kamery i rozdzielczość |
| `custom.max_distance` | jak bardzo dłoń może różnić się od nagranego gestu własnego |
| `custom.min_agreement` | jaka część najbliższych próbek musi wskazać ten sam gest |

Zmiany wczytywane są przy starcie sterowania (okno startowe restartuje je samo po zapisie konfiguracji).

## Struktura

| Plik | Rola |
|---|---|
| `launcher.py`, `Start.bat` | okno startowe |
| `main.py` | pętla główna: kamera → rozpoznawanie → filtracja → akcja → podgląd |
| `gesture_filter.py` | jeden gest = jedna akcja (stabilność w czasie, blokada powtórzeń) |
| `swipe.py` | wykrywanie machnięć z ruchu nadgarstka |
| `features.py`, `custom_classifier.py` | cechy dłoni i klasyfikator gestów własnych (k-NN) |
| `record_gesture.py` | nagrywanie próbek gestów własnych |
| `window_profiles.py` | wybór profilu według aktywnego okna |
| `actions.py` | wysyłanie klawiszy (pynput) |
| `overlay.py` | rysowanie podglądu |
| `config_gui.py` | konfigurator (tkinter) |
| `models/gesture_recognizer.task` | model MediaPipe |

## Znane ograniczenia

- Programy uruchomione jako administrator nie przyjmują klawiszy od zwykłego programu (ograniczenie Windows).
- Po przeniesieniu folderu projektu trzeba utworzyć `.venv` od nowa (instalacja jak wyżej).
