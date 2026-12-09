"""Interacción de puntero, partículas, borrador y animaciones del constructor."""
from collections.abc import Callable
from dataclasses import dataclass
from math import cos, pi, sin
from random import Random

from PySide6.QtCore import (
    QEasingCurve, QElapsedTimer, QEvent, QObject, QPoint, QPointF, QRect, QRectF, QSizeF, Qt, QTimer,
    QVariantAnimation,
)
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetrics, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget

from app.backend.contracts import Family, Mnemonic
from app.frontend.editor.tiles import TileTrack, Toolbox
from app.frontend.styles.theme import FAMILY_COLORS, refresh_style


@dataclass
class _Particle:
    x: float
    y: float
    dx: float
    dy: float
    angle: float
    width: float
    height: float
    color: QColor
    elapsed: float
    duration: float
    gravity: float


@dataclass
class _RingPulse:
    rect: QRectF
    color: QColor
    elapsed: float
    duration: float


class ParticleOverlay(QWidget):
    """Capa transparente sobre la ventana para chispas geométricas, migas de borrador y destellos."""

    def __init__(self, root: QWidget) -> None:
        super().__init__(root)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setGeometry(root.rect())
        self._rng = Random(42)
        self._particles: list[_Particle] = []
        self._rings: list[_RingPulse] = []
        self._last_dirty = QRect()
        self._elapsed = QElapsedTimer()
        self._timer = QTimer(self, interval=16, timerType=Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._tick)
        self.hide()

    def spawn_burst(self, center: QPointF, color_hex: str, mode: str = "spark") -> None:
        self.setGeometry(self.parentWidget().rect())
        count = 9 if mode == "chalk" else 8
        for i in range(count):
            angle = (2 * pi * i) / count + self._rng.uniform(-0.22, 0.22)
            dist = self._rng.uniform(14, 38) if mode == "chalk" else self._rng.uniform(20, 40)
            if mode == "chalk":
                sz = self._rng.uniform(3.0, 6.5)
                w, h = sz, sz * 0.85
                col = QColor("#FDA4AF" if i % 2 == 0 else "#F1F5F9")
                dur, grav = 360.0, 12.0
            else:
                tick = i % 2 == 0
                w, h = (7.0, 2.5) if tick else (4.5, 4.5)
                col = QColor(color_hex)
                dur, grav = 310.0, 0.0
            self._particles.append(_Particle(
                center.x(), center.y(), cos(angle) * dist, sin(angle) * dist,
                angle * 180 / pi, w, h, col, 0.0, dur, grav,
            ))
        self._ensure_running()

    def spawn_ring(self, rect: QRectF, color_hex: str = "#38BDF8") -> None:
        self.setGeometry(self.parentWidget().rect())
        self._rings.append(_RingPulse(rect, QColor(color_hex), 0.0, 380.0))
        self._ensure_running()

    def _ensure_running(self) -> None:
        if not self.isVisible():
            self.show()
        self.raise_()
        if not self._timer.isActive():
            self._elapsed.start()
            self._timer.start()

    def _dirty_bounds(self) -> QRect:
        dirty = QRect()
        for r in self._rings:
            dirty = dirty.united(r.rect.adjusted(-16, -12, 16, 12).toAlignedRect())
        for p in self._particles:
            dirty = dirty.united(QRect(round(p.x - 46), round(p.y - 46), 92, 108))
        return dirty

    def _tick(self) -> None:
        dt = min(64.0, max(1.0, float(self._elapsed.restart())))
        alive_p = []
        for p in self._particles:
            p.elapsed += dt
            if p.elapsed < p.duration:
                alive_p.append(p)
        self._particles = alive_p

        alive_r = []
        for r in self._rings:
            r.elapsed += dt
            if r.elapsed < r.duration:
                alive_r.append(r)
        self._rings = alive_r

        current_dirty = self._dirty_bounds()
        region = self._last_dirty.united(current_dirty)
        self._last_dirty = current_dirty

        if not self._particles and not self._rings:
            self._timer.stop()
            self._last_dirty = QRect()
            self.hide()
        elif not region.isEmpty():
            self.update(region)

    def paintEvent(self, event) -> None:
        if not self._particles and not self._rings:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for ring in self._rings:
            t = ring.elapsed / ring.duration
            ease = 1 - (1 - t) ** 3
            pad = 12 * ease
            col = QColor(ring.color)
            col.setAlphaF(max(0.0, 0.85 * (1 - t)))
            painter.setPen(QPen(col, 2.5 * (1 - 0.5 * t)))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(ring.rect.adjusted(-pad, -pad * 0.65, pad, pad * 0.65), 10 + pad * 0.5, 10 + pad * 0.5)

        painter.setPen(Qt.PenStyle.NoPen)
        for p in self._particles:
            t = p.elapsed / p.duration
            ease = 1 - (1 - t) ** 3
            cx = p.x + p.dx * ease
            cy = p.y + (p.dy + p.gravity * t) * ease
            sc = 1.0 - 0.8 * ease
            painter.save()
            painter.translate(cx, cy)
            painter.rotate(p.angle)
            painter.scale(sc, sc)
            col = QColor(p.color)
            col.setAlphaF(max(0.0, 0.95 * (1 - t)))
            painter.setBrush(col)
            painter.drawRoundedRect(QRectF(-p.width / 2, -p.height / 2, p.width, p.height), 1.5, 1.5)
            painter.restore()


