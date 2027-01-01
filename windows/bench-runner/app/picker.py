"""The Open window of Windows for one .sav file. desk.py runs it in a process of its own, so that neither a hanging window nor a crash in it reaches the dashboard.

    python -B picker.py

Prints the full path as JSON, or null after Cancel. It opens, copies and registers nothing.
"""
import ctypes
import json
from pathlib import Path
import tkinter
from tkinter import filedialog


def pick():
    ctypes.windll.user32.SetProcessDPIAware()           # sharp letters on a scaled screen
    root = tkinter.Tk()
    root.withdraw()
    root.attributes('-topmost', True)                   # The browser is in front. A window that belongs to this one is not opened behind it
    path = filedialog.askopenfilename(parent=root, title='Choose the start save', filetypes=[('ONI save', '*.sav')])
    root.destroy()
    return str(Path(path)) if path else None


if __name__ == '__main__':
    print(json.dumps(pick()))
