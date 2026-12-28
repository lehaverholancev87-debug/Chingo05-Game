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


def unbox():
    """Коробка с новым роботом: рвётся скотч, хлопают створки, вспыхивает лампочка."""
    flaps = [(at, g, mix((0, 1, tone(f, 0.1, 0.03, slide=0.6)), (0, 1.2, noise(0.08, 0.02, 400, 2500, s))))
             for at, g, f, s in ((0.36, 0.8, 210, 5), (0.47, 1.0, 180, 6))]
    return mix((0, 1.5, noise(0.34, 0.6, 1500, 5000, 4, attack=0.12)), *flaps,
               (0.62, 0.7, tune(("E5", "G5", "B5", "E6"), 0.07, 0.08, BELL, last=0.25)))


def ship():
    """Корабль с новым роботом: подлетает с гулом, робот со свистом падает, удар об пол, корабль уносится."""
    hum = [v * (0.65 + 0.35 * math.sin(2 * math.pi * 13 * i / RATE))
           for i, v in enumerate(tone(330, 0.95, 1.5, SOFT, slide=0.6, attack=0.25))]
    thud = mix((0, 1, tone(120, 0.22, 0.07, slide=0.5)), (0, 1.0, noise(0.12, 0.03, 200, 2000, 14)))
    return mix((0, 0.45, hum), (0.85, 0.4, tone(1500, 0.47, 0.8, slide=0.35, attack=0.05)), (1.32, 1.2, thud),
               (1.40, 0.25, tone(260, 0.75, 0.35, SOFT, slide=2.6, attack=0.15)),
               (1.50, 0.45, tune(("E5", "B5", "E6"), 0.07, 0.08, BELL, last=0.2)))


def desk():
    """Стол встал на пол: глухой удар и две ножки следом."""
    legs = [(at, g, mix((0, 1, tone(f, 0.18, 0.05, slide=0.7)), (0, 0.7, noise(0.05, 0.012, 300, 2000, s))))
            for at, g, f, s in ((0, 1, 130, 7), (0.10, 0.5, 170, 8), (0.16, 0.3, 190, 9))]
    return mix(*legs)


def brew():
    """Кофемашина: гудит насос, потом шипит пар."""
    hum = [v * (0.75 + 0.25 * math.sin(2 * math.pi * 11 * i / RATE))
           for i, v in enumerate(tone(98, 0.75, 0.6, REED, slide=1.12, attack=0.08))]
    return mix((0, 0.6, hum), (0.45, 1.3, noise(0.6, 0.22, 2000, 6000, 10, attack=0.12)))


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
    "unbox":   (0.42, unbox),
    "ship":    (0.44, ship),
    "desk":    (0.44, desk),
    "open":    (0.13, lambda: mix((0, 1, noise(0.13, 0.06, 700, 3000, 11, attack=0.04)),
                                  (0.02, 0.3, tone(520, 0.1, 0.04, slide=1.5)))),
    "close":   (0.12, lambda: mix((0, 1, noise(0.12, 0.05, 500, 2200, 12, attack=0.03)),
                                  (0, 0.3, tone(700, 0.1, 0.04, slide=0.65)))),
    "brew":    (0.20, brew),
    "trial":   (0.42, lambda: tune(("G4", "G4", "D5"), 0.16, 0.08, REED, last=0.2)),
    "medal":   (0.50, lambda: tune(("G4", "C5", "E5", "G5"), 0.1, 0.12, BELL, last=0.4)),
    "save":    (0.26, lambda: tune(("G5", "C6"), 0.07, 0.06, SOFT, last=0.1)),
}


# ------------------------------------------------------------------ музыка
MUSIC_RATE = 16000              # высоких частот в этой музыке нет, а файл на треть меньше
MUSIC_PEAK, MUSIC_RMS = 0.6, 0.085