def _eraser_cursor() -> QCursor:
    pix = QPixmap(28, 28)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(14, 14)
    painter.rotate(-28)
    painter.setPen(QPen(QColor("#881337"), 1.8))
    painter.setBrush(QColor("#FB7185"))
    painter.drawRoundedRect(QRectF(-9, -5.5, 18, 11), 3, 3)
    painter.setBrush(QColor("#F8FAFC"))
    painter.drawRoundedRect(QRectF(-9, -5.5, 7, 11), 2, 2)
    painter.end()
    return QCursor(pix, 6, 20)


class TileGhost(QWidget):
    def __init__(self, root: QWidget, family: Family, caption: str, width: int) -> None:
        super().__init__(root)
        self.setFixedSize(width + 32, 104)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.colors = FAMILY_COLORS[family]
        self.caption = caption
        self.angle = 0.0
        self.alpha = 1.0
        self.scale_x = 1.0
        self.scale_y = 1.0
        self.sparks = -1.0
        self.returning = False
        self.paint_width = width

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(self.width() / 2, self.height() / 2)
        painter.setOpacity(self.alpha)
        painter.rotate(self.angle)
        painter.scale(self.scale_x, self.scale_y)
        rect = QRectF(-self.paint_width / 2, -16, self.paint_width, 32)
        shadow_col = QColor(15, 23, 42, 70)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(shadow_col)
        painter.drawRoundedRect(rect.translated(0, 6), 10, 10)

        gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        gradient.setColorAt(0, QColor(self.colors[0]))
        gradient.setColorAt(1, QColor(self.colors[1]))
        border = QColor("#FCD34D") if self.returning else QColor(self.colors[2])
        painter.setPen(QPen(border, 2.5 if self.returning else 2.0))
        painter.setBrush(gradient)
        painter.drawRoundedRect(rect, 10, 10)

        font = QFont("Consolas")
        font.setPixelSize(11)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("white"))
        right_pad = 72 if self.returning else 10
        text = QFontMetrics(font).elidedText(self.caption, Qt.TextElideMode.ElideRight, self.paint_width - 10 - right_pad)
        painter.drawText(rect.adjusted(10, 0, -right_pad, 0), Qt.AlignmentFlag.AlignVCenter, text)

        if self.returning:
            badge = QRectF(rect.right() - 68, rect.top() + 6, 62, 20)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#E11D48"))
            painter.drawRoundedRect(badge, 6, 6)
            bfont = QFont("Segoe UI")
            bfont.setPixelSize(10)
            bfont.setBold(True)
            painter.setFont(bfont)
            painter.setPen(QColor("#FFFFFF"))
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, "↩ Devolver")

        if self.sparks >= 0:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(self.colors[3]))
            painter.setOpacity(max(0.0, 1 - self.sparks))
            for index in range(8):
                angle = index * pi / 4
                x = cos(angle) * (self.paint_width * 0.40 + self.sparks * 20)
                y = sin(angle) * (15 + self.sparks * 20)
                painter.drawEllipse(QPointF(x, y), 2.5, 2.5)

    def center_at(self, point: QPointF) -> None:
        self.move(round(point.x() - self.width() / 2), round(point.y() - self.height() / 2))
        self.update()

    def bounds_at(self, point: QPointF) -> QRect:
        return QRect(round(point.x() - self.paint_width / 2), round(point.y() - 16), self.paint_width, 32)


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
        ghost.angle = angle + 4.5 * progress
        ghost.alpha = max(0.0, 1 - progress)
        s = 1.0 - 0.06 * progress
        ghost.scale_x = s
        ghost.scale_y = s
        ghost.center_at(start + QPointF(3 * progress, 36 * progress))

    def start_fall() -> None:
        _animation(ghost, duration, update, ghost.deleteLater, QEasingCurve.Type.InCubic)

    if delay:
        QTimer.singleShot(delay, ghost, start_fall)
    else:
        start_fall()


