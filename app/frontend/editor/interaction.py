"""Interacción de puntero, partículas, borrador y animaciones del constructor."""
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from math import cos, hypot, pi, sin, sqrt
from random import Random

from PySide6.QtCore import (
    QEasingCurve, QElapsedTimer, QEvent, QObject, QPoint, QPointF, QRect, QRectF, QSizeF, Qt, QTimer,
    QVariantAnimation,
)
from PySide6.QtGui import (
    QBrush, QColor, QCursor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
    QPolygonF, QRegion,
)
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget
from shiboken6 import isValid

from app.backend.contracts import Family, Mnemonic
from app.frontend.editor.tiles import TileBody, TileTrack, Toolbox
from app.frontend.styles.theme import FAMILY_COLORS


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


_MAX_PARTICLES = 48
_MAX_SMOKE = 28
_MAX_FALLING_CARDS = 14


def _grab_transparent(widget: QWidget) -> QPixmap:
    dpr = widget.devicePixelRatioF()
    pix = QPixmap(max(1, round(widget.width() * dpr)), max(1, round(widget.height() * dpr)))
    pix.setDevicePixelRatio(dpr)
    pix.fill(Qt.GlobalColor.transparent)
    widget.render(pix, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
    return pix

_FLAME_BRUSH_OUTER = QBrush(QColor("#F97316"))
_FLAME_BRUSH_MID = QBrush(QColor("#FACC15"))
_FLAME_BRUSH_INNER = QBrush(QColor("#FFFFFF"))


@lru_cache(maxsize=2)
def _rocket_body_pixmap(scale_px: int = 96) -> QPixmap:
    pix = QPixmap(scale_px, scale_px)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = scale_px / 96.0
    p.translate(scale_px / 2.0, scale_px / 2.0)
    p.scale(s, s)

    # Tobera trasera
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#475569"))
    p.drawPolygon(QPolygonF([QPointF(-8.0, 20.0), QPointF(8.0, 20.0), QPointF(10.5, 26.0), QPointF(-10.5, 26.0)]))

    # Aletas rojas
    p.setPen(QPen(QColor("#991B1B"), 1.6))
    p.setBrush(QColor("#EF4444"))
    p.drawPolygon(QPolygonF([QPointF(-12.0, 4.0), QPointF(-24.0, 23.0), QPointF(-10.5, 20.0)]))
    p.drawPolygon(QPolygonF([QPointF(12.0, 4.0), QPointF(24.0, 23.0), QPointF(10.5, 20.0)]))

    # Fuselaje degradado
    body = QPainterPath()
    body.moveTo(-12.5, 20.5)
    body.quadTo(-15.0, -3.0, -9.5, -17.0)
    body.lineTo(9.5, -17.0)
    body.quadTo(15.0, -3.0, 12.5, 20.5)
    body.closeSubpath()
    grad = QLinearGradient(-14.0, 0.0, 14.0, 0.0)
    grad.setColorAt(0.0, QColor("#FFFFFF"))
    grad.setColorAt(1.0, QColor("#CBD5E1"))
    p.setPen(QPen(QColor("#64748B"), 1.5))
    p.setBrush(grad)
    p.drawPath(body)

    # Banda roja
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#DC2626"))
    p.drawRoundedRect(QRectF(-11.2, 11.0, 22.4, 4.5), 1.5, 1.5)

    # Punta roja
    nose = QPainterPath()
    nose.moveTo(-9.8, -16.5)
    nose.quadTo(0.0, -36.0, 9.8, -16.5)
    nose.closeSubpath()
    p.setPen(QPen(QColor("#991B1B"), 1.5))
    p.setBrush(QColor("#EF4444"))
    p.drawPath(nose)

    # Ventanilla celeste con reflejo blanco
    p.setPen(QPen(QColor("#0284C7"), 2.0))
    p.setBrush(QColor("#38BDF8"))
    p.drawEllipse(QPointF(0.0, -2.0), 6.2, 6.2)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#FFFFFF"))
    p.drawEllipse(QPointF(-2.0, -4.0), 2.0, 2.0)

    p.end()
    return pix


def _draw_rocket_cached(painter: QPainter, x: float, y: float, scale: float,
                        sx: float, sy: float, phase: float, angle: float = 0.0) -> None:
    pix = _rocket_body_pixmap(96)
    painter.save()
    painter.translate(x, y)
    if angle:
        painter.rotate(angle)
    painter.scale(scale * sx, scale * sy)

    flicker = 1.0 + 0.20 * sin(phase * 0.11)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(_FLAME_BRUSH_OUTER)
    painter.drawPolygon(QPolygonF([QPointF(-9.0, 24.0), QPointF(9.0, 24.0), QPointF(0.0, 24.0 + 26.0 * flicker)]))
    painter.setBrush(_FLAME_BRUSH_MID)
    painter.drawPolygon(QPolygonF([QPointF(-6.0, 24.0), QPointF(6.0, 24.0), QPointF(0.0, 24.0 + 18.0 * flicker)]))
    painter.setBrush(_FLAME_BRUSH_INNER)
    painter.drawPolygon(QPolygonF([QPointF(-3.0, 24.0), QPointF(3.0, 24.0), QPointF(0.0, 24.0 + 11.0 * flicker)]))

    painter.drawPixmap(QRectF(-48.0, -48.0, 96.0, 96.0), pix, QRectF(0.0, 0.0, 96.0, 96.0))
    painter.restore()


@dataclass
class _SmokePuff:
    x: float
    y: float
    vx: float
    vy: float
    radius0: float
    radius1: float
    elapsed: float
    duration: float


@dataclass
class _FallingCard:
    pixmap: QPixmap
    x: float
    y: float
    half_diag: float
    clip_rect: QRectF
    vx: float
    vy: float
    angle: float
    ang_vel: float
    gravity: float = 2050.0
    elapsed: float = 0.0


@dataclass
class _RocketTarget:
    trigger_y: float
    center: QPointF
    color_hex: str
    side: int
    pixmap: QPixmap | None
    size: QSizeF
    hide_callback: Callable[[], None]
    triggered: bool = False


@dataclass
class _RocketAnim:
    x: float
    start_y: float
    end_y: float
    clip_rect: QRectF
    targets: list[_RocketTarget]
    on_done: Callable[[], None]
    elapsed: float = 0.0
    current_y: float = 0.0
    smoke_acc: float = 0.0
    rng_step: int = 0


class ParticleOverlay(QWidget):
    """Capa transparente sobre la ventana para chispas, humo, cohete y tarjetas cayendo."""

    def __init__(self, root: QWidget) -> None:
        super().__init__(root)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setGeometry(root.rect())
        self._rng = Random(42)
        self._particles: list[_Particle] = []
        self._rings: list[_RingPulse] = []
        self._smoke: list[_SmokePuff] = []
        self._cards: list[_FallingCard] = []
        self._rocket: _RocketAnim | None = None
        self._charge_rocket: tuple[QRectF, float, float] | None = None
        self._last_dirty = QRect()
        self._elapsed = QElapsedTimer()
        self._timer = QTimer(self, interval=16, timerType=Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._tick)
        self.hide()

    def _sync_geometry(self) -> None:
        parent = self.parentWidget()
        if parent is not None and self.geometry() != parent.rect():
            self.setGeometry(parent.rect())

    def spawn_burst(self, center: QPointF, color_hex: str, mode: str = "spark") -> None:
        self._sync_geometry()
        if mode == "chalk":
            count = 9
        elif mode == "fire":
            count = 6
        else:
            count = 8
        for i in range(count):
            angle = (2 * pi * i) / count + self._rng.uniform(-0.22, 0.22)
            dist = self._rng.uniform(14, 38) if mode == "chalk" else self._rng.uniform(20, 40)
            if mode == "chalk":
                sz = self._rng.uniform(3.0, 6.5)
                w, h = sz, sz * 0.85
                col = QColor("#FDA4AF" if i % 2 == 0 else "#F1F5F9")
                dur, grav = 360.0, 12.0
            elif mode == "fire":
                sz = self._rng.uniform(3.2, 5.4)
                w, h = sz, sz * 0.85
                col = QColor(("#F97316", "#FACC15", "#EF4444")[i % 3])
                dur, grav = 280.0, 18.0
            else:
                tick = i % 2 == 0
                w, h = (7.0, 2.5) if tick else (4.5, 4.5)
                col = QColor(color_hex)
                dur, grav = 310.0, 0.0
            self._particles.append(_Particle(
                center.x(), center.y(), cos(angle) * dist, sin(angle) * dist,
                angle * 180 / pi, w, h, col, 0.0, dur, grav,
            ))
        if len(self._particles) > _MAX_PARTICLES:
            self._particles = self._particles[-_MAX_PARTICLES:]
        self._ensure_running()

    def spawn_smoke(self, x: float, y: float, count: int = 2, spread: float = 18.0) -> None:
        self._sync_geometry()
        for _ in range(count):
            ang = self._rng.uniform(0.0, 2.0 * pi)
            spd = self._rng.uniform(12.0, 36.0)
            self._smoke.append(_SmokePuff(
                x=x + self._rng.uniform(-spread * 0.45, spread * 0.45),
                y=y + self._rng.uniform(-spread * 0.25, spread * 0.35),
                vx=cos(ang) * spd,
                vy=sin(ang) * spd * 0.55 + 10.0,
                radius0=self._rng.uniform(6.0, 10.0),
                radius1=self._rng.uniform(18.0, 28.0),
                elapsed=0.0,
                duration=self._rng.uniform(0.30, 0.46),
            ))
        if len(self._smoke) > _MAX_SMOKE:
            self._smoke = self._smoke[-_MAX_SMOKE:]
        self._ensure_running()

    def spawn_falling_card(self, pixmap: QPixmap, center: QPointF, size: QSizeF, clip_rect: QRectF,
                           vx: float, vy: float, ang_vel: float, gravity: float = 2050.0) -> None:
        self._sync_geometry()
        half_diag = 0.5 * sqrt(size.width() ** 2 + size.height() ** 2)
        self._cards.append(_FallingCard(
            pixmap=pixmap,
            x=center.x(),
            y=center.y(),
            half_diag=half_diag,
            clip_rect=clip_rect,
            vx=vx,
            vy=vy,
            angle=0.0,
            ang_vel=ang_vel,
            gravity=gravity,
        ))
        if len(self._cards) > _MAX_FALLING_CARDS:
            self._cards = self._cards[-_MAX_FALLING_CARDS:]
        self._ensure_running()

    def update_charge_rocket(self, clip_rect: QRectF, progress: float) -> None:
        if progress <= 0.01:
            if self._charge_rocket is not None:
                self._charge_rocket = None
                self._ensure_running()
            return
        self._sync_geometry()
        p = max(0.0, min(1.0, float(progress)))
        ease = 1.0 - (1.0 - p) ** 2
        y = (clip_rect.bottom() + 36.0) + ((clip_rect.bottom() - 24.0) - (clip_rect.bottom() + 36.0)) * ease
        self._charge_rocket = (clip_rect, y, p)
        self._ensure_running()

    def launch_rocket(self, clip_rect: QRectF, targets: list[_RocketTarget], on_done: Callable[[], None]) -> None:
        self._sync_geometry()
        cx = clip_rect.center().x()
        ready_y = clip_rect.bottom() - 24.0
        start_y = self._charge_rocket[1] if self._charge_rocket is not None else clip_rect.bottom() + 42.0
        self._charge_rocket = None
        end_y = clip_rect.top() - 78.0
        self.spawn_smoke(cx, ready_y + 12.0, count=6, spread=22.0)
        self.spawn_burst(QPointF(cx, ready_y + 12.0), "#F97316", mode="fire")
        self._rocket = _RocketAnim(
            x=cx,
            start_y=start_y,
            end_y=end_y,
            clip_rect=clip_rect,
            targets=list(targets),
            on_done=on_done,
            current_y=start_y,
        )
        self._ensure_running()

    def spawn_ring(self, rect: QRectF, color_hex: str = "#38BDF8") -> None:
        self._sync_geometry()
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
        for s in self._smoke:
            rad = round(s.radius1 + 6)
            dirty = dirty.united(QRect(round(s.x - rad), round(s.y - rad), rad * 2, rad * 2))
        for c in self._cards:
            if c.clip_rect is not None:
                dirty = dirty.united(c.clip_rect.adjusted(-4, -4, 4, 4).toAlignedRect())
            else:
                half = int(hypot(c.pixmap.width(), c.pixmap.height()) * 0.55) + 12
                dirty = dirty.united(QRect(round(c.x - half), round(c.y - half), half * 2, half * 2))
        if self._rocket is not None:
            dirty = dirty.united(self._rocket.clip_rect.adjusted(-24, -84, 24, 30).toAlignedRect())
        if self._charge_rocket is not None:
            dirty = dirty.united(self._charge_rocket[0].adjusted(-8, -8, 8, 8).toAlignedRect())
        return dirty

    def _tick(self) -> None:
        dt_ms = min(45.0, max(1.0, float(self._elapsed.restart())))
        dt_s = dt_ms / 1000.0

        alive_p = []
        for p in self._particles:
            p.elapsed += dt_ms
            if p.elapsed < p.duration:
                alive_p.append(p)
        self._particles = alive_p

        alive_r = []
        for r in self._rings:
            r.elapsed += dt_ms
            if r.elapsed < r.duration:
                alive_r.append(r)
        self._rings = alive_r

        alive_s = []
        for s in self._smoke:
            s.elapsed += dt_s
            if s.elapsed < s.duration:
                s.vx *= 0.94
                s.vy *= 0.94
                s.x += s.vx * dt_s
                s.y += s.vy * dt_s
                alive_s.append(s)
        self._smoke = alive_s

        alive_c = []
        for c in self._cards:
            c.elapsed += dt_s
            c.vy += c.gravity * dt_s
            c.x += c.vx * dt_s
            c.y += c.vy * dt_s
            c.angle += c.ang_vel * dt_s
            if (c.y - c.half_diag) <= c.clip_rect.bottom() + 10.0 and c.elapsed < 1.10:
                alive_c.append(c)
        self._cards = alive_c

        if self._rocket is not None:
            rk = self._rocket
            rk.elapsed += dt_s
            ready_y = rk.clip_rect.bottom() - 24.0
            if rk.elapsed < 0.18:
                at = rk.elapsed / 0.18
                entry_ease = 1.0 - (1.0 - at) ** 3
                rk.current_y = rk.start_y + (ready_y - rk.start_y) * entry_ease
            else:
                ft = min(1.0, (rk.elapsed - 0.18) / 0.44)
                ease = 0.12 * ft + 0.88 * (ft ** 2.6)
                rk.current_y = ready_y + (rk.end_y - ready_y) * ease

                for tgt in rk.targets:
                    if not tgt.triggered and rk.current_y - 10.0 <= tgt.trigger_y:
                        tgt.triggered = True
                        tgt.hide_callback()
                        if tgt.pixmap is not None:
                            self.spawn_falling_card(
                                tgt.pixmap,
                                tgt.center,
                                tgt.size,
                                rk.clip_rect,
                                vx=tgt.side * self._rng.uniform(38.0, 86.0),
                                vy=-self._rng.uniform(135.0, 205.0),
                                ang_vel=tgt.side * self._rng.uniform(42.0, 85.0),
                                gravity=2050.0,
                            )
                        self.spawn_burst(tgt.center, tgt.color_hex, mode="spark")

                rk.smoke_acc += dt_ms
                if rk.smoke_acc >= 22.0:
                    rk.smoke_acc = 0.0
                    self.spawn_smoke(rk.x, rk.current_y + 22.0, count=2 if self._rng.random() > 0.35 else 1, spread=14.0)

                if ft >= 1.0:
                    for tgt in rk.targets:
                        if not tgt.triggered:
                            tgt.triggered = True
                            tgt.hide_callback()
                    on_done = rk.on_done
                    self._rocket = None
                    QTimer.singleShot(340, self, on_done)

        current_dirty = self._dirty_bounds()
        region = self._last_dirty.united(current_dirty)
        self._last_dirty = current_dirty

        if not self._particles and not self._rings and not self._smoke and not self._cards and self._rocket is None and self._charge_rocket is None:
            self._timer.stop()
            if not region.isEmpty():
                self.update(region)
            self._last_dirty = QRect()
            self.hide()
        elif not region.isEmpty():
            self.update(region)

    def paintEvent(self, event) -> None:
        if not self._particles and not self._rings and not self._smoke and not self._cards and self._rocket is None and self._charge_rocket is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        smooth_cards = len(self._cards) <= 6
        if smooth_cards:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        for c in self._cards:
            painter.save()
            painter.setClipRect(c.clip_rect)
            painter.translate(c.x, c.y)
            painter.rotate(c.angle)
            painter.drawPixmap(QPointF(-c.pixmap.width() / 2.0, -c.pixmap.height() / 2.0), c.pixmap)
            painter.restore()

        for s in self._smoke:
            t = s.elapsed / s.duration
            rad = s.radius0 + (s.radius1 - s.radius0) * (1.0 - (1.0 - t) ** 2)
            col = QColor("#FFFFFF")
            col.setAlphaF(max(0.0, 0.80 * (1.0 - t)))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(col)
            painter.drawEllipse(QPointF(s.x, s.y), rad, rad)

        if self._charge_rocket is not None:
            cr, cy, cp = self._charge_rocket
            painter.save()
            painter.setClipRect(cr)
            jx = sin(cp * 58.0) * (2.0 * cp)
            jy = cos(cp * 74.0) * (1.5 * cp)
            _draw_rocket_cached(painter, cr.center().x() + jx, cy + jy, 0.72, 1.0 + 0.06 * cp, 1.0 - 0.06 * cp, cp * 850.0)
            painter.restore()

        if self._rocket is not None:
            rk = self._rocket
            painter.save()
            painter.setClipRect(rk.clip_rect)
            if rk.elapsed < 0.18:
                jx = sin(rk.elapsed * 95.0) * 2.5
                jy = cos(rk.elapsed * 115.0) * 2.5
                sx, sy = 1.10, 0.90
            else:
                jx = jy = 0.0
                sx, sy = 0.92, 1.12
            _draw_rocket_cached(painter, rk.x + jx, rk.current_y + jy, 0.72, sx, sy, rk.elapsed * 1000.0)
            painter.restore()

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


def _fall(ghost: TileGhost, start: QPointF, delay: int = 0, duration: int = 380) -> None:
    angle = ghost.angle
    side = 1 if int(start.x()) % 2 == 0 else -1

    def update(progress: float) -> None:
        p = float(progress)
        ghost.angle = angle + side * 14.0 * p
        ghost.alpha = 1.0 if p <= 0.55 else max(0.0, 1.0 - (p - 0.55) / 0.45)
        dy = -18.0 * p * (1.0 - p) * 4.0 + 165.0 * p * p
        dx = side * 16.0 * p
        ghost.center_at(start + QPointF(dx, dy))

    def start_fall() -> None:
        _animation(ghost, duration, update, ghost.deleteLater, QEasingCurve.Type.Linear)

    if delay:
        QTimer.singleShot(delay, ghost, start_fall)
    else:
        start_fall()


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
        row = track.rows[row_index]
        row.play_land()
        if particles is not None:
            rect, center = _tile_body_rect(root, track, row_index)
            if not rect.isEmpty():
                colors = FAMILY_COLORS[row.spec.family]
                particles.spawn_burst(center, colors[3], mode="spark")
                particles.spawn_ring(rect, colors[3])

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
        old_scale = self.ghost.scale_x
        self.velocity = self.velocity * 0.63 + (self.target - self.current) * 0.23
        self.current += self.velocity
        target_scale = 0.84 if self._returns else 1.0
        new_scale = old_scale + (target_scale - old_scale) * 0.24
        if abs(target_scale - new_scale) < 0.004:
            new_scale = target_scale
        if self._returns:
            new_angle = old_angle + (-6.0 - old_angle) * 0.24
            if abs(-6.0 - new_angle) < 0.15:
                new_angle = -6.0
        else:
            new_angle = max(-16.0, min(16.0, self.velocity.x() * 0.34))
        new_pos = QPoint(round(self.current.x() - self.ghost.width() / 2),
                         round(self.current.y() - self.ghost.height() / 2))
        if new_pos != old_pos or abs(new_angle - old_angle) >= 0.2 or abs(new_scale - old_scale) >= 0.003:
            self.ghost.angle = new_angle
            self.ghost.scale_x = new_scale
            self.ghost.scale_y = new_scale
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
            animate_tile_land(self.root, self.track, row_index, self.particles)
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
        self._bg_brush = QBrush(QColor("#FFFFFF"))
        self._border_pen = QPen(QColor("#DC2626"), 1.0)
        self._text_dark_pen = QPen(QColor("#B91C1C"))
        self._text_light_pen = QPen(QColor("#FFFFFF"))
        self._grad = QLinearGradient(0.0, 0.0, 100.0, 0.0)
        self._grad.setColorAt(0.0, QColor("#F59E0B"))
        self._grad.setColorAt(1.0, QColor("#DC2626"))
        self._clip_path = QPainterPath()
        self._cancel_anim = QVariantAnimation(self)
        self._cancel_anim.setDuration(130)
        self._cancel_anim.setEasingCurve(QEasingCurve.Type.OutQuad)
        self._cancel_anim.valueChanged.connect(lambda v: self.set_progress(float(v)))
        self.setToolTip("Mantén pulsado 850 ms para eliminar todas las fichas.")
        self.setAccessibleDescription("Mantén pulsado el botón o la tecla Espacio para limpiar.")

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        w, h = float(self.width()), float(self.height())
        self._grad.setFinalStop(w, 0.0)
        path = QPainterPath()
        path.addRoundedRect(QRectF(1.0, 1.0, max(1.0, w - 2.0), max(1.0, h - 2.0)), 6.0, 6.0)
        self._clip_path = path

    def set_progress(self, value: float) -> None:
        self.progress = max(0.0, min(1.0, float(value)))
        self.update()

    def animate_cancel(self) -> None:
        if self.progress > 0.01:
            self._cancel_anim.stop()
            self._cancel_anim.setStartValue(self.progress)
            self._cancel_anim.setEndValue(0.0)
            self._cancel_anim.start()
        else:
            self._cancel_anim.stop()
            self.set_progress(0.0)

    def paintEvent(self, event) -> None:
        if self.progress > 0.0:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            jx = sin(self.progress * 58.0) * (1.8 * self.progress)
            jy = cos(self.progress * 74.0) * (1.1 * self.progress)

            w, h = float(self.width()), float(self.height())
            fill_w = max(0.0, (w - 2.0) * self.progress)
            fill_rect = QRectF(1.0, 1.0, fill_w, max(1.0, h - 2.0))
            text_rect = QRectF(self.rect()).translated(jx, jy)

            painter.save()
            painter.setClipPath(self._clip_path)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self._bg_brush)
            painter.drawRect(QRectF(1.0, 1.0, max(1.0, w - 2.0), max(1.0, h - 2.0)))

            painter.setFont(self.font())
            painter.setPen(self._text_dark_pen)
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, self.text())

            if fill_w > 0.5:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(self._grad)
                painter.drawRect(fill_rect)

                painter.setClipRect(fill_rect, Qt.ClipOperation.IntersectClip)
                painter.setPen(self._text_light_pen)
                painter.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, self.text())

            painter.restore()

            painter.setPen(self._border_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(0.5, 0.5, max(1.0, w - 1.0), max(1.0, h - 1.0)), 7.0, 7.0)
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
        self._hovered_body: TileBody | None = None
        self._shiver_phase = 0.0
        self._shiver_timer = QTimer(self, interval=35)
        self._shiver_timer.timeout.connect(self._tick_shiver)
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
        if self.particles is not None and self.track.isVisible():
            self.particles.update_charge_rocket(self._track_clip_rect(), progress)
        step = min(5, int(progress * 6))
        if step != self._last_charge_step:
            self._last_charge_step = step
            self.sound(f"charge:{step}")
            if step >= 2 and self.particles is not None and self.hold.isVisible():
                btn_center = QPointF(self.hold.mapTo(self.root, self.hold.rect().center()))
                self.particles.spawn_burst(btn_center, "#F97316", mode="fire")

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
            self._set_hovered_body(None)
        self.changed()

    def _set_hovered_body(self, body: TileBody | None) -> None:
        if body is not None and not isValid(body):
            body = None
        if body is self._hovered_body:
            return
        prev = self._hovered_body
        self._hovered_body = None
        if prev is not None and isValid(prev):
            prev.set_eraser_hover(False)
        if body is not None and self.eraser:
            self._hovered_body = body
            body.set_eraser_hover(True, self._shiver_phase)
            if not self._shiver_timer.isActive():
                self._shiver_timer.start()
        else:
            self._shiver_timer.stop()

    def _tick_shiver(self) -> None:
        body = self._hovered_body
        if not self.eraser or body is None or not isValid(body) or not body.isVisible():
            self._set_hovered_body(None)
            return
        self._shiver_phase += 0.65
        body.set_eraser_hover(True, self._shiver_phase)

    def _charge(self) -> None:
        if self.track.rows and not self.busy:
            self.hold._cancel_anim.stop()
            self.set_eraser_mode(False)
            self._last_charge_step = -1
            self.charge.start()

    def cancel_hold(self, instant: bool = False) -> None:
        self.charge.stop()
        self._last_charge_step = -1
        for step in range(6):
            self.stop_sound(f"charge:{step}")
        if instant:
            self.hold._cancel_anim.stop()
            self.hold.set_progress(0.0)
        else:
            if self.particles is not None:
                self.particles.update_charge_rocket(self._track_clip_rect(), 0.0)
            self.hold.animate_cancel()

    def _track_clip_rect(self) -> QRectF:
        return QRectF(self.track.viewport().mapTo(self.root, QPoint(0, 0)), QSizeF(self.track.viewport().size()))

    def _spawn_row_drop(self, index: int, mode: str = "chalk", side: int = 1) -> None:
        if self.particles is None or not (0 <= index < len(self.track.rows)):
            return
        row = self.track.rows[index]
        clip_rect = self._track_clip_rect()
        pixmap = _grab_transparent(row)
        top_left = row.mapTo(self.root, QPoint(0, 0))
        size = QSizeF(row.size())
        center = QPointF(top_left.x() + size.width() / 2.0, top_left.y() + size.height() / 2.0)
        col = "#FB7185" if mode == "chalk" else FAMILY_COLORS[row.spec.family][3]
        self.particles.spawn_burst(center, col, mode=mode)
        self.particles.spawn_falling_card(
            pixmap, center, size, clip_rect,
            vx=side * 54.0, vy=-135.0, ang_vel=side * 62.0, gravity=2050.0,
        )

    def animate_remove(self, index: int, record: bool = True) -> None:
        if self.busy or not (0 <= index < len(self.track.rows)):
            return
        self._spawn_row_drop(index, mode="spark", side=1 if index % 2 == 0 else -1)
        self.sound("remove")
        self._set_hovered_body(None)
        self.erase(index, record)

    def _clear_all(self) -> None:
        self.cancel_hold(instant=True)
        if not self.track.rows:
            return
        self.busy = True
        self.changed()
        self.sound("rocket")
        old_point = self.track.cue.mapTo(self.root, QPoint())
        clip_rect = self._track_clip_rect()
        bounds = clip_rect.toAlignedRect()
        targets: list[_RocketTarget] = []
        grabbed = 0
        side = 1
        for index in reversed(range(len(self.track.rows))):
            row = self.track.rows[index]
            policy = row.sizePolicy()
            if not policy.retainSizeWhenHidden():
                policy.setRetainSizeWhenHidden(True)
                row.setSizePolicy(policy)
            if bounds.intersects(QRect(row.mapTo(self.root, QPoint()), row.size())):
                pixmap = _grab_transparent(row) if grabbed < _MAX_FALLING_CARDS else None
                if pixmap is not None:
                    grabbed += 1
                top_left = row.mapTo(self.root, QPoint(0, 0))
                size = QSizeF(row.size())
                center = QPointF(top_left.x() + size.width() / 2.0, top_left.y() + size.height() / 2.0)
                col = FAMILY_COLORS[row.spec.family][3]
                targets.append(_RocketTarget(
                    trigger_y=center.y(),
                    center=center,
                    color_hex=col,
                    side=side,
                    pixmap=pixmap,
                    size=size,
                    hide_callback=lambda r=row: r.setVisible(False) if isValid(r) else None,
                ))
                side = -side
            else:
                row.setVisible(False)

        if self.particles is not None and self.track.isVisible():
            self.particles.launch_rocket(clip_rect, targets, on_done=lambda: self._settle(old_point))
        else:
            for tgt in targets:
                tgt.hide_callback()
            self._settle(old_point)

    def _settle(self, old_point: QPoint) -> None:
        self.clear()
        self.track.canvas.layout().activate()
        cue = self.track.cue
        vp = self.track.viewport()
        end = cue.mapTo(vp, QPoint())
        start = vp.mapFrom(self.root, old_point)
        if not self.track.isVisible() or (start - end).manhattanLength() < 6:
            self.busy = False
            self.changed()
            return
        start.setY(max(8, min(vp.height() - cue.height(), start.y())))
        end.setY(max(8, end.y()))
        clone = QLabel(cue.text(), vp, objectName="emptyCue")
        clone.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        clone.setAlignment(Qt.AlignmentFlag.AlignCenter)
        clone.resize(cue.size())
        clone.move(start)
        clone.show()
        clone.raise_()
        cue.hide()

        def finish() -> None:
            cue.show()
            clone.deleteLater()
            self.sound("cardPop")
            self.busy = False
            self.changed()

        def update(progress: float) -> None:
            factor = 1 - (1 - progress) ** 3 * cos(8 * progress)
            clone.move((QPointF(start) + (QPointF(end) - QPointF(start)) * factor).toPoint())

        _animation(clone, 560, update, finish)

    def _erase_at(self, point: QPoint) -> None:
        if self.last_y is not None and abs(point.y() - self.last_y) < 8:
            return
        index = self.track.row_at(point)
        if index is not None:
            self.last_y = point.y()
            self._spawn_row_drop(index, mode="chalk", side=1 if index % 2 == 0 else -1)
            self.sound("scrub")
            self._set_hovered_body(None)
            self.erase(index, not self.recorded)
            self.recorded = True

    def eventFilter(self, watched, event) -> bool:
        if not self.eraser or not isinstance(watched, QWidget) or not isValid(watched):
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
        elif kind == QEvent.Type.MouseMove:
            point = event.globalPosition().toPoint()
            index = self.track.row_at(point)
            body = self.track.rows[index].body if index is not None and 0 <= index < len(self.track.rows) else None
            self._set_hovered_body(body)
            if self.erasing:
                self._erase_at(point)
                return True
        elif kind == QEvent.Type.MouseButtonRelease and self.erasing:
            self.erasing = False
            return True
        return False
