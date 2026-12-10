"""Diagrama interactivo RV32I y consulta de bloques y señales."""
from collections.abc import Callable
from dataclasses import dataclass
from math import hypot

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPainterPathStroker, QPen, QPolygonF
from PySide6.QtWidgets import (
    QGraphicsEllipseItem, QGraphicsPathItem, QGraphicsPolygonItem, QGraphicsScene,
    QGraphicsSimpleTextItem, QGraphicsView,
)

from app.backend.contracts import BlockId, ControlSignals, StepTrace
from app.frontend.datapath.geometry import ENDPOINTS, HEIGHT, NODES, STAGES, WIDTH, WIRES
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
    BlockId.IMEM: ("0x0000 – 0x03FF", "32-bit RV32I"),
    BlockId.CONTROL: ("Decodificador · En espera", ""),
    BlockId.REGFILE: ("x0 – x31 (32 bits)", "x0 = 0 cableado"),
    BlockId.ALU: ("—", ""),
    BlockId.DMEM: ("0x1000–0x13FF", "Little-endian 4B"),
    BlockId.MUXWB: ("ALU/MEM", ""),
}


def _font(size: int, mono: bool = False, bold: bool = False) -> QFont:
    font = QFont("Consolas" if mono else "Segoe UI")
    font.setPixelSize(size)
    font.setBold(bold)
    return font


def _center(item: QGraphicsSimpleTextItem, center_x: float, top: float) -> None:
    item.setPos(center_x - item.boundingRect().width() / 2, top)


def _wire_geometry(points: list[QPointF]) -> tuple[QPainterPath, QPolygonF]:
    tip, prev = points[-1], points[-2]
    direction = tip - prev
    direction /= hypot(direction.x(), direction.y())
    normal = QPointF(-direction.y(), direction.x())
    path = QPainterPath(points[0])
    for point in points[1:-1]:
        path.lineTo(point)
    path.lineTo(tip - direction * 6)
    return path, QPolygonF((tip, tip - direction * 8 + normal * 3.8, tip - direction * 8 - normal * 3.8))


def _route(points: tuple, start: QPointF, end: QPointF) -> list[QPointF] | None:
    original = [QPointF(*point) for point in points]
    anchors = original.copy()
    anchors[0] = original[0] + start
    anchors[-1] = original[-1] + end
    routed = [anchors[0]]
    for p, q, a, b in zip(original, original[1:], anchors, anchors[1:]):
        horizontal = p.y() == q.y()
        forward = ((q.x() - p.x()) * (b.x() - a.x()) if horizontal
                   else (q.y() - p.y()) * (b.y() - a.y()))
        if forward <= 0:
            return None
        if a.x() != b.x() and a.y() != b.y():
            if horizontal:
                center = (a.x() + b.x()) / 2
                elbows = (QPointF(center, a.y()), QPointF(center, b.y()))
            else:
                center = (a.y() + b.y()) / 2
                elbows = (QPointF(a.x(), center), QPointF(b.x(), center))
            routed.extend(elbows)
        routed.append(b)
    if (routed[-1] - routed[-2]).manhattanLength() < 8:
        return None
    return routed


@dataclass
class WireItems:
    line: QGraphicsPathItem
    glow: QGraphicsPathItem
    arrow: QGraphicsPolygonItem
    label: QGraphicsSimpleTextItem


_NO_PEN = QPen(Qt.PenStyle.NoPen)
_SELECTED_PEN = QPen(QColor("#FBBF24"), 2.8)
_PULSE_PENS = tuple(
    QPen(QColor("#38BDF8").lighter(round(105 + 45 * (i / 15.0))), 2.4 + 2.2 * (i / 15.0))
    for i in range(16)
)
_BLOCK_STYLES = {
    key: (
        QPen(QColor(node.accent), 2.4),
        QPen(QColor(node.accent).lighter(120), 2.4),
        QPen(QColor("#657892"), 1.5),
        QColor(node.fill),
        QColor(QColor(node.fill).red(), QColor(node.fill).green(), QColor(node.fill).blue(), 110),
        QColor(node.accent).lighter(130),
        QColor(node.accent).lighter(110),
    )
    for key, node in NODES.items()
}
_TITLE_ACTIVE = QColor("#E2E8F0")
_TITLE_DIM = QColor("#B8C7DC")
_EXTRA_ACTIVE = QColor("#94A3B8")
_EXTRA_DIM = QColor("#A6B7CE")
_PC_WB_ACTIVE = QColor("#34D399").lighter(130)


