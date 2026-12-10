"""Una ventana auxiliar reutiliza el panel que ya está montado en el simulador."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QPushButton, QVBoxLayout, QWidget


class FloatingPanel(QDialog):
    dismissed = Signal()

    def __init__(self, parent: QWidget, title: str, key_action=None):
        super().__init__(parent, Qt.WindowType.Tool | Qt.WindowType.WindowCloseButtonHint)
        self.setWindowTitle(title)
        self.setObjectName("tikuFloating")
        self.setMinimumWidth(430)
        self.resize(490, 480)
        self.panel: QWidget | None = None
        self._expanded_height = self.height()
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(8, 6, 8, 8)
        bar = QHBoxLayout()
        if key_action is not None:
            key = QPushButton("Clave")
            key.clicked.connect(key_action)
            bar.addWidget(key)
        bar.addStretch()
        self.toggle = QPushButton("Contraer")
        self.toggle.clicked.connect(self.toggle_content)
        bar.addWidget(self.toggle)
        self._layout.addLayout(bar)

    def attach(self, widget: QWidget) -> None:
        if self.panel is not widget:
            self.panel = widget
            self._layout.addWidget(widget, 1)
        self.expand()
        self.show()
        self.raise_()

    def detach(self) -> QWidget | None:
        widget, self.panel = self.panel, None
        if widget is not None:
            self._layout.removeWidget(widget)
        return widget

    def expand(self) -> None:
        if self.panel is not None and self.panel.isHidden():
            self.panel.show()
            self.toggle.setText("Contraer")
            if self.height() < self._expanded_height:
                self.resize(self.width(), self._expanded_height)

    def toggle_content(self) -> None:
        if self.panel is not None and not self.panel.isHidden():
            self._expanded_height = self.height()
            self.panel.hide()
            self.toggle.setText("Expandir")
            self.adjustSize()
        else:
            self.expand()

    def reject(self) -> None:
        self.close()

    def closeEvent(self, event) -> None:
        self.dismissed.emit()
        event.accept()