def _erase_wipe(ghost: TileGhost, start: QPointF) -> None:
    def update(progress: float) -> None:
        ghost.scale_x = max(0.05, 1.0 - 0.95 * progress)
        ghost.scale_y = max(0.20, 1.0 - 0.80 * (progress ** 1.4))
        ghost.alpha = max(0.0, 1.0 - progress)
        ghost.center_at(start + QPointF(28 * progress, 0))

    _animation(ghost, 210, update, ghost.deleteLater, QEasingCurve.Type.InQuad)


def _tile_body_rect(root: QWidget, track: TileTrack, row_index: int) -> tuple[QRectF, QPointF]:
    vp_rect = QRectF(track.viewport().mapTo(root, QPoint(0, 0)), QSizeF(track.viewport().size()))
    row = track.rows[row_index]
    body = row.body
    if body.width() < track.viewport().width() and body.height() <= 50 and (row.x() != 0 or row.y() != 0 or row_index == 0):
        rect = QRectF(body.mapTo(root, QPoint(0, 0)), QSizeF(body.size()))
    else:
        y = vp_rect.top() + 8 + row_index * 44 - track.verticalScrollBar().value()
        rect = QRectF(vp_rect.left() + 66, y, max(120.0, vp_rect.width() - 78), 34.0)
    rect = rect.intersected(vp_rect.adjusted(2, 2, -2, -2))
    return rect, rect.center()


def animate_tile_land(root: QWidget, track: TileTrack, row_index: int, particles: ParticleOverlay | None) -> None:
    if not root.isVisible() or not (0 <= row_index < len(track.rows)):
        return

    def _run() -> None:
        if not root.isVisible() or not (0 <= row_index < len(track.rows)):
            return
        rect, center = _tile_body_rect(root, track, row_index)
        if rect.isEmpty():
            return
        row = track.rows[row_index]
        colors = FAMILY_COLORS[row.spec.family]
        if particles is not None:
            particles.spawn_burst(center, colors[3], mode="spark")
            particles.spawn_ring(rect, colors[3])

        tile = track.tiles[row_index]
        values = [str(getattr(tile, op.value)) if op.value not in ("rd", "rs1", "rs2")
                  else f"x{getattr(tile, op.value)}" for op in row.spec.operands]
        caption = f"{row.spec.mnemonic.upper()}  " + ", ".join(values)
        ghost = TileGhost(root, row.spec.family, caption, max(120, round(rect.width())))
        ghost.center_at(center + QPointF(0, -8))
        ghost.show()
        ghost.raise_()

        def update(progress: float) -> None:
            if progress < 0.40:
                t = progress / 0.40
                ghost.scale_x = 1.12 - 0.17 * t
                ghost.scale_y = 0.86 + 0.21 * t
                dy = -8 * (1 - t) + 2 * t
            elif progress < 0.72:
                t = (progress - 0.40) / 0.32
                ghost.scale_x = 0.95 + 0.08 * t
                ghost.scale_y = 1.07 - 0.09 * t
                dy = 2 * (1 - t) - t
            else:
                t = (progress - 0.72) / 0.28
                ghost.scale_x = 1.03 - 0.03 * t
                ghost.scale_y = 0.98 + 0.02 * t
                dy = -(1 - t)
            ghost.alpha = max(0.0, 1.0 - progress * progress)
            ghost.center_at(center + QPointF(0, dy))

        _animation(ghost, 260, update, ghost.deleteLater, QEasingCurve.Type.OutCubic)

    QTimer.singleShot(0, root, _run)


