# Air Strings

**A musical instrument made of air.** Stretch strings between your hands in front of a webcam, then pluck them with a finger. Short strings play high notes, and faster movements play louder.

![A harp of eight strings with a new string being stretched between two pinch points](images/play.png)

Air Strings is a desktop app written in Python. It works with a webcam or with just a mouse. The camera image is processed on your computer and is never uploaded.

## Features

- **Hand control:** add, move, tune and delete strings in the air
- **Full-window camera view** with the strings drawn on top
- **Synthesised sound:** every note is computed, with no audio samples
- **Five scales:** pentatonic, C major, A minor, chromatic and free
- **Three sounds:** nylon, steel and muted
- **Ready-made harp** with eight strings, so you can play right away
- **Undo** for adding, moving, deleting and clearing strings

## Getting started

You need Python 3 (developed on 3.11). A webcam is optional.

```
git clone https://github.com/igasmiga/Air-string.git
cd Air-string
pip install -r requirements.txt
python air_strings.py
```

Choose **Play with camera** or **Play with mouse** on the start screen. The first time you turn the camera on, the app downloads a hand tracking model (about 8 MB), so you need an internet connection once.

If you only want to use the mouse, `pip install pygame numpy` is enough.

## Controls

To pinch, touch your thumb and index finger together.

| Action | Hands | Mouse |
|---|---|---|
| Play | Cross a string with your index finger | Move the cursor across a string |
| Add a string | Pinch with both hands in an empty spot, stretch, let go | Drag in an empty spot |
| Move a string | Pinch its middle and move | Drag its middle |
| Tune a string | Pinch one end and pull | Drag one end |
| Delete a string | Carry it by the middle to **Drop here to delete** | Right-click it |

Keyboard: `Ctrl+Z` undoes the last change, and `C` turns the camera on or off.

## How it works

1. **Hand tracking.** MediaPipe Hand Landmarker finds 21 points on each hand. It runs in a background thread, so a slow camera does not hold up the interface.
2. **Pinch detection.** The distance between thumb and index finger is compared with the size of the hand. Separate thresholds for closing and opening prevent flicker.
3. **Smoothing.** A One Euro filter removes jitter when the hand is still and keeps the delay low when it moves.
4. **Plucking.** The app checks whether the path of the fingertip between two frames crosses a string, so fast movements are not skipped.
5. **Pitch.** Frequency is inversely proportional to string length, as on a real string, and is then snapped to the chosen scale.
6. **Sound.** Notes are made with Karplus-Strong plucked-string synthesis.

## Tips

- Good, even light makes hand tracking steadier.
- If pinches are hard to trigger, raise `PINCH_CLOSE` at the top of `air_strings.py`. Keep it below `PINCH_OPEN`.
- Strings lie flat in the plane of the image, because one webcam gives little depth information.

## Built with

[pygame](https://www.pygame.org), [NumPy](https://numpy.org), [OpenCV](https://opencv.org) and [MediaPipe Hand Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker).

Created by [igasmiga](https://github.com/igasmiga).
