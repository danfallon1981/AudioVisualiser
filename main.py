# ============================================================
# MAIN — AUDIO WAVEFORM VISUALISER
# ============================================================
# Entry point. Run this file (`python3 main.py`), not any of the
# other modules directly.
#
# Two independent waveform squares:
#   LEFT  = audio channel 1
#   RIGHT = audio channel 2
#
# What runs where:
#   parameters.py — every tunable value. Edit this to change how
#                    the render looks or behaves.
#   audio.py       — loads/normalises the audio, exposes get_wave().
#   renderer.py    — resolution/canvas geometry, video writer,
#                    ffmpeg mux, output summary.
#   effects.py     — the actual drawing functions (lines, glow,
#                    wash, overview).
#   engine.py      — per-frame state + the main render loop, calls
#                    into audio/effects/renderer every frame.
#
# Importing audio.py and renderer.py runs their module-level setup
# immediately (loading the audio file, resolving canvas geometry) —
# that's intentional, it mirrors how the original single-file script
# ran that setup once at the top before the frame loop.
# ============================================================

import renderer
import engine
import audio  # noqa: F401  (import runs audio loading/setup as a side effect)


def main():
    writer = renderer.create_writer()
    engine.run(writer)
    renderer.mux_audio()
    renderer.print_summary(audio.duration)


if __name__ == "__main__":
    main()
