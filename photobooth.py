import os
# Must be set BEFORE importing picamera2 (same setting as your rpicam-hello command)
os.environ["QT_QPA_PLATFORM"] = "wayland"

from gpiozero import Button
from signal import pause
from datetime import datetime
from picamera2 import Picamera2, Preview
from PIL import Image, ImageDraw, ImageFont
import numpy as np
import time

# ---------- Settings ----------
NUM_PHOTOS = 3             # photos per strip
COUNTDOWN_SECONDS = 3      # countdown before each photo
CAPTURE_SIZE = (1296, 972) # size of each captured photo
PREVIEW_SIZE = (800, 600)  # size of the live preview window
STRIP_PHOTO_WIDTH = 600    # width of each photo inside the strip
PADDING = 30               # white border between photos (pixels)
BOTTOM_SPACE = 90          # extra white space at the bottom of the strip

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
    """Big bold font for the countdown (falls back to the default font)."""
    try:
        return ImageFont.truetype(
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", size)
    except OSError:
        return ImageFont.load_default(size)


def show_text(text):
    """Draw big text over the live preview (the saved photo is not affected)."""
    w, h = PREVIEW_SIZE
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))  # fully transparent
    draw = ImageDraw.Draw(img)
    draw.text((w // 2, h // 2), text, font=get_font(300),
              fill=(255, 255, 255, 230), anchor="mm")
    picam2.set_overlay(np.array(img))


def clear_text():
    picam2.set_overlay(np.zeros((PREVIEW_SIZE[1], PREVIEW_SIZE[0], 4),
                                dtype=np.uint8))


def make_strip(photo_paths, strip_path):
    """Stack the photos vertically on a white background."""
    images = []
    for p in photo_paths:
        img = Image.open(p)
        ratio = STRIP_PHOTO_WIDTH / img.width
        img = img.resize((STRIP_PHOTO_WIDTH, int(img.height * ratio)))
        images.append(img)

    strip_width = STRIP_PHOTO_WIDTH + 2 * PADDING
    strip_height = (sum(i.height for i in images)
                    + PADDING * (len(images) + 1) + BOTTOM_SPACE)

    strip = Image.new("RGB", (strip_width, strip_height), "white")
    y = PADDING
    for img in images:
        strip.paste(img, (PADDING, y))
        y += img.height + PADDING

    strip.save(strip_path, quality=95)


def run_session():
    global busy
    if busy:
        return
    busy = True
    try:
        session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        photo_paths = []

        for n in range(1, NUM_PHOTOS + 1):
            print(f"Photo {n} of {NUM_PHOTOS}")
            for sec in range(COUNTDOWN_SECONDS, 0, -1):
                show_text(str(sec))
                time.sleep(1)
            clear_text()
            path = os.path.join(RAW_DIR, f"{session_id}_{n}.jpg")
            picam2.capture_file(path)  # photo straight from the running camera
            photo_paths.append(path)
            time.sleep(0.5)            # short pause before the next countdown

        strip_path = os.path.join(STRIP_DIR, f"{session_id}_strip.jpg")
        make_strip(photo_paths, strip_path)
        print("Strip saved:", strip_path)
    finally:
        clear_text()
        busy = False  # always allow the next session, even after an error


button.when_pressed = run_session

print("Ready! Press the button to start. Press Ctrl+C to quit.")
pause()
