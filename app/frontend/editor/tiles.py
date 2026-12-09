"""Biblioteca filtrable y pista de fichas de operandos editables."""
from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QEvent, QPoint, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QPushButton, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from app.backend.contracts import Family, InstructionSpec, Mnemonic, Operand, TileNode
from app.frontend.styles.theme import FAMILY_COLORS

_REGISTERS = tuple(f"x{i}" for i in range(32))
_ROLE_LABELS = {"rd": "Registro destino (rd)", "rs1": "Registro fuente (rs1)", "rs2": "Registro fuente (rs2)"}


def tile_style(family: Family, selector: str) -> str:
    top, bottom, bevel, _ = FAMILY_COLORS[family]
    return f"""
{selector} {{
background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {top},stop:1 {bottom});
color: white; border: 1px solid {bottom}; border-bottom: 3px solid {bevel}; border-radius: 8px;
}}
{selector}[marker="next"] {{ border: 2px solid #7DD3FC; border-bottom: 3px solid #38BDF8; }}
{selector}[marker="executed"] {{ border: 2px solid #6EE7B7; border-bottom: 3px solid #34D399; }}
{selector}[marker="fault"] {{ border: 2px solid #FDA4AF; border-bottom: 3px solid #E11D48; }}
{selector}:focus {{ border: 2px solid #0F172A; }}
"""


class Toolbox(QFrame):
    inserted = Signal(object)

    def __init__(self, catalogue: tuple[InstructionSpec, ...], sound: Callable[[str], None], parent=None) -> None:
        super().__init__(parent, objectName="panel")
        self.setMinimumWidth(177)
        self.catalogue = catalogue
        self.active = Family.ARITHMETIC
        self.sound = sound
        self.buttons: dict[Mnemonic, QPushButton] = {}
        outer = QVBoxLayout(self)
        outer.setSpacing(0)
        outer.setContentsMargins(1, 1, 1, 1)
        bar = QFrame(objectName="surfaceBar")
        bar.setProperty("top", True)
        heading = QHBoxLayout(bar)
        heading.setContentsMargins(9, 7, 9, 7)
        heading.addWidget(QLabel("INSTRUCCIONES", objectName="panelTitle"))
        heading.addStretch()
        heading.addWidget(QLabel(f"{len(catalogue)} RV32I", objectName="quiet"))
        outer.addWidget(bar)
        self.return_strip = QLabel("↩ Suelta para devolver a la caja", objectName="returnStrip")
        self.return_strip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.return_strip.hide()
        outer.addWidget(self.return_strip)
        category_box = QWidget()
        categories = QVBoxLayout(category_box)
        categories.setContentsMargins(7, 7, 7, 4)
        categories.setSpacing(3)
        self.categories = {}
        for family in Family:
            row = QPushButton(f"●  {family.value}")
            row.setCheckable(True)
            row.setStyleSheet(
                f"text-align: left; color: {FAMILY_COLORS[family][1]}; padding: 3px 6px; font-size: 11px;")
            row.setChecked(family == self.active)
            row.clicked.connect(lambda checked=False, family=family: self._category(family))
            self.categories[family] = row
            categories.addWidget(row)
        outer.addWidget(category_box)

        search_box = QWidget()
        search_row = QHBoxLayout(search_box)
        search_row.setContentsMargins(8, 4, 8, 5)
        self.search = QLineEdit(placeholderText="Filtrar mnemónico…", objectName="searchInstructions")
        self.search.setAccessibleName("Filtrar instrucciones")
        self.search.textChanged.connect(self._filter)
        search_row.addWidget(self.search)
        outer.addWidget(search_box)

        scroll = QScrollArea(objectName="libraryScroll", widgetResizable=True)
        entries = QWidget(objectName="libraryCards")
        column = QVBoxLayout(entries)
        column.setContentsMargins(7, 1, 7, 4)
        column.setSpacing(5)
        for spec in catalogue:
            name = spec.mnemonic.upper()
            button = QPushButton(f"{name:<5} {spec.syntax}", objectName=f"lib_{spec.mnemonic}")
            button.setProperty("libraryMnemonic", spec.mnemonic.value)
            button.setAccessibleName(f"Añadir {name}")
            button.setToolTip(f"{name} · formato {spec.format}\n{spec.description}")
            button.setStatusTip(f"{name} · {spec.description}")
            button.setStyleSheet(tile_style(spec.family, f"#{button.objectName()}") +
                                 "QPushButton { font: bold 10px 'Consolas'; text-align: left; padding: 5px 6px; }")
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
        tip_bar = QFrame(objectName="surfaceBar")
        tip_layout = QHBoxLayout(tip_bar)
        tip_layout.setContentsMargins(9, 7, 9, 7)
        self.tip = QLabel("Arrastra una ficha o haz clic para añadirla a Tu programa.", objectName="quiet")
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
            button.setChecked(family == self.active and not query)
        self.empty.setVisible(not found)

    def eventFilter(self, watched, event) -> bool:
        if event.type() in (QEvent.Type.Enter, QEvent.Type.FocusIn) and watched.statusTip():
            self.tip.setText(watched.statusTip())
            if event.type() == QEvent.Type.Enter:
                self.sound("hover")
        return False

    def show_return(self, enabled: bool) -> None:
        self.return_strip.setVisible(enabled)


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


