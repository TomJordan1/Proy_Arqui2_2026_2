"""Animación local de transferencias por saltos causales."""
from collections.abc import Callable

from PySide6.QtCore import QEasingCurve, QObject, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QGraphicsItem, QGraphicsScene

from app.backend.contracts import BlockId, BusTransfer

_ROLE_COLORS = {"data": "#38BDF8", "ctrl": "#FB7185", "alu": "#34D399", "mem": "#FBBF24"}
_PATH_SAMPLES = 64


def _sample_path(path: QPainterPath) -> tuple[QPointF, ...]:
    length = path.length()
    return tuple(
        path.pointAtPercent(path.percentAtLength((0.08 + 0.82 * (i / _PATH_SAMPLES)) * length))
        for i in range(_PATH_SAMPLES + 1)
    )


class Packet(QGraphicsItem):
    def __init__(self, transfer: BusTransfer) -> None:
        super().__init__()
        self.color = QColor(_ROLE_COLORS[transfer.role])
        self.font = QFont("Consolas")
        self.font.setPixelSize(9)
        self.font.setBold(True)
        self.text = QFontMetricsF(self.font).elidedText(transfer.label, Qt.TextElideMode.ElideRight, 58)
        self.width = max(34.0, QFontMetricsF(self.font).horizontalAdvance(self.text) + 12)
        self.setZValue(6)
        self.setCacheMode(QGraphicsItem.CacheMode.ItemCoordinateCache)
        self.setToolTip(transfer.label)

    def boundingRect(self) -> QRectF:
        return QRectF(-self.width / 2 - 4, -12, self.width + 8, 24)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        halo = QColor(self.color)
        halo.setAlpha(86)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(halo)
        painter.drawRoundedRect(QRectF(-self.width / 2 - 2, -10, self.width + 4, 20), 10, 10)

        painter.setPen(QPen(self.color, 1.9))
        painter.setBrush(QBrush(QColor("#0F172A")))
        painter.drawRoundedRect(QRectF(-self.width / 2, -8, self.width, 16), 8, 8)
        painter.setFont(self.font)
        painter.setPen(QColor("#FFFFFF"))
        painter.drawText(QRectF(-self.width / 2, -8, self.width, 16), Qt.AlignmentFlag.AlignCenter, self.text)


class PacketAnimator(QObject):
    def __init__(
        self, scene: QGraphicsScene, paths: dict[str, QPainterPath], sound: Callable[[str], None],
        pulse: Callable[[BlockId], None], parent: QObject,
    ) -> None:
        super().__init__(parent)
        self.scene = scene
        self.samples = {bus_id: _sample_path(path) for bus_id, path in paths.items()}
        self.sound = sound
        self.pulse = pulse
        self.animation = QVariantAnimation(self)
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.valueChanged.connect(self._move)
        self.animation.finished.connect(self.stop)
        self.items: list[tuple[BusTransfer, Packet]] = []
        self.launched: set[int] = set()
        self.arrived: set[int] = set()
        self.hops = 1
        self.curve = QEasingCurve(QEasingCurve.Type.OutCubic)

    def stop(self) -> None:
        self.animation.stop()
        for _, packet in self.items:
            self.scene.removeItem(packet)
        self.items.clear()
        self.launched.clear()
        self.arrived.clear()

    def update_paths(self, paths: dict[str, QPainterPath]) -> None:
        self.samples.update({key: _sample_path(path) for key, path in paths.items()})
        if self.items:
            self._move(self.animation.currentValue())

    def play(self, transfers: tuple[BusTransfer, ...], ms: int) -> None:
        self.stop()
        if not transfers:
            return
        self.hops = 1 + max(transfer.hop for transfer in transfers)
        for transfer in transfers:
            packet = Packet(transfer)
            packet.setVisible(False)
            self.scene.addItem(packet)
            self.items.append((transfer, packet))
        self.animation.setDuration(ms * self.hops)
        self._move(0.0)
        self.animation.start()

    def _move(self, progress: float) -> None:
        for index, (transfer, packet) in enumerate(self.items):
            elapsed = progress * self.hops - transfer.hop
            if 0 <= elapsed <= 1:
                if index not in self.launched:
                    self.launched.add(index)
                    self.sound(f"launch:{transfer.sound_kind}")
                packet.show()
                pts = self.samples[transfer.bus_id]
                pos = self.curve.valueForProgress(elapsed) * _PATH_SAMPLES
                idx = min(_PATH_SAMPLES - 1, int(pos))
                frac = pos - idx
                p0, p1 = pts[idx], pts[idx + 1]
                packet.setPos(p0.x() + (p1.x() - p0.x()) * frac, p0.y() + (p1.y() - p0.y()) * frac)
                if elapsed < 0.14:
                    packet.setScale(0.72 + (elapsed / 0.14) * 0.28)
                elif elapsed > 0.84:
                    packet.setScale(1.0 - ((elapsed - 0.84) / 0.16) * 0.42)
                else:
                    packet.setScale(1.0)
                packet.setOpacity(1.0 if elapsed <= 0.86 else max(0.0, 1.0 - (elapsed - 0.86) / 0.14))
            else:
                packet.hide()
            if elapsed >= 0.985 and index not in self.arrived:
                self.arrived.add(index)
                self.sound(f"arrival:{transfer.target_block.value}")
                self.pulse(transfer.target_block)
