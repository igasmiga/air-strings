# Air Strings

**A musical instrument made of air.** Stretch strings between your hands in front of a webcam, then pluck them with a finger. Short strings play high notes, and faster movements play louder.

[![Hands stretching, moving, plucking and retuning strings in front of a webcam](images/demo.gif)](video-how-does-it-work.mp4)

**[Watch the full video: how does it work?](video-how-does-it-work.mp4)** (32 seconds)

Contents: [Video guide](#what-happens-in-the-video) · [Getting started](#getting-started) · [Controls](#controls) · [How it works](#how-it-works) · [Where the ideas come from](#where-the-ideas-come-from) · [Limitations](#limitations)

## What happens in the video

| Time | What you see |
|---|---|
| 0:02 | Both hands pinch, and a string appears between them. Opening the fingers leaves it in the air |
| 0:04 | A second string is stretched. The note name changes with its length |
| 0:07 | One hand grabs the middle of a string and moves it |
| 0:12 | A third string is added |
| 0:18 | An index finger crosses the strings and plays them. They vibrate on screen |
| 0:25 | One end is pulled outwards. The string gets longer and drops from E4 to A2 |

## Getting started

You need Python 3.11 or 3.12 (the versions it was tested with). A webcam is optional, because everything also works with a mouse.

```
git clone https://github.com/igasmiga/Air-strings.git
cd Air-strings
pip install -r requirements.txt
python air_strings.py
```

This is the start screen:

![Start screen with the title Air Strings, the buttons Play with camera and Play with mouse, and a harp of eight strings](images/start.png)

Choose **Play with camera** or **Play with mouse**. The first time you turn the camera on, the app downloads a hand tracking model (about 8 MB), so you need an internet connection once. The camera image is processed on your computer and is never uploaded.

![The app without a camera: a ready-made harp and a new string being stretched](images/play.png)

## Controls

To pinch, touch your thumb and index finger together.

| Action | Hands | Mouse |
|---|---|---|
| Play | Cross a string with your index finger | Move the cursor across a string |
| Add a string | Pinch with both hands in an empty spot, stretch, let go | Drag in an empty spot |
| Move a string | Pinch its middle and move | Drag its middle |
| Tune a string | Pinch one end and pull | Drag one end |
| Delete a string | Carry it by the middle to **Drop here to delete** | Right-click it |

The buttons at the bottom load a ready-made harp, undo or clear, and switch between five scales and three sounds. `Ctrl+Z` also undoes, and `C` turns the camera on or off.

## How it works

```mermaid
flowchart LR
    A[Webcam] --> B[Find 21 points<br>on each hand]
    B --> C[Smooth out<br>the jitter]
    C --> D{Fingers<br>pinched?}
    D -->|Yes| E[Create, move<br>or tune a string]
    D -->|No| F{Fingertip crossed<br>a string?}
    F -->|Yes| G[Play the note and<br>make the string vibrate]
```

### 1. Seeing the hands

MediaPipe finds 21 points on each hand in every camera frame. The app mainly uses the tips of the thumb and index finger. Tracking runs in a background thread, so a slow camera does not hold up the interface.

### 2. Recognising a pinch

The gap between thumb and index finger is divided by the size of the hand, so it does not matter how far you are from the camera. A pinch starts when the gap is below 30% of the hand size and ends when it is above 48%. With a single limit, a hand hovering near it would flicker between open and closed.

### 3. Plucking a string

A camera takes a limited number of pictures per second, and a quick finger can be on one side of a string in one frame and on the other side in the next. The app therefore draws a line between the two fingertip positions and checks whether it crosses the string. The speed of the finger sets the volume.

### 4. Choosing the note

The frequency is a constant divided by the length of the string:

```
frequency = 88 Hz / (string length / window width)
```

Half the length gives twice the frequency, which is one octave higher. The result is then moved to the nearest note of the chosen scale, so it is easy to play in tune. The **Free** scale turns this off.

### 5. Making the sound

There are no recordings in this project. Each note starts as a very short burst of random noise that goes round and round in a loop. The length of the loop sets the pitch. On every pass the noise is slightly softened and made quieter, so it quickly turns into the sound of a plucked string that fades away. Different amounts of softening and fading give the nylon, steel and muted sounds.

### 6. Drawing the vibration

A real string vibrates in several patterns at once. The app adds up the first six, and where you pluck decides how strong each one is. The movement is slowed down, because real strings vibrate too fast to see.

## Where the ideas come from

Air Strings began as a browser version, a single HTML page in Polish. This desktop version was rebuilt in Python with the same instrument at its core, and adds moving and deleting whole strings by hand.

It combines several existing ideas:

| Part | Where it comes from |
|---|---|
| Short strings sound higher | The physics of real strings, described by [Mersenne's laws](https://en.wikipedia.org/wiki/Mersenne%27s_laws) in the 17th century |
| The plucked-string sound | [Karplus-Strong synthesis](https://en.wikipedia.org/wiki/Karplus%E2%80%93Strong_string_synthesis), published by Kevin Karplus and Alex Strong in 1983 |
| Hand tracking | [MediaPipe Hand Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker), a ready-made model from Google |
| Steady but responsive hand movement | The [One Euro filter](https://gery.casiez.net/1euro/) by Géry Casiez, Nicolas Roussel and Daniel Vogel (2012) |
| Window, drawing and audio output | [pygame](https://www.pygame.org) |
| Camera capture and sound calculations | [OpenCV](https://opencv.org) and [NumPy](https://numpy.org) |

## Limitations

- One webcam gives little depth information, so the strings lie flat in the plane of the image.
- Very fast movements can be lost because of motion blur.
- Dim light makes hand tracking less steady.
- If pinches are hard to trigger, raise `PINCH_CLOSE` at the top of `air_strings.py`, but keep it below `PINCH_OPEN`.

## Files

| File | What it is |
|---|---|
| `air_strings.py` | The whole app |
| `requirements.txt` | The Python packages it needs |
| `video-how-does-it-work.mp4` | The demo video |
| `images/` | Pictures for this page |

Created by [igasmiga](https://github.com/igasmiga).
