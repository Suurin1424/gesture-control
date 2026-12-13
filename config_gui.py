"""Konfigurator gestów: profile, przypisanie klawiszy, gest pauzy i gesty własne.

Uruchomienie:  python config_gui.py   (albo przycisk "Konfiguracja" w launcher.py)
Zmiany zapisują się do config.json. main.py wczytuje je przy następnym starcie.
"""
import csv
import json
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, simpledialog, ttk

from actions import parse_key
from window_profiles import load_profiles

BASE_DIR = Path(__file__).parent
CONFIG_PATH = BASE_DIR / "config.json"

BUILTIN_GESTURES = ["Closed_Fist", "Open_Palm", "Pointing_Up", "Thumb_Up",
                    "Thumb_Down", "Victory", "ILoveYou"]
SWIPE_GESTURES = ["Swipe_Right", "Swipe_Left"]

NONE = "(brak)"
# Klawisze do wyboru z listy (nazwy jak w pynput.keyboard.Key albo pojedyncze znaki)
KEY_CHOICES = [NONE, "right", "left", "up", "down", "space", "enter", "page_down",
               "page_up", "home", "end", "esc", "f5", "b", "w",
               "media_play_pause", "media_next", "media_previous",
               "media_volume_up", "media_volume_down"]

# Nazwy klawiszy w tkinter (event.keysym) -> nazwy w pynput
TK_TO_PYNPUT = {"Right": "right", "Left": "left", "Up": "up", "Down": "down",
                "space": "space", "Return": "enter", "Escape": "esc", "Tab": "tab",
                "BackSpace": "backspace", "Delete": "delete", "Home": "home", "End": "end",
                "Prior": "page_up", "Next": "page_down"}
TK_TO_PYNPUT.update({f"F{i}": f"f{i}" for i in range(1, 13)})



def load_custom_names(data_path: Path) -> list[str]:
    if not data_path.exists():
        return []
    with data_path.open(newline="", encoding="utf-8") as f:
        return sorted({row[0] for row in csv.reader(f) if row})


def remove_custom_gesture(data_path: Path, name: str) -> None:
    with data_path.open(newline="", encoding="utf-8") as f:
        rows = [row for row in csv.reader(f) if row and row[0] != name]
    with data_path.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)


def split_list(text: str) -> list[str]:
    """'a.exe, b.exe' -> ['a.exe', 'b.exe']"""
    return [part.strip() for part in text.split(",") if part.strip()]


