# Air Strings

Air Strings is a small experimental musical instrument made from invisible strings. Create a string between two points, then pluck it with your finger or mouse.

![Air Strings preview](assets/air-strings-preview.png)

## Features

- hand tracking through the webcam using MediaPipe,
- create strings by pinching with both hands,
- pluck strings with your index finger,
- mouse mode for testing without a camera,
- generated plucked-string sound,
- ready-made harp layout,
- undo with `Ctrl+Z`,
- dark, minimal interface.

## Installation

Python 3.11 or 3.12 is recommended.

```powershell
py -3.11 -m pip install pygame opencv-python mediapipe
```

## Run

```powershell
py -3.11 air_strings.py
```

## Controls

### Camera mode

1. Press `C` to enable the camera.
2. Pinch your thumb and index finger on both hands.
3. Move your hands apart.
4. Open your fingers to release and create the string.
5. Cut through a string with your index finger to play it.

### Mouse mode

Drag to create a string and move the cursor across it to pluck it. Press `Ctrl+Z` to undo the last string.

## Privacy

Camera frames are processed locally by the application. They are not uploaded anywhere.

## Project structure

```text
air_strings.py       # application
assets/              # README media
```

## License

Personal / experimental project. Add a license before redistributing it publicly.
