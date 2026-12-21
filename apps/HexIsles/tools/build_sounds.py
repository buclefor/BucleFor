#!/usr/bin/env python3
"""Synthesise the chiptune sound effects and the looping music of Hex Isles.

Usage: python3 build_sounds.py   (writes WAV files into ../Resources)
"""
import os
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "Resources")
RATE = 22050
RNG = np.random.default_rng(3)


def write(name, samples, volume=0.8):
    samples = np.clip(samples * volume, -1, 1)
    data = (samples * 32767).astype("<i2").tobytes()
    with wave.open(os.path.join(OUT, name), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(data)


def timeline(seconds):
    return np.arange(int(RATE * seconds)) / RATE


def envelope(t, attack=0.005, decay=0.15):
    return np.minimum(t / attack, 1) * np.exp(-t / decay)


def tone(freq, seconds, wave_type="square", duty=0.5):
    """Oscillator with a frequency that may be an array (for slides)."""
    t = timeline(seconds)
    freq = np.broadcast_to(freq, t.shape)
    phase = np.cumsum(freq) / RATE
    if wave_type == "square":
        return np.where((phase % 1) < duty, 1.0, -1.0) * 0.5
    if wave_type == "triangle":
        return (2 * np.abs(2 * (phase % 1) - 1) - 1) * 0.8
    return np.sin(2 * np.pi * phase)


def noise(seconds, smooth=1):
    raw = RNG.uniform(-1, 1, int(RATE * seconds))
    if smooth > 1:
        raw = np.convolve(raw, np.ones(smooth) / smooth, mode="same") * np.sqrt(smooth)
    return raw


def slide(start, end, seconds):
    return np.geomspace(start, end, int(RATE * seconds))


def notes(sequence, wave_type="square", note_length=0.07, decay=0.08, duty=0.5):
    parts = []
    for freq in sequence:
        t = timeline(note_length)
        parts.append(tone(freq, note_length, wave_type, duty) * envelope(t, decay=decay))
    return np.concatenate(parts)


def main():
    os.makedirs(OUT, exist_ok=True)

    t = timeline(0.12)
    write("sfx_chop.wav", noise(0.12, smooth=6) * envelope(t, decay=0.03) * 0.8 + tone(slide(180, 90, 0.12), 0.12, "sine") * envelope(t, decay=0.05))

    t = timeline(0.14)
    write("sfx_mine.wav", noise(0.14, smooth=2) * envelope(t, decay=0.02) * 0.5 + tone(slide(1400, 1200, 0.14), 0.14, "square", 0.25) * envelope(t, decay=0.04) * 0.6)

    t = timeline(0.22)
    write("sfx_break.wav", tone(slide(300, 900, 0.22), 0.22, "square", 0.3) * envelope(t, decay=0.08) + noise(0.22, 4) * envelope(t, decay=0.04) * 0.4, 0.6)

    write("sfx_pickup.wav", notes([1318, 1760], note_length=0.05, decay=0.05, duty=0.25), 0.45)
    write("sfx_coin.wav", notes([988, 1319, 1319], note_length=0.06, decay=0.09, duty=0.5), 0.4)

    t = timeline(0.18)
    wobble = 1 + 0.15 * np.sin(2 * np.pi * 30 * t)
    write("sfx_squish.wav", tone(slide(500, 160, 0.18) * wobble, 0.18, "sine") * envelope(t, decay=0.08), 0.9)

    t = timeline(0.4)
    write("sfx_poof.wav", tone(slide(700, 120, 0.4), 0.4, "square", 0.4) * envelope(t, decay=0.15) * 0.6 + noise(0.4, 8) * envelope(t, decay=0.12) * 0.5, 0.6)

    t = timeline(0.28)
    write("sfx_hurt.wav", tone(slide(420, 110, 0.28), 0.28, "square", 0.5) * envelope(t, decay=0.12), 0.55)

    t = timeline(0.12)
    write("sfx_swing.wav", noise(0.12, smooth=12) * np.sin(np.pi * t / 0.12) ** 2, 0.35)

    write("sfx_unlock.wav", np.concatenate([notes([523, 659, 784, 1047], note_length=0.09, decay=0.12), notes([1319], note_length=0.5, decay=0.3), np.zeros(2000)]), 0.45)
    write("sfx_eat.wav", np.concatenate([noise(0.05, 3) * envelope(timeline(0.05), decay=0.02), np.zeros(700), noise(0.05, 3) * envelope(timeline(0.05), decay=0.02), notes([880, 1175], note_length=0.07, decay=0.06)]), 0.5)
    write("sfx_open.wav", notes([784, 1175], "triangle", note_length=0.05, decay=0.05), 0.6)
    write("sfx_close.wav", notes([1175, 784], "triangle", note_length=0.05, decay=0.05), 0.6)
    write("sfx_deny.wav", notes([220, 196], "square", note_length=0.09, decay=0.07, duty=0.3), 0.4)

    write("sfx_heal.wav", notes([784, 988, 1319], "triangle", note_length=0.07, decay=0.12), 0.55)

    old = os.path.join(OUT, "music.wav")
    if os.path.exists(old):
        os.remove(old)
    for spec in TRACKS:
        write(f"music_{spec['name']}.wav", music(spec), 0.55)


# One loop per biome (order matches the Biome enum in World.swift). The game crossfades between them.
TRACKS = [
    dict(name="meadow", bpm=112, chords=[(60, 64, 67), (55, 59, 62), (57, 60, 64), (53, 57, 60)],
         scale=[60, 62, 64, 67, 69], lead="square", duty=0.25, decay=0.25, arp=0.12, hats=True, seed=1),
    dict(name="forest", bpm=92, chords=[(57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62)],
         scale=[57, 60, 62, 64, 67], lead="triangle", duty=0.5, decay=0.4, arp=0.09, hats=False, seed=2),
    dict(name="blossom", bpm=100, chords=[(53, 57, 60), (58, 62, 65), (50, 53, 57), (48, 52, 55)],
         scale=[60, 62, 65, 67, 69], lead="sine", duty=0.5, decay=0.35, arp=0.14, hats=True, seed=3),
    dict(name="desert", bpm=104, chords=[(50, 54, 57), (51, 55, 58), (50, 54, 57), (48, 51, 55)],
         scale=[62, 63, 66, 67, 69, 70], lead="square", duty=0.125, decay=0.3, arp=0.1, hats=True, seed=4),
    dict(name="snow", bpm=80, chords=[(52, 55, 59), (48, 52, 55), (55, 59, 62), (50, 54, 57)],
         scale=[64, 66, 67, 71, 74], lead="triangle", duty=0.5, decay=0.9, arp=0.07, hats=False, seed=5),
]


def music(spec):
    """A 16-bar loop: triangle bass, a plucky arpeggio, a lead built from the biome's scale and soft hats."""
    rng = np.random.default_rng(spec["seed"])
    beat = 60 / spec["bpm"]
    step = beat / 2                      # eighth notes
    total_steps = 16 * 8
    length = int(round(total_steps * step * RATE))
    mix = np.zeros(length)

    def place(sample, at_step):
        start = int(round(at_step * step * RATE))
        end = min(length, start + len(sample))
        mix[start:end] += sample[: end - start]
        overflow = start + len(sample) - length
        if overflow > 0:                 # wrap so the loop is seamless
            mix[:overflow] += sample[end - start:]

    def hz(midi):
        return 440 * 2 ** ((midi - 69) / 12)

    # Eight bars of melody, played twice; the second half moves an octave up in places.
    scale = spec["scale"]
    phrases = []
    for bar in range(8):
        line = [None] * 8
        for i in range(8):
            if rng.random() < (0.75 if i % 2 == 0 else 0.35):
                line[i] = int(rng.choice(scale)) + (12 if rng.random() < 0.25 else 0)
        if bar % 4 == 3:
            line[4:] = [None] * 4
        phrases.append(line)

    for bar in range(16):
        root, third, fifth = spec["chords"][bar % 4]
        for i, midi in enumerate([root - 24, root - 12, root - 24, fifth - 24]):
            t = timeline(step * 2)
            place(tone(hz(midi), step * 2, "triangle") * envelope(t, 0.004, 0.3) * 0.5, bar * 8 + i * 2)
        for i in range(8):
            midi = [root, third, fifth, third][i % 4] + 12
            t = timeline(step)
            place(tone(hz(midi), step, "square", 0.125) * envelope(t, 0.002, 0.05) * spec["arp"], bar * 8 + i)
            if spec["hats"]:
                t = timeline(0.04)
                hat = noise(0.04) * envelope(t, 0.001, 0.012) * (0.12 if i % 2 else 0.06)
                place(hat, bar * 8 + i)
        line = phrases[bar % 8]
        for i, midi in enumerate(line):
            if midi is None:
                continue
            hold = 1
            while i + hold < 8 and line[i + hold] is None:
                hold += 1
            t = timeline(step * hold)
            vibrato = hz(midi) * (1 + 0.004 * np.sin(2 * np.pi * 6 * t))
            place(tone(vibrato, step * hold, spec["lead"], spec["duty"]) * envelope(t, 0.004, spec["decay"]) * 0.28, bar * 8 + i)
    return mix / np.max(np.abs(mix))


if __name__ == "__main__":
    main()
