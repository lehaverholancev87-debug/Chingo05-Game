"""Звуки игры. Без Qt и без лишних библиотек: Windows играет через winmm, macOS и Linux — своим плеером.

Файлы лежат в office_game/sounds, их создаёт design/sounds/make.py. Нет колонок, плеера или
файла — игра просто молчит. Всё медленное делает отдельный поток, play() возвращается сразу.

Sounds — короткие сигналы, Music — фоновая музыка по кругу. У музыки свой поток, свой выход и своя
громкость, поэтому сигналам она места не занимает."""

import array
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave

DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sounds")
NAMES = ("click", "start", "stop", "error", "deny", "take", "done", "deliver", "fast", "coffee",
         "buy", "quest", "rank", "victory", "unbox", "ship", "desk", "open", "close", "brew", "trial", "medal", "save")
MUSIC = ("menu", "game")        # файлы music_menu.wav и music_game.wav
GAP = 0.05                      # один и тот же звук не чаще, чем раз в столько секунд
GAPS = {"take": 0.15, "done": 0.15, "deliver": 0.15, "fast": 0.15, "coffee": 0.5, "error": 0.5,
        "brew": 1.5}    # восемь ботов сразу
VOICES = 8                      # сколько звуков звучит одновременно
RETRY_S = 5                     # устройства нет: как часто пробовать снова


def load(name, volume=1.0):
    """(частота, сэмплы нужной громкости) из файла."""
    with wave.open(os.path.join(DIR, name + ".wav"), "rb") as f:
        rate, pcm = f.getframerate(), array.array("h", f.readframes(f.getnframes()))
    if sys.byteorder == "big":
        pcm.byteswap()
    if volume != 1:             # музыку читают в полную громкость, а в ней полтора миллиона чисел
        pcm = array.array("h", (int(v * volume) for v in pcm))
    return rate, pcm


