"""Measure RGB fidelity inside the virtual X11 displays created by integration.py."""
import os
from pathlib import Path
import sys
import time
import tkinter as tk

from PIL import ImageGrab


def probe(outer, outer_auth):
    """Compare the same screen region on both sides of the viewer."""
    root = tk.Tk()
    root.overrideredirect(True)
    width, height = 512, 224
    root.geometry(f"{width}x{height}+96+128")
    canvas = tk.Canvas(root, width=width, height=height, highlightthickness=0, bg="#f5f5f5")
    canvas.pack()
    # Many distinct colors exercise the encoder's photographic-image path.
    for x in range(width):
        color = f"#{x // 2:02x}{255 - x // 2:02x}{(x * 11) % 256:02x}"
        canvas.create_line(x, 0, x, 96, fill=color)
        canvas.create_line(x, 96, x, 128, fill="#ec103f" if x % 2 else "#2075df")
    for row, color in enumerate(("#14273a", "#004fc4", "#bc1b41")):
        canvas.create_text(16, 145 + row * 30, text="Växla 2.0    0123456789    AaBb   |   Xfce",
                           anchor="w", fill=color, font=("DejaVu Sans", 10 + row))
    root.update()
    root.lift()
    root.update()
    x, y = root.winfo_rootx(), root.winfo_rooty()
    box = (x, y, x + width, y + height)
    time.sleep(0.25)
    source = ImageGrab.grab(box, xdisplay=os.environ["DISPLAY"]).convert("RGB")
    if len(set(source.tobytes()[::3])) < 200:
        raise RuntimeError("The test pattern is not visible on the inner display.")
    os.environ["XAUTHORITY"] = str(outer_auth)
    deadline = time.monotonic() + 2
    while True:
        target = ImageGrab.grab(box, xdisplay=outer).convert("RGB")
        if source.tobytes() == target.tobytes() or time.monotonic() > deadline:
            break
        time.sleep(0.1)
    root.destroy()
    pixels = width * height
    different = sum(a != b for a, b in zip(source.getdata(), target.getdata()))
    print(f"RGB check on {outer}: {different} of {pixels} pixels differ", flush=True)
    if different:
        raise RuntimeError("The viewer changed the test pattern.")


if __name__ == "__main__":
    probe(sys.argv[1], Path(sys.argv[2]))