@dataclass(frozen=True)
class DragSource:
    mnemonic: Mnemonic
    index: int | None
    press: QPoint
    width: int


class _AppDragFilter(QObject):
    def __init__(self, owner: "TileDragController") -> None:
        super().__init__(owner)
        self._owner = owner

    def eventFilter(self, watched, event) -> bool:
        return self._owner._handle_app_event(watched, event)


class TileDragController(QObject):
    def __init__(
        self, root: QWidget, library: Toolbox, track: TileTrack,
        drop: Callable[[Mnemonic, int | None, int], int | None], remove: Callable[[int], None],
        sound: Callable[[str], None], enabled: Callable[[], bool],
        particles: ParticleOverlay | None = None,
    ) -> None:
        super().__init__(root)
        self.root, self.library, self.track = root, library, track
        self.drop, self.remove = drop, remove
        self.sound, self.enabled = sound, enabled
        self.particles = particles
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
        self._app_filter = _AppDragFilter(self)
        self._app_filter_installed = False
        for button in self.library.buttons.values():
            button.installEventFilter(self)
        for row in self.track.rows:
            self._watch_row(row)
        self.track.row_created.connect(self._watch_row)

    def _watch_row(self, row) -> None:
        row.body.installEventFilter(self)
        row.mnemonic_label.installEventFilter(self)
        row.grip.installEventFilter(self)

    def _set_app_filter(self, active: bool) -> None:
        if active != self._app_filter_installed:
            app = QApplication.instance()
            if app is not None:
                if active:
                    app.installEventFilter(self._app_filter)
                else:
                    app.removeEventFilter(self._app_filter)
            self._app_filter_installed = active

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.MouseButtonPress and self.candidate is None and isinstance(watched, QWidget) and self.enabled():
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
                    self._set_app_filter(True)
        return False

    def _handle_app_event(self, watched, event) -> bool:
        kind = event.type()
        if kind == QEvent.Type.MouseMove and self.candidate is not None:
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
                self._set_app_filter(False)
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
            if 0 <= source.index < len(self.track.rows):
                self.track.rows[source.index].set_drag_dimmed(True)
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
        old_pos = self.ghost.pos()
        old_angle = self.ghost.angle
        self.velocity = self.velocity * 0.63 + (self.target - self.current) * 0.23
        self.current += self.velocity
        new_angle = max(-16.0, min(16.0, self.velocity.x() * 0.34))
        new_pos = QPoint(round(self.current.x() - self.ghost.width() / 2),
                         round(self.current.y() - self.ghost.height() / 2))
        if new_pos != old_pos or abs(new_angle - old_angle) >= 0.2:
            self.ghost.angle = new_angle
            self.ghost.move(new_pos)
            self.ghost.update()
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
            self.ghost.returning = should_return
            self.ghost.update()
            self.library.show_return(should_return)
            if should_return:
                self.sound("tick")
        slot = None if should_return else self.track.slot_at(point)
        if slot != self._slot:
            self._slot = slot
            self.track.show_slot(slot, self.candidate.mnemonic if slot is not None else None)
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
            ghost.hide()
            ghost.deleteLater()
            row_index = self.drop(source.mnemonic, source.index, slot)
            if row_index is None:
                return
            colors = FAMILY_COLORS[self.track.rows[row_index].spec.family]

            def _emit_burst() -> None:
                if self.particles is not None and 0 <= row_index < len(self.track.rows):
                    r, c = _tile_body_rect(self.root, self.track, row_index)
                    if not r.isEmpty():
                        self.particles.spawn_burst(c, colors[3], mode="spark")
                        self.particles.spawn_ring(r, colors[3])

            QTimer.singleShot(0, self.root, _emit_burst)
            self.sound("snap")
        else:
            self.sound("remove")
            _fall(ghost, start)

    def _reset(self) -> None:
        self._set_app_filter(False)
        self.timer.stop()
        if self.origin_button is not None:
            self.origin_button.setDown(False)
        for row in self.track.rows:
            row.set_drag_dimmed(False)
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
        holding = value > 0.01
        if self.property("holding") != holding:
            self.setProperty("holding", holding)
            refresh_style(self)
        self.update()

    def paintEvent(self, event) -> None:
        if self.progress > 0:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#FFFFFF"))
            painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 6, 6)
            fill_w = max(4, round((self.width() - 2) * self.progress))
            grad = QLinearGradient(0, 0, self.width(), 0)
            grad.setColorAt(0, QColor("#F59E0B"))
            grad.setColorAt(1, QColor("#DC2626"))
            painter.setBrush(grad)
            painter.drawRoundedRect(QRectF(1, 1, fill_w, self.height() - 2), 6, 6)
            painter.setPen(QColor("#DC2626"))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 7, 7)
            painter.setPen(QColor("#FFFFFF" if self.progress > 0.35 else "#B91C1C"))
            painter.setFont(self.font())
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())
        else:
            super().paintEvent(event)