class Loop:
    """Кольцо сэмплов: хвост ноты, не влезший в конец, звучит в начале. Поэтому на стыке нет шва."""

    def __init__(self, sec):
        self.n = round(sec * MUSIC_RATE)
        self.out = [0.0] * self.n
        self.notes = {}

    def add(self, at, gain, key, make):
        """Нота make() в момент at. Одинаковые (key) считаются один раз."""
        if key not in self.notes:
            self.notes[key] = make()
        i, out, n = round(at * MUSIC_RATE), self.out, self.n
        for v in self.notes[key]:
            out[i % n] += gain * v
            i += 1

    def echo(self, delay, gain, times=4):
        dry, d = self.out, round(delay * MUSIC_RATE)
        for k in range(1, times + 1):
            g, s = gain ** k, d * k % self.n
            self.out = [a + g * b for a, b in zip(self.out, dry[-s:] + dry[:-s])]


def voice(freq, sec, attack, release, tail=1e9, parts=((1, 1.0),), detune=0.0):
    """Нота для музыки: мягкое начало, затухание tail и плавный конец release."""
    n, w = int(sec * MUSIC_RATE), 2 * math.pi / MUSIC_RATE
    env = [math.sin(math.pi / 2 * min(1, i / (attack * MUSIC_RATE), (n - i) / (release * MUSIC_RATE))) ** 2 *
           math.exp(-i / MUSIC_RATE / tail) for i in range(n)]
    out = [0.0] * n
    for k, a in parts:
        for f in ((freq * (1 - detune), freq * (1 + detune)) if detune else (freq,)):
            b = a / (2 if detune else 1)
            out = [v + b * math.sin(w * f * k * i) for i, v in enumerate(out)]
    return [v * e for v, e in zip(out, env)]


def hush(sec, tail, k, seed):
    """Щётка по тарелке: шум без низа."""
    rnd, low, out = random.Random(seed), 0.0, []
    for i in range(int(sec * MUSIC_RATE)):
        v = rnd.uniform(-1, 1)
        low += k * (v - low)
        t = i / MUSIC_RATE
        out.append((v - low) * min(1, t / 0.004) * math.exp(-t / tail) * (1 - t / sec))
    return out


PAD = ((1, 1.0), (2, 0.22), (3, 0.06))
KEYS = ((1, 1.0), (2, 0.30), (3, 0.05), (4, 0.05))
CHORDS = {                      # бас и ноты аккорда
    "F": ("F2", "A3 C4 E4 G4"), "C": ("C2", "G3 B3 D4 E4"), "Am": ("A2", "G3 C4 E4 B4"), "G": ("G2", "A3 B3 D4 G4"),
    "Dm": ("D2", "A3 C4 E4 F4"), "Em": ("E2", "G3 B3 D4 G4"),
}


def pads(loop, chords, bar, gain):
    for i, ch in enumerate(chords):
        for name in CHORDS[ch][1].split():
            loop.add(i * bar - 0.4, gain, ("pad", name),
                     lambda: voice(note(name), bar + 1.2, 1.0, 1.3, parts=PAD, detune=0.0018))


def music_menu():
    """Меню: 16 тактов по 4 секунды, только аккорды и редкие колокольчики."""
    bar, loop = 4.0, Loop(64)
    chords = "C Em F C Am Em F G C Em F Am Dm F G G".split()
    # восьмые доли такта и ноты; пустых тактов много: музыка не должна отвлекать
    bells = {0: "0E5 3G5 6B5", 2: "0A5 4G5", 4: "1E5 3C5 6E5", 6: "0C5 4E5 7G5", 8: "0B5 3G5 6D5", 10: "2A5 5C6",
             12: "0F5 3E5 6A4", 14: "0D5 4B4"}
    for i, line in bells.items():
        for x in line.split():
            loop.add(i * bar + int(x[0]) * bar / 8, 0.34, ("bell", x[1:]),
                     lambda: voice(note(x[1:]), 2.6, 0.012, 0.6, 0.75, ((1, 1.0), (2, 0.2), (3, 0.05))))
    loop.echo(0.75, 0.42)
    pads(loop, chords, bar, 0.20)
    for i, ch in enumerate(chords):
        bass = CHORDS[ch][0]
        loop.add(i * bar, 0.36, ("bass", bass), lambda: voice(note(bass) * 2, 3.8, 0.08, 1.2, 2.5, ((1, 1.0), (2, 0.15))))
    return loop.out


