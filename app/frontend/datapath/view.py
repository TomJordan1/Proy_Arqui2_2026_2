"""Diagrama interactivo RV32I y consulta de bloques y señales."""
from collections.abc import Callable
from dataclasses import dataclass
from math import hypot

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (
    QGraphicsPathItem, QGraphicsPolygonItem, QGraphicsRectItem, QGraphicsScene,
    QGraphicsSimpleTextItem, QGraphicsView,
)

from app.backend.contracts import BlockId, ControlSignals, StepTrace
from app.frontend.datapath.geometry import HEIGHT, NODES, STAGES, WIDTH, WIRES
from app.frontend.datapath.packets import PacketAnimator

_BLOCK_DESCRIPTIONS = {
    BlockId.MUXPC: "Selecciona PC + 4 o la dirección de una bifurcación o salto tomado.",
    BlockId.PC: "Contador de programa. Señala la instrucción en curso hasta Escritura y PC.",
    BlockId.IMEM: "Lee la palabra de 32 bits en la dirección indicada por el PC.",
    BlockId.CONTROL: "Interpreta opcode y campos de función y activa las señales de la instrucción.",
    BlockId.REGFILE: "Almacena x0 a x31, lee operandos y recibe resultados. x0 conserva el cero.",
    BlockId.ALU: "Calcula resultados enteros, comparaciones y direcciones efectivas de memoria.",
    BlockId.DMEM: "Lee o escribe cuatro bytes alineados en orden little-endian dentro de 0x1000–0x13FF.",
    BlockId.MUXWB: "Escoge entre resultado de la ALU, enlace PC + 4 o dato leído de memoria.",
}
_LEDS = {
    "RegW": ("reg_write", "#38BDF8", "Solicitud de escritura en el banco. x0 descarta cualquier escritura."),
    "MemR": ("mem_read", "#FBBF24", "Habilitación de lectura de una palabra en memoria de datos."),
    "MemW": ("mem_write", "#FB923C", "Habilitación de escritura de una palabra en memoria de datos."),
    "Br/J": ("branch_jump", "#34D399", "Selección de un destino de control. Se activa cuando se toma el salto."),
}
_IDLE = {
    BlockId.MUXPC: ("PC + 4", ""),
    BlockId.PC: ("0x0000", "Secuencial +4"),
    BlockId.IMEM: ("Instrucción", "Palabra · 32 bits"),
    BlockId.CONTROL: ("Decodificador · En espera", ""),
    BlockId.REGFILE: ("rs1: —    rs2: —", "x0 = 0 cableado"),
    BlockId.ALU: ("En espera", ""),
    BlockId.DMEM: ("Inactiva", "Little-endian 4 B"),
    BlockId.MUXWB: ("Dato", ""),
}


def _font(size: int, mono: bool = False, bold: bool = False) -> QFont:
    font = QFont("Consolas" if mono else "Segoe UI")
    font.setPixelSize(size)
    font.setBold(bold)
    return font


def _center(item: QGraphicsSimpleTextItem, center_x: float, top: float) -> None:
    item.setPos(center_x - item.boundingRect().width() / 2, top)


@dataclass
class WireItems:
    line: QGraphicsPathItem
    glow: QGraphicsPathItem
    arrow: QGraphicsPolygonItem
    label: QGraphicsSimpleTextItem


@dataclass
class BlockItems:
    shape: QGraphicsPathItem
    primary: QGraphicsSimpleTextItem
    secondary: QGraphicsSimpleTextItem