@dataclass
class BlockItems:
    shape: QGraphicsPathItem
    title: QGraphicsSimpleTextItem
    primary: QGraphicsSimpleTextItem
    secondary: QGraphicsSimpleTextItem


@dataclass
class LedItems:
    box: QGraphicsPathItem
    halo: QGraphicsEllipseItem
    dot: QGraphicsEllipseItem
    text: QGraphicsSimpleTextItem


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
        self.setMouseTracking(True)
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.SmartViewportUpdate)
        self.setCacheMode(QGraphicsView.CacheModeFlag.CacheBackground)
        self.setOptimizationFlag(QGraphicsView.OptimizationFlag.DontSavePainterState, True)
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
        self.phase = -2
        self.pc = -1
        self.waiting: int | None = None
        self.selected: str | None = None
        self._hovered: str | None = None
        self._cursor_shape: Qt.CursorShape | None = None
        self._active: set[BlockId] = set()
        self._active_wires: set[str] = set()
        self._block_texts: dict[BlockId, tuple[str, str, bool]] = {}
        self._flow_offset = 0.0
        self._flow_timer = QTimer(self, interval=45, timerType=Qt.TimerType.CoarseTimer)
        self._flow_timer.timeout.connect(self._advance_flow)
        self._wires: dict[str, WireItems] = {}
        self._routes = scene.addPath(QPainterPath(), QPen(QColor("#FDE68A"), 4))
        self._routes.setZValue(1.5)
        self._highlighted_route: str | None = None
        self._blocks: dict[BlockId, BlockItems] = {}
        self._leds: dict[str, LedItems] = {}
        self._led_styles: dict[str, tuple[bool, bool, bool]] = {}
        self._stage_items: list[QGraphicsPathItem] = []
        self._stage_labels: list[QGraphicsSimpleTextItem] = []
        self._pulse_strength: dict[BlockId, float] = {k: 0.0 for k in NODES}
        self._block_dimmed: dict[BlockId, bool | None] = {k: None for k in NODES}
        self._pulse_anims: dict[BlockId, QVariantAnimation] = {}
        self._create_scene(scene)
        self.animator = PacketAnimator(scene, {key: items.line.path() for key, items in self._wires.items()},
                                       sound, self._pulse, self)
        self.animator.animation.finished.connect(self._flow_timer.stop)
        self.render_state(None, -1, 0, 0)

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        painter.fillRect(rect, QColor("#0B1220"))
        left = max(0, int(rect.left()) // 16 * 16)
        right = min(WIDTH, int(rect.right()) + 1)
        top = max(0, int(rect.top()) // 16 * 16)
        bottom = min(HEIGHT, int(rect.bottom()) + 1)
        minor = QPen(QColor(56, 189, 248, 15), 0.7)
        major = QPen(QColor(56, 189, 248, 31), 0.7)
        for x in range(left, right + 1, 16):
            painter.setPen(major if x % 80 == 0 else minor)
            painter.drawLine(x, top, x, bottom)
        for y in range(top, bottom + 1, 16):
            painter.setPen(major if y % 80 == 0 else minor)
            painter.drawLine(left, y, right, y)

    def _create_scene(self, scene: QGraphicsScene) -> None:
        for rect, name in STAGES:
            area = QPainterPath()
            area.addRoundedRect(QRectF(*rect), 10, 10)
            self._stage_items.append(scene.addPath(area, QPen(QColor(51, 65, 85, 115)), QColor(30, 41, 59, 72)))
            label = scene.addSimpleText(name, _font(9.5, bold=True))
            label.setBrush(QColor("#64748B"))
            _center(label, rect[0] + rect[2] / 2, 11)
            self._stage_labels.append(label)
        for key, wire in WIRES.items():
            path, arrow_shape = _wire_geometry([QPointF(*point) for point in wire.points])
            shadow = scene.addPath(path)
            line = scene.addPath(path)
            arrow = scene.addPolygon(arrow_shape)
            arrow.setPen(QPen(Qt.PenStyle.NoPen))
            arrow.setZValue(1)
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
                border.addRoundedRect(QRectF(*node.rect), 9, 9)
            shape = scene.addPath(border, QPen(QColor(node.accent), 1.8), QColor(node.fill))
            shape.setZValue(2)
            shape.setData(0, key.value)
            shape.setToolTip(f"{node.name}\n{_BLOCK_DESCRIPTIONS[key]}")
            title = QGraphicsSimpleTextItem(node.name, shape)
            title.setFont(_font(11 if key != BlockId.MUXPC else 9, bold=True))
            title.setBrush(QColor("#E2E8F0"))
            _center(title, x + w / 2 + (7 if key == BlockId.ALU else 0),
                    y + (27 if key == BlockId.ALU else 23 if key == BlockId.MUXWB else 2 if key == BlockId.MUXPC else 8))
            result = QGraphicsSimpleTextItem(shape)
            result.setFont(_font(11 if key != BlockId.MUXPC else 9, mono=True, bold=True))
            extra = QGraphicsSimpleTextItem(shape)
            extra.setFont(_font(9.5, mono=True))
            extra.setBrush(_EXTRA_ACTIVE)
            self._blocks[key] = BlockItems(shape, title, result, extra)

            anim = QVariantAnimation(self)
            anim.setDuration(440)
            anim.setStartValue(1.0)
            anim.setEndValue(0.0)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            anim.valueChanged.connect(lambda val, k=key: self._on_pulse(k, float(val)))
            self._pulse_anims[key] = anim

        control = self._blocks[BlockId.CONTROL].shape
        for i, (key, (_, _, desc)) in enumerate(_LEDS.items()):
            x = 277 + i * 44
            led_path = QPainterPath()
            led_path.addRoundedRect(QRectF(x, 104, 40, 21), 6, 6)
            box = QGraphicsPathItem(led_path, control)
            box.setData(0, key)
            box.setToolTip(f"{key}: {desc}")
            box.setZValue(1)
            halo = QGraphicsEllipseItem(x + 2.5, 109.0, 11, 11, box)
            halo.setPen(QPen(Qt.PenStyle.NoPen))
            halo.setVisible(False)
            dot = QGraphicsEllipseItem(x + 5.0, 111.5, 6, 6, box)
            dot.setPen(QPen(Qt.PenStyle.NoPen))
            text = QGraphicsSimpleTextItem(key, box)
            text.setFont(_font(8.5, mono=True, bold=True))
            _center(text, x + 25.5, 109.0)
            self._leds[key] = LedItems(box, halo, dot, text)

    def _on_pulse(self, key: BlockId, strength: float) -> None:
        self._pulse_strength[key] = strength
        self._style_block(key)

    def _advance_flow(self) -> None:
        if not self._active_wires or not self.isVisible():
            self._flow_timer.stop()
            return
        self._flow_offset = (self._flow_offset + 1.1) % 14.0
        for key in self._active_wires:
            items = self._wires[key]
            pen = items.line.pen()
            pen.setDashOffset(-self._flow_offset)
            items.line.setPen(pen)

    def render_state(self, trace: StepTrace | None, phase: int, pc: int, packet_ms: int,
                     waiting: int | None = None) -> None:
        previous_phase = self.phase
        new_phase = trace is not self.trace or phase != self.phase
        new_pc = pc != self.pc
        new_wait = waiting != self.waiting
        self.waiting = waiting
        self.trace, self.phase, self.pc = trace, phase, pc
        if not new_phase and not new_pc and not new_wait:
            return

        phase_trace = trace.phases[phase] if trace is not None and phase >= 0 else None
        self._active = set(phase_trace.active_blocks) if phase_trace else set()
        previous_wires = self._active_wires
        self._active_wires = set(phase_trace.active_buses) if phase_trace else set()

        if phase != previous_phase:
            for index, (item, label) in enumerate(zip(self._stage_items, self._stage_labels)):
                if previous_phase >= -1 and index not in (phase, previous_phase):
                    continue
                is_cur = index == phase
                item.setPen(QPen(QColor(56, 189, 248, 125) if is_cur else QColor(51, 65, 85, 115), 1.4))
                item.setBrush(QColor(56, 189, 248, 22) if is_cur else QColor(30, 41, 59, 72))
                label.setBrush(QColor("#BAE6FD" if is_cur else "#A6B7CE"))

        if new_phase:
            changed_wires = self._wires if previous_phase == -2 else previous_wires ^ self._active_wires
            for key in changed_wires:
                items = self._wires[key]
                wire = WIRES[key]
                active = key in self._active_wires
                color = QColor(wire.color if active else "#64748B")
                glow = QColor(wire.color)
                glow.setAlpha(68)
                items.glow.setPen(
                    QPen(glow, 7.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap, Qt.PenJoinStyle.RoundJoin)
                    if (active and packet_ms > 0) else _NO_PEN
                )
                pen = QPen(color, 3.3 if active else 2.0)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                if active:
                    pen.setDashPattern([6.0, 4.0])
                    pen.setDashOffset(-self._flow_offset)
                elif wire.dashed:
                    pen.setDashPattern([2.5, 2.5])
                items.line.setPen(pen)
                items.line.setOpacity(1.0)
                items.arrow.setBrush(color)
                items.arrow.setOpacity(1.0)
                items.label.setBrush(QColor("#E2E8F0" if active else "#B8C7DC"))

        if new_phase:
            self.animator.stop()
            if phase_trace and packet_ms and phase_trace.packets:
                self.animator.play(phase_trace.packets, packet_ms)
        if (
            self._active_wires
            and self.isVisible()
            and packet_ms > 0
            and self.animator.animation.state() == QVariantAnimation.State.Running
        ):
            if not self._flow_timer.isActive():
                self._flow_timer.start()
        else:
            self._flow_timer.stop()

        values = dict(_IDLE)
        values[BlockId.PC] = (f"0x{pc:04X}", "Secuencial +4")
        if waiting is not None:
            self._active = {BlockId.PC, BlockId.IMEM, BlockId.CONTROL}
            values[BlockId.IMEM] = ("ecall", "0x00000073")
            values[BlockId.CONTROL] = (f"ECALL {waiting} · Espera", "")
            values[BlockId.PC] = (f"0x{pc:04X}", "Esperando entrada")
        signals = trace.signals if trace else ControlSignals()
        if trace:
            access = trace.mem_access
            console = trace.console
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
                BlockId.ALU: _IDLE[BlockId.ALU] if console else
                (trace.instruction.assembly.split()[0].upper(), f"0x{trace.alu_result:X}" if trace.alu_result is not None else ""),
                BlockId.DMEM: (f"Dir 0x{access.address:04X}",
                               f"{'Escribe' if access.write else 'Lee'} {console.size if console else 4} B")
                if access else _IDLE[BlockId.DMEM],
                BlockId.MUXWB: ("Consola" if console and signals.reg_write else
                               "DMEM" if signals.mem_read else "PC + 4"
                               if trace.alu_operation in ("JAL", "JALR") else "ALU"
                               if signals.reg_write else "—", ""),
            })
        for key, (main, extra) in values.items():
            self._set_block_text(key, main, extra)
            self._style_block(key)

        self._style_leds(signals)

    def _style_leds(self, signals: ControlSignals, only_key: str | None = None) -> None:
        for key, led in self._leds.items():
            if only_key is not None and key != only_key:
                continue
            field, accent, _ = _LEDS[key]
            on = getattr(signals, field)
            selected = self.selected == key
            hovered = self._hovered == key
            style = (on, selected, hovered)
            if self._led_styles.get(key) == style:
                continue
            self._led_styles[key] = style
            led.box.setBrush(QColor("#0F172A" if on else "#1E293B"))
            border_color = QColor("#FBBF24") if (selected or hovered) else QColor(accent if on else "#334155")
            led.box.setPen(QPen(border_color, 1.8 if selected else (1.4 if hovered or on else 1.0)))
            led.dot.setBrush(QColor(accent) if on else QBrush(Qt.BrushStyle.NoBrush))
            led.dot.setPen(QPen(Qt.PenStyle.NoPen) if on else QPen(QColor("#A6B7CE"), 1.1))
            if on:
                halo_col = QColor(accent)
                halo_col.setAlpha(85)
                led.halo.setBrush(halo_col)
                led.halo.setVisible(True)
            else:
                led.halo.setVisible(False)
            led.text.setBrush(QColor("#F8FAFC" if on else "#94A3B8"))

    def replay_current(self, duration: int) -> None:
        if self.trace and 0 <= self.phase < 4:
            self.animator.play(self.trace.phases[self.phase].packets, duration)
            if (
                self._active_wires
                and self.isVisible()
                and duration > 0
                and self.animator.animation.state() == QVariantAnimation.State.Running
                and not self._flow_timer.isActive()
            ):
                self._flow_timer.start()

    def _set_block_text(self, key: BlockId, main: str, extra: str) -> None:
        pc_wb = key == BlockId.PC and self.phase == 3
        sig = (main, extra, pc_wb)
        previous = self._block_texts.get(key)
        if previous == sig:
            return
        self._block_texts[key] = sig
        items = self._blocks[key]
        x, y, w, _ = NODES[key].rect
        center = x + w / 2 + (9 if key == BlockId.ALU else 0)
        top = y + (43 if key == BlockId.ALU else 43 if key == BlockId.MUXWB else 14 if key == BlockId.MUXPC else 28)
        for index, (item, text) in enumerate(((items.primary, main), (items.secondary, extra))):
            if previous is None or previous[index] != text:
                item.setText(QFontMetricsF(item.font()).elidedText(text, Qt.TextElideMode.ElideRight, w - 15))
                _center(item, center, top + 16 * index)
        if pc_wb:
            items.primary.setBrush(_PC_WB_ACTIVE)
        else:
            dimmed = bool(self._block_dimmed.get(key))
            items.primary.setBrush(_BLOCK_STYLES[key][6 if dimmed else 5])

    def _style_block(self, key: BlockId) -> None:
        items = self._blocks[key]
        shape = items.shape
        selected = self.selected == key
        hovered = self._hovered == key.value
        highlighted = selected or key in self._active or hovered
        pulse = self._pulse_strength[key]
        pen_active, pen_hover, pen_dim, brush_active, brush_dim, prim_active, prim_dim = _BLOCK_STYLES[key]

        if selected:
            shape.setPen(_SELECTED_PEN)
        elif pulse > 0.01:
            shape.setPen(_PULSE_PENS[min(15, round(pulse * 15))])
        elif hovered:
            shape.setPen(pen_hover)
        elif self.trace and not highlighted:
            shape.setPen(pen_dim)
        else:
            shape.setPen(pen_active)

        dimmed = bool(self.trace) and not highlighted and pulse <= 0.01
        if dimmed != self._block_dimmed[key]:
            self._block_dimmed[key] = dimmed
            shape.setBrush(brush_dim if dimmed else brush_active)
            items.title.setBrush(_TITLE_DIM if dimmed else _TITLE_ACTIVE)
            items.secondary.setBrush(_EXTRA_DIM if dimmed else _EXTRA_ACTIVE)
            if not (key == BlockId.PC and self.phase == 3):
                items.primary.setBrush(prim_dim if dimmed else prim_active)

    def _pulse(self, key: BlockId) -> None:
        anim = self._pulse_anims[key]
        anim.stop()
        anim.start()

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
        item = self._leds[key].box if key in self._leds else self._blocks[BlockId(key)].shape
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

    def center_diagram(self) -> None:
        self._set_center(self.diagram_rect.center())
        self.panned.emit()

    def pan_view(self, dx: int, dy: int) -> None:
        if self.zoom == 100:
            self.set_zoom(140)
        self._set_center(self.center + QPointF(dx, dy))
        self.panned.emit()

    def highlight_component(self, block: BlockId, *, focus: bool = False) -> None:
        self._select(block.value)
        self._pulse(block)
        if focus:
            self.set_zoom(max(150, self.zoom))
            self._set_center(self._blocks[block].shape.sceneBoundingRect().center())
            self.panned.emit()

    def highlight_route(self, key: str) -> None:
        self._highlighted_route = key
        self._routes.setPath(self._wires[key].line.path())
        self._set_center(self._wires[key].line.path().boundingRect().center())
        self.panned.emit()

    def move_component(self, block: BlockId, dx: int, dy: int) -> bool:
        offsets = {key: items.shape.pos() for key, items in self._blocks.items()}
        offsets[block] += QPointF(dx, dy)
        position = offsets[block]
        rect = QRectF(*NODES[block].rect).translated(position)
        stage = next(QRectF(*area) for area, _ in STAGES if QRectF(*area).contains(QRectF(*NODES[block].rect)))
        if (abs(position.x()) > 96 or abs(position.y()) > 96
                or not stage.adjusted(4, 24, -4, -4).contains(rect)):
            return False
        for key, node in NODES.items():
            if key != block and rect.adjusted(-9, -9, 9, 9).intersects(QRectF(*node.rect).translated(offsets[key])):
                return False
        return self._apply_layout(offsets, block)

    def reset_layout(self) -> None:
        self._apply_layout({block: QPointF() for block in NODES})

    def _apply_layout(self, offsets: dict[BlockId, QPointF], changed: BlockId | None = None) -> bool:
        stroker = QPainterPathStroker()
        stroker.setWidth(6)
        geometries = {}
        for key, (start, end) in ENDPOINTS.items():
            if changed is not None and changed not in (start, end):
                if stroker.createStroke(self._wires[key].line.path()).intersects(
                    self._blocks[changed].shape.path().translated(offsets[changed])
                ):
                    return False
                continue
            points = _route(WIRES[key].points, offsets[start], offsets[end])
            if points is None:
                return False
            path, arrow = _wire_geometry(points)
            if changed is not None:
                stroke = stroker.createStroke(path)
                for block, items in self._blocks.items():
                    if block not in (start, end) and stroke.intersects(items.shape.path().translated(offsets[block])):
                        return False
            geometries[key] = (path, arrow)
        for key, position in offsets.items():
            self._blocks[key].shape.setPos(position)
        for key, (path, arrow) in geometries.items():
            items = self._wires[key]
            items.line.setPath(path)
            items.glow.setPath(path)
            items.arrow.setPolygon(arrow)
            start, end = ENDPOINTS[key]
            shift = (offsets[start] + offsets[end]) / 2
            x, y = WIRES[key].text_anchor
            _center(items.label, x + shift.x(), y + shift.y())
        self.animator.update_paths({key: path for key, (path, _) in geometries.items()})
        if self._highlighted_route:
            self._routes.setPath(self._wires[self._highlighted_route].line.path())
        self.panned.emit()
        return True

    def wheelEvent(self, event) -> None:
        change = 20 if event.angleDelta().y() > 0 else -20
        if event.angleDelta().y():
            self.set_zoom(self.zoom + change, event.position().toPoint())
        event.accept()

    def _key_at(self, pos: QPoint) -> str | None:
        found = self.itemAt(pos)
        while found is not None and found.data(0) is None:
            found = found.parentItem()
        return found.data(0) if found is not None else None

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.press = self.last_pan = event.position().toPoint()
            self._dragged = False
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            event.accept()
        else:
            super().mousePressEvent(event)

    def _style_key(self, key: str | None) -> None:
        if key is None:
            return
        if key in self._leds:
            self._style_leds(self.trace.signals if self.trace else ControlSignals(), only_key=key)
        else:
            self._style_block(BlockId(key))

    def _set_cursor_shape(self, shape: Qt.CursorShape | None) -> None:
        if shape != self._cursor_shape:
            self._cursor_shape = shape
            if shape is None:
                self.viewport().unsetCursor()
            else:
                self.viewport().setCursor(shape)

    def mouseMoveEvent(self, event) -> None:
        if self.press is not None:
            point = event.position().toPoint()
            if self._dragged or (point - self.press).manhattanLength() >= 4:
                self._dragged = True
                self._set_cursor_shape(Qt.CursorShape.ClosedHandCursor)
                self._set_center(self.center + self.mapToScene(self.last_pan) - self.mapToScene(point))
                self.last_pan = point
                self.panned.emit()
            event.accept()
        else:
            hovered = self._key_at(event.position().toPoint())
            if hovered != self._hovered:
                previous = self._hovered
                self._hovered = hovered
                self._style_key(previous)
                self._style_key(hovered)
            if hovered is not None:
                self._set_cursor_shape(Qt.CursorShape.PointingHandCursor)
            elif self.zoom > 100:
                self._set_cursor_shape(Qt.CursorShape.OpenHandCursor)
            else:
                self._set_cursor_shape(None)
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self.press is None:
            super().mouseReleaseEvent(event)
            return
        if not self._dragged:
            key = self._key_at(event.position().toPoint())
            if key is not None:
                self._select(key)
                self.inspect_requested.emit(self.selected, self.anchor(self.selected))
        self.press = self.last_pan = None
        self._set_cursor_shape(None)
        event.accept()

    def leaveEvent(self, event) -> None:
        if self._hovered is not None:
            previous = self._hovered
            self._hovered = None
            self._style_key(previous)
        self._set_cursor_shape(None)
        super().leaveEvent(event)

    def _select(self, key: str) -> None:
        previous = self.selected
        self.selected = key
        self._style_key(previous)
        self._style_key(key)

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
