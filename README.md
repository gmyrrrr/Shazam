# Karaoke Live

Recognize music playing nearby and follow the previous, current and next lines of synced lyrics in a floating window. This independent Python project uses ShazamIO for recognition and LRCLIB for lyrics. It also works with [Gesture Studio](https://github.com/gmyrrrr/GestureControl).

## Install on macOS

Use Python 3.12 with Tk, Git and an internet connection. Check Tk with `python3.12 -m tkinter` and close the test window. Homebrew users can install missing components with `brew install python@3.12 python-tk@3.12`.

Run these commands in Terminal. This location matches the default Gesture Studio configuration.

```sh
mkdir -p "$HOME/Documents/Projects"
cd "$HOME/Documents/Projects"
git clone https://github.com/gmyrrrr/Shazam.git
cd Shazam
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python karaoke.py
```

Allow microphone access for your launcher when prompted. Play music near the default input. The first match takes at least eight seconds. Use **− 0.5 s** or **+ 0.5 s** to adjust the lyric timing. **Reset** clears that offset. Close the window to stop listening.

## Launch again

```sh
cd "$HOME/Documents/Projects/Shazam"
.venv/bin/python karaoke.py
```

For gesture control, close the standalone window first. Open Gesture Studio, press **R** to refresh available modes, then **4** and **K**. Press **J** to restart recognition or **K** to stop. Gesture Studio uses shorter sampling and retry intervals.

## Data and troubleshooting

- The microphone starts when the window opens. Audio samples are held in memory and passed to ShazamIO for online recognition. The app sends song and artist names to LRCLIB for synced lyrics. No personal API keys are required.
- The script does not save audio or lyrics to disk. The Gesture Studio launcher redirects diagnostic output to a local log. Closing Gesture Studio or pausing gestures does not necessarily stop a separate karaoke process. Close the karaoke window to stop it.
- If input fails, check the default microphone and macOS microphone permissions. Recognition and lyric availability depend on third-party services. Some tracks have no timed lyrics.
- Run `.venv/bin/python -m unittest -v` to check lyric parsing and lookup with synthetic data, without using the microphone or network.
