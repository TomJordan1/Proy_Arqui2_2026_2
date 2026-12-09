"""Síntesis PCM de gestos y paquetes, con reproducción local en Qt."""
from array import array
from functools import lru_cache
from math import exp, pi, sin, tanh
from random import Random

from PySide6.QtCore import QBuffer, QByteArray, QEvent, QIODevice, QObject, QTimer
from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QMediaDevices

from PySide6.QtWidgets import QApplication

_SAMPLE_RATE = 44_100
_BASE = {
    "hover": (760, 880, 0.036, 0.08), "uiClick": (430, 590, 0.060, 0.14),
    "param": (550, 740, 0.068, 0.10), "pickup": (300, 620, 0.12, 0.17),
    "tick": (690, 800, 0.037, 0.10), "snap": (290, 744, 0.18, 0.18),
    "remove": (350, 141, 0.15, 0.15), "scrub": (220, 123, 0.095, 0.60),
    "suction": (545, 99, 0.21, 0.18), "charge": (141, 498, 0.85, 0.10),
    "sweep": (710, 125, 0.30, 0.32), "undo": (336, 836, 0.18, 0.08),
    "runStart": (242, 615, 0.19, 0.15), "pause": (470, 231, 0.15, 0.14),
    "reset": (333, 166, 0.19, 0.15), "save": (600, 993, 0.14, 0.08),
    "done": (454, 921, 0.24, 0.07), "err": (144, 112, 0.20, 0.31),
    "cardPop": (400, 564, 0.09, 0.13),
    "tutor": (484, 686, 0.13, 0.08),
}
_PACKET_FREQ = {"addr": 550, "ctrl": 670, "op1": 340, "op2": 410, "mem": 245, "wb": 780, "branch": 890}
_BLOCK_FREQ = {"PC": 580, "MUXPC": 535, "IMEM": 641, "CONTROL": 744, "REGFILE": 445,
               "ALU": 375, "DMEM": 254, "MUXWB": 890}


@lru_cache(maxsize=64)
def _sample(kind: str) -> bytes:
    name, _, part = kind.partition(":")
    if name == "launch":
        frequency = _PACKET_FREQ[part]
        start, end, duration, noise = frequency * 0.75, frequency, 0.066, 0.09
    elif name == "arrival":
        frequency = _BLOCK_FREQ[part]
        start, end, duration, noise = frequency, frequency * 0.86, 0.082, 0.13
    else:
        start, end, duration, noise = _BASE[name]

    count = int(_SAMPLE_RATE * duration)
    rng = Random(kind)
    signal = array("h")
    filtered_noise = 0.0
    phase = 0.0
    for index in range(count):
        ratio = index / count
        filtered_noise = 0.85 * filtered_noise + 0.15 * rng.uniform(-1, 1)
        phase += 2 * pi * (start + (end - start) * ratio) / _SAMPLE_RATE
        envelope = min(1.0, index / 130) * min(1.0, (count - index) / 290)
        if name != "charge":
            envelope *= exp(-3.4 * ratio)
        harmonic = sin(phase) + 0.22 * sin(phase * 1.5) + noise * 2 * filtered_noise
        signal.append(int(6500 * envelope * tanh(0.83 * harmonic)))
    return signal.tobytes()


class ProceduralAudioEngine(QObject):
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
        sink.setVolume(0.42)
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
