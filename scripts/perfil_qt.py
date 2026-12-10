"""Perfil reproducible de Qt para comparar dos revisiones en el mismo escritorio."""
from collections import Counter
from contextlib import contextmanager
from ctypes import Structure, byref, c_size_t, windll, wintypes
from pathlib import Path
from statistics import median
from time import perf_counter, process_time
import cProfile
import gc
import io
import json
import pstats
import sys

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QColor, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

sys.path.insert(0, str(Path.cwd()))
sys.path.insert(0, str(Path.cwd() / "tests"))
from app.main import create_window
from app.backend.contracts import SessionState
from test_tutor import MockDeepSeek, TEST_KEY, answer

tag, result_path = sys.argv[1], Path(sys.argv[2])
private = result_path.parent / f"perfil-{tag}"
private.mkdir(parents=True, exist_ok=False)
app = QApplication([])
app.setApplicationName("TIKU")
app.setStyle("Fusion")
client = MockDeepSeek()
metric = {}
counter = Counter()
profile = cProfile.Profile()

class Memory(Structure):
    _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
        (name, c_size_t) for name in ("peak", "working", "pppeak", "pp", "pnpeak", "pn", "page", "pagepeak")
    ]

def working_mib():
    gc.collect()
    measure = Memory()
    measure.cb = __import__("ctypes").sizeof(measure)
    windll.psapi.GetProcessMemoryInfo(wintypes.HANDLE(-1), byref(measure), measure.cb)
    return round(measure.working / 1024**2, 2)

@contextmanager
def timed(label):
    start, cpu = perf_counter(), process_time()
    yield
    metric[label] = dict(ms=round((perf_counter()-start)*1000, 2),
                         cpu_ms=round((process_time()-cpu)*1000, 2))

class Paints(QObject):
    def __init__(self, *targets):
        super().__init__()
        self.targets = dict(targets)
        for control in self.targets:
            control.installEventFilter(self)
    def eventFilter(self, control, event):
        if event.type() == QEvent.Type.Paint:
            name = self.targets[control]
            counter[f"{name}.pintados"] += 1
            counter[f"{name}.area_px"] += event.region().boundingRect().width() * event.region().boundingRect().height()
        return False

with timed("inicio"):
    w = create_window(private / "programs", sound=False, tutor_client=client)
    w.resize(1280, 720)
    w.show()
    app.processEvents()
w.grab().save(str(private / "inicio.png"))
watch = Paints((w.datapath.viewport(), "plano"), (w.state_panel.register_view.viewport(), "registro"),
               (w.state_panel.memory_view.viewport(), "memoria"))
for name, model in (("registro", w.state_panel.register_model), ("memoria", w.state_panel.memory_model),
                    ("listado", w.listing.listing_model)):
    def changed(a, b, roles, key=name):
        counter[f"{key}.filas_notificadas"] += b.row() - a.row() + 1
    model.dataChanged.connect(changed)

with timed("doce_pasos"):
    for _ in range(12):
        w.step.click()
        app.processEvents()
assert w.session.snapshot.registers[3] == 12 and w.session.visual_pc() == 12
QTest.qWait(115)
w.grab().save(str(private / "wb.png"))

with timed("animacion_750_ms"):
    w.datapath.replay_current(530)
    QTest.qWait(750)
metric["animacion"] = dict(counter)
counter.clear()

src = private / "bucle.s"
src.write_text("lui x10, 1\nloop: addi x1, x1, 1\nsw x1, 0(x10)\njal x0, loop\n", encoding="utf-8")
with timed("abrir"):
    assert w.import_path(src)
    w.session.prepare()
    app.processEvents()
w._baseline = w.session.draft
with timed("cambiar_ejemplo"):
    for example in tuple(w._examples.values())[:6]:
        w._load_record(example, prepare=True)
        app.processEvents()
w.import_path(src)
w.session.prepare()
w.speed.setCurrentText("Rápido")
counter.clear()
metric["rss_inicial_mib"] = working_mib()
with timed("ejecucion_10000"):
    profile.enable()
    for batch in range(625):
        w.session.run_batch()
        if batch % 2 == 0:
            app.processEvents()
    app.processEvents()
    profile.disable()
assert w.session.limit_reached and w.session.snapshot.step == 10000
metric["ejecucion_10000"].update(counter)
metric["rss_final_mib"] = working_mib()

with timed("desplazar_memoria"):
    bar = w.state_panel.memory_view.verticalScrollBar()
    for x in range(0, bar.maximum(), 110):
        bar.setValue(x)
        app.processEvents()

src = private / "grande.s"
src.write_text("addi x7, x7, 1\n" * 256, encoding="utf-8")
assert w.import_path(src)
costs = []
with timed("edicion_256_fichas"):
    from dataclasses import replace
    for value in range(2, 15):
        initial = perf_counter()
        w._edit_tile(121, replace(w.session.draft.tiles[121], imm=value))
        app.processEvents()
        costs.append((perf_counter()-initial)*1000)
metric["edicion_256_fichas"]["mediana_click_ms"] = round(median(costs),2)
w._load_record(next(iter(w._examples.values())), prepare=True)
with timed("redimensionar"):
    for size in [(1400, 760), (1550, 835), (1280, 720)]*3:
        w.resize(*size)
        app.processEvents()

dock = w.builder_dock
dock.show_tutor(expand=True)
assert w.tutor.configure(TEST_KEY, False)
with timed("peticion_simulada"):
    assert w.tutor.ask("Compara el PC y los registros de una instrucción inicial")
    client.respond(answer("El **PC** identifica la siguiente instrucción."))
    app.processEvents()
with timed("160_mensajes_locales"):
    for n in range(160):
        w.tutor._add("TukiTuki AI" if hasattr(w.tutor, "mode") else "DeepSeek", f"Mensaje {n} con **RV32I** y código en línea: " + "valor del banco de registros " * 12)
        if n % 4 == 0:
            app.processEvents()
    app.processEvents()
w.grab().save(str(private / "tutor.png"))

# Simula la paleta del sistema para comprobar que los controles usan sus colores propios.
original = app.palette()
dark = QPalette(original)
dark.setColor(QPalette.ColorRole.Window, QColor("#111216"))
dark.setColor(QPalette.ColorRole.Base, QColor("#111216"))
dark.setColor(QPalette.ColorRole.Text, QColor("#E9E9E9"))
dark.setColor(QPalette.ColorRole.WindowText, QColor("#E9E9E9"))
dark.setColor(QPalette.ColorRole.ButtonText, QColor("#E9E9E9"))
with timed("cambiar_paleta_sistema"):
    app.setPalette(dark)
    app.processEvents()
w.programs.showPopup()
QTest.qWait(130)
w.programs.view().window().grab().save(str(private / "selector-oscuro.png"))
w.programs.hidePopup()

def screenshot_prompt():
    dialog = app.activeModalWidget()
    if dialog:
        dialog.grab().save(str(private / "dialogo-oscuro.png"))
        dialog.reject()
w._edit_tile(0, replace(w.session.draft.tiles[0], imm=8))
QTimer.singleShot(120, screenshot_prompt)
assert not w._may_leave()
app.setPalette(original)
w._baseline = w.session.draft
w.close()
out = io.StringIO()
pstats.Stats(profile,stream=out).sort_stats("cumulative").print_stats(26)
(result_path.parent / ("perfil-" + tag + ".txt")).write_text(out.getvalue(),encoding="utf-8")
result_path.write_text(json.dumps(metric,indent=2,ensure_ascii=False),encoding="utf-8")
print(json.dumps(metric,ensure_ascii=False))
