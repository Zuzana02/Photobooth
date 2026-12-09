from gpiozero import Button
from signal import pause

button = Button(17)  # GPIO17 = physical pin 11

def on_press():
    print("Button pressed!")

button.when_pressed = on_press  # run on_press() every time the button is pressed
pause()                         # keep the program running and wait