class TileRow(QFrame):
    edited = Signal(int, object)
    reorder = Signal(int, int)
    remove = Signal(int)

    def __init__(self, index: int, spec: InstructionSpec, parser: Callable[[str], int]) -> None:
        super().__init__()
        self.index = index
        self.spec = spec
        self.parser = parser
        self.tile = None
        self._controls = {}
        self._known_labels: tuple[str, ...] | None = None
        self._marker = None
        self.setProperty("tileIndex", index)
        self.setMinimumHeight(33)
        self.setFixedHeight(33)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(1, 0, 2, 1)
        layout.setSpacing(4)
        self.address = QLabel()
        self.address.setFixedWidth(53)
        self.address.setStyleSheet("font: bold 10px 'Consolas'; color: #475569;")
        layout.addWidget(self.address)
        self.body = QFrame(objectName="tileBody")
        self.body.setProperty("tileDragIndex", index)
        self.body.setStyleSheet(tile_style(spec.family, "QFrame#tileBody") + """
QFrame#tileBody QLabel { color: white; font: bold 12px 'Consolas'; }
QFrame#tileBody QComboBox, QFrame#tileBody QLineEdit { font: bold 11px 'Consolas'; padding: 2px 4px; }
QFrame#tileBody QPushButton { color: white; background-color: rgba(0,0,0,55);
                              border: 1px solid #E2E8F0; font-weight: bold; padding: 1px 4px; }
QFrame#tileBody QPushButton:focus { border: 2px solid #FDE68A; }
""")
        inner = QHBoxLayout(self.body)
        inner.setContentsMargins(5, 2, 4, 4)
        inner.setSpacing(3)
        mnemonic = QLabel(spec.mnemonic.upper())
        mnemonic.setProperty("tileDragIndex", index)
        mnemonic.setToolTip(spec.description)
        inner.addWidget(mnemonic)
        for role in spec.operands:
            if spec.indirect and role == Operand.RS1:
                inner.addWidget(QLabel("("))
            if role == Operand.IMM:
                control = QLineEdit()
                control.setMaxLength(12)
                control.setMaximumWidth(72)
                low, high = spec.immediate_range
                control.setToolTip(f"Inmediato decimal o hexadecimal entre {low} y {high}.")
                control.setAccessibleName("Inmediato")
                control.textEdited.connect(self._immediate)
            else:
                control = QComboBox()
                control.setStyleSheet("QComboBox { padding-right: 12px; } QComboBox::drop-down { width: 14px; }")
                if role == Operand.TARGET:
                    control.setMinimumWidth(64)
                    control.setMaximumWidth(110)
                    control.setAccessibleName("Etiqueta de destino")
                else:
                    control.addItems(_REGISTERS)
                    control.setFixedWidth(52)
                    control.setAccessibleName(_ROLE_LABELS[role.value])
                control.currentIndexChanged.connect(lambda value, role=role: self._choose(role, value))
            self._controls[role] = control
            inner.addWidget(control)
            if spec.indirect and role == Operand.RS1:
                inner.addWidget(QLabel(")"))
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

    def _immediate(self, text: str) -> None:
        try:
            value = self.parser(text.strip())
        except ValueError:
            value = None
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
        self.body.setProperty("marker", state)
        style = self.body.style()
        style.unpolish(self.body)
        style.polish(self.body)
        address = f"0x{self.index * 4:04X}"
        prefix = {"next": "▶ ", "executed": "✓ ", "fault": "! "}.get(state, "")
        self.address.setText(prefix + address)
        self.address.setToolTip({"next": "PC visible", "executed": "Instrucción ejecutada",
                                 "fault": "Instrucción con error"}.get(state, address))


