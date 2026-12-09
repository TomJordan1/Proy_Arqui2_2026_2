"""Biblioteca filtrable y pista de fichas de operandos editables."""
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QEasingCurve, QEvent, QPoint, QRectF, QStringListModel, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter, QPen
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


class TileBody(QFrame):
    def __init__(self, object_name: str = "tileBody") -> None:
        super().__init__(objectName=object_name)
        self._marker = ""

    def set_marker(self, state: str) -> None:
        if state != self._marker:
            self._marker = state
            self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        spec = _MARKER_COLORS.get(self._marker)
        if spec is None:
            return
        border, bevel, width = spec
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        half = width / 2.0
        rect = QRectF(self.rect()).adjusted(half, half, -half, -half)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(border, width))
        painter.drawRoundedRect(rect, 9.0, 9.0)
        painter.setPen(QPen(bevel, 2.0))
        painter.drawLine(QPoint(round(rect.left() + 8), round(rect.bottom())),
                         QPoint(round(rect.right() - 8), round(rect.bottom())))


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
            button = QPushButton(objectName=f"lib_{spec.mnemonic}")
            button.setProperty("libraryMnemonic", spec.mnemonic.value)
            button.setAccessibleName(f"Añadir {name}")
            button.setToolTip(f"{name} · formato {spec.format}\n{spec.description}")
            button.setStatusTip(f"{name} (Fmt {spec.format}): {spec.description}")
            button.setFixedHeight(32)
            button.setCursor(Qt.CursorShape.OpenHandCursor)
            button.setStyleSheet(tile_style(spec.family, f"#{button.objectName()}"))
            inner = QHBoxLayout(button)
            inner.setContentsMargins(10, 0, 10, 2)
            inner.setSpacing(6)
            mn_lbl = QLabel(name)
            mn_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            mn_lbl.setStyleSheet("color: #FFFFFF; font: 800 11.5px 'Consolas'; background: transparent;")
            syn_lbl = QLabel(spec.syntax)
            syn_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            syn_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            syn_lbl.setStyleSheet("color: rgba(255,255,255,230); font: 600 10.5px 'Consolas'; background: transparent;")
            inner.addWidget(mn_lbl)
            inner.addWidget(syn_lbl, 1)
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
        self.tip = QLabel("Arrastra una ficha viva o haz clic para añadirla a Tu programa.", objectName="quiet")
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
            if event.type() == QEvent.Type.Enter:
                self.sound("hover")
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
        self.setMinimumHeight(38)
        self.setFixedHeight(38)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 0, 2, 1)
        layout.setSpacing(6)

        self.address = TileAddress()
        self.address.setFixedWidth(56)
        self.address.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.address.setStyleSheet("font: bold 10.5px 'Consolas';")
        layout.addWidget(self.address)

        self.body = TileBody()
        self.body.setProperty("tileDragIndex", index)
        self.body.setCursor(Qt.CursorShape.OpenHandCursor)
        self.body.setStyleSheet(tile_style(spec.family, "QFrame#tileBody"))
        inner = QHBoxLayout(self.body)
        inner.setContentsMargins(8, 3, 6, 4)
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
                control.setMaxLength(12)
                control.setMaximumWidth(70)
                low, high = spec.immediate_range
                control.setToolTip(f"Inmediato decimal o hexadecimal entre {low} y {high}.")
                control.setAccessibleName("Inmediato")
                control.textEdited.connect(self._immediate)
                control.editingFinished.connect(self._flush_immediate)
            else:
                control = OperandSelector(objectName="tileOperand")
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
        self.label_button.setAccessibleName("Editar etiquetas de esta línea")
        self.label_button.clicked.connect(self._edit_label)
        inner.addWidget(self.label_button)

        grip = TileGrip("⠿")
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
        self._text = f"{label} · {addr}"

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
                        row.set_drag_dimmed(False)
                        row.set_index(index)
                    else:
                        row = TileRow(index, self.by_mnemonic[tile.mnemonic], self.parser, self._registers)
                        row.edited.connect(self.edited.emit)
                        row.reorder.connect(self.reorder.emit)
                        row.remove.connect(self.remove.emit)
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
