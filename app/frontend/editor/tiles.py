"""Biblioteca filtrable y pista de fichas de operandos editables."""
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import replace

from math import cos, sin

from PySide6.QtCore import QEasingCurve, QEvent, QPoint, QPointF, QRectF, QStringListModel, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QComboBox, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
    QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from app.backend.contracts import Family, InstructionSpec, Mnemonic, Operand, TileNode
from app.frontend.styles.theme import FAMILY_COLORS, refresh_style, style_combo_popup

_REGISTERS = tuple(f"x{i}" for i in range(32))
_ROLE_LABELS = {"rd": "Registro destino (rd)", "rs1": "Registro fuente (rs1)", "rs2": "Registro fuente (rs2)"}
_MARKER_COLORS = {
    "next": (QColor("#FCD34D"), QColor("#F59E0B"), 3.0),
    "executed": (QColor("#6EE7B7"), QColor("#10B981"), 2.0),
    "fault": (QColor("#FDA4AF"), QColor("#E11D48"), 2.0),
}


class TileButton(QPushButton):
    """Ficha de la biblioteca con elevación elástica y sombra en 2 capas sin QGraphicsDropShadowEffect."""

    def __init__(self, spec: InstructionSpec, object_name: str, sound: Callable[[str], None] | None = None) -> None:
        super().__init__(objectName=object_name)
        self._mn_text = spec.mnemonic.upper()
        self._syn_text = spec.syntax
        self._sound = sound
        top_hex, bottom_hex, bevel_hex, _ = FAMILY_COLORS[spec.family]
        self._grad = QLinearGradient(0.0, -15.0, 0.0, 15.0)
        self._grad.setColorAt(0.0, QColor(top_hex))
        self._grad.setColorAt(1.0, QColor(bottom_hex))
        border_col = QColor(bottom_hex)
        self._pen_rest = QPen(border_col, 1.0)
        self._pen_hover = QPen(border_col.lighter(122), 1.2)
        self._pen_focus = QPen(QColor("#0F172A"), 2.0)
        self._pen_bevel = QPen(QColor(bevel_hex), 2.0)
        self._shadow_fuzzy = QColor(15, 23, 42, 24)
        self._shadow_bevel = QColor(15, 23, 42, 58)
        self._mn_font = QFont("Consolas")
        self._mn_font.setPixelSize(12)
        self._mn_font.setWeight(QFont.Weight.ExtraBold)
        self._syn_font = QFont("Consolas")
        self._syn_font.setPixelSize(11)
        self._syn_font.setWeight(QFont.Weight.DemiBold)
        self._mn_pen = QPen(QColor("#FFFFFF"))
        self._syn_pen = QPen(QColor(255, 255, 255, 230))

        self._hover_t = 0.0
        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(150)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutBack)
        self._hover_anim.valueChanged.connect(self._on_hover_step)
        self.setStyleSheet(f"#{object_name} {{ background: transparent; border: none; }}")

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        half_h = max(1.0, (self.height() - 8.0) * 0.5)
        self._grad.setStart(0.0, -half_h)
        self._grad.setFinalStop(0.0, half_h)

    def _on_hover_step(self, value: float) -> None:
        self._hover_t = float(value)
        self.update()

    def _on_land_step(self, value: float) -> None:
        self._land_t = float(value)
        self.update()

    def play_land(self) -> None:
        self._land_anim.stop()
        self._land_t = 0.0
        self._land_anim.start()
        self.update()

    def _animate_to(self, target: float) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(target)
        self._hover_anim.start()

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._animate_to(1.0)
        if self._sound is not None:
            self._sound("hover")

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._animate_to(0.0)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = max(0.0, self._hover_t)
        w, h = float(self.width()), float(self.height())
        cx, cy = w * 0.5, h * 0.5
        pill_rect = QRectF(-cx + 3.0, -cy + 3.0, max(1.0, w - 6.0), max(1.0, h - 8.0))

        painter.translate(cx, cy - 1.5 * t)
        scale = 1.0 + 0.014 * t
        painter.scale(scale, scale)

        offset_y = 3.0 + 2.0 * t
        self._shadow_fuzzy.setAlpha(max(0, min(255, round(24 + 18 * t))))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._shadow_fuzzy)
        painter.drawRoundedRect(
            pill_rect.translated(0.0, offset_y).adjusted(-1.2 * t, -1.2 * t, 1.2 * t, 1.2 * t),
            10.0, 10.0,
        )

        self._shadow_bevel.setAlpha(max(0, min(255, round(58 + 18 * t))))
        painter.setBrush(self._shadow_bevel)
        painter.drawRoundedRect(pill_rect.translated(0.0, 2.0 + 1.5 * t), 10.0, 10.0)

        painter.setBrush(self._grad)
        pen = self._pen_focus if self.hasFocus() else (self._pen_hover if t > 0.05 else self._pen_rest)
        painter.setPen(pen)
        painter.drawRoundedRect(pill_rect, 10.0, 10.0)

        painter.setPen(self._pen_bevel)
        painter.drawLine(QPointF(pill_rect.left() + 8.0, pill_rect.bottom()),
                         QPointF(pill_rect.right() - 8.0, pill_rect.bottom()))

        inner = pill_rect.adjusted(10.0, 0.0, -10.0, -1.0)
        painter.setFont(self._mn_font)
        painter.setPen(self._mn_pen)
        mn_w = QFontMetricsF(self._mn_font).horizontalAdvance(self._mn_text) + 8.0
        painter.drawText(inner, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._mn_text)

        painter.setFont(self._syn_font)
        painter.setPen(self._syn_pen)
        avail = max(10.0, inner.width() - mn_w)
        syn = QFontMetricsF(self._syn_font).elidedText(self._syn_text, Qt.TextElideMode.ElideRight, avail)
        painter.drawText(inner, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, syn)


