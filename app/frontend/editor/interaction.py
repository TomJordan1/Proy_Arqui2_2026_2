"""Interacción de puntero, borrador y animaciones del constructor."""
from collections.abc import Callable
from dataclasses import dataclass
from math import cos, pi, sin

from PySide6.QtCore import (
    QEasingCurve, QEvent, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer, QVariantAnimation,
)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget

from app.backend.contracts import Family, Mnemonic
from app.frontend.editor.tiles import TileTrack, Toolbox
from app.frontend.styles.theme import FAMILY_COLORS


class TileGhost(QWidget):
    def __init__(self, root: QWidget, family: Family, caption: str, width: int) -> None:
        super().__init__(root)
        self.setFixedSize(width + 28, 100)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.colors = FAMILY_COLORS[family]
        self.caption = caption
        self.angle = 0.0
        self.alpha = 1.0
        self.scale = 1.0
        self.sparks = -1.0
        self.paint_width = width

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(self.width() / 2, self.height() / 2)
        painter.setOpacity(self.alpha)
        painter.rotate(self.angle)
        painter.scale(self.scale, 1 / self.scale)
        rect = QRectF(-self.paint_width / 2, -15, self.paint_width, 30)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        gradient.setColorAt(0, QColor(self.colors[0]))
        gradient.setColorAt(1, QColor(self.colors[1]))
        painter.setPen(QPen(QColor(self.colors[2]), 2))
        painter.setBrush(gradient)
        painter.drawRoundedRect(rect, 8, 8)
        font = QFont("Consolas")
        font.setPixelSize(11)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("white"))
        text = QFontMetrics(font).elidedText(self.caption, Qt.TextElideMode.ElideRight, self.paint_width - 18)
        painter.drawText(rect.adjusted(9, 0, -9, 0), Qt.AlignmentFlag.AlignVCenter, text)
        if self.sparks >= 0:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(self.colors[3]))
            painter.setOpacity(1 - self.sparks)
            for index in range(8):
                angle = index * pi / 4
                x = cos(angle) * (self.paint_width * 0.40 + self.sparks * 19)
                y = sin(angle) * (15 + self.sparks * 20)
                painter.drawEllipse(QPointF(x, y), 2.5, 2.5)

    def center_at(self, point: QPointF) -> None:
        self.move(round(point.x() - self.width() / 2), round(point.y() - self.height() / 2))
        self.update()

    def bounds_at(self, point: QPointF) -> QRect:
        return QRect(round(point.x() - self.paint_width / 2), round(point.y() - 15), self.paint_width, 30)


def _animation(owner: QWidget, duration: int, update: Callable, finished: Callable,
               curve: QEasingCurve.Type = QEasingCurve.Type.Linear) -> None:
    animation = QVariantAnimation(owner)
    animation.setDuration(duration)
    animation.setStartValue(0.0)
    animation.setEndValue(1.0)
    animation.setEasingCurve(curve)
    animation.valueChanged.connect(update)
    animation.finished.connect(finished)
    animation.start(QVariantAnimation.DeletionPolicy.DeleteWhenStopped)


def _fall(ghost: TileGhost, start: QPointF, delay: int = 0, duration: int = 320) -> None:
    angle = ghost.angle

    def update(progress: float) -> None:
        ghost.angle = angle + 7 * progress
        ghost.alpha = 1 - progress
        ghost.center_at(start + QPointF(5 * progress, 42 * progress))

    def start_fall() -> None:
        _animation(ghost, duration, update, ghost.deleteLater, QEasingCurve.Type.InCubic)

    if delay:
        QTimer.singleShot(delay, ghost, start_fall)
    else:
        start_fall()


@dataclass(frozen=True)
class DragSource:
    mnemonic: Mnemonic
    index: int | None
    press: QPoint
    width: int