class DatapathView(QGraphicsView):
    inspect_requested = Signal(str, QPoint)
    zoom_changed = Signal(int)
    panned = Signal()

    def __init__(self, sound: Callable[[str], None], parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("datapath")
        self.setAccessibleName("Camino de datos RV32I")
        self.setAccessibleDescription("Usa flechas para seleccionar un bloque o señal y Enter para abrir el inspector. "
                                      "Mantén Ctrl con las flechas para desplazar el plano ampliado.")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.MinimalViewportUpdate)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.NoAnchor)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.NoAnchor)
        self.setMinimumHeight(178)
        self.diagram_rect = QRectF(0, 0, WIDTH, HEIGHT)
        scene = QGraphicsScene(self)
        scene.setSceneRect(self.diagram_rect)
        scene.setBackgroundBrush(QColor("#0B1220"))
        self.setScene(scene)
        self.zoom = 100
        self.center = self.diagram_rect.center()
        self.press: QPoint | None = None
        self.last_pan: QPoint | None = None
        self._dragged = False
        self.trace: StepTrace | None = None
        self.phase = -1
        self.pc = 0
        self.selected: str | None = None
        self._active: set[BlockId] = set()
        self._wires: dict[str, WireItems] = {}
        self._blocks: dict[BlockId, BlockItems] = {}
        self._leds: dict[str, tuple[QGraphicsRectItem, QGraphicsSimpleTextItem]] = {}
        self._stage_items: list[QGraphicsPathItem] = []
        self._pulses: dict[BlockId, QTimer] = {}
        self._create_scene(scene)
        self.animator = PacketAnimator(scene, {key: items.line.path() for key, items in self._wires.items()},
                                       sound, self._pulse, self)
        self.render_state(None, -1, 0, 0)

    def _create_scene(self, scene: QGraphicsScene) -> None:
        for step in (12, 48):
            pen = QPen(QColor(56, 189, 248, 22 if step == 12 else 30), 0.55)
            for x in range(0, WIDTH + 1, step):
                scene.addLine(x, 0, x, HEIGHT, pen)
            for y in range(0, HEIGHT + 1, step):
                scene.addLine(0, y, WIDTH, y, pen)
        for rect, name in STAGES:
            area = QPainterPath()
            area.addRoundedRect(QRectF(*rect), 10, 10)
            self._stage_items.append(scene.addPath(area, QPen(QColor("#27364D")), QColor(30, 41, 59, 82)))
            label = scene.addSimpleText(name, _font(10, bold=True))
            label.setBrush(QColor("#9AACC6"))
            _center(label, rect[0] + rect[2] / 2, 10)
        for key, wire in WIRES.items():
            path = QPainterPath(QPointF(*wire.points[0]))
            for point in wire.points[1:]:
                path.lineTo(QPointF(*point))
            shadow = scene.addPath(path)
            line = scene.addPath(path)
            tip = QPointF(*wire.points[-1])
            prev = QPointF(*wire.points[-2])
            direction = tip - prev
            direction /= hypot(direction.x(), direction.y())
            normal = QPointF(-direction.y(), direction.x())
            arrow = scene.addPolygon(QPolygonF((tip, tip - direction * 7 + normal * 3.5,
                                               tip - direction * 7 - normal * 3.5)))
            arrow.setPen(QPen(Qt.PenStyle.NoPen))
            label = scene.addSimpleText(wire.label, _font(9, mono=True, bold=True))
            _center(label, *wire.text_anchor)
            self._wires[key] = WireItems(line, shadow, arrow, label)
        for key, node in NODES.items():
            x, y, w, h = node.rect
            border = QPainterPath()
            if node.polygon:
                border.addPolygon(QPolygonF([QPointF(*point) for point in node.polygon]))
                border.closeSubpath()
            else:
                border.addRoundedRect(QRectF(*node.rect), 8, 8)
            shape = scene.addPath(border, QPen(QColor(node.accent), 1.4), QColor(node.fill))
            shape.setZValue(2)
            shape.setData(0, key.value)
            shape.setToolTip(f"{node.name}\n{_BLOCK_DESCRIPTIONS[key]}")
            title = QGraphicsSimpleTextItem(node.name, shape)
            title.setFont(_font(12 if key != BlockId.MUXPC else 10, bold=True))
            title.setBrush(QColor("#E3EDF9"))
            _center(title, x + w / 2 + (7 if key == BlockId.ALU else 0),
                    y + (27 if key == BlockId.ALU else 23 if key == BlockId.MUXWB else 0 if key == BlockId.MUXPC else 8))
            result = QGraphicsSimpleTextItem(shape)
            result.setFont(_font(11 if key != BlockId.MUXPC else 9, mono=True, bold=True))
            extra = QGraphicsSimpleTextItem(shape)
            extra.setFont(_font(10, mono=True))
            extra.setBrush(QColor("#B0C1D9"))
            self._blocks[key] = BlockItems(shape, result, extra)
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(lambda key=key: self._style_block(key))
            self._pulses[key] = timer
        control = self._blocks[BlockId.CONTROL].shape
        for i, (key, (_, _, desc)) in enumerate(_LEDS.items()):
            x = 277 + i * 44
            item = QGraphicsRectItem(QRectF(x, 104, 40, 21), control)
            item.setData(0, key)
            item.setToolTip(f"{key} · {desc}")
            item.setZValue(1)
            text = QGraphicsSimpleTextItem(key, item)
            text.setFont(_font(9, mono=True, bold=True))
            _center(text, x + 20, 108)
            self._leds[key] = item, text

    def render_state(self, trace: StepTrace | None, phase: int, pc: int, packet_ms: int) -> None:
        new_phase = trace is not self.trace or phase != self.phase
        self.trace, self.phase, self.pc = trace, phase, pc
        phase_trace = trace.phases[phase] if trace is not None and phase >= 0 else None
        self._active = set(phase_trace.active_blocks) if phase_trace else set()
        active_wires = set(phase_trace.active_buses) if phase_trace else set()
        for index, item in enumerate(self._stage_items):
            color = QColor("#375B83" if index == phase else "#27364D")
            item.setPen(QPen(color, 1.5))
        for key, items in self._wires.items():
            wire = WIRES[key]
            active = key in active_wires
            color = QColor(wire.color if active else "#546780")
            glow = QColor(wire.color)
            glow.setAlpha(58)
            items.glow.setPen(QPen(glow, 7) if active else QPen(Qt.PenStyle.NoPen))
            pen = QPen(color, 3.2 if active else 1.8)
            if wire.dashed:
                pen.setDashPattern([2.0, 2.0])
            items.line.setPen(pen)
            items.arrow.setBrush(color)
            items.label.setBrush(QColor("#E2E8F0" if active else "#8D9EB6"))

        values = dict(_IDLE)
        values[BlockId.PC] = (f"0x{pc:04X}", "Secuencial +4")
        signals = trace.signals if trace else ControlSignals()
        if trace:
            access = trace.mem_access
            branch = signals.branch_jump
            regs = trace.reg_change
            delta = (f"x{regs[0]}: 0x{regs[1]:X} → 0x{regs[2]:X}" if regs else
                     "x0 descartado" if trace.x0_discarded else "Sin escritura rd")
            values.update({
                BlockId.MUXPC: ("SALTO" if branch else "PC + 4", ""),
                BlockId.PC: (f"0x{pc:04X}", "Salto tomado" if branch else "Secuencial +4"),
                BlockId.IMEM: (trace.instruction.assembly, f"0x{trace.instruction.word:08X}"),
                BlockId.CONTROL: (trace.component_notes[BlockId.CONTROL].split(" · RegW")[0], ""),
                BlockId.REGFILE: (trace.component_notes[BlockId.REGFILE].split(".")[0], delta),
                BlockId.ALU: (trace.instruction.assembly.split()[0].upper(),
                              f"0x{trace.alu_result:X}" if trace.alu_result is not None else ""),
                BlockId.DMEM: (f"Dir 0x{access.address:04X}", f"{'Escribe' if access.write else 'Lee'} 4 B")
                if access else _IDLE[BlockId.DMEM],
                BlockId.MUXWB: ("DMEM" if signals.mem_read else "PC + 4"
                               if trace.alu_operation in ("JAL", "JALR") else "ALU"
                               if signals.reg_write else "—", ""),
            })
        for key, (main, extra) in values.items():
            self._set_block_text(key, main, extra)
            self._style_block(key)
        for key, (box, name) in self._leds.items():
            field, accent, _ = _LEDS[key]
            on = getattr(signals, field)
            box.setBrush(QColor("#203248" if on else "#172236"))
            box.setPen(QPen(QColor(accent if on else "#516077"), 2 if self.selected == key else 1))
            name.setBrush(QColor(accent if on else "#B1BFD1"))
        if new_phase:
            self.animator.stop()
            if phase_trace and packet_ms:
                self.animator.play(phase_trace.packets, packet_ms)

    def replay_current(self, duration: int) -> None:
        if self.trace and 0 <= self.phase < 4:
            self.animator.play(self.trace.phases[self.phase].packets, duration)

    def _set_block_text(self, key: BlockId, main: str, extra: str) -> None:
        items = self._blocks[key]
        x, y, w, _ = NODES[key].rect
        center = x + w / 2 + (9 if key == BlockId.ALU else 0)
        top = y + (43 if key == BlockId.ALU else 43 if key == BlockId.MUXWB else 14 if key == BlockId.MUXPC else 28)
        for index, (item, text) in enumerate(((items.primary, main), (items.secondary, extra))):
            item.setText(QFontMetricsF(item.font()).elidedText(text, Qt.TextElideMode.ElideRight, w - 15))
            _center(item, center, top + 16 * index)
        accent = "#34D399" if key == BlockId.PC and self.phase == 3 else NODES[key].accent
        items.primary.setBrush(QColor(accent).lighter(130))

    def _style_block(self, key: BlockId) -> None:
        shape = self._blocks[key].shape
        highlighted = self.selected == key or key in self._active
        width = 2.5 if highlighted else 1.35
        color = QColor(NODES[key].accent)
        if self._pulses[key].isActive():
            width = 4
            color = color.lighter(150)
        elif self.trace and not highlighted:
            color = color.darker(149)
        shape.setPen(QPen(color, width))

    def _pulse(self, key: BlockId) -> None:
        self._pulses[key].start(125)
        self._style_block(key)

    def details(self, key: str) -> tuple[str, str, str]:
        if key in _LEDS:
            flag, _, description = _LEDS[key]
            is_on = self.trace is not None and getattr(self.trace.signals, flag)
            return key, description, "ACTIVA (1)" if is_on else "INACTIVA (0)"
        block = BlockId(key)
        note = self.trace.component_notes[block] if self.trace else _IDLE[block][0]
        if block == BlockId.PC:
            note = f"PC visible: 0x{self.pc:04X}"
        return NODES[block].name, _BLOCK_DESCRIPTIONS[block], note

    def anchor(self, key: str) -> QPoint:
        item = self._leds[key][0] if key in self._leds else self._blocks[BlockId(key)].shape
        border = item.sceneBoundingRect()
        return self.viewport().mapToGlobal(self.mapFromScene(border.topRight()))

    def _apply_transform(self) -> None:
        if not self.viewport().width() or not self.viewport().height():
            return
        self.resetTransform()
        self.fitInView(self.diagram_rect.adjusted(-7, -3, 7, 3), Qt.AspectRatioMode.KeepAspectRatio)
        factor = self.zoom / 100
        self.scale(factor, factor)
        self.centerOn(self.center)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply_transform()

    def set_zoom(self, zoom: int, anchor: QPoint | None = None) -> None:
        old_position = self.mapToScene(anchor) if anchor is not None else None
        self.zoom = max(100, min(260, zoom))
        if self.zoom == 100:
            self.center = self.diagram_rect.center()
        self._apply_transform()
        if self.zoom > 100 and old_position is not None:
            self._set_center(self.center + old_position - self.mapToScene(anchor))
        self.zoom_changed.emit(self.zoom)
        self.panned.emit()

    def _set_center(self, point: QPointF) -> None:
        self.center = QPointF(max(0, min(WIDTH, point.x())), max(0, min(HEIGHT, point.y())))
        self.centerOn(self.center)

    def wheelEvent(self, event) -> None:
        change = 20 if event.angleDelta().y() > 0 else -20
        if event.angleDelta().y():
            self.set_zoom(self.zoom + change, event.position().toPoint())
        event.accept()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.press = self.last_pan = event.position().toPoint()
            self._dragged = False
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self.press is not None:
            point = event.position().toPoint()
            if self._dragged or (point - self.press).manhattanLength() >= 4:
                self._dragged = True
                self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
                self._set_center(self.center + self.mapToScene(self.last_pan) - self.mapToScene(point))
                self.last_pan = point
                self.panned.emit()
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self.press is None:
            super().mouseReleaseEvent(event)
            return
        found = self.itemAt(event.position().toPoint())
        if not self._dragged:
            while found is not None and found.data(0) is None:
                found = found.parentItem()
            if found is not None:
                self._select(found.data(0))
                self.inspect_requested.emit(self.selected, self.anchor(self.selected))
        self.press = self.last_pan = None
        self.viewport().unsetCursor()
        event.accept()

    def _select(self, key: str) -> None:
        self.selected = key
        self.render_state(self.trace, self.phase, self.pc, 0)

    def keyPressEvent(self, event) -> None:
        keys = (*[key.value for key in NODES], *_LEDS)
        directions = {
            Qt.Key.Key_Left: QPointF(-56, 0), Qt.Key.Key_Right: QPointF(56, 0),
            Qt.Key.Key_Up: QPointF(0, -36), Qt.Key.Key_Down: QPointF(0, 36),
        }
        if event.key() in directions and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if self.zoom > 100:
                self._set_center(self.center + directions[event.key()])
                self.panned.emit()
            event.accept()
        elif event.key() in directions:
            delta = -1 if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Up) else 1
            current = keys.index(self.selected) if self.selected in keys else (-1 if delta > 0 else 0)
            self._select(keys[(current + delta) % len(keys)])
            point = self.mapToScene(self.viewport().mapFromGlobal(self.anchor(self.selected)))
            self.ensureVisible(QRectF(point, point), 30, 30)
            event.accept()
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            if self.selected is None:
                self._select(BlockId.PC.value)
            self.inspect_requested.emit(self.selected, self.anchor(self.selected))
            event.accept()
        else:
            super().keyPressEvent(event)
