from itertools import combinations, pairwise
from time import perf_counter

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox

from app.backend.contracts import BlockId, Mnemonic, SessionState as State
from app.frontend.datapath.geometry import NODES, WIRES
from app.main import create_window

LEFT = Qt.MouseButton.LeftButton


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: QMessageBox.StandardButton.Discard)
    widget = create_window(tmp_path / "programs", sound=False)
    widget.resize(1280, 720)
    widget.show()
    QTest.qWait(45)
    yield widget
    widget.close()
    widget.deleteLater()
    qapp.processEvents()


def click(widget):
    QTest.mouseClick(widget, LEFT)


def wait_until(predicate, seconds=2):
    deadline = perf_counter() + seconds
    while not predicate() and perf_counter() < deadline:
        QTest.qWait(12)
    assert predicate()


def _move(widget, local):
    event = QMouseEvent(QEvent.Type.MouseMove, QPointF(local), QPointF(widget.mapToGlobal(local)),
                        Qt.MouseButton.NoButton, LEFT, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(widget, event)


def test_phase_pc_guide_and_read_only_listing(window):
    area = window.datapath.geometry()
    assert window.size().toTuple() == (1280, 720)
    assert not window.guide.isVisible()
    for index, pc in enumerate((0, 0, 0, 4)):
        click(window.step)
        assert window.session.phase_index == index
        assert window.datapath.pc == window.listing.listing_model.active == pc
        assert f"0x{pc:04X}" in window.pc_value.text()
        assert window.track.rows[pc // 4].address.text().startswith("▶")
        assert window.guide.isVisible() and window.guide.size().toTuple() == (500, 92)
        assert window.datapath.geometry() == area
    assert window.session.snapshot.registers[1] == 7
    before = window.guide.pos()
    QTest.mousePress(window.guide, LEFT, pos=QPoint(9, 9))
    _move(window.guide, QPoint(89, -62))
    QTest.mouseRelease(window.guide, LEFT, pos=QPoint(9, 9))
    assert window.guide.pos() != before
    origin = window.guide.pos()
    window.guide.setFocus()
    QTest.keyClick(window.guide, Qt.Key.Key_Right)
    assert window.guide.pos().x() == origin.x() + 18
    click(window.phase_buttons[0])
    assert window.datapath.pc == 0 and window.session.snapshot.pc == 4
    click(window.guide_switch)
    assert not window.guide.isVisible()
    click(window.reset)
    assert window.datapath.pc == 0 and not window.guide.isVisible()


def test_datapath_inspectors_zoom_pan_and_panel(window):
    view = window.datapath
    click(window.step)
    positions = [(name, QPointF(x + w / 2, y + h / 2)) for name, node in NODES.items()
                 for x, y, w, h in (node.rect,)]
    positions += [(name, QPointF(296 + index * 44, 115))
                  for index, name in enumerate(("RegW", "MemR", "MemW", "Br/J"))]
    for key, scene_position in positions:
        QTest.mouseClick(view.viewport(), LEFT, pos=view.mapFromScene(scene_position))
        assert window.popover.isVisible() and window.popover.key == key
        assert window.popover.live.text()
        if key == "RegW":
            assert window.popover.live.text() == "ACTIVA (1)"
        window.popover.dismiss()

    view.setFocus()
    QTest.keyClick(view, Qt.Key.Key_Right)
    QTest.keyClick(view, Qt.Key.Key_Return)
    assert window.popover.isVisible()
    window.popover.dismiss()
    for _ in range(10):
        click(window.zoom_in)
    assert view.zoom == 260 and window.zoom_reset.text() == "260%"
    center_with_keyboard = view.center
    QTest.keyClick(view, Qt.Key.Key_Right, Qt.KeyboardModifier.ControlModifier)
    assert view.center.x() > center_with_keyboard.x()
    center_before = view.center
    position = view.viewport().rect().center()
    QTest.mousePress(view.viewport(), LEFT, pos=position)
    _move(view.viewport(), position + QPoint(49, 5))
    QTest.mouseRelease(view.viewport(), LEFT, pos=position + QPoint(49, 5))
    assert view.center != center_before
    click(window.zoom_reset)
    assert view.zoom == 100
    click(window.fullscreen)
    assert window.isFullScreen()
    QTest.keyClick(window, Qt.Key.Key_Escape)
    if window.isFullScreen():
        wait_until(lambda: not window.isFullScreen())
    click(window.state_panel.expand)
    assert not view.isVisible() and window.state_panel.expand.text() == "Restaurar"
    click(window.state_panel.expand)
    assert view.isVisible()
    click(window.state_panel.used)
    model = window.state_panel.register_model
    assert model.rows == (0, 1)
    click(window.state_panel.findChild(type(window.step), "baseBin"))
    assert model.data(model.index(1, 2)) == f"{7:032b}"


def test_geometry_has_fifteen_orthogonal_nonintersecting_wires():
    assert len(WIRES) == 15
    segments = []
    for name, wire in WIRES.items():
        for (x0, y0), (x1, y1) in pairwise(wire.points):
            assert (x0 == x1) != (y0 == y1)
            segments.append((name, min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)))
    for (wire_a, a, b, c, d), (wire_b, x, y, v, w) in combinations(segments, 2):
        if wire_a != wire_b:
            assert max(a, x) > min(b, y) or max(c, v) > min(d, w), (wire_a, wire_b)


def test_constructor_drag_reorder_return_and_undo(window):
    track, library = window.track, window.library
    source = library.buttons[Mnemonic.SUB]
    destination = track.viewport()
    target = destination.mapFromGlobal(track.rows[0].mapToGlobal(QPoint(80, 3)))
    QTest.mousePress(source, LEFT)
    _move(destination, target)
    assert track.slot.isVisible() and track.slot.text().endswith("0x0000")
    QTest.mouseRelease(destination, LEFT, pos=target)
    assert tuple(t.mnemonic for t in track.tiles) == ("sub", "addi", "addi", "add")
    QTest.keyClick(track.rows[0].grip, Qt.Key.Key_Down)
    assert track.tiles[1].mnemonic == Mnemonic.SUB
    first_grip = track.rows[1].grip
    QTest.mousePress(first_grip, LEFT)
    _move(source, source.rect().center())
    assert library.return_strip.isVisible()
    QTest.mouseRelease(source, LEFT)
    assert len(track.tiles) == 3 and window.undo.isEnabled()
    window.toast.undo.click()
    assert track.tiles[1].mnemonic == Mnemonic.SUB and len(track.tiles) == 4


def test_eraser_hold_clear_and_keyboard_recovery(window):
    before = window.track.tiles
    click(window.show_clean)
    click(window.clear_all)
    assert window.track.tiles == before
    click(window.eraser)
    click(window.track.rows[0].body)
    assert len(window.track.tiles) == 2
    QTest.mouseClick(window.track.viewport(), Qt.MouseButton.RightButton)
    assert not window.cleaner.eraser
    window.step.setFocus()
    QTest.keyClick(window.step, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert window.track.tiles == before
    QTest.mousePress(window.clear_all, LEFT)
    wait_until(lambda: window.cleaner.busy, seconds=1.25)
    QTest.mouseRelease(window.clear_all, LEFT)
    wait_until(lambda: not window.cleaner.busy, seconds=2.2)
    assert window.track.tiles == ()
    click(window.undo)
    assert window.track.tiles == before


def test_library_persistence_and_invalid_edit_recovery(window, tmp_path, monkeypatch):
    source = tmp_path / "ejemplo.s"
    source.write_text("addi x3, x0, 201\n", encoding="utf-8")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(source), ""))
    click(window.import_s)
    assert window.session.draft.tiles[0].imm == 201
    monkeypatch.setattr(QInputDialog, "getText", lambda *args, **kwargs: ("Mi ejemplo", True))
    click(window.save)
    assert window.session.list_programs()[0].draft.title == "Mi ejemplo"
    assert window.delete.isVisible()
    control = window.track.rows[0]._controls["imm"]
    control.setFocus()
    control.selectAll()
    QTest.keyClicks(control, "2048")
    wait_until(lambda: bool(window.session.listing.diagnostics))
    assert window.session.listing.diagnostics[0].code == "E_IMMEDIATE"
    click(window.prepare)
    assert window.session.state == State.ERROR
    assert "Línea 1" in window.explanation.text()
    control.setFocus()
    control.selectAll()
    QTest.keyClicks(control, "21")
    click(window.step)
    assert window.session.snapshot.registers[3] == 21
    click(window.reset)
    assert window.session.snapshot.registers[3] == 0


