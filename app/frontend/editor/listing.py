"""Listado de solo lectura, con direcciones y palabras de máquina."""
from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QHeaderView, QTableView

from app.backend.contracts import AssemblyListing


_BG_INVALID = QColor("#713348")
_BG_ACTIVE = QColor("#1E3A8A")
_BG_EXECUTED = QColor("#164E63")
_FG_ACTIVE_PC = QColor("#7DD3FC")
_FG_ACTIVE = QColor("#FFFFFF")
_FG_LINE = QColor("#64748B")
_FG_MUTED = QColor("#94A3B8")
_FG_TEXT = QColor("#F1F5F9")


class ListingModel(QAbstractTableModel):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.listing = AssemblyListing(())
        self._row_cache: list[tuple[str, str, str, str, str]] = []
        self.active = self.executed = self.invalid = None

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.listing.rows)

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else 4

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return ("Lín.", "PC", "Instrucción", "Palabra")[section]
        return None

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row_idx = index.row()
        row = self.listing.rows[row_idx]
        if role == Qt.ItemDataRole.BackgroundRole:
            if row.pc == self.invalid:
                return _BG_INVALID
            if row.pc == self.active:
                return _BG_ACTIVE
            if row.pc == self.executed:
                return _BG_EXECUTED
        elif role == Qt.ItemDataRole.ForegroundRole:
            col = index.column()
            if row.pc == self.active:
                return _FG_ACTIVE_PC if col == 1 else _FG_ACTIVE
            if col == 0:
                return _FG_LINE
            if col in (1, 3):
                return _FG_MUTED
            return _FG_TEXT
        elif role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            line_s, pc_s, active_pc_s, instr_s, word_s = self._row_cache[row_idx]
            col = index.column()
            if col == 0:
                return line_s
            if col == 1:
                return active_pc_s if row.pc == self.active else pc_s
            if col == 2:
                return instr_s
            return word_s
        return None

    def _rebuild_cache(self, listing: AssemblyListing) -> list[tuple[str, str, str, str, str]]:
        cache: list[tuple[str, str, str, str, str]] = []
        for row in listing.rows:
            text = " ".join(f"{label}:" for label in row.labels)
            instruction = f"{text} {row.assembly}".strip()
            pc_s = f"0x{row.pc:04X}"
            cache.append((
                str(row.line),
                pc_s,
                f"▶ {pc_s}",
                instruction,
                f"0x{row.word:08X}" if row.word is not None else "—",
            ))
        return cache

    def render_state(self, listing: AssemblyListing, active: int, executed: int | None, invalid: int | None) -> None:
        if listing is not self.listing:
            self.beginResetModel()
            self.listing, self.active, self.executed, self.invalid = listing, active, executed, invalid
            self._row_cache = self._rebuild_cache(listing)
            self.endResetModel()
        elif (active, executed, invalid) != (self.active, self.executed, self.invalid):
            previous = (self.active, self.executed, self.invalid)
            self.active, self.executed, self.invalid = active, executed, invalid
            for address in {*previous, active, executed, invalid}:
                if address is not None and 0 <= address // 4 < len(self.listing.rows):
                    i = address // 4
                    self.dataChanged.emit(self.index(i, 0), self.index(i, 3), [])


class AssemblyView(QTableView):
    def __init__(self, parent=None) -> None:
        super().__init__(parent, objectName="listing")
        self.setAccessibleName("Ensamblador RV32I de solo lectura")
        self.listing_model = ListingModel(self)
        self.setModel(self.listing_model)
        self.setAlternatingRowColors(True)
        self.setShowGrid(False)
        self.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(19)
        header = self.horizontalHeader()
        header.setMinimumSectionSize(27)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        for column, width in ((0, 31), (1, 65), (3, 85)):
            self.setColumnWidth(column, width)
        self.setMinimumHeight(80)

    def render_state(self, listing: AssemblyListing, pc: int, executed: int | None, invalid: int | None,
                     follow: bool) -> None:
        previous = self.listing_model.active
        self.listing_model.render_state(listing, pc, executed, invalid)
        if follow and pc != previous:
            row = pc // 4
            if not 0 <= row < len(listing.rows) and executed is not None:
                row = executed // 4
            if 0 <= row < len(listing.rows):
                self.scrollTo(self.listing_model.index(row, 0), QTableView.ScrollHint.EnsureVisible)