class _TileBodyFrame(QFrame):
    """Cuerpo de ficha en el carril con elevación elástica y sombra cacheada en paintEvent."""

    hovered_entered = Signal()

    def __init__(self, family: Family, object_name: str = "tileBody") -> None:
        super().__init__(objectName=object_name)
        self._marker = ""
        self._eraser_hovered = False
        self._shiver_phase = 0.0
        self._hover_t = 0.0
        self._land_t = 1.0

        top_hex, bottom_hex, bevel_hex, _ = FAMILY_COLORS[family]
        self._grad = QLinearGradient(0.0, 0.0, 0.0, 40.0)
        self._grad.setColorAt(0.0, QColor(top_hex))
        self._grad.setColorAt(1.0, QColor(bottom_hex))
        border_col = QColor(bottom_hex)
        self._pen_rest = QPen(border_col, 1.0)
        self._pen_hover = QPen(border_col.lighter(122), 1.2)
        self._bevel_pen = QPen(QColor(bevel_hex), 2.0)
        self._eraser_pen = QPen(QColor("#FB7185"), 2.0)
        self._stripe_pen = QPen(QColor(255, 255, 255, 42), 6.0)
        self._shadow_fuzzy = QColor(15, 23, 42, 24)
        self._shadow_bevel = QColor(15, 23, 42, 58)

        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(150)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutBack)
        self._hover_anim.valueChanged.connect(self._on_hover_step)

        self._land_anim = QVariantAnimation(self)
        self._land_anim.setDuration(280)
        self._land_anim.setStartValue(0.0)
        self._land_anim.setEndValue(1.0)
        self._land_anim.setEasingCurve(QEasingCurve.Type.Linear)
        self._land_anim.valueChanged.connect(self._on_land_step)
        self.setStyleSheet("QFrame#tileBody { background: transparent; border: none; }")

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._grad.setStart(0.0, 0.0)
        self._grad.setFinalStop(0.0, float(max(1, self.height())))

    def _on_hover_step(self, value: float) -> None:
        self._hover_t = float(value)
        self.update()

    def _on_land_step(self, value: float) -> None:
        self._land_t = float(value)
        self.update()

    def play_land(self) -> None:
        self._land_anim.stop()
        self._land_t = 0.0
        self._land_anim.start()
        self.update()

    def _animate_to(self, target: float) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(target)
        self._hover_anim.start()

    def set_marker(self, state: str) -> None:
        if state != self._marker:
            self._marker = state
            self.update()

    def set_eraser_hover(self, active: bool, phase: float = 0.0) -> None:
        if active != self._eraser_hovered or (active and phase != self._shiver_phase):
            self._eraser_hovered = active
            self._shiver_phase = phase
            self.update()

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._animate_to(1.0)
        self.hovered_entered.emit()

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._animate_to(0.0)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = max(0.0, self._hover_t)
        w, h = float(self.width()), float(self.height())
        lift = 2.0 * t
        grow_x = 2.5 * t
        grow_y = 0.8 * t
        card_rect = QRectF(4.0 - grow_x, 5.0 - lift - grow_y, max(1.0, w - 8.0 + grow_x * 2.0), max(1.0, h - 11.0 + grow_y * 2.0))
        if self._land_t < 1.0:
            p = self._land_t
            if p < 0.40:
                u = p / 0.40
                u = u * u * (3.0 - 2.0 * u)
                sx = 1.03 - 0.05 * u
                sy = 0.88 + 0.18 * u
                dy = -4.0 + 5.5 * u
            elif p < 0.72:
                u = (p - 0.40) / 0.32
                u = u * u * (3.0 - 2.0 * u)
                sx = 0.98 + 0.03 * u
                sy = 1.06 - 0.07 * u
                dy = 1.5 - 2.2 * u
            else:
                u = (p - 0.72) / 0.28
                u = u * u * (3.0 - 2.0 * u)
                sx = 1.01 - 0.01 * u
                sy = 0.99 + 0.01 * u
                dy = -0.7 + 0.7 * u
            max_sx = (w - 2.0) / max(1.0, card_rect.width())
            sx = min(sx, max_sx)
            cx, cy = w * 0.5, h * 0.5
            painter.translate(cx, cy + dy)
            painter.scale(sx, sy)
            painter.translate(-cx, -cy)

        self._shadow_fuzzy.setAlpha(max(0, min(255, round(24 + 18 * t))))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._shadow_fuzzy)
        painter.drawRoundedRect(
            card_rect.translated(0.0, 3.5 + 2.5 * t).adjusted(-1.5 * t, -1.5 * t, 1.5 * t, 1.5 * t),
            11.0, 11.0,
        )

        self._shadow_bevel.setAlpha(max(0, min(255, round(58 + 18 * t))))
        painter.setBrush(self._shadow_bevel)
        painter.drawRoundedRect(card_rect.translated(0.0, 2.5 + 1.5 * t), 11.0, 11.0)

        painter.setBrush(self._grad)
        painter.setPen(self._pen_hover if t > 0.05 else self._pen_rest)
        painter.drawRoundedRect(card_rect, 11.0, 11.0)

        if self._eraser_hovered:
            dx = sin(self._shiver_phase) * 1.4
            dy = cos(self._shiver_phase * 1.3) * 0.9
            angle = sin(self._shiver_phase * 0.85) * 0.8
            painter.save()
            painter.translate(card_rect.center())
            painter.rotate(angle)
            painter.translate(-card_rect.center() + QPointF(dx, dy))
            clip = QPainterPath()
            clip.addRoundedRect(card_rect, 11.0, 11.0)
            painter.setClipPath(clip)
            painter.setPen(self._stripe_pen)
            span = int(card_rect.width() + card_rect.height())
            for offset in range(-int(card_rect.height()), span, 16):
                painter.drawLine(QPointF(card_rect.left() + offset, card_rect.top()),
                                 QPointF(card_rect.left() + offset - card_rect.height(), card_rect.bottom()))
            painter.setClipping(False)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(self._eraser_pen)
            painter.drawRoundedRect(card_rect, 11.0, 11.0)
            painter.restore()
            return

        spec = _MARKER_COLORS.get(self._marker)
        if spec is None:
            painter.setPen(self._bevel_pen)
            painter.drawLine(QPointF(card_rect.left() + 8.0, card_rect.bottom()),
                             QPointF(card_rect.right() - 8.0, card_rect.bottom()))
            return
        border, bevel, width = spec
        half = width / 2.0
        m_rect = card_rect.adjusted(half, half, -half, -half)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(border, width))
        painter.drawRoundedRect(m_rect, 10.0, 10.0)
        painter.setPen(QPen(bevel, 2.0))
        painter.drawLine(QPointF(m_rect.left() + 8.0, m_rect.bottom()),
                         QPointF(m_rect.right() - 8.0, m_rect.bottom()))