def save(path, rate, pcm):
    if sys.byteorder == "big":
        pcm = pcm[:]
        pcm.byteswap()
    with wave.open(path, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(pcm.tobytes())


class WinOut:
    """Выходы winmm: открыть, отдать буфер, закрыть."""

    def __init__(self):
        import ctypes as ct
        from ctypes import wintypes as wt

        class Format(ct.Structure):
            _fields_ = [("tag", wt.WORD), ("channels", wt.WORD), ("rate", wt.DWORD), ("bytes_per_sec", wt.DWORD),
                        ("align", wt.WORD), ("bits", wt.WORD), ("extra", wt.WORD)]

        class Header(ct.Structure):
            _fields_ = [("data", ct.c_void_p), ("length", wt.DWORD), ("recorded", wt.DWORD), ("user", ct.c_size_t),
                        ("flags", wt.DWORD), ("loops", wt.DWORD), ("next", ct.c_void_p), ("reserved", ct.c_size_t)]

        self.ct, self.Format, self.Header = ct, Format, Header
        self.mm = ct.WinDLL("winmm")
        self.mm.waveOutOpen.argtypes = [ct.POINTER(ct.c_void_p), wt.UINT, ct.POINTER(Format), ct.c_size_t,
                                        ct.c_size_t, wt.DWORD]
        for fn in ("waveOutPrepareHeader", "waveOutUnprepareHeader", "waveOutWrite"):
            getattr(self.mm, fn).argtypes = [ct.c_void_p, ct.POINTER(Header), wt.UINT]
        for fn in ("waveOutReset", "waveOutClose"):
            getattr(self.mm, fn).argtypes = [ct.c_void_p]

    DONE = 1                            # WHDR_DONE: Windows закончила с буфером

    def _open(self, rate):
        """Новый выход или None, если устройства нет."""
        out, fmt = self.ct.c_void_p(), self.Format(1, 1, rate, rate * 2, 2, 16, 0)
        if self.mm.waveOutOpen(self.ct.byref(out), 0xFFFFFFFF, self.ct.byref(fmt), 0, 0, 0):
            return None
        return out

    def _send(self, out, buf):
        """(заголовок, получилось ли). Заголовок и буфер нельзя терять, пока Windows их играет."""
        head = self.Header(data=self.ct.cast(buf, self.ct.c_void_p).value, length=len(buf))
        size = self.ct.sizeof(head)
        return head, not (self.mm.waveOutPrepareHeader(out, self.ct.byref(head), size) or
                          self.mm.waveOutWrite(out, self.ct.byref(head), size))

    def _free(self, out, head):
        self.mm.waveOutUnprepareHeader(out, self.ct.byref(head), self.ct.sizeof(head))


class WinPlayer(WinOut):
    """Несколько открытых выходов winmm: каждый играет один звук, смешивает их сама Windows."""

    def __init__(self):
        super().__init__()
        self.voices = []                # [выход, заголовок, буфер]
        self.cache = {}

    def play(self, name, volume):
        """False: звук не удался (нет устройства)."""
        key = name, volume
        if key not in self.cache:       # прежняя громкость больше не нужна; что ещё звучит, держит сам голос
            self.cache = {k: v for k, v in self.cache.items() if k[1] == volume}
            rate, pcm = load(name, volume)
            data = pcm.tobytes()
            self.cache[key] = rate, self.ct.create_string_buffer(data, len(data))
        rate, buf = self.cache[key]
        voice = next((v for v in self.voices if v[1].flags & self.DONE), None)
        if voice is None:
            if len(self.voices) >= VOICES:
                return True             # все заняты: этот звук никто и не расслышит
            out = self._open(rate)
            if out is None:
                return False
            voice = [out, self.Header(), None]
            self.voices.append(voice)
        else:
            self._free(*voice[:2])
        head, ok = self._send(voice[0], buf)
        voice[1:] = head, buf
        if not ok:
            self.close()                # наушники выдернули: в следующий раз откроем заново
            return False
        return True

    def close(self):
        for voice in self.voices:
            self.mm.waveOutReset(voice[0])
            self._free(*voice[:2])
            self.mm.waveOutClose(voice[0])
        self.voices.clear()


class CommandPlayer:
    """Плеер системы: отдельный процесс на звук. Громкость уже учтена во временном файле."""

    COMMANDS = (("afplay",), ("pw-play",), ("paplay",), ("aplay", "-q"))

    def __init__(self):
        self.command = next((c for c in self.COMMANDS if shutil.which(c[0])), None)
        if self.command is None:
            raise OSError("no audio player")
        self.tmp = tempfile.TemporaryDirectory(prefix="botoffice-", ignore_cleanup_errors=True)
        self.running = []

    def play(self, name, volume):
        self.running = [p for p in self.running if p.poll() is None]
        if len(self.running) >= VOICES:
            return True
        path = os.path.join(self.tmp.name, f"{name}-{round(volume * 100)}.wav")
        if not os.path.exists(path):
            self._forget(f"-{round(volume * 100)}.wav")
            save(path, *load(name, volume))
        self.running.append(subprocess.Popen([*self.command, path], stdin=subprocess.DEVNULL,
                                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        return True

    def _forget(self, keep):
        """Убрать файлы прежней громкости. Пока что-то звучит, не трогаем: плеер мог ещё не открыть свой файл."""
        if self.running:
            return
        for name in os.listdir(self.tmp.name):
            if not name.endswith(keep):
                try:
                    os.remove(os.path.join(self.tmp.name, name))
                except OSError:
                    pass

    def close(self):
        for p in self.running:
            if p.poll() is None:
                p.terminate()
            p.wait()
        self.tmp.cleanup()


class Sounds:
    """play("buy") из любого места интерфейса. Пока не вызван open(), всё тихо: так работают тесты."""

    def __init__(self, player=None):
        self.volume = 1.0
        self._make = player or (WinPlayer if sys.platform == "win32" else CommandPlayer)
        self._queue = queue.Queue()
        self._thread = None
        self._last = {}

    def open(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._work, name="sounds", daemon=True)
            self._thread.start()

    def play(self, name):
        now = time.perf_counter()
        if self._thread is None or name not in NAMES or not self.volume or now - self._last.get(name, -1e9) < GAPS.get(name, GAP):
            return
        self._last[name] = now
        self._queue.put((name, self.volume, now))

    def close(self):
        if self._thread is not None:
            self._queue.put(None)
            self._thread.join(1)
            self._thread = None

    def _work(self):
        try:
            player = self._make()
        except (OSError, AttributeError):
            player = None
        silent_until = 0.0
        while (item := self._queue.get()) is not None:
            name, volume, asked = item
            now = time.perf_counter()
            if player is None or now < silent_until or now - asked > 0.5:      # опоздавший звук только собьёт с толку
                continue
            try:
                ok = player.play(name, volume)
            except (OSError, EOFError, wave.Error):
                ok = False
            if not ok:
                silent_until = now + RETRY_S
        if player is not None:
            player.close()


# ------------------------------------------------------------------ музыка
class Mixer:
    """Музыка кусками: круг без шва, плавные громкость, пауза и переход между мелодиями.
    Ушедшая мелодия помнит своё место: после меню игра звучит дальше, а не сначала."""

    CHUNK_S = 0.15
    FADE_S = 0.9                        # от тишины до полной громкости файла

    def __init__(self):
        self.name, self.gain = None, 0.0
        self.tracks, self.at = {}, {}

    def next(self, name, volume):
        """(частота, сэмплы) или None, если играть нечего. name=None — затихнуть."""
        if self.gain <= 0:
            if name is None or volume <= 0:
                return None
            self.name = name
        if self.name not in self.tracks:
            self.tracks[self.name] = load("music_" + self.name)
        rate, pcm = self.tracks[self.name]
        n, at = int(rate * self.CHUNK_S), self.at.get(self.name, 0)
        part = pcm[at:at + n]
        while len(part) < n:
            part += pcm[:n - len(part)]
        self.at[self.name] = (at + n) % len(pcm)
        goal, was, most = volume if name == self.name else 0.0, self.gain, self.CHUNK_S / self.FADE_S
        self.gain = was + max(-most, min(most, goal - was))
        step = (self.gain - was) / n
        return rate, array.array("h", [int(v * (was + step * i)) for i, v in enumerate(part)])


class WinMusic(WinOut):
    """Один выход winmm и очередь из нескольких коротких кусков: громкость меняется на ходу."""

    AHEAD = 4                           # столько кусков отдано вперёд: 0,6 с запаса, если игра занята

    def __init__(self):
        super().__init__()
        self.mixer, self.out, self.sent, self.moved = Mixer(), None, [], 0.0

    def update(self, name, volume):
        """Долить музыку. Возвращает, через сколько секунд позвать снова (None — пока не попросят)."""
        now = time.perf_counter()
        while self.sent and self.sent[0][0].flags & self.DONE:
            self._free(self.out, self.sent.pop(0)[0])
            self.moved = now
        if self.sent and now - self.moved > 3:          # устройство пропало и буферы не возвращает
            self.close()
            return RETRY_S
        while len(self.sent) < self.AHEAD:
            got = self.mixer.next(name, volume)
            if got is None:
                break
            if self.out is None:
                self.out = self._open(got[0])
                if self.out is None:
                    return RETRY_S
            if not self.sent:
                self.moved = now
            data = got[1].tobytes()
            buf = self.ct.create_string_buffer(data, len(data))
            head, ok = self._send(self.out, buf)
            self.sent.append((head, buf))
            if not ok:
                self.close()
                return RETRY_S
        if not self.sent:
            self.close()                # тишина: устройство не держим
            return None
        return Mixer.CHUNK_S / 2

    def close(self):
        if self.out is not None:
            self.mm.waveOutReset(self.out)
            for head, _ in self.sent:
                self._free(self.out, head)
            self.mm.waveOutClose(self.out)
        self.out, self.sent = None, []


class CommandMusic:
    """Плеер системы: процесс играет мелодию до конца и запускается снова. Громкость поменялась —
    перезапускаем с того же места, но только когда её перестали крутить."""

    SETTLE_S = 0.3

    def __init__(self):
        self.command = next((c for c in CommandPlayer.COMMANDS if shutil.which(c[0])), None)
        if self.command is None:
            raise OSError("no audio player")
        self.tmp = tempfile.TemporaryDirectory(prefix="botoffice-", ignore_cleanup_errors=True)
        self.process, self.now, self.began, self.at = None, (None, 0), 0.0, {}
        self.wish = None, 0.0           # новая громкость и когда её попросили

    def update(self, name, volume):
        if name is None or volume <= 0:
            self._stop()
            return None
        if self.process is not None and self.now[0] == name:
            code = self.process.poll()
            if code is None and self.now[1] == volume:
                self.wish = None, 0.0
                return 0.1
            if code is None:
                now = time.perf_counter()
                if self.wish[0] != volume:
                    self.wish = volume, now
                left = self.wish[1] + self.SETTLE_S - now
                if left > 0:
                    return left
            else:
                self.process = None
                self.at[name] = 0.0
                if code:
                    return RETRY_S
        self._stop()
        rate, pcm = load("music_" + name, volume)
        self.at[name] = self.at.get(name, 0.0) % (len(pcm) / rate)
        path = os.path.join(self.tmp.name, "music.wav")
        save(path, rate, pcm[int(self.at[name] * rate):])
        self.process = subprocess.Popen([*self.command, path], stdin=subprocess.DEVNULL,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.now, self.began, self.wish = (name, volume), time.perf_counter(), (None, 0.0)
        return 0.1

    def _stop(self):
        if self.process is not None:
            self.at[self.now[0]] = self.at.get(self.now[0], 0.0) + time.perf_counter() - self.began
            if self.process.poll() is None:
                self.process.terminate()
            self.process.wait()
            self.process = None

    def close(self):
        self._stop()
        self.tmp.cleanup()


class Music:
    """play("game") включает мелодию по кругу, pause(True) приглушает. До open() молчит, как и Sounds."""

    def __init__(self, player=None):
        self._make = player or (WinMusic if sys.platform == "win32" else CommandMusic)
        self._name, self._volume, self._paused, self._closing = None, 0.0, False, False
        self._changed = threading.Condition()
        self._thread = None

    @property
    def volume(self):
        return self._volume

    @volume.setter
    def volume(self, v):
        self._set(_volume=v)

    @property
    def playing(self):
        """Что должно звучать сейчас: имя мелодии или None."""
        return self._name if self._volume > 0 and not self._paused else None

    def play(self, name):
        self._set(_name=name if name in MUSIC else None)

    def pause(self, on):
        self._set(_paused=bool(on))

    def _set(self, **values):
        with self._changed:
            self.__dict__.update(values)
            self._changed.notify()

    def open(self):
        if self._thread is None:
            self._closing = False
            self._thread = threading.Thread(target=self._work, name="music", daemon=True)
            self._thread.start()

    def close(self):
        if self._thread is not None:
            self._set(_closing=True)
            self._thread.join(1)
            self._thread = None

    def _work(self):
        try:
            player = self._make()
        except (OSError, AttributeError):
            return
        seen, until = None, 0.0
        while True:
            with self._changed:
                while not self._closing and seen == (self.playing, self._volume):
                    left = None if until is None else until - time.perf_counter()
                    if left is not None and left <= 0:
                        break
                    self._changed.wait(left)
                if self._closing:
                    break
                seen = self.playing, self._volume
            try:
                wait = player.update(*seen)
            except (OSError, EOFError, wave.Error):
                wait = RETRY_S
            until = None if wait is None else time.perf_counter() + wait
        player.close()
