"""Все звуки игры: этот скрипт считает их по формулам и пишет в office_game/sounds.

    python design/sounds/make.py

Чужих записей, библиотек звуков и мелодий здесь нет: только синусы, шум и простые трезвучия."""

import array
import math
import pathlib
import random
import sys
import wave

RATE = 22050
OUT = pathlib.Path(__file__).resolve().parents[2] / "office_game" / "sounds"

BELL = ((1, 1.0), (2, 0.35), (3, 0.12), (4.2, 0.06))      # (во сколько раз выше основного тона, громкость)
SOFT = ((1, 1.0), (2, 0.18))
REED = ((1, 1.0), (3, 0.3), (5, 0.12))


def note(name):
    """Частота ноты: «A4» — 440 Гц."""
    semitone = {"C": -9, "D": -7, "E": -5, "F": -4, "G": -2, "A": 0, "B": 2}[name[0]] + name.count("#")
    return 440 * 2 ** ((semitone + 12 * (int(name[-1]) - 4)) / 12)


def tone(freq, sec, tail, parts=SOFT, slide=1.0, attack=0.005):
    """Нота с быстрым началом и затуханием tail (секунд до 1/e). slide: во сколько раз уйдёт высота."""
    out, phase, n = [], 0.0, int(sec * RATE)
    for i in range(n):
        t = i / RATE
        phase += 2 * math.pi * freq * slide ** (i / n) / RATE
        env = min(1, t / attack) * math.exp(-t / tail) * min(1, (n - i) / (0.01 * RATE))
        out.append(env * sum(a * math.sin(phase * k) for k, a in parts))
    return out


def noise(sec, tail, low, high, seed, attack=0.004):
    """Шум между частотами low и high: шорох бумаги, струя кофе."""
    rnd, a, b, out, n = random.Random(seed), 0.0, 0.0, [], int(sec * RATE)
    ka, kb = (1 - math.exp(-2 * math.pi * f / RATE) for f in (high, low))
    for i in range(n):
        a += ka * (rnd.uniform(-1, 1) - a)
        b += kb * (a - b)
        t = i / RATE
        out.append((a - b) * min(1, t / attack) * math.exp(-t / tail) * min(1, (n - i) / (0.01 * RATE)))
    return out


def mix(*layers):
    """Сложить слои (когда начать, громкость, звук)."""
    out = [0.0] * max(int(at * RATE) + len(s) for at, _, s in layers)
    for at, gain, s in layers:
        start = int(at * RATE)
        for i, v in enumerate(s):
            out[start + i] += gain * v
    return out


def tune(names, step, tail, parts=BELL, last=None):
    """Ноты по очереди через step секунд; последняя звучит дольше (last)."""
    end = len(names) - 1
    return mix(*((i * step, 1, tone(note(n), (last or tail) * 4 if i == end else tail * 4,
                                    last if last and i == end else tail, parts)) for i, n in enumerate(names)))


def coffee():
    """Струя и три «буль»."""
    drops = [(0.12 + 0.17 * i, 0.5, tone(f, 0.12, 0.05, slide=1.7)) for i, f in enumerate((300, 360, 430))]
    return mix((0, 1.6, noise(0.7, 0.45, 500, 2200, 3, attack=0.08)), *drops)


def victory():
    chord = [(0.72, 0.5, tone(note(n), 1.8, 0.55, BELL)) for n in ("C5", "E5", "G5", "C6")]
    return mix((0, 0.8, tune(("C5", "E5", "G5", "E5", "G5", "C6"), 0.12, 0.12)), *chord)


# имя: (громкость пика от 0 до 1, звук). Частые звуки тише редких
SOUNDS = {
    "click":   (0.16, lambda: mix((0, 1, tone(1500, 0.04, 0.008)), (0, 0.6, noise(0.02, 0.005, 1500, 6000, 1)))),
    "start":   (0.40, lambda: tune(("E5", "B5"), 0.09, 0.09, SOFT)),
    "stop":    (0.36, lambda: tune(("B4", "E4"), 0.09, 0.09, SOFT)),
    "error":   (0.42, lambda: mix((0, 1, tone(note("D4"), 0.16, 0.12, REED)),
                                  (0.15, 1, tone(note("A3"), 0.3, 0.14, REED)))),
    "deny":    (0.32, lambda: mix((0, 1, tone(190, 0.09, 0.05, REED)), (0.11, 1, tone(170, 0.12, 0.06, REED)))),
    "take":    (0.20, lambda: mix((0, 1, noise(0.12, 0.035, 1200, 5000, 2)), (0.05, 0.25, tone(620, 0.07, 0.02)))),
    "done":    (0.22, lambda: tone(note("A5"), 0.22, 0.06, SOFT)),
    "deliver": (0.36, lambda: tune(("B5", "E6"), 0.06, 0.05, BELL, last=0.12)),
    "fast":    (0.40, lambda: tune(("B5", "E6", "G#6"), 0.055, 0.05, BELL, last=0.14)),
    "coffee":  (0.30, coffee),
    "buy":     (0.46, lambda: tune(("G4", "C5", "G5"), 0.075, 0.1, BELL, last=0.16)),
    "quest":   (0.48, lambda: tune(("D5", "F#5", "A5", "D6"), 0.09, 0.1, BELL, last=0.22)),
    "rank":    (0.55, lambda: tune(("C5", "E5", "G5", "C6", "G5", "C6"), 0.11, 0.12, BELL, last=0.35)),
    "victory": (0.62, victory),
}


def main():
    OUT.mkdir(exist_ok=True)
    for name, (peak, make) in SOUNDS.items():
        s = make()
        k = 32767 * peak / max(map(abs, s))
        pcm = array.array("h", (round(v * k) for v in s))
        if sys.byteorder == "big":
            pcm.byteswap()
        with wave.open(str(OUT / f"{name}.wav"), "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(RATE)
            f.writeframes(pcm.tobytes())
        print(f"{name:8} {len(s) / RATE:.2f} с")


if __name__ == "__main__":
    main()
