import os
# Must be set BEFORE importing picamera2
os.environ["QT_QPA_PLATFORM"] = "wayland"

import subprocess
import threading
import time
from datetime import datetime
from signal import pause

import numpy as np
from gpiozero import Button
from picamera2 import Picamera2, Preview
from PIL import Image, ImageDraw, ImageFont

# ---------- Settings ----------
NUM_PHOTOS = 3             # photos per strip
COUNTDOWN_SECONDS = 3      # countdown before each photo
CAPTURE_SIZE = (1296, 972) # size of each captured photo
PREVIEW_SIZE = (800, 600)  # size of the live preview window
STRIP_PHOTO_WIDTH = 600    # width of each photo inside the strip
PADDING = 30               # white border between photos (pixels)
BOTTOM_SPACE = 90          # extra white space at the bottom of the strip

# Printer settings
PRINT_ENABLED = True                    # set to False to disable printing
PRINTER_ADDRESS = "6A:F0:0D:CD:C6:AF"   # Bluetooth address of the printer
TIMINI_DIR = os.path.expanduser("~/TiMini-Print")
TIMINI_PYTHON = os.path.join(TIMINI_DIR, "venv/bin/python3")

BASE_DIR = os.path.expanduser("~/Photobooth")
RAW_DIR = os.path.join(BASE_DIR, "raw")       # single photos
STRIP_DIR = os.path.join(BASE_DIR, "strips")  # finished strips
os.makedirs(RAW_DIR, exist_ok=True)
os.makedirs(STRIP_DIR, exist_ok=True)

# ---------- Camera: open once, keep the live preview running ----------
picam2 = Picamera2()
config = picam2.create_preview_configuration(main={"size": CAPTURE_SIZE})
picam2.configure(config)
picam2.start_preview(Preview.QT, width=PREVIEW_SIZE[0], height=PREVIEW_SIZE[1])
picam2.start()

button = Button(17, bounce_time=0.1)  # GPIO17 = physical pin 11
busy = False  # blocks new sessions while one is running


def get_font(size):
    """Load a bold font, fall back to the default one."""
    try:
        return ImageFont.truetype(
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", size)
    except OSError:
        return ImageFont.load_default(size)


def show_text(text):
    """Show big white text in the middle of the live preview."""
    img = Image.new("RGBA", PREVIEW_SIZE, (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    font = get_font(250)
    bbox = draw.textbbox((0, 0), text, font=font)
    w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x = (PREVIEW_SIZE[0] - w) // 2 - bbox[0]
    y = (PREVIEW_SIZE[1] - h) // 2 - bbox[1]
    draw.text((x, y), text, font=font, fill=(255, 255, 255, 255),
              stroke_width=6, stroke_fill=(0, 0, 0, 255))
    picam2.set_overlay(np.array(img))


def clear_text():
    """Remove the text from the live preview."""
    empty = np.zeros((PREVIEW_SIZE[1], PREVIEW_SIZE[0], 4), dtype=np.uint8)
    picam2.set_overlay(empty)


def make_strip(photo_paths, strip_path):
    """Put the photos below each other on a white background."""
    photos = []
    for path in photo_paths:
        img = Image.open(path).convert("RGB")
        ratio = STRIP_PHOTO_WIDTH / img.width
        img = img.resize((STRIP_PHOTO_WIDTH, int(img.height * ratio)))
        photos.append(img)

    strip_width = STRIP_PHOTO_WIDTH + 2 * PADDING
    strip_height = PADDING + sum(p.height + PADDING for p in photos) + BOTTOM_SPACE
    strip = Image.new("RGB", (strip_width, strip_height), "white")

    y = PADDING
    for p in photos:
        strip.paste(p, (PADDING, y))
        y += p.height + PADDING

    strip.save(strip_path, quality=95)


def print_strip(strip_path):
    """Print the strip in a background thread so the camera keeps running."""
    def worker():
        scan = None
        try:
            # Keep a Bluetooth scan running, otherwise the Pi forgets the printer
            scan = subprocess.Popen(
                ["bluetoothctl", "--timeout", "40", "scan", "on"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(8)
            result = subprocess.run(
                [TIMINI_PYTHON, "timiniprint_command_line.py",
                 "--bluetooth", PRINTER_ADDRESS, strip_path],
                cwd=TIMINI_DIR, timeout=90, capture_output=True, text=True)
            print("Printer finished, return code:", result.returncode)
        except Exception as e:
            print("Printing failed:", e)
        finally:
            if scan is not None:
                scan.terminate()

    threading.Thread(target=worker, daemon=True).start()


def run_session():
    """One full session: countdown + photo, repeated, then build and print the strip."""
    global busy
    if busy:
        return
    busy = True
    try:
        session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        photo_paths = []

        for n in range(1, NUM_PHOTOS + 1):
            for seconds in range(COUNTDOWN_SECONDS, 0, -1):
                show_text(str(seconds))
                time.sleep(1)
            clear_text()
            time.sleep(0.2)

            photo_path = os.path.join(RAW_DIR, f"{session_id}_{n}.jpg")
            picam2.capture_file(photo_path)
            photo_paths.append(photo_path)
            time.sleep(0.5)

        strip_path = os.path.join(STRIP_DIR, f"{session_id}_strip.jpg")
        make_strip(photo_paths, strip_path)
        print("Strip saved:", strip_path)

        if PRINT_ENABLED:
            print_strip(strip_path)
    finally:
        clear_text()
        busy = False


button.when_pressed = run_session
print("Ready! Press the button to start. Press Ctrl+C to quit.")
pause()
