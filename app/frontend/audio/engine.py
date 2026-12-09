"""Síntesis PCM multicapa de gestos, fases y paquetes, fiel al Prototipo v7."""
from array import array
from math import exp, pi, sin, tanh
from random import Random
import threading
import time

from PySide6.QtCore import QEvent, QIODevice, QObject, QTimer, Signal
from PySide6.QtMultimedia import QAudio, QAudioFormat, QAudioSink, QMediaDevices
from PySide6.QtWidgets import QApplication

_SAMPLE_RATE = 44_100
_THROTTLE_SECONDS = {"hover": 0.065, "tick": 0.065}
_MAX_VOICES = 6
_BUFFER_BYTES = 8192
_PUMP_INTERVAL_MS = 16
_SILENCE_TAIL = b"\x00" * (int(_SAMPLE_RATE * 0.008) * 2)

# Cada capa es:
# - ("tone", wave, f_start, f_end, dur, vol, delay, attack)
# - ("noise", dur, vol, delay)
_RECIPES: dict[str, tuple[tuple, ...]] = {
    "hover": (("tone", "triangle", 820, 640, 0.024, 0.055, 0.0, 0.002),),
    "uiClick": (
        ("tone", "triangle", 640, 920, 0.040, 0.14, 0.0, 0.003),
        ("noise", 0.018, 0.08, 0.0),
    ),
    "param": (
        ("tone", "sine", 780, 1040, 0.042, 0.14, 0.0, 0.003),
        ("noise", 0.015, 0.07, 0.0),
    ),
    "pickup": (
        ("tone", "triangle", 330, 780, 0.085, 0.22, 0.0, 0.005),
        ("tone", "sine", 660, 1080, 0.060, 0.14, 0.025, 0.004),
    ),
    "tick": (
        ("tone", "triangle", 720, 480, 0.032, 0.15, 0.0, 0.002),
        ("noise", 0.014, 0.06, 0.0),
    ),
    "snap": (
        ("tone", "sine", 190, 72, 0.095, 0.28, 0.0, 0.003),
        ("tone", "triangle", 523.25, 659.25, 0.070, 0.20, 0.012, 0.004),
        ("tone", "sine", 783.99, 1046.5, 0.075, 0.15, 0.045, 0.004),
        ("noise", 0.022, 0.11, 0.0),
    ),
    "remove": (
        ("tone", "triangle", 480, 150, 0.12, 0.22, 0.0, 0.004),
        ("tone", "sine", 260, 90, 0.10, 0.16, 0.03, 0.004),
    ),
    "scrub": (
        ("noise", 0.075, 0.18, 0.0),
        ("tone", "triangle", 380, 175, 0.075, 0.17, 0.0, 0.003),
        ("tone", "sine", 580, 260, 0.055, 0.11, 0.025, 0.003),
    ),
    "suction": (
        ("tone", "sine", 540, 190, 0.10, 0.24, 0.0, 0.004),
        ("tone", "triangle", 250, 760, 0.065, 0.18, 0.06, 0.004),
    ),
    "charge": (("tone", "triangle", 340, 420, 0.060, 0.15, 0.0, 0.004),),
    "sweep": (
        ("tone", "triangle", 720, 220, 0.16, 0.24, 0.0, 0.005),
        ("tone", "sine", 520, 150, 0.18, 0.18, 0.055, 0.005),
        ("noise", 0.14, 0.12, 0.02),
    ),
    "rocket": (
        ("noise", 0.16, 0.18, 0.0),
        ("tone", "sine", 140, 260, 0.13, 0.22, 0.0, 0.006),
        ("tone", "triangle", 280, 1180, 0.34, 0.24, 0.10, 0.010),
        ("noise", 0.30, 0.14, 0.12),
        ("tone", "sine", 620, 1480, 0.22, 0.16, 0.20, 0.008),
    ),
    "undo": (
        ("tone", "triangle", 330, 660, 0.080, 0.20, 0.0, 0.004),
        ("tone", "sine", 660, 987.77, 0.085, 0.17, 0.05, 0.004),
    ),
    "runStart": (
        ("tone", "triangle", 440, 440, 0.070, 0.18, 0.0, 0.004),
        ("tone", "triangle", 554.37, 554.37, 0.070, 0.19, 0.055, 0.004),
        ("tone", "sine", 659.25, 880, 0.110, 0.22, 0.110, 0.005),
    ),
    "pause": (
        ("tone", "triangle", 587.33, 560, 0.070, 0.17, 0.0, 0.004),
        ("tone", "sine", 440, 420, 0.090, 0.16, 0.060, 0.004),
    ),
    "reset": (
        ("tone", "triangle", 680, 260, 0.080, 0.16, 0.0, 0.004),
        ("tone", "sine", 523.25, 783.99, 0.090, 0.18, 0.065, 0.004),
    ),
    "phase0": (
        ("tone", "sine", 523.25, 659.25, 0.070, 0.16, 0.0, 0.004),
        ("tone", "triangle", 1046.5, 1046.5, 0.045, 0.08, 0.020, 0.003),
    ),
    "phase1": (
        ("tone", "triangle", 587.33, 740, 0.055, 0.15, 0.0, 0.003),
        ("noise", 0.020, 0.08, 0.0),
        ("tone", "sine", 880, 783.99, 0.045, 0.11, 0.035, 0.003),
    ),
    "phase2": (
        ("tone", "triangle", 659.25, 880, 0.075, 0.18, 0.0, 0.004),
        ("tone", "sine", 987.77, 1174.66, 0.060, 0.11, 0.025, 0.004),
    ),
    "phase2_mem": (
        ("tone", "sine", 240, 130, 0.090, 0.24, 0.0, 0.004),
        ("tone", "triangle", 440, 523.25, 0.070, 0.16, 0.025, 0.004),
    ),
    "phase3": (
        ("tone", "sine", 783.99, 1046.5, 0.090, 0.19, 0.0, 0.004),
        ("tone", "triangle", 1046.5, 1318.5, 0.070, 0.11, 0.030, 0.004),
    ),
    "phase3_branch": (
        ("tone", "sine", 320, 880, 0.120, 0.22, 0.0, 0.004),
        ("tone", "triangle", 640, 1180, 0.080, 0.15, 0.045, 0.004),
    ),
    "cardPop": (
        ("tone", "sine", 420, 660, 0.060, 0.13, 0.0, 0.003),
        ("tone", "triangle", 660, 880, 0.050, 0.09, 0.025, 0.003),
    ),
    "done": (
        ("tone", "triangle", 523.25, 523.25, 0.090, 0.20, 0.0, 0.004),
        ("tone", "triangle", 659.25, 659.25, 0.090, 0.20, 0.075, 0.004),
        ("tone", "triangle", 783.99, 783.99, 0.100, 0.21, 0.150, 0.004),
        ("tone", "sine", 1046.5, 1046.5, 0.240, 0.24, 0.225, 0.005),
    ),
    "save": (
        ("tone", "sine", 987.77, 987.77, 0.070, 0.19, 0.0, 0.004),
        ("tone", "sine", 1318.5, 1318.5, 0.160, 0.21, 0.070, 0.004),
    ),
    "tutor": (
        ("tone", "sine", 523.25, 659.25, 0.080, 0.16, 0.0, 0.004),
        ("tone", "sine", 783.99, 987.77, 0.100, 0.14, 0.065, 0.004),
    ),
    "err": (
        ("tone", "sawtooth", 195, 125, 0.140, 0.18, 0.0, 0.005),
        ("tone", "triangle", 145, 95, 0.150, 0.20, 0.060, 0.005),
    ),
    "launch:addr": (
        ("tone", "sine", 620, 1180, 0.085, 0.14, 0.0, 0.003),
        ("noise", 0.030, 0.05, 0.0),
    ),
    "launch:ctrl": (
        ("tone", "triangle", 860, 620, 0.055, 0.13, 0.0, 0.002),
        ("noise", 0.022, 0.08, 0.0),
    ),
    "launch:op1": (("tone", "triangle", 523.25, 783.99, 0.080, 0.15, 0.0, 0.004),),
    "launch:op2": (("tone", "triangle", 659.25, 987.77, 0.080, 0.14, 0.0, 0.004),),
    "launch:mem": (
        ("tone", "sine", 320, 480, 0.090, 0.18, 0.0, 0.004),
        ("tone", "triangle", 640, 520, 0.055, 0.09, 0.020, 0.003),
    ),
    "launch:wb": (
        ("tone", "sine", 493.88, 987.77, 0.110, 0.17, 0.0, 0.005),
        ("tone", "triangle", 739.99, 1174.66, 0.080, 0.10, 0.030, 0.004),
    ),
    "launch:branch": (
        ("tone", "sine", 290, 880, 0.130, 0.21, 0.0, 0.004),
        ("tone", "triangle", 580, 1160, 0.080, 0.12, 0.040, 0.004),
    ),
    "arrival:IMEM": (("tone", "sine", 1046.5, 1318.5, 0.065, 0.14, 0.0, 0.002),),
    "arrival:CONTROL": (
        ("tone", "triangle", 940, 1180, 0.045, 0.13, 0.0, 0.002),
        ("noise", 0.018, 0.07, 0.0),
    ),
    "arrival:ALU": (
        ("tone", "triangle", 783.99, 1046.5, 0.075, 0.15, 0.0, 0.002),
        ("tone", "sine", 1174.66, 1567.98, 0.060, 0.09, 0.018, 0.002),
    ),
    "arrival:DMEM": (
        ("tone", "sine", 230, 125, 0.085, 0.22, 0.0, 0.003),
        ("tone", "triangle", 460, 587.33, 0.060, 0.12, 0.020, 0.003),
    ),
    "arrival:REGFILE": (
        ("tone", "sine", 880, 1318.5, 0.095, 0.18, 0.0, 0.003),
        ("tone", "triangle", 1318.5, 1760, 0.070, 0.10, 0.030, 0.003),
    ),
    "arrival:PC": (
        ("tone", "triangle", 660, 880, 0.055, 0.15, 0.0, 0.002),
        ("noise", 0.014, 0.06, 0.0),
    ),
    "arrival:MUXPC": (("tone", "sine", 987.77, 1174.66, 0.045, 0.12, 0.0, 0.002),),
    "arrival:MUXWB": (("tone", "sine", 987.77, 1174.66, 0.045, 0.12, 0.0, 0.002),),
}

