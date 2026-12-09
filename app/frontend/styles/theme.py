"""Tema claro de trabajo y superficies técnicas de TIKU."""
from app.backend.contracts import Family
from app.paths import resource_path

FAMILY_COLORS = {
    Family.ARITHMETIC: ("#2563EB", "#1D4ED8", "#1E3A8A", "#38BDF8"),
    Family.LOGIC: ("#4F46E5", "#4338CA", "#312E81", "#818CF8"),
    Family.SHIFT: ("#0F766E", "#115E59", "#124541", "#2DD4BF"),
    Family.MEMORY: ("#B45309", "#92400E", "#78350F", "#FBBF24"),
    Family.FLOW: ("#047857", "#065F46", "#064E3B", "#34D399"),
}

STYLESHEET = """
QWidget { font-family: 'Segoe UI'; font-size: 12px; color: #0F172A; }
#root { background: #E9EFF6; }
QFrame#panel { background: #FFFFFF; border: 1px solid #CFD9E6; border-radius: 13px; }
QFrame#toolbar, QFrame#processorBar { background: #131C2E; }
QFrame#processorBar { border-top-left-radius: 12px; border-top-right-radius: 12px; }
QFrame#dock { background: #162033; }
QFrame#surfaceBar { background: #F8FAFC; border-bottom: 1px solid #E2E8F0; }
QFrame#surfaceBar[top="true"] { border-top-left-radius: 12px; border-top-right-radius: 12px; }
QLabel#panelTitle { font-size: 12px; font-weight: 800; }
QLabel#lightTitle { color: #F1F5F9; font-size: 12px; font-weight: 800; }
QLabel#brandName { color: #FFFFFF; font-size: 17px; font-weight: 800; }
QLabel#brandSubtitle { color: #A9B8CB; font-size: 10px; }
QLabel#archBadge { background: #263E63; color: #D7ECFF; border-radius: 4px; padding: 2px 4px;
                   font-family:'Consolas'; font-size: 10px; font-weight: bold; }
QLabel#quiet { color: #475569; }
QLabel#lightQuiet { color: #D5E1F0; }
QLabel#count { background: #E2E8F0; color: #334155; border-radius: 7px; padding: 2px 6px;
              font: bold 11px 'Consolas'; }
QLabel#sessionState { background: #334155; color: #F1F5F9; border-radius: 10px; padding: 4px 10px;
                     font-weight: bold; }
QLabel#sessionState[state="READY"] { color: #DBEAFE; background: #1E3A8A; }
QLabel#sessionState[state="RUNNING"], QLabel#sessionState[state="FINISHED"] {
    color: #D1FAE5; background: #065F46; }
QLabel#sessionState[state="PAUSED"] { color: #FEF3C7; background: #78350F; }
QLabel#sessionState[state="ERROR"] { color: #FFE4E6; background: #9F1239; }
QPushButton, QToolButton, QComboBox, QLineEdit {
    background: #FFFFFF; border: 1px solid #B9C7D8; border-radius: 7px; padding: 4px 8px;
    font-weight: 600; selection-background-color: #1D4ED8; selection-color: #FFFFFF;
}
QPushButton:hover, QToolButton:hover, QComboBox:hover { background: #EFF6FF; border-color: #6D91BE; }
QPushButton:pressed, QToolButton:pressed { background: #DBEAFE; }
QPushButton:checked, QToolButton:checked { background: #DBEAFE; color: #1E3A8A; border-color: #93B4E8; }
QPushButton:focus, QToolButton:focus, QComboBox:focus, QLineEdit:focus, QCheckBox:focus, QTableView:focus {
    border: 2px solid #1D4ED8;
}
QPushButton:disabled, QToolButton:disabled, QComboBox:disabled {
    color: #65748A; background: #EDF2F7; border-color: #DCE4EE;
}
QComboBox::drop-down { width: 17px; border: none; }
QComboBox::down-arrow { width: 9px; height: 9px; image: url("@chevron-down@"); }
QFrame#toolbar QComboBox::down-arrow { image: url("@chevron-light@"); }
QCheckBox::indicator { width: 12px; height: 12px; border: 1px solid #70849C; border-radius: 3px; background: #FFFFFF; }
QCheckBox::indicator:checked { background: #1D4ED8; border-color: #1D4ED8; image: url("@check@"); }
QComboBox QAbstractItemView { background: #FFFFFF; color: #0F172A; selection-background-color: #DBEAFE;
                             selection-color: #132B59; border: 1px solid #B9C7D8; outline: 0; }
QFrame#toolbar QPushButton, QFrame#toolbar QComboBox, QFrame#processorBar QPushButton,
QFrame#dock QPushButton, QFrame#overlay QPushButton {
    background: #1E293B; color: #E2E8F0; border-color: #475569;
}
QFrame#toolbar QPushButton:hover, QFrame#toolbar QComboBox:hover, QFrame#processorBar QPushButton:hover,
QFrame#dock QPushButton:hover, QFrame#overlay QPushButton:hover { background: #334155; color: white; }
QFrame#toolbar QPushButton:focus, QFrame#toolbar QComboBox:focus, QFrame#processorBar QPushButton:focus,
QFrame#dock QPushButton:focus, QFrame#overlay QPushButton:focus { border: 2px solid #FBBF24; }
QFrame#processorBar QPushButton:checked, QFrame#overlay QPushButton:checked {
    background: #164866; color: #E0F2FE; border-color: #38BDF8; }
QFrame#processorBar QPushButton:disabled, QFrame#dock QPushButton:disabled, QFrame#overlay QPushButton:disabled {
    color: #A1AEC0; background: #1B273B; border-color: #34435B; }
QFrame#dock QPushButton#run { background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #16803D,stop:1 #116032);
    color: #FFFFFF; border: 1px solid #348B55; border-bottom: 4px solid #14532D; border-radius: 10px;
    padding: 5px 15px; font-weight: 800; }
QFrame#dock QPushButton#run[running="true"] { background: #9A4A08; border-color: #78350F; }
QFrame#dock QPushButton#step { background: #1D4ED8; color: #FFFFFF; border-color: #416DDD;
    border-bottom: 4px solid #183B99; border-radius: 10px; padding: 5px 13px; font-weight: 800; }
QFrame#dock QPushButton#run:focus, QFrame#dock QPushButton#step:focus { border: 2px solid #FBBF24; }
QLabel#pcValue { font: bold 13px 'Consolas'; color: #7DD3FC; background: #0F172A;
                 border: 1px solid #334155; border-radius: 7px; padding: 5px 9px; }
QLabel#pcValue[written="true"] { color: #6EE7B7; }
QLabel#returnStrip { color: #FFFFFF; background: #9F1239; padding: 4px; font-weight: bold; }
QLabel#emptyCue { background: #F8FAFC; color: #475569; border: 1px dashed #9AAFC9;
                  border-radius: 8px; padding: 6px; }
QLabel#eraserHint { color: #9F1239; padding: 3px; }
QFrame#builderDockBar { background: #1E293B; }
QFrame#builderDockBar QPushButton {
    background: #263449; color: #E2E8F0; border-color: #536782; font-size: 11px; padding: 3px 5px;
}
QFrame#builderDockBar QPushButton:checked { background: #365276; border-color: #86ADF0; color: white; }
QFrame#builderDockBar QPushButton:focus { border: 2px solid #FBBF24; }
QFrame#tutorPanel { background: #F8FAFC; }
QFrame#tutorSettings { background: #EDF4FC; border: 1px solid #B3C8DF; border-radius: 7px; }
QFrame#builderDiagnostic { background: #FFF1F2; border-bottom: 1px solid #FDA4AF; }
QFrame#builderDiagnostic QLabel { color: #9F1239; font-weight: bold; }
QPlainTextEdit#tutorHistory {
    background-color: #FFFFFF; border: 1px solid #CFD9E6; border-radius: 6px; padding: 3px;
}
QPlainTextEdit#tutorHistory:focus { border: 2px solid #1D4ED8; }
QFrame#proposalPreview { background: #F0F7FF; border: 1px dashed #6091C4; border-radius: 7px; }
QLabel#previewTitle { color: #173C6B; font-weight: bold; }
QListWidget#tutorPreviewRows { background: #FFFFFF; border: 1px solid #CFD9E6; font: 11px 'Consolas'; }
QPushButton#sendTutor, QPushButton#acceptTutorProposal {
    color: #FFFFFF; background: #1D4ED8; border-color: #1E40AF; font-weight: bold;
}
QPushButton#sendTutor:hover, QPushButton#acceptTutorProposal:hover { background: #1740B0; }
QPushButton#sendTutor:disabled, QPushButton#acceptTutorProposal:disabled {
    color: #475569; background: #E2E8F0; border-color: #B9C7D8;
}
QPushButton#sendTutor:focus, QPushButton#acceptTutorProposal:focus { border: 2px solid #0F172A; }
QTableView { gridline-color: #E2E8F0; border: 0; background: #FFFFFF; alternate-background-color: #F8FAFC;
             color: #0F172A; font-family: 'Consolas'; font-size: 11px; selection-background-color: #DBEAFE; }
QTableView#listing { background: #0F172A; alternate-background-color: #121F35; color: #E2E8F0;
                     selection-background-color: #253C66; selection-color: white; }
QHeaderView::section { background: #F1F5F9; color: #334155; font-weight: bold; padding: 4px;
                      border: 0; border-bottom: 1px solid #CFD9E6; }
QTableView#listing QHeaderView::section { background: #253149; color: #C8D5E8; font-size: 10px;
                                         border-bottom: 1px solid #415370; padding: 3px; }
QScrollArea { border: 0; background: transparent; }
#libraryScroll, #libraryCards { background: #FFFFFF; }
QScrollBar:vertical { background: #E9EFF6; width: 8px; border: 0; margin: 0; }
QScrollBar::handle:vertical { background: #A3B6CD; border-radius: 3px; min-height: 23px; }
QScrollBar:horizontal { background: #E9EFF6; height: 8px; border: 0; margin: 0; }
QScrollBar::handle:horizontal { background: #A3B6CD; border-radius: 3px; min-width: 23px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }
QFrame#overlay { background: #0D1526; border: 1px solid #526883; border-radius: 12px; }
QFrame#overlay:focus { border: 2px solid #FBBF24; }
QFrame#overlay QLabel { background: transparent; color: #E2E8F0; font-size: 11px; }
QFrame#overlay QLabel#overlayTitle { color: #BAE6FD; font-weight: 800; }
QFrame#overlay QLabel#overlayTip { color: #ACBCD0; font-size: 10px; }
QFrame#overlay QPushButton { padding: 2px 6px; }
QGraphicsView { border: 0; background: #0B1220; }
QGraphicsView:focus { border: 2px solid #D69624; }
QToolTip { color: #F8FAFC; background: #18263C; border: 1px solid #64748B; padding: 5px; }
"""

for icon in ("chevron-down", "chevron-light", "check"):
    STYLESHEET = STYLESHEET.replace(f"@{icon}@", resource_path(f"public/icons/{icon}.svg").as_posix())


def refresh_style(widget) -> None:
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()