class TrackCanvas(QWidget):
    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(event.rect(), QColor("#F8FAFC"))
        for unit, color in ((10, "#EDF2F7"), (20, "#E6EEF7")):
            painter.setPen(QPen(QColor(color)))
            rect = event.rect()
            for x in range(rect.left() // unit * unit, rect.right() + 1, unit):
                painter.drawLine(x, rect.top(), x, rect.bottom())
            for y in range(rect.top() // unit * unit, rect.bottom() + 1, unit):
                painter.drawLine(rect.left(), y, rect.right(), y)


class TileTrack(QScrollArea):
    edited = Signal(int, object)
    reorder = Signal(int, int)
    remove = Signal(int)

    def __init__(self, catalogue: tuple[InstructionSpec, ...], parser: Callable[[str], int], parent=None) -> None:
        super().__init__(parent, objectName="tileTrack", widgetResizable=True)
        self.setAccessibleName("Carril de fichas")
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.by_mnemonic = {spec.mnemonic: spec for spec in catalogue}
        self.parser = parser
        self.tiles: tuple[TileNode, ...] = ()
        self.rows: list[TileRow] = []
        self._marked: set[int] = set()
        self.canvas = TrackCanvas()
        self.stack = QVBoxLayout(self.canvas)
        self.stack.setContentsMargins(7, 7, 7, 8)
        self.stack.setSpacing(4)
        self.cue = QLabel("+ Arrastra una ficha aquí o haz clic en la biblioteca", objectName="emptyCue")
        self.cue.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cue.setWordWrap(True)
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        policy.setRetainSizeWhenHidden(True)
        self.cue.setSizePolicy(policy)
        self.stack.addWidget(self.cue)
        self.stack.addStretch()
        self.setWidget(self.canvas)
        self.slot = QLabel(self.viewport())
        self.slot.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.slot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.slot.setStyleSheet("border: 1px dashed #1D4ED8; color: #1E3A8A; background: #DBEAFE;"
                                "border-radius: 5px; font: bold 11px 'Consolas';")
        self.slot.hide()

    def set_tiles(self, tiles: tuple[TileNode, ...]) -> None:
        if tiles is self.tiles:
            return
        prior, self.tiles = self.tiles, tiles
        structure = tuple(t.mnemonic for t in tiles)
        if structure != tuple(t.mnemonic for t in prior):
            for row in self.rows:
                self.stack.removeWidget(row)
                row.hide()
                row.deleteLater()
            self.rows.clear()
            self._marked.clear()
            for index, tile in enumerate(tiles):
                row = TileRow(index, self.by_mnemonic[tile.mnemonic], self.parser)
                row.edited.connect(self.edited.emit)
                row.reorder.connect(self.reorder.emit)
                row.remove.connect(self.remove.emit)
                self.stack.insertWidget(index, row)
                self.rows.append(row)
        labels = tuple(dict.fromkeys(label for tile in tiles for label in tile.labels))
        for row, tile in zip(self.rows, tiles, strict=True):
            row.set_model(tile, labels)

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

    def show_slot(self, index: int | None) -> None:
        if index is None:
            self.slot.hide()
            return
        row = self.rows[index] if index < len(self.rows) else self.cue
        y = self.viewport().mapFromGlobal(self.canvas.mapToGlobal(row.geometry().topLeft())).y()
        y = max(0, min(self.viewport().height() - 18, y - 6))
        self.slot.setText(f"Soltar aquí · PC 0x{index * 4:04X}")
        self.slot.setGeometry(8, y, max(50, self.viewport().width() - 16), 18)
        self.slot.show()
        self.slot.raise_()

    def follow(self, index: int) -> None:
        if 0 <= index < len(self.rows):
            self.ensureWidgetVisible(self.rows[index], 0, 5)
