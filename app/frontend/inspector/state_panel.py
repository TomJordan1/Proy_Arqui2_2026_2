"""Tablas nativas de registros y palabras de memoria."""
from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QFrame, QHBoxLayout, QHeaderView, QLabel, QPushButton,
    QTableView, QVBoxLayout,
)

from app.backend.contracts import CpuSnapshot, DATA_BASE, DATA_SIZE, StepTrace
from app.paths import resource_path

_DISPLAY = Qt.ItemDataRole.DisplayRole
_BACKGROUND = Qt.ItemDataRole.BackgroundRole
_TOOLTIP = Qt.ItemDataRole.ToolTipRole


def _word(value: int, base: str) -> str:
    if base == "Dec":
        return str(value if value < 2**31 else value - 2**32)
    if base == "Bin":
        return f"{value:032b}"
    return f"0x{value:08X}"


class StateTable(QAbstractTableModel):
    def __init__(self, registers: bool, parent=None) -> None:
        super().__init__(parent)
        self.registers = registers
        self.snapshot = CpuSnapshot(0)
        self.trace = None
        self.base = "Hex"
        self.rows = tuple(range(32 if registers else DATA_SIZE // 4))
        self.lock_icon = QIcon(str(resource_path("public/icons/lock.svg"))) if registers else None

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else 3

    def headerData(self, section, orientation, role=_DISPLAY):
        if orientation == Qt.Orientation.Horizontal and role == _DISPLAY:
            return ("Reg.", "Cambio", "Valor")[section] if self.registers else ("Dirección", "Bytes (LE)", "Palabra")[section]
        return None

    def update_state(self, snapshot: CpuSnapshot, trace: StepTrace | None, base: str, only_used: bool) -> None:
        rows = tuple(sorted(snapshot.used_registers)) if only_used and self.registers else (
            tuple(range(32)) if self.registers else self.rows)
        if rows != self.rows:
            self.beginResetModel()
            self.rows, self.snapshot, self.trace, self.base = rows, snapshot, trace, base
            self.endResetModel()
        elif (snapshot, trace, base) != (self.snapshot, self.trace, self.base):
            self.snapshot, self.trace, self.base = snapshot, trace, base
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.rows) - 1, 2), [])

    def data(self, index: QModelIndex, role=_DISPLAY):
        if not index.isValid():
            return None
        row = self.rows[index.row()]
        if role == Qt.ItemDataRole.DecorationRole and self.registers and row == 0 and index.column() == 0:
            return self.lock_icon
        if role not in (_DISPLAY, _TOOLTIP, _BACKGROUND):
            return None
        if self.registers:
            change = self.trace.reg_change if self.trace else None
            hit = change is not None and change[0] == row
            if role == _BACKGROUND:
                return QColor("#DFECFF") if hit else None
            if role == _TOOLTIP and row == 0:
                return "x0 · fijo a cero. Cualquier escritura se descarta."
            delta = f"{_word(change[1], 'Dec')} → {_word(change[2], 'Dec')}" if hit else ""
            values = (f"x{row}", delta, _word(self.snapshot.registers[row], self.base))
        else:
            addr = DATA_BASE + row * 4
            access = self.trace.mem_access if self.trace else None
            hit = access is not None and access.address == addr
            if role == _BACKGROUND:
                return QColor("#FEEDCC") if hit else None
            raw = self.snapshot.memory[row * 4:row * 4 + 4]
            if role == _TOOLTIP and hit:
                return (f"Escritura: {_word(access.before, self.base)} → {_word(access.value, self.base)}"
                        if access.write else f"Lectura: {_word(access.value, self.base)}")
            values = (f"0x{addr:04X}", raw.hex(" ").upper(), _word(int.from_bytes(raw, "little"), self.base))
        return values[index.column()]


class StatePanel(QFrame):
    expand_changed = Signal(bool)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(145)
        self.snapshot = CpuSnapshot(0)
        self.trace = None
        self.base = "Hex"
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        bar = QFrame(objectName="surfaceBar")
        action = QHBoxLayout(bar)
        action.setContentsMargins(9, 5, 9, 5)
        action.setSpacing(4)
        self.used = QCheckBox("Solo usados", objectName="onlyUsed")
        action.addWidget(self.used)
        action.addStretch()
        bases = QButtonGroup(self)
        for value in ("Hex", "Dec", "Bin"):
            button = QPushButton(value, objectName=f"base{value}")
            button.setCheckable(True)
            button.setChecked(value == self.base)
            button.clicked.connect(lambda checked=False, value=value: self._change_base(value))
            bases.addButton(button)
            action.addWidget(button)
        self.expand = QPushButton("Ampliar", objectName="expandState")
        self.expand.setCheckable(True)
        self.expand.toggled.connect(self._expand)
        action.addWidget(self.expand)
        outer.addWidget(bar)
        tables = QHBoxLayout()
        tables.setContentsMargins(6, 4, 6, 6)
        tables.setSpacing(6)
        self.register_model = StateTable(True, self)
        self.memory_model = StateTable(False, self)
        self.register_view = self._table(tables, "Registros (x0–x31)", "registers", self.register_model)
        self.memory_view = self._table(tables, "Memoria (0x1000–0x13FF)", "memory", self.memory_model)
        self.used.toggled.connect(self._render)
        outer.addLayout(tables, 1)

    def _table(self, host, title: str, key: str, model: StateTable) -> QTableView:
        column = QVBoxLayout()
        column.setSpacing(3)
        column.addWidget(QLabel(title, objectName="panelTitle"))
        table = QTableView(objectName=key)
        table.setAccessibleName(title)
        table.setModel(model)
        table.setAlternatingRowColors(True)
        table.setShowGrid(False)
        table.setVerticalScrollMode(QTableView.ScrollMode.ScrollPerPixel)
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(21)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        table.horizontalHeader().setStretchLastSection(True)
        table.setColumnWidth(0, 54 if model.registers else 70)
        table.setColumnWidth(1, 74 if model.registers else 90)
        table.setMinimumWidth(135)
        column.addWidget(table)
        host.addLayout(column, 1)
        return table

    def _expand(self, active: bool) -> None:
        self.expand.setText("Restaurar" if active else "Ampliar")
        self.expand_changed.emit(active)

    def _change_base(self, base: str) -> None:
        self.base = base
        for table in (self.register_view, self.memory_view):
            table.horizontalHeader().setStretchLastSection(base != "Bin")
            if base == "Bin":
                table.setColumnWidth(2, 230)
        self._render()

    def _render(self) -> None:
        for model in (self.register_model, self.memory_model):
            model.update_state(self.snapshot, self.trace, self.base, self.used.isChecked())

    def render_state(self, snapshot: CpuSnapshot, trace: StepTrace | None, follow: bool) -> None:
        moved = trace is not self.trace
        self.snapshot, self.trace = snapshot, trace
        self._render()
        if trace is not None and moved and follow:
            if trace.reg_change:
                index = self.register_model.rows.index(trace.reg_change[0])
                self.register_view.scrollTo(self.register_model.index(index, 0), QTableView.ScrollHint.EnsureVisible)
            if trace.mem_access:
                index = (trace.mem_access.address - DATA_BASE) // 4
                self.memory_view.scrollTo(self.memory_model.index(index, 0), QTableView.ScrollHint.EnsureVisible)
