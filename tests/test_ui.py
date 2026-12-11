from itertools import combinations, pairwise
from time import perf_counter

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QColor, QMouseEvent, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox

from app.backend.contracts import BlockId, Mnemonic, SessionState as State
from app.backend.storage.programs import ProgramRepository
from app.frontend.datapath.geometry import NODES, WIRES
from app.main import create_window

LEFT = Qt.MouseButton.LeftButton


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    widget = create_window(tmp_path / "programs", sound=False)
    monkeypatch.setattr(widget, "_confirm_program", lambda *args: QMessageBox.StandardButton.Discard)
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


def test_program_management_keeps_examples_and_unsaved_edits(window, tmp_path, monkeypatch):
    store = ProgramRepository(tmp_path / "programs")
    title_sequence = iter(("Copia del ejemplo", "Trabajo", "Renombrado"))
    monkeypatch.setattr(QInputDialog, "getText", lambda *args, **kwargs: (next(title_sequence), True))
    built_in = window.program_id
    original = window.session.draft
    assert window.delete.isVisible() and not window.delete.isEnabled()
    assert not window.rename_program.isEnabled()
    window._delete_program()
    assert window.program_id == built_in and store.list() == ()
    window.duplicate_program.trigger()
    copy = window.program_id
    assert copy != built_in and store.load(copy).draft.tiles == original.tiles
    assert window.delete.isEnabled() and window.rename_program.isEnabled()

    click(window.new)
    click(window.library.buttons[Mnemonic.ADDI])
    click(window.save)
    active = window.program_id
    saved = store.load(active).draft.tiles
    click(window.library.buttons[Mnemonic.ADDI])
    window.rename_program.trigger()
    assert len(window.session.draft.tiles) == 2
    assert window.session.draft.title == "Renombrado" and store.load(active).draft.tiles == saved
    assert window.programs.currentText() == "Renombrado"

    checks = []
    options = QMessageBox.StandardButton

    def refuse(title, message, labels, default):
        checks.append((title, message))
        assert default == options.No and labels[options.No] == "Cancelar"
        return options.No

    monkeypatch.setattr(window, "_confirm_program", refuse)
    click(window.delete)
    assert "«Renombrado»" in checks[0][1] and "sin guardar" in checks[0][1]
    assert window.program_id == active and len(store.list()) == 2
    monkeypatch.setattr(window, "_confirm_program", lambda *args: options.Yes)
    click(window.delete)
    assert not window.program_id and window.programs.findData(active) == -1
    assert [item.program_id for item in ProgramRepository(tmp_path / "programs").list()] == [copy]
    window._choose_program(window.programs.findData(copy))
    assert window.session.draft.tiles == original.tiles
    window._choose_program(window.programs.findData(built_in))
    assert window.session.draft == original


def test_program_popup_keeps_dark_text_on_light_rows_with_an_os_dark_palette(window, qapp):
    saved = qapp.palette()
    dark = QPalette(saved)
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
        dark.setColor(role, QColor("#E2E8F0"))
    dark.setColor(QPalette.ColorRole.Base, QColor("#111216"))
    dark.setColor(QPalette.ColorRole.Window, QColor("#111216"))
    qapp.setPalette(dark)
    try:
        window.programs.showPopup()
        QTest.qWait(55)
        view = window.programs.view()
        row = view.visualRect(window.programs.model().index(window.programs.currentIndex() + 1, 0))
        pixmap = view.viewport().grab()
        scale = pixmap.devicePixelRatio()
        image = pixmap.toImage().copy(int(7 * scale), int((row.y() + 3) * scale),
                                      int(105 * scale), int((row.height() - 6) * scale))
        ink = sum(image.pixelColor(x, y).lightness() < 85
                  for x in range(image.width()) for y in range(image.height()))
        light = sum(image.pixelColor(x, y).lightness() > 235
                    for x in range(image.width()) for y in range(image.height()))
        assert ink > 15 and light > image.width() * image.height() * 0.65
    finally:
        window.programs.hidePopup()
        qapp.setPalette(saved)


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


