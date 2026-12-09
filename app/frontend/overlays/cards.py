"""Capas flotantes que no participan en el layout de la ventana."""
from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from app.backend.contracts import StepTrace


class FloatingStepGuideCard(QFrame):
    step_requested = Signal()
    back_requested = Signal()
    phase_requested = Signal(int)
    dismissed = Signal()

    def __init__(self, parent) -> None:
        super().__init__(parent, objectName="overlay")
        self.setAccessibleName("Guía paso a paso")
        self.setAccessibleDescription("Con el marco enfocado, mueve la tarjeta con las flechas.")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedSize(500, 92)
        self.hide()
        self._preferred_position: QPoint | None = None
        self._minimum_left = 0
        self._drag_offset: QPoint | None = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        grid = QGridLayout(self)
        grid.setContentsMargins(12, 6, 9, 6)
        grid.setVerticalSpacing(1)
        self.title = QLabel(objectName="overlayTitle")
        self.title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.body = QLabel()
        self.body.setWordWrap(True)
        self.body.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.tip = QLabel(objectName="overlayTip")
        self.tip.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.tip.setMinimumWidth(0)
        grid.addWidget(self.title, 0, 0)
        grid.addWidget(self.body, 1, 0)
        grid.addWidget(self.tip, 2, 0)
        grid.setColumnStretch(0, 1)
        close = QPushButton("×", objectName="closeGuide")
        close.setAccessibleName("Cerrar guía")
        close.clicked.connect(self.dismissed.emit)
        grid.addWidget(close, 0, 2, Qt.AlignmentFlag.AlignRight)
        arrows = QHBoxLayout()
        arrows.setSpacing(4)
        for text, name, signal in (("‹", "Fase anterior", self.back_requested), ("›", "Siguiente fase", self.step_requested)):
            button = QPushButton(text)
            button.setAccessibleName(name)
            button.clicked.connect(signal.emit)
            arrows.addWidget(button)
        grid.addLayout(arrows, 1, 2)
        dots = QHBoxLayout()
        dots.setSpacing(3)
        self.dots = []
        for index, code in enumerate(("IF", "ID", "EX", "WB")):
            button = QPushButton("●")
            button.setFixedSize(16, 15)
            button.setStyleSheet("padding: 0px; font-size: 8px;")
            button.setAccessibleName(f"Inspeccionar fase {code}")
            button.setToolTip(code)
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, index=index: self.phase_requested.emit(index))
            dots.addWidget(button)
            self.dots.append(button)
        grid.addLayout(dots, 2, 2)

    def render_state(self, trace: StepTrace, phase: int) -> None:
        entry = trace.guide[phase]
        self.title.setStyleSheet(f"color: {entry.accent}")
        title = f"{entry.code}  ·  {phase + 1}/4  ·  {entry.label.upper()}  ·  Paso {trace.snapshot.step}"
        self.title.setText(title)
        self.body.setText(entry.body_es)
        self.tip.setText(QFontMetrics(self.tip.font()).elidedText(entry.tip_es, Qt.TextElideMode.ElideRight, 386))
        self.tip.setToolTip(entry.tip_es)
        for index, dot in enumerate(self.dots):
            dot.setChecked(index == phase)

    def place(self, minimum_left: int = 0) -> None:
        self._minimum_left = minimum_left
        parent = self.parentWidget()
        point = self._preferred_position
        if point is None:
            point = QPoint((parent.width() - self.width()) // 2, parent.height() - self.height() - 64)
        self._move_clamped(point)

    def _move_clamped(self, point: QPoint) -> None:
        parent = self.parentWidget()
        x = max(self._minimum_left, point.x())
        self.move(max(0, min(parent.width() - self.width(), x)),
                  max(0, min(parent.height() - self.height(), point.y())))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.position().toPoint()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None:
            point = self.parentWidget().mapFromGlobal(event.globalPosition().toPoint())
            self._preferred_position = point - self._drag_offset
            self._move_clamped(self._preferred_position)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        self._drag_offset = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        event.accept()

    def keyPressEvent(self, event) -> None:
        movement = {
            Qt.Key.Key_Left: QPoint(-18, 0), Qt.Key.Key_Right: QPoint(18, 0),
            Qt.Key.Key_Up: QPoint(0, -18), Qt.Key.Key_Down: QPoint(0, 18),
        }.get(event.key())
        if movement is None:
            super().keyPressEvent(event)
        else:
            self._preferred_position = self.pos() + movement
            self._move_clamped(self._preferred_position)
            event.accept()


class BlockInspectorPopover(QFrame):
    def __init__(self, parent) -> None:
        super().__init__(parent, objectName="overlay")
        self.setAccessibleName("Inspector de bloque o señal")
        self.setFixedWidth(276)
        self.key: str | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 7, 10, 8)
        layout.setSpacing(4)
        heading = QHBoxLayout()
        self.title = QLabel(objectName="overlayTitle")
        self.close_button = QPushButton("×")
        self.close_button.setAccessibleName("Cerrar inspector")
        self.close_button.clicked.connect(self.dismiss)
        heading.addWidget(self.title, 1)
        heading.addWidget(self.close_button)
        self.description = QLabel()
        self.description.setWordWrap(True)
        self.live = QLabel(objectName="overlayTip")
        self.live.setWordWrap(True)
        layout.addLayout(heading)
        layout.addWidget(self.description)
        layout.addWidget(self.live)
        self.hide()

    def show_for(self, key: str, heading: str, description: str, live: str, global_anchor: QPoint) -> None:
        self.key = key
        self.title.setText(heading)
        self.description.setText(description)
        self.live.setText(live)
        self.adjustSize()
        self.place(global_anchor)
        self.show()
        self.raise_()

    def place(self, global_anchor: QPoint) -> None:
        parent = self.parentWidget()
        point = parent.mapFromGlobal(global_anchor)
        x = point.x() + 8
        if x + self.width() > parent.width():
            x = point.x() - self.width() - 8
        self.move(max(6, min(x, parent.width() - self.width() - 6)),
                  max(6, min(point.y(), parent.height() - self.height() - 65)))

    def dismiss(self) -> None:
        self.key = None
        self.hide()


class Toast(QFrame):
    undo_requested = Signal()

    def __init__(self, parent) -> None:
        super().__init__(parent, objectName="overlay")
        line = QHBoxLayout(self)
        line.setContentsMargins(10, 5, 7, 5)
        self.label = QLabel()
        self.label.setMaximumWidth(390)
        self.label.setWordWrap(True)
        self.undo = QPushButton("Deshacer")
        self.undo.clicked.connect(self.undo_requested.emit)
        line.addWidget(self.label)
        line.addWidget(self.undo)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.hide)
        self.hide()

    def post(self, message: str, undo: bool = False) -> None:
        self.label.setText(message)
        self.undo.setVisible(undo)
        self.adjustSize()
        self.place()
        self.show()
        self.raise_()
        self.timer.start(3600)

    def place(self) -> None:
        self.move(max(8, self.parentWidget().width() - self.width() - 13), 53)
