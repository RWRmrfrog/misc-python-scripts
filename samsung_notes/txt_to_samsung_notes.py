"""
txt_to_samsung_notes.py
Automates importing .txt files into Samsung Notes via ADB.

Requirements:
  - ADB (Android Platform Tools) installed
      Download: https://developer.android.com/studio/releases/platform-tools
  - USB Debugging enabled on your Samsung:
      Settings > About Phone > tap "Build Number" 7 times
      Then: Settings > Developer Options > enable USB Debugging
  - Samsung Notes open on your device before running this script

Usage:
    python txt_to_samsung_notes.py <input_folder>

Example:
    python txt_to_samsung_notes.py C:/notes/txt
"""

import os
import sys
import subprocess
import time
import shutil


# ─────────────────────────────────────────────
# ADB setup
# ─────────────────────────────────────────────

def run_adb(*args):
    return subprocess.run(["adb"] + list(args), capture_output=True, text=True)


def shell(cmd):
    return subprocess.run(["adb", "shell", cmd], capture_output=True, text=True)


def tap(x, y):
    shell(f"input tap {x} {y}")
    time.sleep(0.4)


def keyevent(code):
    shell(f"input keyevent {code}")
    time.sleep(0.2)
5

# ─────────────────────────────────────────────
# Clipboard paste (supports ALL characters)
# ─────────────────────────────────────────────

def paste_text(text):
    """
    Types text reliably, including special characters,
    by sending characters one-by-one.
    """
    for ch in text:
        if ch == " ":
            shell("input keyevent 62")  # SPACE
        elif ch == "\n":
            shell("input keyevent 66")  # ENTER
        else:
            # escape special shell chars
            if ch in r'"\$`':
                ch = "\\" + ch
            shell(f"input text '{ch}'")
        time.sleep(0.02)


# ─────────────────────────────────────────────
# Coordinates (based on your device)
# ─────────────────────────────────────────────

# You can tweak these slightly if needed
TITLE_POS = (270, 190)
BODY_POS  = (950, 850)
NEW_NOTE  = (930, 2010)
BACK_BTN  = (90, 180)


# ─────────────────────────────────────────────
# Notes automation
# ─────────────────────────────────────────────

def open_new_note():
    tap(*NEW_NOTE)
    time.sleep(2.5)


def type_title(title):
    tap(*TITLE_POS)
    time.sleep(0.3)
    paste_text(title)


def type_body(content):
    tap(*BODY_POS)
    time.sleep(0.3)
    paste_text(content)


def save_and_close():
    # Close keyboard just in case
    keyevent(111)  # ESC
    time.sleep(0.3)

    tap(*BACK_BTN)
    time.sleep(2)


# ─────────────────────────────────────────────
# Checks
# ─────────────────────────────────────────────

def check_device():
    out = run_adb("devices").stdout
    if "\tdevice" not in out:
        print("\nERROR: No device detected.")
        sys.exit(1)


# ─────────────────────────────────────────────
# Main import
# ─────────────────────────────────────────────

def import_notes(folder):
    files = sorted(f for f in os.listdir(folder) if f.lower().endswith(".txt"))

    if not files:
        print("No .txt files found.")
        return

    print(f"\nFound {len(files)} notes.")
    print("\nIMPORTANT:")
    print("1. Unlock your phone")
    print("2. Open Samsung Notes")
    print("3. Stay on the main notes screen")
    print("4. Do NOT touch the phone\n")

    input("Press ENTER to start...")

    for i, filename in enumerate(files, 1):
        path = os.path.join(folder, filename)
        title = os.path.splitext(filename)[0]

        print(f"[{i}/{len(files)}] {filename}")

        with open(path, encoding="utf-8") as f:
            content = f.read().strip()

        if not content:
            print("  Skipped (empty)")
            continue

        open_new_note()
        type_title(title)
        type_body(content)
        save_and_close()

        print("  Done")


# ─────────────────────────────────────────────
# Entry
# ─────────────────────────────────────────────

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python script.py <folder>")
        sys.exit(1)

    folder = sys.argv[1]

    if not os.path.isdir(folder):
        print("Invalid folder.")
        sys.exit(1)

    check_device()
    import_notes(folder)