TileBody = _TileBodyFrame


def tile_style(family: Family, selector: str) -> str:
    top, bottom, bevel, _ = FAMILY_COLORS[family]
    return f"""
{selector} {{
background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {top},stop:1 {bottom});
color: white; border: 1px solid {bottom}; border-bottom: 3px solid {bevel}; border-radius: 10px;
}}
{selector}:hover {{
background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {top},stop:1 {top});
border-color: {bevel};
}}
{selector}:focus {{ border: 2px solid #0F172A; }}
"""


class Toolbox(QFrame):
    inserted = Signal(object)

    def __init__(self, catalogue: tuple[InstructionSpec, ...], sound: Callable[[str], None], parent=None) -> None:
        super().__init__(parent, objectName="panel")
        self.setMinimumWidth(185)
        self.catalogue = catalogue
        self.active = Family.ARITHMETIC
        self.sound = sound
        self.buttons: dict[Mnemonic, QPushButton] = {}
        self._chevrons: dict[Family, QLabel] = {}
        outer = QVBoxLayout(self)
        outer.setSpacing(0)
        outer.setContentsMargins(1, 1, 1, 1)

        bar = QFrame(objectName="surfaceBar")
        bar.setProperty("top", True)
        heading = QHBoxLayout(bar)
        heading.setContentsMargins(11, 8, 11, 8)
        heading.addWidget(QLabel("INSTRUCCIONES", objectName="panelTitle"))
        heading.addStretch()
        count = QLabel(f"{len(catalogue)} RV32I", objectName="quiet")
        count.setStyleSheet("font-family: 'Consolas'; font-size: 10.5px; font-weight: bold; color: #64748B;")
        count.setToolTip(
            "19 instrucciones base reales de RV32I (registros x0–x31).\n"
            "Al importar archivos .s o aceptar propuestas también se expanden pseudoinstrucciones "
            "(li, la, mv, j, nop, ret), alias ABI (a0–a7, t0–t6, s0–s11…) y directivas (.data, .text)."
        )
        heading.addWidget(count)
        outer.addWidget(bar)

        self.return_strip = QLabel("↩ Soltar para devolver a la caja", objectName="returnStrip")
        self.return_strip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.return_strip.hide()
        outer.addWidget(self.return_strip)

        category_box = QWidget()
        categories = QVBoxLayout(category_box)
        categories.setContentsMargins(8, 7, 8, 6)
        categories.setSpacing(2)
        self.categories = {}
        for family in Family:
            row = QPushButton(objectName="catBtn")
            row.setCursor(Qt.CursorShape.PointingHandCursor)
            row.setCheckable(True)
            row.setChecked(family == self.active)
            row.setFixedHeight(26)
            row.setAccessibleName(family.value)
            inner = QHBoxLayout(row)
            inner.setContentsMargins(8, 0, 8, 0)
            inner.setSpacing(7)
            dot = QLabel("●")
            dot.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            dot.setStyleSheet(f"color: {FAMILY_COLORS[family][0]}; font-size: 11px; background: transparent;")
            name = QLabel(family.value)
            name.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            name.setStyleSheet("font-size: 11.5px; font-weight: 700; color: #1E293B; background: transparent;")
            chevron = QLabel("›")
            chevron.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            chevron.setStyleSheet("font-size: 14px; font-weight: 800; color: #2563EB; background: transparent;")
            chevron.setVisible(family == self.active)
            inner.addWidget(dot)
            inner.addWidget(name, 1)
            inner.addWidget(chevron)
            row.clicked.connect(lambda checked=False, family=family: self._category(family))
            self.categories[family] = row
            self._chevrons[family] = chevron
            categories.addWidget(row)
        outer.addWidget(category_box)

        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet("background: #E2E8F0;")
        outer.addWidget(divider)

        search_box = QWidget()
        search_row = QHBoxLayout(search_box)
        search_row.setContentsMargins(9, 7, 9, 6)
        self.search = QLineEdit(placeholderText="Filtrar mnemónico…", objectName="searchInstructions")
        self.search.setAccessibleName("Filtrar instrucciones")
        self.search.setStyleSheet("background: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 8px; padding: 4px 8px;")
        self.search.textChanged.connect(self._filter)
        search_row.addWidget(self.search)
        outer.addWidget(search_box)

        scroll = QScrollArea(objectName="libraryScroll", widgetResizable=True)
        entries = QWidget(objectName="libraryCards")
        column = QVBoxLayout(entries)
        column.setContentsMargins(9, 2, 9, 6)
        column.setSpacing(6)
        for spec in catalogue:
            name = spec.mnemonic.upper()
            button = TileButton(spec, f"lib_{spec.mnemonic}", self.sound)
            button.setProperty("libraryMnemonic", spec.mnemonic.value)
            button.setAccessibleName(f"Añadir {name}")
            button.setToolTip(f"{name} (formato {spec.format})\n{spec.description}")
            button.setStatusTip(f"{name} (Fmt {spec.format}): {spec.description}")
            button.setFixedHeight(38)
            button.setCursor(Qt.CursorShape.OpenHandCursor)
            button.setMouseTracking(True)
            button.installEventFilter(self)
            button.clicked.connect(lambda checked=False, mn=spec.mnemonic: self.inserted.emit(mn))
            self.buttons[spec.mnemonic] = button
            column.addWidget(button)
        self.empty = QLabel("Sin coincidencias", objectName="quiet")
        self.empty.hide()
        column.addWidget(self.empty)
        column.addStretch()
        scroll.setWidget(entries)
        outer.addWidget(scroll, 1)

        tip_bar = QFrame(objectName="surfaceTip")
        tip_layout = QHBoxLayout(tip_bar)
        tip_layout.setContentsMargins(10, 7, 10, 8)
        self.tip = QLabel(
            "Arrastra o haz clic en una ficha base RV32I. Al importar .s o propuestas se expanden li, mv, j y alias ABI.",
            objectName="quiet",
        )
        self.tip.setToolTip(count.toolTip())
        self.tip.setWordWrap(True)
        self.tip.setFixedHeight(38)
        tip_layout.addWidget(self.tip)
        outer.addWidget(tip_bar)
        self._filter()

    def _category(self, family: Family) -> None:
        self.active = family
        self.sound("uiClick")
        self.search.clear()
        self._filter()

    def _filter(self) -> None:
        query = self.search.text().strip().lower()
        found = False
        for spec in self.catalogue:
            visible = query in spec.mnemonic.value if query else spec.family == self.active
            self.buttons[spec.mnemonic].setVisible(visible)
            found |= visible
        for family, button in self.categories.items():
            active = family == self.active and not query
            button.setChecked(active)
            self._chevrons[family].setVisible(active)
        self.empty.setVisible(not found)

    def eventFilter(self, watched, event) -> bool:
        if event.type() in (QEvent.Type.Enter, QEvent.Type.FocusIn) and watched.statusTip():
            self.tip.setText(watched.statusTip())
        return False

    def show_return(self, enabled: bool) -> None:
        self.return_strip.setVisible(enabled)
        if self.property("returnActive") != enabled:
            self.setProperty("returnActive", enabled)
            refresh_style(self)


