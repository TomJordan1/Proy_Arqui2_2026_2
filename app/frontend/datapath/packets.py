"""Animación local de transferencias por saltos causales."""
from collections.abc import Callable

from PySide6.QtCore import QEasingCurve, QObject, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QGraphicsItem, QGraphicsScene

from app.backend.contracts import BlockId, BusTransfer

_ROLE_COLORS = {"data": "#38BDF8", "ctrl": "#FB7185", "alu": "#34D399", "mem": "#FBBF24"}


class Packet(QGraphicsItem):
    def __init__(self, transfer: BusTransfer) -> None:
        super().__init__()
        self.color = QColor(_ROLE_COLORS[transfer.role])
        self.font = QFont("Consolas")
        self.font.setPixelSize(10)
        self.font.setBold(True)
        self.text = QFontMetricsF(self.font).elidedText(transfer.label, Qt.TextElideMode.ElideRight, 54)
        self.width = QFontMetricsF(self.font).horizontalAdvance(self.text) + 12
        self.setZValue(6)
        self.setToolTip(transfer.label)

    def boundingRect(self) -> QRectF:
        return QRectF(-self.width / 2 - 2, -8, self.width + 4, 16)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(self.color, 1))
        painter.setBrush(QBrush(QColor("#102032")))
        painter.drawRoundedRect(QRectF(-self.width / 2, -6, self.width, 12), 6, 6)
        painter.setFont(self.font)
        painter.setPen(self.color.lighter(150))
        painter.drawText(round(-self.width / 2 + 6), 3, self.text)


class PacketAnimator(QObject):
    def __init__(
        self, scene: QGraphicsScene, paths: dict[str, QPainterPath], sound: Callable[[str], None],
        pulse: Callable[[BlockId], None], parent: QObject,
    ) -> None:
        super().__init__(parent)
        self.scene = scene
        self.paths = paths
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
                path = self.paths[transfer.bus_id]
                fraction = 0.08 + 0.82 * self.curve.valueForProgress(elapsed)
                packet.setPos(path.pointAtPercent(path.percentAtLength(fraction * path.length())))
                packet.setOpacity(min(1.0, 0.45 + elapsed * 5, 0.12 + 2.1 * (1 - elapsed)))
            else:
                packet.hide()
            if elapsed >= 0.985 and index not in self.arrived:
                self.arrived.add(index)
                self.sound(f"arrival:{transfer.target_block.value}")
                self.pulse(transfer.target_block)
