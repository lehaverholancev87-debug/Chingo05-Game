"""Звуки игры. Без Qt и без лишних библиотек: Windows играет через winmm, macOS и Linux — своим плеером.

Файлы лежат в office_game/sounds, их создаёт design/sounds/make.py. Нет колонок, плеера или
файла — игра просто молчит. Всё медленное делает отдельный поток, play() возвращается сразу."""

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
         "buy", "quest", "rank", "victory")
GAP = 0.05                      # один и тот же звук не чаще, чем раз в столько секунд
GAPS = {"take": 0.15, "done": 0.15, "deliver": 0.15, "fast": 0.15, "coffee": 0.5, "error": 0.5}    # восемь ботов сразу
VOICES = 8                      # сколько звуков звучит одновременно
RETRY_S = 5                     # устройства нет: как часто пробовать снова


def load(name, volume=1.0):
    """(частота, сэмплы нужной громкости) из файла."""
    with wave.open(os.path.join(DIR, name + ".wav"), "rb") as f:
        rate, pcm = f.getframerate(), array.array("h", f.readframes(f.getnframes()))
    if sys.byteorder == "big":
        pcm.byteswap()
    return rate, array.array("h", (int(v * volume) for v in pcm))


class WinPlayer:
    """Несколько открытых выходов winmm: каждый играет один звук, смешивает их сама Windows."""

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
        self.voices = []                # [выход, заголовок, буфер]
        self.cache = {}

    DONE = 1                            # WHDR_DONE: Windows закончила с буфером

    def play(self, name, volume):
        """False: звук не удался (нет устройства)."""
        key = name, volume
        if key not in self.cache:
            rate, pcm = load(name, volume)
            data = pcm.tobytes()
            self.cache[key] = rate, self.ct.create_string_buffer(data, len(data))
        rate, buf = self.cache[key]
        voice = next((v for v in self.voices if v[1].flags & self.DONE), None)
        if voice is None:
            if len(self.voices) >= VOICES:
                return True             # все заняты: этот звук никто и не расслышит
            out = self.ct.c_void_p()
            fmt = self.Format(1, 1, rate, rate * 2, 2, 16, 0)
            if self.mm.waveOutOpen(self.ct.byref(out), 0xFFFFFFFF, self.ct.byref(fmt), 0, 0, 0):
                return False
            voice = [out, self.Header(), None]
            self.voices.append(voice)
        else:
            self._free(voice)
        head = self.Header(data=self.ct.cast(buf, self.ct.c_void_p).value, length=len(buf))
        voice[1:] = head, buf
        size = self.ct.sizeof(head)
        if self.mm.waveOutPrepareHeader(voice[0], self.ct.byref(head), size) or \
                self.mm.waveOutWrite(voice[0], self.ct.byref(head), size):
            self.close()                # наушники выдернули: в следующий раз откроем заново
            return False
        return True

    def _free(self, voice):
        self.mm.waveOutUnprepareHeader(voice[0], self.ct.byref(voice[1]), self.ct.sizeof(voice[1]))

    def close(self):
        for voice in self.voices:
            self.mm.waveOutReset(voice[0])
            self._free(voice)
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
            rate, pcm = load(name, volume)
            if sys.byteorder == "big":
                pcm.byteswap()
            with wave.open(path, "wb") as f:
                f.setnchannels(1)
                f.setsampwidth(2)
                f.setframerate(rate)
                f.writeframes(pcm.tobytes())
        self.running.append(subprocess.Popen([*self.command, path], stdin=subprocess.DEVNULL,
                                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        return True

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
        if self._thread is None or not self.volume or now - self._last.get(name, -1e9) < GAPS.get(name, GAP):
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