_PULSE_KINDS = frozenset({"pickup", "snap", "scrub", "suction", "sweep", "undo", "runStart", "done", "save", "err"})


def _wave_sample(wave: str, phase: float) -> float:
    frac = (phase / (2 * pi)) % 1.0
    if wave == "triangle":
        return 1.0 - 4.0 * abs(frac - 0.5)
    if wave == "sawtooth":
        return 2.0 * frac - 1.0
    return sin(phase)


_PCM_CACHE: dict[str, array] = {}
_CACHE_LOCK = threading.Lock()
_PRELOAD_STARTED = False


def _synthesize_samples(kind: str) -> array:
    if kind.startswith("charge:"):
        step = int(kind.split(":")[1])
        p = step / 5.0
        f = 300 + p * 540
        base = ("tone", "triangle", f, f * 1.18, 0.055, 0.14 + p * 0.08, 0.0, 0.003)
        if step >= 3:
            layers: tuple[tuple, ...] = (base, ("noise", 0.045, 0.05 + p * 0.08, 0.0))
        else:
            layers = (base,)
    else:
        layers = _RECIPES.get(kind, (("tone", "sine", 580, 880, 0.07, 0.13, 0.0, 0.003),))

    total_sec = max(layer[4] + layer[6] if layer[0] == "tone" else layer[1] + layer[3] for layer in layers) + 0.015
    total_samples = int(_SAMPLE_RATE * total_sec)
    mix = [0.0] * total_samples
    rng = Random(kind)

    for layer in layers:
        if layer[0] == "tone":
            _, wave, f_start, f_end, dur, vol, delay, attack = layer
            start_i = int(_SAMPLE_RATE * delay)
            count = max(1, int(_SAMPLE_RATE * dur))
            phase = 0.0
            for i in range(count):
                idx = start_i + i
                if idx >= total_samples:
                    break
                ratio = i / count
                freq = f_start * ((f_end / f_start) ** ratio) if f_start > 0 and f_end > 0 else f_start
                phase += 2 * pi * freq / _SAMPLE_RATE
                att = min(1.0, (i / _SAMPLE_RATE) / max(0.001, min(attack, dur * 0.35)))
                env = att * exp(-4.8 * ratio)
                mix[idx] += vol * env * _wave_sample(wave, phase)
        else:
            _, dur, vol, delay = layer
            start_i = int(_SAMPLE_RATE * delay)
            count = max(1, int(_SAMPLE_RATE * dur))
            lp = 0.0
            for i in range(count):
                idx = start_i + i
                if idx >= total_samples:
                    break
                lp = 0.72 * lp + 0.28 * rng.uniform(-1.0, 1.0)
                env = exp(-5.0 * (i / count))
                mix[idx] += vol * env * lp

    return array("h", (int(24000 * tanh(sample)) for sample in mix))


