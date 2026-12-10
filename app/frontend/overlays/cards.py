"""Capas flotantes que no participan en el layout de la ventana."""
from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from app.backend.contracts import StepTrace
from app.frontend.styles.theme import refresh_style

_ACCENT_STYLES = {
    "#38BDF8": ("rgba(56, 189, 248, 45)", "rgba(56, 189, 248, 110)", "#7DD3FC"),
    "#FB7185": ("rgba(251, 113, 133, 45)", "rgba(251, 113, 133, 110)", "#FDA4AF"),
    "#34D399": ("rgba(52, 211, 153, 45)", "rgba(52, 211, 153, 110)", "#6EE7B7"),
    "#FBBF24": ("rgba(251, 191, 36, 45)", "rgba(251, 191, 36, 110)", "#FCD34D"),
}


class _GripDots(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(10, 26)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#64748B"))
        for row in (5, 13, 21):
            for col in (2, 7):
                painter.drawEllipse(QPoint(col, row), 1.3, 1.3)


def _apply_shadow(widget: QWidget) -> None:
    # Sombra/borde resuelto por QSS en #overlay para evitar blur gaussiano por CPU en cada repintado.
    pass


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
        _apply_shadow(self)
        self.hide()
        self._preferred_position: QPoint | None = None
        self._minimum_left = 0
        self._drag_offset: QPoint | None = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(10, 6, 9, 6)
        outer.setSpacing(8)
        outer.addWidget(_GripDots(self), 0, Qt.AlignmentFlag.AlignVCenter)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setVerticalSpacing(1)
        grid.setHorizontalSpacing(6)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(6)
        self.title = QLabel(objectName="overlayTitle")
        self.title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.asm = QLabel(objectName="overlayAsm")
        self.asm.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.step_badge = QLabel(objectName="overlayStep")
        self.step_badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        header.addWidget(self.title)
        header.addWidget(self.asm, 1)
        header.addWidget(self.step_badge)

        self.body = QLabel()
        self.body.setWordWrap(True)
        self.body.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.tip = QLabel(objectName="overlayTip")
        self.tip.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.tip.setMinimumWidth(0)

        grid.addLayout(header, 0, 0)
        grid.addWidget(self.body, 1, 0)
        grid.addWidget(self.tip, 2, 0)
        grid.setColumnStretch(0, 1)

        close = QPushButton("×", objectName="closeGuide")
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.setAccessibleName("Cerrar guía")
        close.setFixedSize(20, 18)
        close.clicked.connect(self.dismissed.emit)
        grid.addWidget(close, 0, 1, Qt.AlignmentFlag.AlignRight)

        arrows = QHBoxLayout()
        arrows.setSpacing(4)
        for text, name, signal in (("‹", "Fase anterior", self.back_requested), ("›", "Siguiente fase", self.step_requested)):
            button = QPushButton(text)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setAccessibleName(name)
            button.setFixedSize(22, 20)
            button.clicked.connect(signal.emit)
            arrows.addWidget(button)
        grid.addLayout(arrows, 1, 1, Qt.AlignmentFlag.AlignRight)

        dots = QHBoxLayout()
        dots.setSpacing(4)
        self.dots = []
        for index, code in enumerate(("IF", "ID", "EX", "WB")):
            button = QPushButton("")
            button.setAccessibleName(f"Inspeccionar fase {code}")
            button.setToolTip(f"Ir a fase {index + 1} ({code})")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda checked=False, index=index: self.phase_requested.emit(index))
            dots.addWidget(button)
            self.dots.append(button)
        grid.addLayout(dots, 2, 1, Qt.AlignmentFlag.AlignRight)
        self._last_phase = -1
        outer.addLayout(grid, 1)

    def render_state(self, trace: StepTrace, phase: int) -> None:
        entry = trace.guide[phase]
        self.title.setText(f"{entry.code}: {entry.label.upper()}")
        self.asm.setText(QFontMetrics(self.asm.font()).elidedText(trace.instruction.assembly, Qt.TextElideMode.ElideRight, 130))
        self.step_badge.setText(f"Paso {trace.snapshot.step}")
        self.body.setText(entry.body_es)
        self.tip.setText(QFontMetrics(self.tip.font()).elidedText(entry.tip_es, Qt.TextElideMode.ElideRight, 370))
        self.tip.setToolTip(entry.tip_es)
        if phase != self._last_phase:
            self._last_phase = phase
            bg, border, fg = _ACCENT_STYLES.get(entry.accent.upper(), ("rgba(56,189,248,45)", "rgba(56,189,248,110)", entry.accent))
            self.title.setStyleSheet(
                f"background: {bg}; border: 1px solid {border}; border-radius: 4px; "
                f"padding: 1px 5px; color: {fg}; font-family: 'Consolas'; font-size: 9.5px; font-weight: 800;"
            )
            for index, dot in enumerate(self.dots):
                active = index == phase
                dot.setChecked(active)
                if active:
                    dot.setFixedSize(16, 6)
                    dot.setStyleSheet(
                        "QPushButton { background: #38BDF8; border: none; border-radius: 3px; padding: 0px; }"
                        "QPushButton:hover { background: #7DD3FC; }"
                    )
                elif index < phase:
                    dot.setFixedSize(7, 7)
                    dot.setStyleSheet(
                        "QPushButton { background: #0369A1; border: none; border-radius: 3px; padding: 0px; }"
                        "QPushButton:hover { background: #38BDF8; }"
                    )
                else:
                    dot.setFixedSize(7, 7)
                    dot.setStyleSheet(
                        "QPushButton { background: #334155; border: none; border-radius: 3px; padding: 0px; }"
                        "QPushButton:hover { background: #64748B; }"
                    )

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
            self.setProperty("dragging", True)
            refresh_style(self)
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
        self.setProperty("dragging", False)
        refresh_style(self)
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
        _apply_shadow(self)
        self.key: str | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 9)
        layout.setSpacing(5)
        heading = QHBoxLayout()
        self.title = QLabel(objectName="overlayTitle")
        self.close_button = QPushButton("×", objectName="closeGuide")
        self.close_button.setFixedSize(20, 18)
        self.close_button.setAccessibleName("Cerrar inspector")
        self.close_button.clicked.connect(self.dismiss)
        heading.addWidget(self.title, 1)
        heading.addWidget(self.close_button)
        layout.addLayout(heading)

        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet("background: #1E293B;")
        layout.addWidget(divider)

        self.description = QLabel()
        self.description.setWordWrap(True)
        self.description.setStyleSheet("color: #CBD5E1; font-size: 11px;")
        self.live = QLabel(objectName="inspLiveBox")
        self.live.setWordWrap(True)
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
        _apply_shadow(self)
        line = QHBoxLayout(self)
        line.setContentsMargins(11, 6, 8, 6)
        line.setSpacing(8)
        self.label = QLabel()
        self.label.setTextFormat(Qt.TextFormat.PlainText)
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