def test_hover_clean_pill_auto_collapse(window):
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QEnterEvent

    pill = window.clean_group
    assert not pill.property("expanded")

    # 1. Al salir del rectángulo con _pinned=True, espera el timer de gracia y se contrae
    click(window.show_clean)
    assert pill._pinned and pill.property("expanded")
    pill.leaveEvent(QEvent(QEvent.Type.Leave))
    assert pill._leave_timer.isActive()
    # Si vuelve a entrar antes del timeout, cancela el cierre
    pill.enterEvent(QEnterEvent(QPointF(1, 1), QPointF(1, 1), QPointF(1, 1)))
    assert not pill._leave_timer.isActive()
    assert pill.property("expanded")

    pill.leaveEvent(QEvent(QEvent.Type.Leave))
    wait_until(lambda: not pill.property("expanded") and pill.options.maximumWidth() == 0, seconds=1.0)
    assert not window.show_clean.isChecked()
    assert not pill._pinned

    # 2. Al hacer clic fuera mientras está expandida, se contrae inmediatamente
    click(window.show_clean)
    assert pill._pinned and pill.property("expanded")
    QTest.mouseClick(window.step, LEFT)
    assert not pill.property("expanded")
    assert not window.show_clean.isChecked()
    assert not pill._pinned

    # 3. Con Borrador activo, salir del ratón no contrae; al desactivar Borrador fuera de la píldora, se contrae
    click(window.show_clean)
    click(window.eraser)
    assert window.cleaner.eraser and pill.property("expanded")
    pill.leaveEvent(QEvent(QEvent.Type.Leave))
    assert not pill._leave_timer.isActive()
    assert pill.property("expanded")
    window.cleaner.set_eraser_mode(False)
    wait_until(lambda: not pill.property("expanded") and pill.options.maximumWidth() == 0, seconds=1.0)
    assert not window.show_clean.isChecked()
    assert not pill._pinned


def test_eraser_hover_deleted_tile_does_not_crash(window):
    from shiboken6 import isValid

    window.cleaner.set_eraser_mode(True)
    body = window.track.rows[0].body
    window.cleaner._set_hovered_body(body)
    assert window.cleaner._hovered_body is body
    assert window.cleaner._shiver_timer.isActive()

    # Erasing a hovered tile via _erase_at clears hover cleanly
    window.cleaner._erase_at(body.mapToGlobal(body.rect().center()))
    assert window.cleaner._hovered_body is None
    assert not window.cleaner._shiver_timer.isActive()

    # Even if the hovered TileBody is deleted externally while hovered, shiver/reset does not raise
    dangling_body = window.track.rows[0].body
    window.cleaner._set_hovered_body(dangling_body)
    assert window.cleaner._shiver_timer.isActive()

    window.track.set_tiles(())
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()
    assert not isValid(dangling_body)

    window.cleaner._tick_shiver()
    assert window.cleaner._hovered_body is None
    assert not window.cleaner._shiver_timer.isActive()

    window.cleaner._set_hovered_body(None)
    assert window.cleaner._hovered_body is None
    assert not window.cleaner._shiver_timer.isActive()


def test_clear_all_rocket_does_not_reveal_offscreen_tiles(window, tmp_path, monkeypatch):
    from shiboken6 import isValid

    source = tmp_path / "largo.s"
    source.write_text("\n".join(f"addi x1, x1, {i + 1}" for i in range(25)) + "\n", encoding="utf-8")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(source), ""))
    click(window.import_s)
    QApplication.processEvents()
    assert len(window.track.rows) == 25

    bounds = window.cleaner._track_clip_rect().toAlignedRect()
    rows_snapshot = list(window.track.rows)
    offscreen = [
        r for r in rows_snapshot
        if not bounds.intersects(QRect(r.mapTo(window.cleaner.root, QPoint()), r.size()))
    ]
    assert offscreen

    window.cleaner._clear_all()
    assert all(r.sizePolicy().retainSizeWhenHidden() for r in rows_snapshot)
    assert all(not r.isVisible() for r in offscreen)

    wait_until(lambda: window.particles._rocket is None, seconds=1.5)
    assert all((not isValid(r)) or (not r.isVisible()) for r in rows_snapshot)

    wait_until(lambda: not window.cleaner.busy, seconds=1.5)
    assert window.track.tiles == ()

