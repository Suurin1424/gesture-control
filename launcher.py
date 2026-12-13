"""Okno startowe: uruchamianie i zatrzymywanie sterowania gestami oraz konfiguracja.

Uruchomienie: dwuklik na Start.bat albo  python launcher.py
"""
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from config_gui import ConfigApp

BASE_DIR = Path(__file__).parent
MAIN_SCRIPT = BASE_DIR / "main.py"
LOG_LINES = 200  # ile ostatnich linii logu trzymac w oknie
# Na Windows nie otwieraj dodatkowego okna konsoli dla main.py
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Launcher:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.process: subprocess.Popen | None = None
        self.lines: queue.Queue[str] = queue.Queue()
        self.config_window: tk.Toplevel | None = None

        root.title("Sterowanie gestami")
        root.minsize(460, 320)
        root.protocol("WM_DELETE_WINDOW", self.on_close)

        header = ttk.Frame(root, padding=10)
        header.pack(fill="x")
        ttk.Label(header, text="Sterowanie gestami", font=("Segoe UI", 14, "bold")).pack(anchor="w")
        self.status = ttk.Label(header, text="Zatrzymane", foreground="gray")
        self.status.pack(anchor="w")
        self.profile = ttk.Label(header, text="Profil: –")
        self.profile.pack(anchor="w")

        buttons = ttk.Frame(root, padding=(10, 0))
        buttons.pack(fill="x")
        self.start_btn = ttk.Button(buttons, text="▶ Start", command=self.start)
        self.start_btn.pack(side="left")
        self.stop_btn = ttk.Button(buttons, text="■ Stop", command=self.stop)
        self.stop_btn.pack(side="left", padx=6)
        self.stop_btn.state(["disabled"])
        ttk.Button(buttons, text="Konfiguracja", command=self.open_config).pack(side="right")

        ttk.Label(root, text="Komunikaty programu:", padding=(10, 10, 10, 2)).pack(anchor="w")
        self.log = tk.Text(root, height=12, state="disabled", wrap="word", font=("Consolas", 9))
        self.log.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.root.after(100, self.poll)

    # ---------- uruchamianie main.py ----------

    def start(self) -> None:
        if self.process is not None:
            return
        env = dict(os.environ, PYTHONIOENCODING="utf-8")  # polskie znaki w komunikatach
        self.process = subprocess.Popen(
            [sys.executable, "-u", str(MAIN_SCRIPT)], cwd=BASE_DIR, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
        # Czytanie wyjscia blokuje, wiec robi to osobny watek; okno odbiera linie przez kolejke.
        threading.Thread(target=self.read_output, args=(self.process,), daemon=True).start()
        self.set_running(True)
        self.write_log("--- Start sterowania (zamknięcie okna podglądu też zatrzymuje) ---")

    def read_output(self, process: subprocess.Popen) -> None:
        for line in process.stdout:
            self.lines.put(line.rstrip())

    def stop(self) -> None:
        if self.process is None:
            return
        self.process.terminate()
        try:
            self.process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.process.kill()

    def poll(self) -> None:
        """Co 100 ms: przepisz nowe linie do logu i sprawdz, czy main.py nadal dziala."""
        while not self.lines.empty():
            line = self.lines.get()
            if line.startswith("Profil: "):
                self.profile.config(text=line)
            self.write_log(line)
        if self.process is not None and self.process.poll() is not None:
            code = self.process.returncode
            self.process = None
            self.set_running(False)
            self.write_log(f"--- Zatrzymano (kod {code}) ---")
        self.root.after(100, self.poll)

    def set_running(self, running: bool) -> None:
        self.status.config(text="Działa" if running else "Zatrzymane",
                           foreground="green" if running else "gray")
        self.start_btn.state(["disabled"] if running else ["!disabled"])
        self.stop_btn.state(["!disabled"] if running else ["disabled"])
        if not running:
            self.profile.config(text="Profil: –")

    def write_log(self, text: str) -> None:
        self.log.config(state="normal")
        self.log.insert("end", text + "\n")
        lines = int(self.log.index("end-1c").split(".")[0])
        if lines > LOG_LINES:
            self.log.delete("1.0", f"{lines - LOG_LINES}.0")
        self.log.see("end")
        self.log.config(state="disabled")

    # ---------- konfiguracja ----------

    def open_config(self) -> None:
        if self.config_window is not None and self.config_window.winfo_exists():
            self.config_window.lift()
            return
        self.config_window = tk.Toplevel(self.root)
        ConfigApp(self.config_window, on_save=self.on_config_saved)

    def on_config_saved(self) -> None:
        """main.py czyta config.json tylko przy starcie - po zapisie restartujemy sterowanie."""
        if self.process is None:
            return
        self.write_log("--- Zmieniono konfigurację: ponowne uruchomienie ---")
        self.stop()
        self.process = None
        self.start()

    def on_close(self) -> None:
        self.stop()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    Launcher(root)
    root.mainloop()
