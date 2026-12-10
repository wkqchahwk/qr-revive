"""Minimal Tkinter GUI: open a photo, recover the QR payload, save a clean copy.

Run:  python -m qr_revive.gui
"""

from __future__ import annotations

import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import cv2
from PIL import Image, ImageTk

from .clipboard import grab_clipboard
from .pipeline import clean_render, load_gray, recover
from .safety import safe_url, sanitize_text, url_host

BG = "#12141a"
FG = "#e8eaf0"
ACCENT = "#5ee08a"
SUB = "#9aa3b2"


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("qr_revive — QR recovery")
        root.configure(bg=BG)
        root.geometry("980x620")
        self.path: Path | None = None
        self.source = None
        self.text: str | None = None
        self.display: str = ""
        self._photo = None
        self._build()

    def _build(self):
        top = tk.Frame(self.root, bg=BG)
        top.pack(fill="x", padx=16, pady=12)
        tk.Label(top, text="qr_revive", bg=BG, fg=FG, font=("Segoe UI", 18, "bold")).pack(
            side="left"
        )
        tk.Label(
            top, text="Recover QR payloads from blurry photos", bg=BG, fg=SUB, font=("Segoe UI", 10)
        ).pack(side="left", padx=12)
        ttk.Button(top, text="Open image", command=self.open_file).pack(side="right", padx=4)
        ttk.Button(top, text="Clipboard", command=self.paste_clipboard).pack(side="right", padx=4)
        self.btn = ttk.Button(top, text="Recover", command=self.start, state="disabled")
        self.btn.pack(side="right", padx=4)

        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True, padx=16, pady=(0, 8))

        self.canvas = tk.Label(
            body, bg="#1b1e26", fg=SUB, text="Open an image to begin", font=("Segoe UI", 11)
        )
        self.canvas.pack(side="left", fill="both", expand=True)

        right = tk.Frame(body, bg=BG, width=360)
        right.pack(side="right", fill="y", padx=(12, 0))
        right.pack_propagate(False)
        tk.Label(right, text="Result", bg=BG, fg=SUB, font=("Segoe UI", 10)).pack(anchor="w")
        self.out = tk.Text(
            right,
            height=8,
            bg="#1b1e26",
            fg=FG,
            wrap="word",
            insertbackground=FG,
            relief="flat",
            font=("Consolas", 11),
        )
        self.out.pack(fill="x", pady=(4, 8))
        self.meta = tk.Label(
            right, text="", bg=BG, fg=SUB, justify="left", anchor="w", font=("Segoe UI", 9)
        )
        self.meta.pack(fill="x")

        row = tk.Frame(right, bg=BG)
        row.pack(fill="x", pady=8)
        ttk.Button(row, text="Copy", command=self.copy).pack(side="left")
        ttk.Button(row, text="Save clean QR", command=self.save_clean).pack(side="left", padx=6)
        ttk.Button(row, text="Open", command=self.open_url).pack(side="left")

        self.auto_open = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            right, text="Open recovered link automatically", variable=self.auto_open
        ).pack(anchor="w")

        self.status = tk.Label(
            self.root, text="Idle", bg=BG, fg=SUB, anchor="w", font=("Segoe UI", 9)
        )
        self.status.pack(fill="x", padx=16, pady=(0, 10))

    # ------------------------------------------------------------------ actions
    def open_file(self):
        p = filedialog.askopenfilename(
            title="Select a QR photo",
            filetypes=[
                ("Images", "*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff"),
                ("All files", "*.*"),
            ],
        )
        if not p:
            return
        self.path = Path(p)
        from .imageio import imread

        img = imread(self.path, cv2.IMREAD_COLOR)
        if img is None:
            messagebox.showerror("Error", "Cannot read this image.")
            return
        self.source = self.path
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        pil = Image.fromarray(rgb)
        pil.thumbnail((560, 520))
        self._photo = ImageTk.PhotoImage(pil)
        self.canvas.configure(image=self._photo, text="")
        self.out.delete("1.0", "end")
        self.text = None
        self.display = ""
        self.meta.configure(text=f"{self.path.name}  ·  {img.shape[1]}×{img.shape[0]}")
        self.btn.configure(state="normal")
        self.status.configure(text="Ready", fg=SUB)

    def paste_clipboard(self):
        gray = grab_clipboard()
        if gray is None:
            self.status.configure(text="No image on the clipboard", fg="#ff6b6b")
            return
        self.source = gray
        self.path = None
        pil = Image.fromarray(gray).convert("RGB")
        pil.thumbnail((560, 520))
        self._photo = ImageTk.PhotoImage(pil)
        self.canvas.configure(image=self._photo, text="")
        self.out.delete("1.0", "end")
        self.text = None
        self.display = ""
        self.meta.configure(text=f"Clipboard image  ·  {gray.shape[1]}×{gray.shape[0]}")
        self.btn.configure(state="normal")
        self.status.configure(text="Ready", fg=SUB)

    def start(self):
        if self.source is None:
            return
        self.btn.configure(state="disabled")
        self.status.configure(text="Recovering... (up to 15 s)", fg=SUB)
        self.out.delete("1.0", "end")
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            gray = load_gray(self.source)
            res = recover(gray, max_seconds=15)
        except Exception as exc:  # pragma: no cover - GUI safety net
            message = str(exc)
            self.root.after(0, lambda: self._fail(message))
            return
        self.root.after(0, lambda: self._done(res))

    def _done(self, res):
        self.btn.configure(state="normal")
        if res.ok:
            self.text = res.text
            self.display = sanitize_text(res.text)
            self.out.insert("1.0", self.display)
            self.meta.configure(
                text=f"v{res.version} · {res.modules} modules · ECC {res.ecc}\n"
                f"{res.stage} · {res.elapsed:.2f}s · {res.attempts} matrices"
            )
            self.status.configure(text="Recovered", fg=ACCENT)
            self.copy()
            url = safe_url(self.text)
            if self.auto_open.get() and url:
                webbrowser.open(url)
                self.status.configure(text=f"Recovered - opened {url_host(url)}", fg=ACCENT)
        else:
            self.text = None
            self.display = ""
            self.status.configure(
                text="Not recovered - try a sharper image or a different angle", fg="#ff6b6b"
            )
            self.meta.configure(text=f"{res.elapsed:.2f}s · {res.attempts} matrices")

    def _fail(self, msg):
        self.btn.configure(state="normal")
        self.status.configure(text="Error", fg="#ff6b6b")
        messagebox.showerror("Error", sanitize_text(msg, 500))

    def copy(self):
        if self.display:
            self.root.clipboard_clear()
            self.root.clipboard_append(self.display)
            self.status.configure(text="Copied to clipboard", fg=ACCENT)

    def save_clean(self):
        if not self.text:
            return
        p = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG", "*.png")])
        if p:
            clean_render(self.text, p)
            self.status.configure(text=f"Saved: {p}", fg=ACCENT)

    def open_url(self):
        url = safe_url(self.text)
        if url:
            webbrowser.open(url)


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