def test_actual_qtimer_run_limit_and_pause(window, tmp_path):
    source = tmp_path / "bucle.s"
    source.write_text("bucle: addi x1, x1, 1\njal x0, bucle\n", encoding="utf-8")
    assert window.import_path(source)
    window.speed.setCurrentText("Rápido")
    click(window.run)
    wait_until(lambda: window.session.snapshot.step >= 16)
    stop = perf_counter()
    click(window.run)
    pause_ms = (perf_counter() - stop) * 1000
    steps = window.session.snapshot.step
    assert window.session.state == State.PAUSED and pause_ms <= 200
    QTest.qWait(65)
    assert window.session.snapshot.step == steps
    click(window.reset)
    assert not window.guide.isVisible()
    start = perf_counter()
    click(window.run)
    wait_until(lambda: window.session.limit_reached, seconds=20)
    total = perf_counter() - start
    assert window.session.snapshot.step == 10000
    assert window.session.snapshot.registers[1] == 5000
    assert total <= 20
    print(f"QTimer: 10000 instrucciones en {total:.3f} s. Pausa: {pause_ms:.2f} ms.")


def test_fullscreen_icon_and_replay_from_ready(window):
    assert not window.fullscreen.icon().isNull()
    assert window.fullscreen.text() == ""
    assert window.session.current_trace is None
    assert window.replay.isEnabled()

    click(window.fullscreen)
    assert window.isFullScreen()
    assert not window.fullscreen.icon().isNull()
    assert window.fullscreen.text() == ""

    window.speed.setCurrentText("Rápido")
    click(window.replay)
    assert window.session.current_trace is not None
    assert window.session.phase_index == 0
    wait_until(lambda: not window.replay_timer.isActive() and window.session.phase_index == 3)

    QTest.keyClick(window, Qt.Key.Key_Escape)
    if window.isFullScreen():
        wait_until(lambda: not window.isFullScreen())