def _get_pcm(kind: str) -> array:
    cached = _PCM_CACHE.get(kind)
    if cached is not None:
        return cached
    samples = _synthesize_samples(kind)
    with _CACHE_LOCK:
        _PCM_CACHE.setdefault(kind, samples)
        return _PCM_CACHE[kind]


def _preload_recipes() -> None:
    keys = [*_RECIPES.keys(), *(f"charge:{i}" for i in range(6))]
    for kind in keys:
        if kind not in _PCM_CACHE:
            samples = _synthesize_samples(kind)
            with _CACHE_LOCK:
                _PCM_CACHE.setdefault(kind, samples)


def _start_preload() -> None:
    global _PRELOAD_STARTED
    if _PRELOAD_STARTED:
        return
    _PRELOAD_STARTED = True
    threading.Thread(target=_preload_recipes, name="tiku-audio-preload", daemon=True).start()


class ProceduralAudioEngine(QObject):
    triggered = Signal(str)

    def __init__(self, enabled: bool = True, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.muted = not enabled
        self._available = enabled
        self._unlocked = False
        if enabled:
            QApplication.instance().installEventFilter(self)
            _start_preload()
        self._voices: list[list] = []  # [kind, array('h'), offset]
        self._last_played: dict[str, float] = {}
        self._device = None
        self._sink: QAudioSink | None = None
        self._io: QIODevice | None = None
        self._format = QAudioFormat()
        self._format.setSampleRate(_SAMPLE_RATE)
        self._format.setChannelCount(1)
        self._format.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        self._pump_timer = QTimer(self, interval=_PUMP_INTERVAL_MS)
        self._pump_timer.timeout.connect(self._pump)

    def unlock(self) -> None:
        if not self._unlocked:
            self._unlocked = True
            QApplication.instance().removeEventFilter(self)

    def eventFilter(self, watched, event) -> bool:
        if event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress, QEvent.Type.TouchBegin):
            self.unlock()
        return False

    def set_muted(self, muted: bool) -> None:
        self.muted = muted
        if muted:
            self.stop()

    def _teardown_sink(self) -> None:
        if self._sink is not None:
            self._sink.stop()
            self._sink.deleteLater()
            self._sink = None
        self._io = None
        self._device = None

    def _ensure_sink(self) -> bool:
        if self._sink is not None:
            if (
                self._sink.state().value != QAudio.State.StoppedState.value
                and self._sink.error().value == QAudio.Error.NoError.value
                and self._io is not None
            ):
                return True
            self._teardown_sink()
        if self._device is None:
            self._device = QMediaDevices.defaultAudioOutput()
            if self._device.isNull() or not self._device.isFormatSupported(self._format):
                self._available = False
                return False
        self._sink = QAudioSink(self._device, self._format, self)
        self._sink.setVolume(0.45)
        self._sink.setBufferSize(_BUFFER_BYTES)
        self._io = self._sink.start()
        if self._io is None:
            self._teardown_sink()
            self._available = False
            return False
        return True

    def play(self, kind: str) -> None:
        if self.muted or not self._available or not self._unlocked:
            return
        cooldown = _THROTTLE_SECONDS.get(kind)
        if cooldown is not None:
            now = time.monotonic()
            if now - self._last_played.get(kind, 0.0) < cooldown:
                return
            self._last_played[kind] = now
        if kind in _PULSE_KINDS:
            self.triggered.emit(kind)
        if not self._ensure_sink():
            return
        if len(self._voices) >= _MAX_VOICES:
            self._voices.pop(0)
        self._voices.append([kind, _get_pcm(kind), 0])
        self._pump()
        if self._voices and not self._pump_timer.isActive():
            self._pump_timer.start()

    def _pump(self) -> None:
        if not self._voices or self._sink is None or self._io is None:
            self._pump_timer.stop()
            return
        if (
            self._sink.state().value == QAudio.State.StoppedState.value
            or self._sink.error().value != QAudio.Error.NoError.value
        ):
            if not self._ensure_sink():
                self._voices.clear()
                self._pump_timer.stop()
                return
        free_samples = self._sink.bytesFree() // 2
        if free_samples <= 0:
            return
        chunk = min(free_samples, 2048)
        if len(self._voices) == 1:
            voice = self._voices[0]
            pcm, offset = voice[1], voice[2]
            end = min(len(pcm), offset + chunk)
            out = pcm[offset:end].tobytes()
            voice[2] = end
            if end >= len(pcm):
                self._voices.clear()
        else:
            mix = [0] * chunk
            max_len = 0
            alive: list[list] = []
            for voice in self._voices:
                pcm, offset = voice[1], voice[2]
                avail = min(chunk, len(pcm) - offset)
                if avail > max_len:
                    max_len = avail
                for i in range(avail):
                    mix[i] += pcm[offset + i]
                voice[2] = offset + avail
                if voice[2] < len(pcm):
                    alive.append(voice)
            self._voices = alive
            out = array("h", (32767 if s > 32767 else (-32768 if s < -32768 else s) for s in mix[:max_len])).tobytes()
        if not self._voices and out:
            out += _SILENCE_TAIL
        if out:
            self._io.write(out)
        if not self._voices:
            self._pump_timer.stop()

    def stop(self, kind: str | None = None) -> None:
        if kind is None:
            self._voices.clear()
        else:
            self._voices = [v for v in self._voices if v[0] != kind]
        if not self._voices:
            self._pump_timer.stop()

    def close(self) -> None:
        self._pump_timer.stop()
        self._voices.clear()
        self._teardown_sink()
