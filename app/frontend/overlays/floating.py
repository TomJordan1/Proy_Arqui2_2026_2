"""Tarjeta flotante sin marco que reutiliza el panel ya montado en el simulador."""
from collections.abc import Callable

from PySide6.QtCore import QEasingCurve, QPoint, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QSizeGrip, QVBoxLayout, QWidget,
)

from app.frontend.overlays.cards import _GripDots
from app.frontend.styles.theme import refresh_style

_COLLAPSED_H = 38
_MARGIN = 12


class FloatingPanel(QFrame):
    dismissed = Signal()

    def __init__(self, parent: QWidget, title: str, key_action=None,
                 sound: Callable[[str], None] = lambda _name: None):
        super().__init__(parent, objectName="overlay")
        self.setAccessibleName(title)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumWidth(430)
        self.resize(490, 480)
        self.hide()
        self.panel: QWidget | None = None
        self._sound = sound
        self._expanded_height = 480
        self._collapsed = False
        self._preferred_position: QPoint | None = None
        self._drag_offset: QPoint | None = None
        self._closing_anim = False

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(10, 6, 10, 6)
        self._layout.setSpacing(6)

        self._header = QWidget(self)
        self._header.setFixedHeight(26)
        self._header.setCursor(Qt.CursorShape.OpenHandCursor)
        bar = QHBoxLayout(self._header)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(6)
        bar.addWidget(_GripDots(self._header), 0, Qt.AlignmentFlag.AlignVCenter)
        self._icon_label = QLabel(self._header)
        self._icon_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._icon_label.hide()
        bar.addWidget(self._icon_label)
        self.title_label = QLabel(title, objectName="overlayTitle")
        self.title_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        bar.addWidget(self.title_label, 1)
        if key_action is not None:
            key = QPushButton("Clave")
            key.setCursor(Qt.CursorShape.PointingHandCursor)
            key.clicked.connect(key_action)
            bar.addWidget(key)
        self.toggle = QPushButton("▴")
        self.toggle.setAccessibleName("Contraer panel")
        self.toggle.setToolTip("Contraer")
        self.toggle.setFixedSize(24, 20)
        self.toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle.clicked.connect(self.toggle_content)
        bar.addWidget(self.toggle)
        self.close_button = QPushButton("×", objectName="closeGuide")
        self.close_button.setAccessibleName(f"Cerrar {title}")
        self.close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_button.setFixedSize(20, 18)
        self.close_button.clicked.connect(self.close)
        bar.addWidget(self.close_button)
        self._layout.addWidget(self._header)

        self._grip_row = QWidget(self)
        self._grip_row.setFixedHeight(10)
        grip_layout = QHBoxLayout(self._grip_row)
        grip_layout.setContentsMargins(0, 0, 0, 0)
        grip_layout.addStretch(1)
        self._grip = QSizeGrip(self)
        self._grip.setFixedSize(12, 10)
        grip_layout.addWidget(self._grip)
        self._layout.addWidget(self._grip_row)

        self._height_anim = QVariantAnimation(self, duration=180, easingCurve=QEasingCurve.Type.OutCubic)
        self._height_anim.valueChanged.connect(self._apply_height)
        self._height_anim.finished.connect(self._on_height_finished)

        self._slide_anim = QVariantAnimation(self, duration=160, easingCurve=QEasingCurve.Type.OutCubic)
        self._slide_anim.valueChanged.connect(lambda value: self.move(self.x(), int(value)))

    @staticmethod
    def isModal() -> bool:
        return False

    def setWindowIcon(self, icon: QIcon) -> None:
        if icon.isNull():
            self._icon_label.hide()
        else:
            self._icon_label.setPixmap(icon.pixmap(18, 18))
            self._icon_label.show()

    def _apply_height(self, value) -> None:
        height = int(value)
        self.setFixedHeight(height)
        self.clamp_to_parent()

    def _on_height_finished(self) -> None:
        if not self._collapsed:
            self.setMinimumHeight(180)
            self.setMaximumHeight(16777215)
            self.resize(self.width(), self._expanded_height)
        self.clamp_to_parent()

    def clamp_to_parent(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        max_w = max(self.minimumWidth(), parent.width() - 2 * _MARGIN)
        max_h = max(_COLLAPSED_H, parent.height() - 2 * _MARGIN)
        if self.width() > max_w:
            self.resize(max_w, self.height())
        if not self._collapsed and self.height() > max_h:
            self.resize(self.width(), max_h)
        target = self._preferred_position
        if target is None:
            target = QPoint(parent.width() - self.width() - _MARGIN, _MARGIN + 42)
        x = max(_MARGIN, min(parent.width() - self.width() - _MARGIN, target.x()))
        y = max(_MARGIN, min(parent.height() - self.height() - _MARGIN, target.y()))
        self.move(x, y)

    def attach(self, widget: QWidget) -> None:
        was_hidden = self.isHidden()
        if self.panel is not widget:
            self.panel = widget
            self._layout.insertWidget(1, widget, 1)
        self._collapsed = False
        self._height_anim.stop()
        self.setMinimumHeight(180)
        self.setMaximumHeight(16777215)
        self.panel.show()
        self._grip_row.show()
        self.toggle.setText("▴")
        self.toggle.setToolTip("Contraer")
        self.toggle.setAccessibleName("Contraer panel")
        self.resize(self.width(), self._expanded_height)
        self.clamp_to_parent()
        self.show()
        self.raise_()
        if was_hidden:
            self._sound("cardPop")
            end_y = self.y()
            self._slide_anim.stop()
            self._slide_anim.setStartValue(end_y + 12)
            self._slide_anim.setEndValue(end_y)
            self._slide_anim.start()

    def detach(self) -> QWidget | None:
        widget, self.panel = self.panel, None
        if widget is not None:
            self._layout.removeWidget(widget)
        return widget

    def expand(self) -> None:
        if self.panel is not None and (self._collapsed or self.panel.isHidden()):
            self._collapsed = False
            self.panel.show()
            self._grip_row.show()
            self.toggle.setText("▴")
            self.toggle.setToolTip("Contraer")
            self.toggle.setAccessibleName("Contraer panel")
            self._sound("uiClick")
            self._height_anim.stop()
            self._height_anim.setStartValue(self.height())
            self._height_anim.setEndValue(self._expanded_height)
            self._height_anim.start()

    def toggle_content(self) -> None:
        if self.panel is not None and not self._collapsed and not self.panel.isHidden():
            self._expanded_height = max(220, self.height())
            self._collapsed = True
            self.panel.hide()
            self._grip_row.hide()
            self.toggle.setText("▾")
            self.toggle.setToolTip("Expandir")
            self.toggle.setAccessibleName("Expandir panel")
            self._sound("uiClick")
            self._height_anim.stop()
            self._height_anim.setStartValue(self.height())
            self._height_anim.setEndValue(_COLLAPSED_H)
            self._height_anim.start()
        else:
            self.expand()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.close()
            event.accept()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._header.geometry().contains(event.position().toPoint()):
            self._drag_offset = event.position().toPoint()
            self._header.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.setProperty("dragging", True)
            refresh_style(self)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and self.parentWidget() is not None:
            point = self.parentWidget().mapFromGlobal(event.globalPosition().toPoint())
            self._preferred_position = point - self._drag_offset
            self.clamp_to_parent()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._drag_offset is not None:
            self._drag_offset = None
            self._header.setCursor(Qt.CursorShape.OpenHandCursor)
            self.setProperty("dragging", False)
            refresh_style(self)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def closeEvent(self, event) -> None:
        self._height_anim.stop()
        self._slide_anim.stop()
        if not self._collapsed and self.panel is not None and not self.panel.isHidden():
            self._expanded_height = max(220, self.height())
        if self.isVisible():
            self._sound("cardPop")
        self.hide()
        self.dismissed.emit()
        event.accept()