class TileDragController(QObject):
    def __init__(
        self, root: QWidget, library: Toolbox, track: TileTrack,
        drop: Callable[[Mnemonic, int | None, int], int | None], remove: Callable[[int], None],
        sound: Callable[[str], None], enabled: Callable[[], bool],
    ) -> None:
        super().__init__(root)
        self.root, self.library, self.track = root, library, track
        self.drop, self.remove = drop, remove
        self.sound, self.enabled = sound, enabled
        self.candidate: DragSource | None = None
        self.origin_button: QPushButton | None = None
        self.ghost: TileGhost | None = None
        self.timer = QTimer(self, interval=16, timerType=Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self._move)
        self.target = QPointF()
        self.current = QPointF()
        self.velocity = QPointF()
        self._slot: int | None = None
        self._returns = False
        QApplication.instance().installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:
        kind = event.type()
        if kind == QEvent.Type.MouseButtonPress and isinstance(watched, QWidget) and self.enabled():
            if event.button() == Qt.MouseButton.LeftButton:
                if not self.root.isAncestorOf(watched):
                    return False
                mn = watched.property("libraryMnemonic")
                index = watched.property("tileDragIndex")
                if mn is not None or index is not None:
                    mnemonic = Mnemonic(mn) if index is None else self.track.tiles[index].mnemonic
                    width = watched.width() if index is None else self.track.rows[index].body.width()
                    self.candidate = DragSource(mnemonic, index, event.globalPosition().toPoint(), max(120, width))
                    self.origin_button = watched if isinstance(watched, QPushButton) else None
        elif kind == QEvent.Type.MouseMove and self.candidate is not None:
            point = event.globalPosition().toPoint()
            if self.ghost is None and (self.candidate.press - point).manhattanLength() >= 5:
                self._start(point)
            if self.ghost is not None:
                self.target = QPointF(self.root.mapFromGlobal(point))
                self._update_target(point)
                return True
        elif kind == QEvent.Type.MouseButtonRelease and self.candidate is not None:
            if event.button() == Qt.MouseButton.LeftButton:
                if self.ghost is not None:
                    self._release(event.globalPosition().toPoint())
                    return True
                self.candidate, self.origin_button = None, None
        elif kind == QEvent.Type.WindowDeactivate and watched is self.root.window():
            self.cancel()
        return False

    def _start(self, point: QPoint) -> None:
        source = self.candidate
        spec = self.track.by_mnemonic[source.mnemonic]
        if source.index is not None:
            tile = self.track.tiles[source.index]
            values = [str(getattr(tile, operand.value)) if operand.value not in ("rd", "rs1", "rs2")
                      else f"x{getattr(tile, operand.value)}" for operand in spec.operands]
            caption = f"{spec.mnemonic.upper()}  " + ", ".join(values)
        else:
            caption = f"{spec.mnemonic.upper()}  {spec.syntax}"
        self.ghost = TileGhost(self.root, spec.family, caption, source.width)
        self.current = self.target = QPointF(self.root.mapFromGlobal(point))
        self.velocity = QPointF()
        self.ghost.center_at(self.current)
        self.ghost.show()
        self.ghost.raise_()
        self.sound("pickup")
        self.timer.start()

    def _move(self) -> None:
        self.velocity = self.velocity * 0.63 + (self.target - self.current) * 0.23
        self.current += self.velocity
        self.ghost.angle = max(-16, min(16, self.velocity.x() * 0.34))
        self.ghost.center_at(self.current)
        global_point = self.root.mapToGlobal(self.target.toPoint())
        edge_y = self.track.viewport().mapFromGlobal(global_point).y()
        if self._slot is not None:
            scroll = self.track.verticalScrollBar()
            if edge_y < 16 or edge_y > self.track.viewport().height() - 16:
                scroll.setValue(scroll.value() + (-10 if edge_y < 16 else 10))
                self._update_target(global_point)

    def _update_target(self, point: QPoint) -> None:
        ghost_bounds = self.ghost.bounds_at(QPointF(self.root.mapFromGlobal(point)))
        box = QRect(self.library.mapTo(self.root, QPoint(0, 0)), self.library.size())
        should_return = self.candidate.index is not None and ghost_bounds.intersects(box)
        if should_return != self._returns:
            self._returns = should_return
            self.library.show_return(should_return)
        slot = None if should_return else self.track.slot_at(point)
        if slot != self._slot:
            self._slot = slot
            self.track.show_slot(slot)
            if slot is not None:
                self.sound("tick")

    def _release(self, point: QPoint) -> None:
        self._update_target(point)
        source, ghost, slot, should_return = self.candidate, self.ghost, self._slot, self._returns
        start = self.current
        self._reset()
        if should_return:
            self.remove(source.index)
            self.sound("suction")
            _fall(ghost, start)
        elif slot is not None:
            row_index = self.drop(source.mnemonic, source.index, slot)
            if row_index is None:
                _fall(ghost, start)
                return
            self.track.canvas.layout().activate()
            body = self.track.rows[row_index].body
            end = QPointF(body.mapTo(self.root, body.rect().center()))

            def land(progress: float) -> None:
                ghost.angle *= 1 - progress
                ghost.scale = 1 + sin(2 * pi * progress) * (1 - progress) * 0.22
                ghost.sparks = min(1.0, progress)
                ghost.alpha = max(0.0, 1 - progress * progress)
                ghost.center_at(start + (end - start) * progress)

            self.sound("snap")
            _animation(ghost, 280, land, ghost.deleteLater, QEasingCurve.Type.OutBack)
        else:
            self.sound("remove")
            _fall(ghost, start)

    def _reset(self) -> None:
        self.timer.stop()
        if self.origin_button is not None:
            self.origin_button.setDown(False)
        self.candidate = self.origin_button = self.ghost = None
        self._slot = None
        self._returns = False
        self.track.show_slot(None)
        self.library.show_return(False)

    def cancel(self) -> bool:
        if self.candidate is None:
            return False
        ghost, start = self.ghost, self.current
        self._reset()
        if ghost is not None:
            _fall(ghost, start)
        return True