class TileGrip(QPushButton):
    reorder = Signal(int)
    delete_requested = Signal()

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            self.reorder.emit(-1 if event.key() == Qt.Key.Key_Up else 1)
            event.accept()
        elif event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_requested.emit()
            event.accept()
        else:
            super().keyPressEvent(event)


class TileAddress(QLabel):
    def __init__(self) -> None:
        super().__init__()
        self.ink = QColor("#64748B")

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setPen(self.ink)
        painter.drawText(self.contentsRect(), int(self.alignment()), self.text())


class OperandSelector(QComboBox):
    def showPopup(self) -> None:
        if self.view().objectName() != "tikuComboPopup":
            style_combo_popup(self)
        super().showPopup()


class TileRow(QFrame):
    edited = Signal(int, object)
    reorder = Signal(int, int)
    remove = Signal(int)

    def __init__(self, index: int, spec: InstructionSpec, parser: Callable[[str], int],
                 registers: QStringListModel) -> None:
        super().__init__()
        self.index = index
        self.spec = spec
        self.parser = parser
        self.tile = None
        self._controls = {}
        self._known_labels: tuple[str, ...] | None = None
        self._marker = None
        self._opacity: QGraphicsOpacityEffect | None = None
        self._pending_imm_text: str | None = None
        self._imm_timer = QTimer(self, interval=150, singleShot=True)
        self._imm_timer.timeout.connect(self._flush_immediate)
        self.setProperty("tileIndex", index)
        self.setMinimumHeight(42)
        self.setFixedHeight(42)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 0, 2, 1)
        layout.setSpacing(6)

        self.address = TileAddress()
        self.address.setFixedWidth(56)
        self.address.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.address.setStyleSheet("font: bold 10.5px 'Consolas';")
        layout.addWidget(self.address)

        self.body = _TileBodyFrame(spec.family, "tileBody")
        self.body.setProperty("tileDragIndex", index)
        self.body.setCursor(Qt.CursorShape.OpenHandCursor)
        inner = QHBoxLayout(self.body)
        inner.setContentsMargins(13, 6, 11, 8)
        inner.setSpacing(4)
        mnemonic = QLabel(spec.mnemonic.upper(), objectName="tileMnemonic")
        mnemonic.setProperty("tileDragIndex", index)
        mnemonic.setToolTip(spec.description)
        self.mnemonic_label = mnemonic
        inner.addWidget(mnemonic)

        for pos, role in enumerate(spec.operands):
            if pos > 0 and not (spec.indirect and role == Operand.RS1):
                comma = QLabel(",", objectName="tilePunct")
                inner.addWidget(comma)
            if spec.indirect and role == Operand.RS1:
                paren_l = QLabel("(", objectName="tilePunct")
                inner.addWidget(paren_l)
            if role == Operand.IMM:
                control = QLineEdit()
                control.setCursor(Qt.CursorShape.ArrowCursor)
                control.setMaxLength(12)
                control.setMaximumWidth(70)
                low, high = spec.immediate_range
                control.setToolTip(f"Inmediato decimal o hexadecimal entre {low} y {high}.")
                control.setAccessibleName("Inmediato")
                control.textEdited.connect(self._immediate)
                control.editingFinished.connect(self._flush_immediate)
            else:
                control = OperandSelector(objectName="tileOperand")
                control.setCursor(Qt.CursorShape.PointingHandCursor)
                if role == Operand.TARGET:
                    control.setMinimumWidth(64)
                    control.setMaximumWidth(108)
                    control.setAccessibleName("Etiqueta de destino")
                else:
                    control.setModel(registers)
                    control.setFixedWidth(52)
                    control.setAccessibleName(_ROLE_LABELS[role.value])
                control.currentIndexChanged.connect(lambda value, role=role: self._choose(role, value))
            self._controls[role] = control
            inner.addWidget(control)
            if spec.indirect and role == Operand.RS1:
                paren_r = QLabel(")", objectName="tilePunct")
                inner.addWidget(paren_r)
        inner.addStretch()

        self.label_button = QPushButton("Etq.")
        self.label_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.label_button.setAccessibleName("Editar etiquetas de esta línea")
        self.label_button.clicked.connect(self._edit_label)
        inner.addWidget(self.label_button)

        grip = TileGrip("⠿")
        grip.setCursor(Qt.CursorShape.OpenHandCursor)
        grip.setProperty("tileDragIndex", index)
        grip.setToolTip("Arrastra, usa ↑ o ↓ para mover la ficha o Supr para quitarla.")
        grip.setAccessibleName(f"Mover o quitar la ficha {spec.mnemonic.upper()}")
        grip.setAccessibleDescription("Usa flecha arriba o abajo para mover y Suprimir para quitar.")
        grip.reorder.connect(lambda delta: self.reorder.emit(self.index, delta))
        grip.delete_requested.connect(lambda: self.remove.emit(self.index))
        self.grip = grip
        inner.addWidget(grip)
        layout.addWidget(self.body, 1)
        self.mark("")

    def play_land(self) -> None:
        self.body.play_land()

    def set_index(self, index: int) -> None:
        if self.index != index:
            self.index = index
            self.setProperty("tileIndex", index)
            self.body.setProperty("tileDragIndex", index)
            self.mnemonic_label.setProperty("tileDragIndex", index)
            self.grip.setProperty("tileDragIndex", index)
            if self._marker == "":
                address = f"0x{index * 4:04X}"
                self.address.setText(address)
                self.address.setToolTip(address)
            else:
                self._marker = None
                self.mark("")

    def set_drag_dimmed(self, dimmed: bool) -> None:
        if dimmed:
            if self._opacity is None:
                self._opacity = QGraphicsOpacityEffect(self.body)
                self.body.setGraphicsEffect(self._opacity)
            self._opacity.setOpacity(0.24)
        elif self._opacity is not None:
            self.body.setGraphicsEffect(None)
            self._opacity = None

    def set_model(self, tile: TileNode, labels: tuple[str, ...]) -> None:
        previous = self.tile
        self.tile = tile
        label_signature = (labels, tile.target)
        for role, control in self._controls.items():
            value = getattr(tile, role.value)
            if previous is not None and value == getattr(previous, role.value) and role != Operand.TARGET:
                continue
            control.blockSignals(True)
            if role == Operand.IMM:
                if not control.hasFocus() or previous is None:
                    display = "" if value is None else (f"0x{value:X}" if self.spec.format == "U" and value >= 0
                                                         else str(value))
                    control.setText(display)
            elif role == Operand.TARGET:
                if label_signature != self._known_labels:
                    control.clear()
                    control.addItem("Etiqueta…", "")
                    for label in labels:
                        control.addItem(label, label)
                    if tile.target and tile.target not in labels:
                        control.addItem(tile.target, tile.target)
                    control.setCurrentIndex(max(0, control.findData(tile.target)))
            else:
                control.setCurrentIndex(value if value is not None and 0 <= value <= 31 else -1)
            control.blockSignals(False)
        self._known_labels = label_signature
        if previous is None or previous.labels != tile.labels:
            if tile.labels:
                self.label_button.setText(f"{tile.labels[0][:8]}:")
                self.label_button.setToolTip("Etiquetas: " + ", ".join(tile.labels))
            else:
                self.label_button.setText("Etq.")
                self.label_button.setToolTip("Añadir una etiqueta")

    def _choose(self, role: Operand, current: int) -> None:
        if self.tile is not None and current >= 0:
            value = self._controls[role].currentData() if role == Operand.TARGET else current
            self.edited.emit(self.index, replace(self.tile, **{role.value: value}))

    def flush_edits(self) -> None:
        self._flush_immediate()

    def _immediate(self, text: str) -> None:
        self._pending_imm_text = text
        self._imm_timer.start()

    def _flush_immediate(self) -> None:
        self._imm_timer.stop()
        if self._pending_imm_text is None or self.tile is None:
            return
        text = self._pending_imm_text
        self._pending_imm_text = None
        try:
            value = self.parser(text.strip())
        except ValueError:
            value = None
        if value != self.tile.imm:
            self.edited.emit(self.index, replace(self.tile, imm=value))

    def _edit_label(self) -> None:
        value, accepted = QInputDialog.getText(self, "Etiquetas de instrucción", "Nombres separados por comas",
                                                text=", ".join(self.tile.labels))
        if accepted:
            labels = tuple(v.strip() for v in value.split(",") if v.strip())
            self.edited.emit(self.index, replace(self.tile, labels=labels))

    def mark(self, state: str) -> None:
        if state == self._marker:
            return
        self._marker = state
        self.body.set_marker(state)
        address = f"0x{self.index * 4:04X}"
        prefix = {"next": "▶ ", "executed": "✓ ", "fault": "! "}.get(state, "")
        self.address.ink = QColor({"next": "#1D4ED8", "executed": "#047857",
                                   "fault": "#BE123C"}.get(state, "#526176"))
        self.address.setText(prefix + address)
        self.address.setToolTip({"next": "PC visible", "executed": "Instrucción ejecutada",
                                 "fault": "Instrucción con error"}.get(state, address))