class WorkspaceCleanController(QObject):
    eraser = False
    busy = False

    def __init__(
        self, root: QWidget, track: TileTrack, hold: HoldButton, toggle: QPushButton,
        erase: Callable[[int, bool], None], clear: Callable[[], None],
        sound: Callable[[str], None], stop_sound: Callable[[str], None], changed: Callable[[], None],
        particles: ParticleOverlay | None = None,
    ) -> None:
        super().__init__(root)
        self.root, self.track, self.hold, self.toggle = root, track, hold, toggle
        self.erase, self.clear, self.sound, self.stop_sound = erase, clear, sound, stop_sound
        self.particles = particles
        self.erasing = False
        self.last_y: int | None = None
        self.recorded = False
        self.changed = changed
        self._last_charge_step = -1
        self._eraser_cursor = _eraser_cursor()
        self.charge = QVariantAnimation(self)
        self.charge.setDuration(850)
        self.charge.setStartValue(0.0)
        self.charge.setEndValue(1.0)
        self.charge.valueChanged.connect(self._on_charge)
        self.charge.finished.connect(self._clear_all)
        hold.pressed.connect(self._charge)
        hold.released.connect(self.cancel_hold)
        toggle.toggled.connect(self.set_eraser_mode)
        self._filter_installed = False

    def _on_charge(self, value: float) -> None:
        progress = float(value)
        self.hold.set_progress(progress)
        step = min(5, int(progress * 6))
        if step != self._last_charge_step:
            self._last_charge_step = step
            self.sound(f"charge:{step}")

    def set_eraser_mode(self, active: bool) -> None:
        self.eraser = active and not self.busy
        self.erasing = False
        self.last_y = None
        if self.eraser != self._filter_installed:
            app = QApplication.instance()
            if app is not None:
                if self.eraser:
                    app.installEventFilter(self)
                else:
                    app.removeEventFilter(self)
            self._filter_installed = self.eraser
        if self.toggle.isChecked() != self.eraser:
            self.toggle.setChecked(self.eraser)
        self.toggle.setText("Salir (Esc)" if self.eraser else "Borrador")
        self.track.canvas.set_eraser_visual(self.eraser)
        if self.eraser:
            self.track.viewport().setCursor(self._eraser_cursor)
        else:
            self.track.viewport().unsetCursor()
        self.changed()

    def _charge(self) -> None:
        if self.track.rows and not self.busy:
            self.set_eraser_mode(False)
            self._last_charge_step = -1
            self.charge.start()

    def cancel_hold(self) -> None:
        self.charge.stop()
        self._last_charge_step = -1
        self.hold.set_progress(0)
        for step in range(6):
            self.stop_sound(f"charge:{step}")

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
            if self.particles is not None and order < 6:
                colors = FAMILY_COLORS[self.track.rows[index].spec.family]
                QTimer.singleShot(min(order * 24, 150), self, lambda c=center, col=colors[3]: self.particles.spawn_burst(c, col, mode="spark"))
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
            if self.particles is not None:
                self.particles.spawn_burst(start, "#FB7185", mode="chalk")
            self.sound("scrub")
            _erase_wipe(ghost, start)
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
