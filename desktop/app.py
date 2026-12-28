"""VitalPilot desktop window (Tkinter, standard library only).

Author: Aryanmouli Cherupalli. This is the file PyInstaller packages
into VitalPilot.exe for Windows. Voice buttons use the platform speech
tools when present and fall back to typing, saying so plainly.
"""

import os
import sys
import tkinter as tk
from tkinter import scrolledtext

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent import handle, load_state, save_state  # noqa: E402

STATE_PATH = os.environ.get(
    "VITALPILOT_STATE",
    os.path.join(os.path.expanduser("~"), "vitalpilot-state.json"),
)

BG = "#06231C"
PANEL = "#0C352B"
INK = "#EDFAF3"
MUTED = "#A9D8C3"
ACCENT = "#2EE6A8"


class VitalPilotApp:
    def __init__(self, root):
        self.root = root
        root.title("VitalPilot Agent")
        root.geometry("780x660")
        root.configure(bg=BG)
        self.state = load_state(STATE_PATH)

        tk.Label(root, text="VitalPilot", font=("Segoe UI", 26, "bold"),
                 bg=BG, fg=INK).pack(anchor="w", padx=20, pady=(16, 0))
        tk.Label(root, text="Your health habits helper. Habits, water, sleep, steps and "
                            "mood, in plain words. Tracking only, not medical advice.",
                 font=("Segoe UI", 11), bg=BG, fg=MUTED).pack(anchor="w", padx=20)
        mode = "Gemini live" if os.environ.get("GEMINI_API_KEY") else "Offline demo mode (no Gemini key)"
        tk.Label(root, text=mode, font=("Segoe UI", 10, "bold"),
                 bg=BG, fg=ACCENT).pack(anchor="w", padx=20, pady=(4, 10))

        quick = tk.Frame(root, bg=BG)
        quick.pack(fill="x", padx=20, pady=(0, 8))
        for label, command in [
            ("Briefing", "briefing"),
            ("Weekly report", "weekly report"),
            ("Habits", "habits"),
            ("Approvals", "approvals"),
            ("Help", "help"),
        ]:
            tk.Button(quick, text=label, command=lambda c=command: self.send(c),
                      bg=PANEL, fg=INK, font=("Segoe UI", 10), relief="flat",
                      padx=12, pady=5).pack(side="left", padx=(0, 8))

        self.output = scrolledtext.ScrolledText(
            root, wrap=tk.WORD, font=("Segoe UI", 11),
            bg=PANEL, fg=INK, insertbackground=INK, relief="flat")
        self.output.pack(fill="both", expand=True, padx=20, pady=6)
        self.say("VitalPilot", "Say help for commands. Try: add habit morning stretch daily")

        row = tk.Frame(root, bg=BG)
        row.pack(fill="x", padx=20, pady=(6, 18))
        self.entry = tk.Text(row, height=3, font=("Segoe UI", 11), bg=PANEL,
                             fg=INK, insertbackground=INK, relief="flat")
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Control-Return>", lambda _event: self.send())
        tk.Button(row, text="Send", command=lambda: self.send(), bg=ACCENT, fg=BG,
                  font=("Segoe UI", 11, "bold"), relief="flat", padx=18).pack(side="left", padx=(8, 0))
        tk.Button(row, text="Voice", command=self.voice, bg=PANEL, fg=INK,
                  font=("Segoe UI", 11), relief="flat", padx=14).pack(side="left", padx=(8, 0))
        self.entry.focus_set()

    def say(self, who, text):
        self.output.insert(tk.END, f"{who}: {text}\n\n")
        self.output.see(tk.END)

    def send(self, command=None):
        if command is None:
            command = self.entry.get("1.0", tk.END).strip()
            self.entry.delete("1.0", tk.END)
        if not command:
            return
        self.say("You", command)
        result = handle(self.state, command)
        self.state = result["state"]
        save_state(STATE_PATH, self.state)
        self.say("VitalPilot", result["reply"])
        self.speak(result["reply"])

    def voice(self):
        try:
            import speech_recognition  # optional, not bundled
            recognizer = speech_recognition.Recognizer()
            with speech_recognition.Microphone() as source:
                audio = recognizer.listen(source, timeout=5)
            self.entry.insert("1.0", recognizer.recognize_google(audio))
            self.send()
        except Exception:
            self.say("VitalPilot", "Voice input is not available on this "
                                   "machine, so typed input stays on. Type your command below.")

    def speak(self, text):
        try:
            import pyttsx3  # optional, not bundled
            engine = pyttsx3.init()
            engine.say(text[:300])
            engine.runAndWait()
        except Exception:
            pass  # text reply already shown; voice out is best effort


def main():
    root = tk.Tk()
    VitalPilotApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