class TrackCanvas(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._eraser = False

    def set_eraser_visual(self, active: bool) -> None:
        if self._eraser != active:
            self._eraser = active
            self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        bg = QColor("#FFF1F2") if self._eraser else QColor("#F8FAFC")
        painter.fillRect(event.rect(), bg)
        grid = QColor(244, 63, 94, 28) if self._eraser else QColor(148, 163, 184, 42)
        painter.setPen(QPen(grid, 1))
        rect = event.rect()
        for x in range(rect.left() // 20 * 20, rect.right() + 1, 20):
            painter.drawLine(x, rect.top(), x, rect.bottom())
        for y in range(rect.top() // 20 * 20, rect.bottom() + 1, 20):
            painter.drawLine(rect.left(), y, rect.right(), y)
        if self._eraser:
            painter.setPen(QPen(QColor(244, 63, 94, 120), 3))
            painter.drawRect(self.rect().adjusted(1, 1, -2, -2))


class MagneticSlot(QFrame):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFixedHeight(36)
        self._text = ""
        self._glow = 0.0
        outer = QHBoxLayout(self)
        outer.setContentsMargins(62, 0, 2, 0)
        outer.setSpacing(0)
        self._box = QWidget()
        box_row = QHBoxLayout(self._box)
        box_row.setContentsMargins(10, 4, 10, 4)
        box_row.setSpacing(8)
        self._dot = QLabel("●")
        self._dot.setStyleSheet("color: #2563EB; font-size: 9px; background: transparent; border: none;")
        self._label = QLabel("Soltar aquí")
        self._label.setStyleSheet("color: #1E40AF; font: 800 11px 'Segoe UI'; background: transparent; border: none;")
        self._addr = QLabel("0x0000")
        self._addr.setStyleSheet(
            "background: #2563EB; color: #FFFFFF; border-radius: 6px; padding: 2px 7px;"
            "font: 800 10.5px 'Consolas'; border: none;"
        )
        box_row.addWidget(self._dot)
        box_row.addWidget(self._label)
        box_row.addStretch()
        box_row.addWidget(self._addr)
        outer.addWidget(self._box)

        self._pulse = QVariantAnimation(self)
        self._pulse.setDuration(1000)
        self._pulse.setStartValue(0.0)
        self._pulse.setEndValue(1.0)
        self._pulse.setLoopCount(-1)
        self._pulse.setEasingCurve(QEasingCurve.Type.InOutSine)
        self._pulse.valueChanged.connect(self._on_pulse)

    def set_slot(self, index: int, mnemonic: Mnemonic | None = None) -> None:
        addr = f"0x{index * 4:04X}"
        label = f"Soltar aquí ({mnemonic.upper()})" if mnemonic is not None else "Soltar aquí"
        self._label.setText(label)
        self._addr.setText(addr)
        self._text = f"{label}: {addr}"

    def text(self) -> str:
        return self._text

    def _on_pulse(self, value: float) -> None:
        self._glow = float(value)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self._box.geometry().adjusted(1, 1, -1, -1)
        alpha = round(215 + 35 * self._glow)
        painter.setBrush(QColor(239, 246, 255, alpha))
        pen = QPen(QColor("#3B82F6"), 2, Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.drawRoundedRect(rect, 10, 10)

    def setVisible(self, visible: bool) -> None:
        super().setVisible(visible)
        if visible:
            if self._pulse.state() != QVariantAnimation.State.Running:
                self._pulse.start()
        else:
            self._pulse.stop()


class TileTrack(QScrollArea):
    edited = Signal(int, object)
    reorder = Signal(int, int)
    remove = Signal(int)
    row_created = Signal(object)
    row_hovered = Signal()

    def __init__(self, catalogue: tuple[InstructionSpec, ...], parser: Callable[[str], int], parent=None) -> None:
        super().__init__(parent, objectName="tileTrack", widgetResizable=True)
        self.setAccessibleName("Carril de fichas")
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.by_mnemonic = {spec.mnemonic: spec for spec in catalogue}
        self.parser = parser
        self._registers = QStringListModel(_REGISTERS, self)
        self._slot_state: tuple[int | None, Mnemonic | None] = (None, None)
        self.tiles: tuple[TileNode, ...] = ()
        self.rows: list[TileRow] = []
        self._marked: set[int] = set()
        self._labels: tuple[str, ...] = ()
        self.canvas = TrackCanvas()
        self.stack = QVBoxLayout(self.canvas)
        self.stack.setContentsMargins(8, 8, 8, 10)
        self.stack.setSpacing(6)
        self.cue = QLabel("+ Arrastra una ficha aquí o haz clic en la biblioteca", objectName="emptyCue")
        self.cue.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cue.setWordWrap(True)
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        policy.setRetainSizeWhenHidden(True)
        self.cue.setSizePolicy(policy)
        self.stack.addWidget(self.cue)
        self.stack.addStretch()
        self.setWidget(self.canvas)
        self.slot = MagneticSlot(self.canvas)
        self.slot.hide()

    def set_tiles(self, tiles: tuple[TileNode, ...]) -> None:
        if tiles is self.tiles:
            return
        prior, self.tiles = self.tiles, tiles
        structure = tuple(t.mnemonic for t in tiles)
        if structure != tuple(t.mnemonic for t in prior):
            self.show_slot(None)
            self.canvas.setUpdatesEnabled(False)
            try:
                pool: dict[Mnemonic, deque[TileRow]] = defaultdict(deque)
                for row in self.rows:
                    self.stack.removeWidget(row)
                    pool[row.spec.mnemonic].append(row)
                self.rows.clear()
                self._marked.clear()
                for index, tile in enumerate(tiles):
                    bucket = pool[tile.mnemonic]
                    if bucket:
                        row = bucket.popleft()
                        row.tile = None
                        row.body._land_anim.stop()
                        row.body._land_t = 1.0
                        row.body.set_eraser_hover(False)
                        row.set_drag_dimmed(False)
                        policy = row.sizePolicy()
                        if policy.retainSizeWhenHidden():
                            policy.setRetainSizeWhenHidden(False)
                            row.setSizePolicy(policy)
                        row.set_index(index)
                    else:
                        row = TileRow(index, self.by_mnemonic[tile.mnemonic], self.parser, self._registers)
                        row.edited.connect(self.edited.emit)
                        row.reorder.connect(self.reorder.emit)
                        row.remove.connect(self.remove.emit)
                        row.body.hovered_entered.connect(self.row_hovered.emit)
                        self.row_created.emit(row)
                    self.stack.insertWidget(index, row)
                    row.show()
                    self.rows.append(row)
                for leftover in pool.values():
                    for row in leftover:
                        row.hide()
                        row.deleteLater()
            finally:
                self.canvas.setUpdatesEnabled(True)
        labels = tuple(dict.fromkeys(label for tile in tiles for label in tile.labels))
        for row, tile in zip(self.rows, tiles, strict=True):
            if row.tile != tile or labels != self._labels:
                row.set_model(tile, labels)
        self._labels = labels

    def mark(self, pc: int, executed: int | None, fault: int | None) -> None:
        indices = {address // 4 for address in (pc, executed, fault) if address is not None}
        for index in self._marked | indices:
            if 0 <= index < len(self.rows):
                address = index * 4
                marker = ("fault" if address == fault else "next" if address == pc else
                          "executed" if address == executed else "")
                self.rows[index].mark(marker)
        self._marked = indices

    def row_at(self, point: QPoint) -> int | None:
        if self.viewport().rect().contains(self.viewport().mapFromGlobal(point)):
            y = self.canvas.mapFromGlobal(point).y()
            for index, row in enumerate(self.rows):
                if row.geometry().top() <= y <= row.geometry().bottom():
                    return index
        return None

    def slot_at(self, point: QPoint) -> int | None:
        if not self.viewport().rect().contains(self.viewport().mapFromGlobal(point)):
            return None
        y = self.canvas.mapFromGlobal(point).y()
        for index, row in enumerate(self.rows):
            if y < row.geometry().center().y():
                return index
        return len(self.rows)

    def show_slot(self, index: int | None, mnemonic: Mnemonic | None = None) -> None:
        state = (index, mnemonic if index is not None else None)
        if state == self._slot_state:
            return
        self._slot_state = state
        self.stack.removeWidget(self.slot)
        if index is None:
            self.slot.hide()
            return
        index = max(0, min(index, len(self.rows)))
        self.slot.set_slot(index, mnemonic)
        self.stack.insertWidget(index, self.slot)
        self.slot.show()

    def flush_edits(self) -> None:
        for row in self.rows:
            row.flush_edits()

    def follow(self, index: int) -> None:
        if 0 <= index < len(self.rows):
            self.ensureWidgetVisible(self.rows[index], 0, 5)