class ConfigApp:
    def __init__(self, master: tk.Misc, on_save=None):
        """master: tk.Tk (samodzielnie) albo tk.Toplevel (z launcher.py).
        on_save: funkcja wywolywana po udanym zapisie (launcher restartuje wtedy sterowanie)."""
        self.master = master
        self.on_save = on_save
        self.config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        self.profiles, self.default = load_profiles(self.config)
        self.data_path = BASE_DIR / self.config["custom"]["data_path"]
        self.current = self.default              # profil wyswietlany w tabeli
        self.vars: dict[str, tk.StringVar] = {}  # gest -> wybrany klawisz (dla self.current)
        self.recording = None                    # proces record_gesture.py, gdy trwa nagrywanie
        self.capture_target = None               # gest, dla ktorego czekamy na nacisniecie klawisza

        master.title("Konfiguracja gestów")
        master.resizable(False, False)
        master.bind("<KeyPress>", self.on_key)

        # --- wybor profilu ---
        top = ttk.LabelFrame(master, text="Profil (zestaw klawiszy dla danego programu)", padding=10)
        top.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 0))
        self.profile_var = tk.StringVar(value=self.current)
        self.profile_box = ttk.Combobox(top, textvariable=self.profile_var, state="readonly", width=24)
        self.profile_box.grid(row=0, column=0, padx=(0, 6))
        self.profile_box.bind("<<ComboboxSelected>>", self.on_profile_selected)
        ttk.Button(top, text="Nowy profil", command=self.new_profile).grid(row=0, column=1, padx=2)
        self.delete_profile_btn = ttk.Button(top, text="Usuń profil", command=self.delete_profile)
        self.delete_profile_btn.grid(row=0, column=2, padx=2)
        self.default_label = ttk.Label(top, foreground="gray")
        self.default_label.grid(row=0, column=3, padx=6, sticky="w")

        ttk.Label(top, text="Programy (.exe, po przecinku):").grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.processes_var = tk.StringVar()
        self.processes_entry = ttk.Entry(top, textvariable=self.processes_var, width=50)
        self.processes_entry.grid(row=1, column=1, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Label(top, text="Fragment tytułu okna (po przecinku):").grid(row=2, column=0, sticky="w", pady=(4, 0))
        self.titles_var = tk.StringVar()
        self.titles_entry = ttk.Entry(top, textvariable=self.titles_var, width=50)
        self.titles_entry.grid(row=2, column=1, columnspan=3, sticky="w", pady=(4, 0))

        # --- tabela gestow ---
        self.table = ttk.Frame(master, padding=10)
        self.table.grid(row=1, column=0, sticky="nsew")

        # --- dol: pauza, nagrywanie, zapis ---
        bottom = ttk.Frame(master, padding=(10, 0, 10, 10))
        bottom.grid(row=2, column=0, sticky="ew")
        ttk.Label(bottom, text="Gest pauzy (wszystkie profile):").pack(side="left")
        self.pause_var = tk.StringVar(value=self.config.get("pause_gesture") or NONE)
        self.pause_box = ttk.Combobox(bottom, textvariable=self.pause_var, state="readonly", width=14)
        self.pause_box.pack(side="left", padx=(4, 16))
        self.record_btn = ttk.Button(bottom, text="Nagraj nowy gest", command=self.record_new)
        self.record_btn.pack(side="left")
        ttk.Button(bottom, text="Zapisz", command=self.save).pack(side="right")

        self.status = ttk.Label(master, padding=(10, 0, 10, 10), foreground="gray")
        self.status.grid(row=3, column=0, sticky="w")
        self.show_profile(self.current)

    # ---------- profile ----------

    def show_profile(self, name: str) -> None:
        self.current = name
        profile = self.profiles[name]
        self.profile_box.config(values=list(self.profiles))
        self.profile_var.set(name)
        is_default = name == self.default
        self.default_label.config(text="domyślny – gdy żaden inny profil nie pasuje" if is_default else "")
        self.delete_profile_btn.state(["disabled"] if is_default else ["!disabled"])
        state = ["disabled"] if is_default else ["!disabled"]
        for widget in (self.processes_entry, self.titles_entry):
            widget.state(state)
        self.processes_var.set(", ".join(profile["processes"]))
        self.titles_var.set(", ".join(profile["titles"]))
        self.build_table()

    def store_current(self) -> None:
        """Przepisuje to, co widac w oknie, do self.profiles (jeszcze bez zapisu na dysk)."""
        profile = self.profiles[self.current]
        # Gesty spoza tabeli (np. wlasne, ktorych probek nie ma na tym komputerze) zostaja bez zmian.
        mappings = {g: k for g, k in profile["mappings"].items() if g not in self.vars}
        for gesture, var in self.vars.items():
            value = var.get().strip()
            if value not in ("", NONE):
                mappings[gesture] = value
        profile["mappings"] = mappings
        if self.current != self.default:
            profile["processes"] = split_list(self.processes_var.get())
            profile["titles"] = split_list(self.titles_var.get())

    def on_profile_selected(self, _event=None) -> None:
        self.store_current()
        self.show_profile(self.profile_var.get())

    def new_profile(self) -> None:
        name = simpledialog.askstring("Nowy profil", "Nazwa profilu (np. Spotify):", parent=self.master)
        if not name or not name.strip():
            return
        name = name.strip()
        if name in self.profiles:
            messagebox.showerror("Błąd", f"Profil {name} już istnieje.", parent=self.master)
            return
        self.store_current()
        # Nowy profil startuje od kopii przypisan profilu domyslnego.
        self.profiles[name] = {"processes": [], "titles": [],
                               "mappings": dict(self.profiles[self.default]["mappings"])}
        self.show_profile(name)
        self.status.config(text="Wpisz nazwę programu (.exe) lub fragment tytułu okna, potem zmień klawisze.")

    def delete_profile(self) -> None:
        if self.current == self.default:
            return
        if not messagebox.askyesno("Usuń profil", f"Usunąć profil {self.current}?", parent=self.master):
            return
        del self.profiles[self.current]
        self.vars = {}
        self.show_profile(self.default)

    # ---------- tabela gestow ----------

    def build_table(self) -> None:
        for child in self.table.winfo_children():
            child.destroy()
        custom = load_custom_names(self.data_path)
        rows = ([(g, "gotowy") for g in BUILTIN_GESTURES]
                + [(g, "machnięcie") for g in SWIPE_GESTURES]
                + [(g, "własny") for g in custom])
        self.pause_box.config(values=[NONE] + [g for g, kind in rows if kind != "machnięcie"])

        for col, text in enumerate(["Gest", "Typ", "Akcja (klawisz)", ""]):
            ttk.Label(self.table, text=text, font=("Segoe UI", 9, "bold")).grid(
                row=0, column=col, sticky="w", padx=4, pady=(0, 6))

        mappings = self.profiles[self.current]["mappings"]
        self.vars = {}
        for r, (gesture, kind) in enumerate(rows, start=1):
            var = tk.StringVar(value=mappings.get(gesture, NONE))
            self.vars[gesture] = var
            ttk.Label(self.table, text=gesture).grid(row=r, column=0, sticky="w", padx=4, pady=2)
            ttk.Label(self.table, text=kind, foreground="gray").grid(row=r, column=1, sticky="w", padx=4)
            ttk.Combobox(self.table, textvariable=var, values=KEY_CHOICES, width=18).grid(
                row=r, column=2, padx=4)
            ttk.Button(self.table, text="Naciśnij klawisz",
                       command=lambda g=gesture: self.start_capture(g)).grid(row=r, column=3, padx=4)
            if kind == "własny":
                ttk.Button(self.table, text="Nagraj ponownie",
                           command=lambda g=gesture: self.record(g, replace=True)).grid(row=r, column=4, padx=2)
                ttk.Button(self.table, text="Usuń",
                           command=lambda g=gesture: self.delete_custom(g)).grid(row=r, column=5, padx=2)

        swipe_req = self.config["swipe"].get("required_gesture")
        if swipe_req:
            ttk.Label(self.table, foreground="gray",
                      text=f"Uwaga: {swipe_req} jest warunkiem machnięcia – "
                           f"przypisanie mu klawisza spowoduje akcję przy każdym machnięciu.").grid(
                row=len(rows) + 1, column=0, columnspan=6, sticky="w", padx=4, pady=(8, 0))

    # ---------- przechwytywanie klawisza ----------

    def start_capture(self, gesture: str) -> None:
        self.capture_target = gesture
        self.status.config(text=f"Naciśnij klawisz dla gestu {gesture}…")

    def on_key(self, event) -> None:
        if self.capture_target is None:
            return
        name = TK_TO_PYNPUT.get(event.keysym)
        if name is None and len(event.char) == 1 and event.char.isprintable() and event.char != " ":
            name = event.char.lower()
        if name is None:
            self.status.config(text=f"Klawisz {event.keysym} nie jest obsługiwany – wybierz z listy.")
        else:
            self.vars[self.capture_target].set(name)
            self.status.config(text=f"{self.capture_target} → {name}")
        self.capture_target = None

    # ---------- gesty wlasne ----------

    def record_new(self) -> None:
        name = simpledialog.askstring("Nowy gest", "Nazwa gestu (bez spacji):", parent=self.master)
        if not name:
            return
        name = name.strip()
        if " " in name or name in BUILTIN_GESTURES or name in SWIPE_GESTURES:
            messagebox.showerror("Błąd", "Nazwa nie może mieć spacji ani pokrywać się z gestem gotowym.",
                                 parent=self.master)
            return
        self.record(name, replace=False)

    def record(self, name: str, replace: bool) -> None:
        if self.recording is not None:
            return
        self.store_current()
        cmd = [sys.executable, str(BASE_DIR / "record_gesture.py"), name]
        if replace:
            cmd.append("--replace")
        self.recording = subprocess.Popen(cmd, cwd=BASE_DIR)
        self.record_btn.state(["disabled"])
        self.status.config(text=f"Nagrywanie gestu {name} w osobnym oknie (spacja = start, q = zapisz)…")
        self.master.after(500, self.check_recording)

    def check_recording(self) -> None:
        if self.recording.poll() is None:  # proces nadal dziala
            self.master.after(500, self.check_recording)
            return
        self.recording = None
        self.record_btn.state(["!disabled"])
        self.status.config(text="Nagrywanie zakończone. Przypisz akcję i kliknij Zapisz.")
        self.build_table()

    def delete_custom(self, name: str) -> None:
        if not messagebox.askyesno("Usuń gest", f"Usunąć wszystkie próbki gestu {name}?", parent=self.master):
            return
        self.store_current()
        remove_custom_gesture(self.data_path, name)
        for profile in self.profiles.values():
            profile["mappings"].pop(name, None)
        if self.pause_var.get() == name:
            self.pause_var.set(NONE)
        self.build_table()
        self.status.config(text=f"Usunięto próbki gestu {name}. Kliknij Zapisz, aby zaktualizować config.json.")

    # ---------- zapis ----------

    def save(self) -> None:
        self.store_current()
        pause = self.pause_var.get()
        pause = None if pause == NONE else pause

        for name, profile in self.profiles.items():
            for gesture, key in profile["mappings"].items():
                try:
                    parse_key(key)  # ta sama walidacja co w main.py
                except ValueError:
                    messagebox.showerror("Błąd", f"Profil {name}: nieznany klawisz '{key}' dla gestu {gesture}.",
                                         parent=self.master)
                    return
            if pause and pause in profile["mappings"]:
                messagebox.showerror("Błąd", f"Gest pauzy {pause} ma klawisz w profilu {name} – usuń go.",
                                     parent=self.master)
                return

        self.config.pop("mappings", None)  # stary format zastapiony profilami
        self.config["default_profile"] = self.default
        self.config["profiles"] = self.profiles
        self.config["pause_gesture"] = pause
        CONFIG_PATH.write_text(json.dumps(self.config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        self.status.config(text="Zapisano config.json.")
        if self.on_save is not None:
            self.on_save()


if __name__ == "__main__":
    root = tk.Tk()
    ConfigApp(root)
    root.mainloop()