def music_game():
    """Игра: 32 такта по 3 секунды (80 ударов в минуту), мягкие клавиши, бас и тихие щётки."""
    bar, beat, loop = 3.0, 0.75, Loop(96)
    a, b = "F Em Dm C F Em Am G".split(), "Dm G C Am Dm Em F G".split()
    chords = a + b + a + "F G Em Am F Dm G C".split()
    swing = beat * 0.62                                 # вторая восьмая чуть запаздывает
    # такт: доли («.» — вторая восьмая) и ноты. Третья часть почти без мелодии: отдых
    tune_ = {0: "0A4 1C5 2E5", 1: "0.D5 2B4", 2: "1A4 2C5 3D5", 3: "0E5", 5: "0G5 1E5 2D5", 6: "0C5 2.A4", 7: "1B4",
             8: "0F5 1.E5 3C5", 9: "0D5", 10: "0E5 1G5 2.E5", 12: "0A5 1G5 2E5", 13: "0.D5 2B4", 14: "0C5 2A4",
             19: "2E5 3G5", 22: "0C5 2B4",
             24: "0A4 1C5 2G5", 25: "0G5 2D5", 26: "0E5 1.B4", 27: "0C5", 28: "0A5 2.G5", 29: "0F5 2E5", 30: "0D5 2B4"}
    for i, line in tune_.items():
        for x in line.split():
            off, name = "." in x, x[1:].lstrip(".")
            loop.add(i * bar + int(x[0]) * beat + (swing if off else 0), 0.30, ("lead", name),
                     lambda: voice(note(name), 1.9, 0.014, 0.5, 0.55, KEYS))
    loop.echo(beat * 1.5, 0.34, 3)
    rnd = random.Random(8)
    for i, ch in enumerate(chords):
        root, names = CHORDS[ch][0], CHORDS[ch][1].split()
        for at, g in ((0, 0.17), (1.5 * beat + 0.09, 0.09) if i % 2 else (2 * beat, 0.10)):
            for k, name in enumerate(names):            # аккорд чуть вразнобой, как пальцами
                loop.add(i * bar + at + k * 0.018, g * rnd.uniform(0.85, 1.1), ("keys", name),
                         lambda: voice(note(name), 2.4, 0.012, 0.7, 0.9, KEYS))
        low = lambda: voice(note(root) * 2, 1.4, 0.02, 0.4, 0.8, ((1, 1.0), (2, 0.2)))
        loop.add(i * bar, 0.42, ("bass", root), low)
        loop.add(i * bar + 2 * beat + (swing if i % 2 else 0), 0.26, ("bass", root), low)
        if 16 <= i < 20:                                # передышка без ударных
            continue
        for k in (0, 2):
            loop.add(i * bar + k * beat, 0.34, "kick", lambda: voice(58, 0.22, 0.006, 0.1, 0.07))
        for k in range(4):
            loop.add(i * bar + k * beat + (swing if k % 2 else 0), 0.045 if k % 2 else 0.03, "brush",
                     lambda: hush(0.16, 0.035, 0.55, 5))
    pads(loop, chords, bar, 0.055)
    return loop.out


MUSIC = {"music_menu": music_menu, "music_game": music_game}


def write(name, s, k, rate):
    pcm = array.array("h", (round(v * k) for v in s))
    if sys.byteorder == "big":
        pcm.byteswap()
    with wave.open(str(OUT / f"{name}.wav"), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(pcm.tobytes())
    print(f"{name:10} {len(s) / rate:.2f} с")


def main():
    OUT.mkdir(exist_ok=True)
    for name, (peak, make) in SOUNDS.items():
        s = make()
        k = 32767 * peak / max(map(abs, s))
        write(name, s, k, RATE)
    for name, make in MUSIC.items():
        s = make()
        rms = math.sqrt(sum(v * v for v in s) / len(s))
        write(name, s, 32767 * min(MUSIC_PEAK / max(map(abs, s)), MUSIC_RMS / rms), MUSIC_RATE)


if __name__ == "__main__":
    main()
