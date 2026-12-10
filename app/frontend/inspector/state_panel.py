"""Tablas nativas de registros y palabras de memoria."""
from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, QTimer, Signal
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
_REGISTER_ROWS = tuple(range(32))
_MEMORY_ROWS = tuple(range(DATA_SIZE // 4))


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
        self.flash = False
        self.rows = _REGISTER_ROWS if registers else _MEMORY_ROWS
        self.lock_icon = QIcon(str(resource_path("public/icons/lock.svg"))) if registers else None

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else 3

    def headerData(self, section, orientation, role=_DISPLAY):
        if orientation == Qt.Orientation.Horizontal and role == _DISPLAY:
            return ("Reg.", "Cambio", "Valor")[section] if self.registers else ("Dirección", "Bytes (LE)", "Palabra")[section]
        return None

    def _emit_row(self, row_idx: int, roles: list[int]) -> None:
        self.dataChanged.emit(self.index(row_idx, 0), self.index(row_idx, 2), roles)

    def set_flash(self, active: bool) -> None:
        if self.flash != active:
            self.flash = active
            highlighted = self._highlight_row(self.trace)
            if highlighted in self.rows:
                i = self.rows.index(highlighted)
                self._emit_row(i, [_BACKGROUND])

    def _highlight_row(self, trace: StepTrace | None) -> int | None:
        if trace is not None:
            if self.registers and trace.reg_change:
                return trace.reg_change[0]
            if not self.registers and trace.mem_access:
                return (trace.mem_access.address - DATA_BASE) // 4
        return None

    def update_state(self, snapshot: CpuSnapshot, trace: StepTrace | None, base: str, only_used: bool) -> None:
        rows = _REGISTER_ROWS if self.registers else _MEMORY_ROWS
        if only_used and self.registers:
            rows = tuple(sorted(snapshot.used_registers))
        if rows != self.rows:
            self.beginResetModel()
            self.rows, self.snapshot, self.trace, self.base = rows, snapshot, trace, base
            self.endResetModel()
            return
        previous, old_trace, old_base = self.snapshot, self.trace, self.base
        self.snapshot, self.trace, self.base = snapshot, trace, base
        if base != old_base and rows:
            self.dataChanged.emit(self.index(0, 0), self.index(len(rows) - 1, 2), [_DISPLAY, _TOOLTIP])
            return
        changed: set[int] = set()
        if self.registers and previous.registers != snapshot.registers:
            changed.update(i for i in rows if previous.registers[i] != snapshot.registers[i])
        if not self.registers and previous.memory != snapshot.memory:
            changed.update(i for i in rows if previous.memory[i * 4:i * 4 + 4] != snapshot.memory[i * 4:i * 4 + 4])
        if trace is not old_trace:
            field = "reg_change" if self.registers else "mem_access"
            if getattr(trace, field, None) != getattr(old_trace, field, None):
                changed.update(i for t in (old_trace, trace) if (i := self._highlight_row(t)) is not None)
        indices = [i for i, row in enumerate(rows) if row in changed] if changed else []
        if indices:
            start = end = indices[0]
            for index in indices[1:]:
                if index != end + 1:
                    self.dataChanged.emit(self.index(start, 0), self.index(end, 2), [])
                    start = index
                end = index
            self.dataChanged.emit(self.index(start, 0), self.index(end, 2), [])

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
                if hit:
                    return QColor("#FDE68A") if self.flash else QColor("#DFECFF")
                return None
            if role == _TOOLTIP and row == 0:
                return "x0: fijo a cero. Cualquier escritura se descarta."
            delta = f"{_word(change[1], 'Dec')} → {_word(change[2], 'Dec')}" if hit else ""
            values = (f"x{row}", delta, _word(self.snapshot.registers[row], self.base))
        else:
            addr = DATA_BASE + row * 4
            access = self.trace.mem_access if self.trace else None
            hit = access is not None and access.address == addr
            if role == _BACKGROUND:
                if hit:
                    return QColor("#FDE68A") if self.flash else QColor("#FEEDCC")
                return None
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
        action.setContentsMargins(10, 5, 10, 5)
        action.setSpacing(6)
        self.used = QCheckBox("Solo usados", objectName="onlyUsed")
        action.addWidget(self.used)
        action.addStretch()

        seg = QHBoxLayout()
        seg.setContentsMargins(0, 0, 0, 0)
        seg.setSpacing(0)
        bases = QButtonGroup(self)
        for value in ("Hex", "Dec", "Bin"):
            button = QPushButton(value, objectName=f"base{value}")
            button.setCheckable(True)
            button.setChecked(value == self.base)
            button.clicked.connect(lambda checked=False, value=value: self._change_base(value))
            bases.addButton(button)
            seg.addWidget(button)
        action.addLayout(seg)

        self.expand = QPushButton("Ampliar", objectName="expandState")
        self.expand.setCheckable(True)
        self.expand.toggled.connect(self._expand)
        action.addWidget(self.expand)
        outer.addWidget(bar)

        tables = QHBoxLayout()
        tables.setContentsMargins(8, 6, 8, 8)
        tables.setSpacing(8)
        self.register_model = StateTable(True, self)
        self.memory_model = StateTable(False, self)
        self.dot_regs = QLabel("Cambio", objectName="dotRegs")
        self.dot_regs.hide()
        self.dot_mem = QLabel("Escrita", objectName="dotMem")
        self.dot_mem.hide()
        self.register_view = self._table(tables, "Registros (x0–x31)", "registers", self.register_model, self.dot_regs)
        self.memory_view = self._table(tables, "Memoria (0x1000–0x13FF)", "memory", self.memory_model, self.dot_mem)
        self.used.toggled.connect(self._render)
        self._flash_timer = QTimer(self, singleShot=True)
        self._flash_timer.timeout.connect(self._clear_flash)
        outer.addLayout(tables, 1)

    def _table(self, host, title: str, key: str, model: StateTable, badge: QLabel) -> QTableView:
        card = QFrame(objectName="stateCard")
        column = QVBoxLayout(card)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        header = QFrame(objectName="stateCardHeader")
        heading = QHBoxLayout(header)
        heading.setContentsMargins(9, 4, 9, 4)
        heading.setSpacing(4)
        heading.addWidget(QLabel(title, objectName="subTitle"))
        heading.addStretch()
        heading.addWidget(badge)
        column.addWidget(header)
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
        column.addWidget(table, 1)
        host.addWidget(card, 1)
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

    def _clear_flash(self) -> None:
        self.register_model.set_flash(False)
        self.memory_model.set_flash(False)

    def render_state(self, snapshot: CpuSnapshot, trace: StepTrace | None, follow: bool) -> None:
        moved = trace is not self.trace
        if not moved and snapshot is self.snapshot:
            if not follow and (self.register_model.flash or self.memory_model.flash):
                self._clear_flash()
            return
        self.snapshot, self.trace = snapshot, trace
        if moved:
            self.dot_regs.setVisible(bool(trace and trace.reg_change))
            self.dot_mem.setVisible(bool(trace and trace.mem_access))
            if trace and trace.mem_access:
                self.dot_mem.setText("Escrita" if trace.mem_access.write else "Leída")
        self._render()
        if moved:
            self.register_model.set_flash(bool(follow and trace and trace.reg_change))
            self.memory_model.set_flash(bool(follow and trace and trace.mem_access))
            if self.register_model.flash or self.memory_model.flash:
                self._flash_timer.start(420)
        elif not follow:
            self._clear_flash()
        if trace is not None and moved and follow:
            if trace.reg_change:
                index = self.register_model.rows.index(trace.reg_change[0])
                self.register_view.scrollTo(self.register_model.index(index, 0), QTableView.ScrollHint.EnsureVisible)
            if trace.mem_access:
                index = (trace.mem_access.address - DATA_BASE) // 4
                self.memory_view.scrollTo(self.memory_model.index(index, 0), QTableView.ScrollHint.EnsureVisible)

    def highlight_register(self, register: int) -> None:
        if register not in self.register_model.rows:
            self.used.setChecked(False)
        index = self.register_model.rows.index(register)
        self.register_view.setCurrentIndex(self.register_model.index(index, 0))
        self.register_view.selectRow(index)
        self.register_view.scrollTo(self.register_model.index(index, 0), QTableView.ScrollHint.EnsureVisible)