class HoldButton(QPushButton):
    def __init__(self) -> None:
        super().__init__("Limpiar todo", objectName="clearAll")
        self.progress = 0.0
        self.setToolTip("Mantén pulsado 850 ms para eliminar todas las fichas.")
        self.setAccessibleDescription("Mantén pulsado el botón o la tecla Espacio para limpiar.")

    def set_progress(self, value: float) -> None:
        self.progress = value
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self.progress:
            painter = QPainter(self)
            painter.fillRect(3, self.height() - 4, round((self.width() - 6) * self.progress), 3, QColor("#C13759"))


class WorkspaceCleanController(QObject):
    eraser = False
    busy = False

    def __init__(
        self, root: QWidget, track: TileTrack, hold: HoldButton, toggle: QPushButton,
        erase: Callable[[int, bool], None], clear: Callable[[], None],
        sound: Callable[[str], None], stop_sound: Callable[[str], None], changed: Callable[[], None],
    ) -> None:
        super().__init__(root)
        self.root, self.track, self.hold, self.toggle = root, track, hold, toggle
        self.erase, self.clear, self.sound, self.stop_sound = erase, clear, sound, stop_sound
        self.erasing = False
        self.last_y: int | None = None
        self.recorded = False
        self.changed = changed
        self.charge = QVariantAnimation(self)
        self.charge.setDuration(850)
        self.charge.setStartValue(0.0)
        self.charge.setEndValue(1.0)
        self.charge.valueChanged.connect(hold.set_progress)
        self.charge.finished.connect(self._clear_all)
        hold.pressed.connect(self._charge)
        hold.released.connect(self.cancel_hold)
        toggle.toggled.connect(self.set_eraser_mode)
        QApplication.instance().installEventFilter(self)

    def set_eraser_mode(self, active: bool) -> None:
        self.eraser = active and not self.busy
        self.erasing = False
        self.last_y = None
        if self.toggle.isChecked() != self.eraser:
            self.toggle.setChecked(self.eraser)
        self.toggle.setText("Salir (Esc)" if self.eraser else "Borrador")
        if self.eraser:
            self.track.viewport().setCursor(Qt.CursorShape.CrossCursor)
        else:
            self.track.viewport().unsetCursor()
        self.changed()

    def _charge(self) -> None:
        if self.track.rows and not self.busy:
            self.set_eraser_mode(False)
            self.sound("charge")
            self.charge.start()

    def cancel_hold(self) -> None:
        self.charge.stop()
        self.hold.set_progress(0)
        self.stop_sound("charge")

    def _make_ghost(self, index: int) -> tuple[TileGhost, QPointF]:
        row = self.track.rows[index]
        tile = self.track.tiles[index]
        values = [f"{k}={v}" for k, v in (("rd", tile.rd), ("rs1", tile.rs1), ("rs2", tile.rs2),
                                                ("imm", tile.imm), ("destino", tile.target or None))
                  if v is not None]
        body = row.body
        ghost = TileGhost(self.root, row.spec.family, f"{row.spec.mnemonic.upper()}  " + "  ".join(values),
                          body.width())
        center = QPointF(body.mapTo(self.root, body.rect().center()))
        ghost.center_at(center)
        ghost.show()
        ghost.raise_()
        return ghost, center

    def _clear_all(self) -> None:
        self.cancel_hold()
        if not self.track.rows:
            return
        self.busy = True
        self.changed()
        self.sound("sweep")
        old_point = self.track.cue.mapTo(self.root, QPoint())
        visible = []
        bounds = QRect(self.track.viewport().mapTo(self.root, QPoint()), self.track.viewport().size())
        for index in reversed(range(len(self.track.rows))):
            row = self.track.rows[index]
            if bounds.intersects(QRect(row.mapTo(self.root, QPoint()), row.size())):
                visible.append(index)
        for order, index in enumerate(visible):
            ghost, center = self._make_ghost(index)
            effect = self.track.rows[index].body
            effect.setVisible(False)
            _fall(ghost, center, min(order * 24, 210), 360)
        QTimer.singleShot(360 + min(max(len(visible) - 1, 0) * 24, 210), self, lambda: self._settle(old_point))

    def _settle(self, old_point: QPoint) -> None:
        self.clear()
        self.track.canvas.layout().activate()
        cue = self.track.cue
        end = cue.mapTo(self.root, QPoint())
        if not self.track.isVisible() or (old_point - end).manhattanLength() < 6:
            self.busy = False
            self.changed()
            return
        viewport = QRect(self.track.viewport().mapTo(self.root, QPoint()), self.track.viewport().size())
        old_point.setY(max(viewport.top(), min(viewport.bottom() - cue.height(), old_point.y())))
        clone = QLabel(cue.text(), self.root, objectName="emptyCue")
        clone.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        clone.setAlignment(Qt.AlignmentFlag.AlignCenter)
        clone.resize(cue.size())
        clone.move(old_point)
        clone.show()
        clone.raise_()
        cue.hide()

        def finish() -> None:
            cue.show()
            clone.deleteLater()
            self.busy = False
            self.changed()

        def update(progress: float) -> None:
            factor = 1 - (1 - progress) ** 3 * cos(8 * progress)
            clone.move((QPointF(old_point) + (QPointF(end) - QPointF(old_point)) * factor).toPoint())

        _animation(clone, 560, update, finish)

    def _erase_at(self, point: QPoint) -> None:
        if self.last_y is not None and abs(point.y() - self.last_y) < 8:
            return
        index = self.track.row_at(point)
        if index is not None:
            self.last_y = point.y()
            ghost, start = self._make_ghost(index)
            self.sound("scrub")
            _fall(ghost, start, duration=210)
            self.erase(index, not self.recorded)
            self.recorded = True

    def eventFilter(self, watched, event) -> bool:
        if not self.eraser or not isinstance(watched, QWidget):
            return False
        kind = event.type()
        if kind == QEvent.Type.MouseButtonPress and self.root.isAncestorOf(watched):
            if event.button() == Qt.MouseButton.RightButton:
                self.set_eraser_mode(False)
                return True
            point = event.globalPosition().toPoint()
            if not self.track.viewport().rect().contains(self.track.viewport().mapFromGlobal(point)):
                if watched is not self.toggle:
                    self.set_eraser_mode(False)
                return False
            if event.button() == Qt.MouseButton.LeftButton:
                self.erasing, self.recorded, self.last_y = True, False, None
                self._erase_at(point)
                return True
        elif kind == QEvent.Type.MouseMove and self.erasing:
            self._erase_at(event.globalPosition().toPoint())
            return True
        elif kind == QEvent.Type.MouseButtonRelease and self.erasing:
            self.erasing = False
            return True
        return False
