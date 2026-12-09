"""Síntesis PCM multicapa de gestos, fases y paquetes, fiel al Prototipo v7."""
from array import array
from functools import lru_cache
from math import exp, pi, sin, tanh
from random import Random

from PySide6.QtCore import QBuffer, QByteArray, QEvent, QIODevice, QObject, QTimer, Signal
from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QMediaDevices
from PySide6.QtWidgets import QApplication

_SAMPLE_RATE = 44_100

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


@lru_cache(maxsize=64)
def _sample(kind: str) -> bytes:
    if kind.startswith("charge:"):
        step = int(kind.split(":")[1])
        p = step / 5.0
        f = 300 + p * 540
        layers: tuple[tuple, ...] = (("tone", "triangle", f, f * 1.18, 0.055, 0.14 + p * 0.08, 0.0, 0.003),)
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

    signal = array("h")
    for sample in mix:
        signal.append(int(24000 * tanh(sample)))
    return signal.tobytes()


class ProceduralAudioEngine(QObject):
    triggered = Signal(str)

    def __init__(self, enabled: bool = True, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.muted = not enabled
        self._available = enabled
        self._unlocked = False
        if enabled:
            QApplication.instance().installEventFilter(self)
        self._voices: list[tuple[str, QAudioSink, QBuffer]] = []
        self._device = None
        self._format = QAudioFormat()
        self._format.setSampleRate(_SAMPLE_RATE)
        self._format.setChannelCount(1)
        self._format.setSampleFormat(QAudioFormat.SampleFormat.Int16)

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

    def play(self, kind: str) -> None:
        if self.muted or not self._available or not self._unlocked:
            return
        if kind in _PULSE_KINDS:
            self.triggered.emit(kind)
        if self._device is None:
            self._device = QMediaDevices.defaultAudioOutput()
            if self._device.isNull() or not self._device.isFormatSupported(self._format):
                self._available = False
                return
        if len(self._voices) >= 6:
            self._retire(self._voices[0])
        data = QBuffer(self)
        pcm = _sample(kind)
        data.setData(QByteArray(pcm))
        data.open(QIODevice.OpenModeFlag.ReadOnly)
        sink = QAudioSink(self._device, self._format, self)
        sink.setVolume(0.45)
        voice = (kind, sink, data)
        self._voices.append(voice)
        sink.start(data)
        cleanup = QTimer(sink)
        cleanup.setSingleShot(True)
        cleanup.timeout.connect(lambda: self._retire(voice))
        cleanup.start(round(len(pcm) / 2 / _SAMPLE_RATE * 1000) + 220)

    def stop(self, kind: str | None = None) -> None:
        for voice in tuple(self._voices):
            if kind is None or kind == voice[0]:
                self._retire(voice)

    def _retire(self, voice: tuple[str, QAudioSink, QBuffer]) -> None:
        if voice in self._voices:
            self._voices.remove(voice)
            _, sink, buffer = voice
            sink.stop()
            buffer.close()
            sink.deleteLater()
            buffer.deleteLater()
