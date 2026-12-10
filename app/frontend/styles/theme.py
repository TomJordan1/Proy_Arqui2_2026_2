"""Tema claro de trabajo y superficies técnicas de TIKU (paridad visual Prototipo v7)."""
from functools import lru_cache

from PySide6.QtCore import QLibraryInfo, Qt, QTranslator
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QStyledItemDelegate

from app.backend.contracts import Family
from app.paths import resource_path

COLORS = {
    "canvas": "#E9EFF6", "surface": "#FFFFFF", "raised": "#F8FAFC",
    "text": "#0F172A", "secondary": "#475569", "disabled-text": "#526176",
    "disabled-surface": "#EDF2F7", "border": "#77879B",
    "selection": "#1D4ED8", "selected-text": "#FFFFFF", "hover": "#EAF2FF",
    "technical": "#0B1220", "technical-text": "#E2E8F0", "technical-muted": "#A6B7CE",
    "focus-dark": "#FBBF24", "link": "#1D4ED8", "visited": "#6536A7",
    "danger": "#9F1239", "warning": "#92400E", "success": "#065F46",
    "code-bg": "#233650", "chat-user": "#1E3A5F", "chat-reply": "#18263A", "chat-link": "#7DD3FC",
    "agent-accent": "#A5F3D2", "console-error": "#FDA4AF",
}

FAMILY_COLORS = {
    Family.ARITHMETIC: ("#2563EB", "#1D4ED8", "#1E3A8A", "#38BDF8"),
    Family.LOGIC: ("#4F46E5", "#4338CA", "#312E81", "#818CF8"),
    Family.SHIFT: ("#0F766E", "#115E59", "#134E4A", "#2DD4BF"),
    Family.MEMORY: ("#A34A08", "#92400E", "#78350F", "#FBBF24"),
    Family.FLOW: ("#047857", "#065F46", "#064E3B", "#34D399"),
}

STYLESHEET = """
QWidget { font-family: 'Segoe UI'; font-size: 12px; color: @text@; }
#root { background: @canvas@; }
QFrame#panel { background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 14px; }
QFrame#panel[returnActive="true"] { border: 2px solid #F97316; }

QFrame#toolbar, QFrame#processorBar { background: #131C2E; }
QFrame#processorBar { border-top-left-radius: 13px; border-top-right-radius: 13px; border-bottom: 1px solid #1E293B; }
QFrame#dock { background: #162033; border-top: 1px solid #334155; }
QFrame#surfaceBar { background: #F8FAFC; border-bottom: 1px solid #E2E8F0; }
QFrame#surfaceBar[top="true"] { border-top-left-radius: 13px; border-top-right-radius: 13px; }
QFrame#surfaceTip { background: #F8FAFC; border-top: 1px solid #E2E8F0; border-bottom-left-radius: 13px; border-bottom-right-radius: 13px; }
QFrame#cleanGroup { background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 9px; }
QFrame#cleanGroup[expanded="true"], QFrame#cleanGroup[eraser="true"] {
    background: #FFF5F5; border-color: #FCA5A5;
}
QPushButton#showClean {
    background: transparent; border: none; border-radius: 7px; padding: 3px 6px;
    color: #475569; font-size: 11px; font-weight: 700;
}
QPushButton#showClean:hover, QPushButton#showClean:checked { background: #FFE4E6; color: #BE123C; }

QLabel#panelTitle { font-size: 11px; font-weight: 800; color: #1E293B; letter-spacing: 0.4px; }
QLabel#subTitle { font-size: 11px; font-weight: 700; color: #1E293B; }
QLabel#lightTitle { color: #F8FAFC; font-size: 12px; font-weight: 800; letter-spacing: 0.4px; }
QLabel#brandName { color: #FFFFFF; font-size: 16px; font-weight: 800; letter-spacing: 0.4px; }
QLabel#brandSubtitle { color: #94A3B8; font-size: 10px; }
QLabel#archBadge {
    background: #1E3A5F; color: #BFDBFE; border: 1px solid #3B82F6;
    border-radius: 5px; padding: 1px 6px; font-family: 'Consolas'; font-size: 10px; font-weight: bold;
}
QLabel#quiet { color: #475569; font-size: 11px; }
QLabel#lightQuiet { color: #CBD5E1; font-size: 11px; font-weight: 500; }
QLabel#count {
    background: #E2E8F0; color: #334155; border-radius: 9px; padding: 2px 8px;
    font: bold 11px 'Consolas';
}
QLabel#headerDivider { background: #334155; }
QLabel#procDot { background: #38BDF8; border-radius: 5px; }
QLabel#feedbackDot { color: #34D399; font-size: 10px; font-weight: bold; }

QLabel#sessionState {
    background: #334155; color: #E2E8F0; border-radius: 11px; padding: 4px 11px;
    font-size: 11px; font-weight: 700;
}
QLabel#sessionState[state="READY"] { color: #DBEAFE; background: #1E3A8A; border: 1px solid #3B82F6; }
QLabel#sessionState[state="RUNNING"], QLabel#sessionState[state="FINISHED"] {
    color: #D1FAE5; background: #065F46; border: 1px solid #10B981;
}
QLabel#sessionState[state="PAUSED"] { color: #FEF3C7; background: #78350F; border: 1px solid #F59E0B; }
QLabel#sessionState[state="WAITING"] { color: #FEF3C7; background: #78350F; border: 1px solid #F59E0B; }
QLabel#sessionState[state="ERROR"] { color: #FFE4E6; background: #9F1239; border: 1px solid #FB7185; }

QPushButton, QToolButton, QComboBox, QLineEdit {
    background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 8px; padding: 4px 9px;
    font-weight: 600; selection-background-color: #1D4ED8; selection-color: #FFFFFF;
}
QPushButton:hover, QToolButton:hover, QComboBox:hover { background: #EFF6FF; border-color: #6D91BE; }
QPushButton:pressed, QToolButton:pressed { background: #DBEAFE; }
QPushButton:checked, QToolButton:checked { background: #DBEAFE; color: #1E3A8A; border-color: #93B4E8; }
QPushButton:focus, QToolButton:focus, QComboBox:focus, QLineEdit:focus, QTableView:focus {
    border: 2px solid #1D4ED8;
}
QPushButton:disabled, QToolButton:disabled, QComboBox:disabled {
    color: @disabled-text@; background: @disabled-surface@; border-color: #B9C7D8;
}

QDialog, QMessageBox, QInputDialog, QFileDialog {
    background: @surface@; color: @text@;
}
QMessageBox QLabel, QInputDialog QLabel { color: @text@; background: transparent; }
QMenu { color: @text@; background: @surface@; border: 1px solid @border@; padding: 4px; }
QMenu::item { color: @text@; padding: 5px 24px 5px 9px; }
QMenu::item:selected { color: @selected-text@; background: @selection@; border-radius: 4px; }
QMenu::item:disabled { color: @disabled-text@; background: @surface@; }
QMenu::separator { height: 1px; background: #CBD5E1; margin: 3px 5px; }
QAbstractItemView { color: @text@; background: @surface@; selection-color: @selected-text@; selection-background-color: @selection@; }
QLineEdit, QTextEdit, QPlainTextEdit { color: @text@; background: @surface@; placeholder-text-color: @secondary@; }
QLineEdit:disabled, QTextEdit:disabled, QPlainTextEdit:disabled { color: @disabled-text@; background: @disabled-surface@; }
QSpinBox, QSpinBox QLineEdit {
    color: @text@; background: @surface@; selection-color: @selected-text@; selection-background-color: @selection@;
}
QSpinBox { border: 1px solid @border@; padding: 3px 6px; border-radius: 5px; }
QSpinBox:focus { border: 2px solid @selection@; }
QSpinBox:disabled, QSpinBox:disabled QLineEdit { color: @disabled-text@; background: @disabled-surface@; }

QPushButton#catBtn {
    background: transparent; border: 1px solid transparent; border-radius: 8px;
    padding: 4px 8px; text-align: left; font-size: 11.5px; font-weight: 700;
}
QPushButton#catBtn:hover { background: #F1F5F9; border-color: transparent; }
QPushButton#catBtn:checked { background: #EFF6FF; border: 1px solid #BFDBFE; color: #1E3A8A; }

QPushButton#eraser {
    background: #FFF1F2; color: #BE123C; border: 1px solid #FECDD3; border-radius: 7px;
    font-size: 11px; font-weight: 700; padding: 3px 7px;
}
QPushButton#eraser:hover { background: #FFE4E6; border-color: #FDA4AF; }
QPushButton#eraser:checked {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #BE123C,stop:1 #9F1239);
    color: #FFFFFF; border: 1px solid #BE123C;
}
QPushButton#clearAll {
    background: #FFFFFF; color: #B91C1C; border: 1px solid #FECACA; border-radius: 7px;
    font-size: 11px; font-weight: 700; padding: 3px 7px;
}
QPushButton#clearAll:hover { background: #FEF2F2; border-color: #FCA5A5; }

QPushButton#baseHex, QPushButton#baseDec, QPushButton#baseBin {
    padding: 3px 9px; font-size: 11px; font-weight: 700; background: #FFFFFF; color: #334155;
    border: 1px solid #CBD5E1;
}
QPushButton#baseHex { border-top-left-radius: 8px; border-bottom-left-radius: 8px; border-top-right-radius: 0; border-bottom-right-radius: 0; border-right: none; }
QPushButton#baseDec { border-radius: 0; border-right: none; }
QPushButton#baseBin { border-top-right-radius: 8px; border-bottom-right-radius: 8px; border-top-left-radius: 0; border-bottom-left-radius: 0; }
QPushButton#baseHex:checked, QPushButton#baseDec:checked, QPushButton#baseBin:checked {
    background: #0F172A; color: #FFFFFF; border-color: #0F172A;
}

QFrame#stateCard {
    background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 11px;
}
QFrame#stateCardHeader {
    background: #F8FAFC; border-bottom: 1px solid #E2E8F0;
    border-top-left-radius: 10px; border-top-right-radius: 10px;
}
QLabel#dotRegs {
    background: #DBEAFE; color: #1E40AF; border-radius: 4px; padding: 1px 6px; font-size: 10px; font-weight: 700;
}
QLabel#dotMem {
    background: #FEF3C7; color: #92400E; border-radius: 4px; padding: 1px 6px; font-size: 10px; font-weight: 700;
}

QComboBox::drop-down { width: 17px; border: none; }
QComboBox::down-arrow { width: 9px; height: 9px; image: url("@chevron-down@"); }
QComboBox#tileOperand { padding-right: 12px; }
QComboBox#tileOperand::drop-down { width: 14px; }
QFrame#toolbar QComboBox::down-arrow, QFrame#dock QComboBox::down-arrow { image: url("@chevron-light@"); }
QCheckBox::indicator { width: 13px; height: 13px; border: 1px solid #94A3B8; border-radius: 4px; background: #FFFFFF; }
QCheckBox::indicator:checked { background: #1D4ED8; border-color: #1D4ED8; image: url("@check@"); }
QComboBox QAbstractItemView, QListView#tikuComboPopup {
    background: @surface@; color: @text@; selection-background-color: @selection@;
    selection-color: @selected-text@; border: 1px solid @border@; outline: 0;
}
QListView#tikuComboPopup::item { color: @text@; padding: 4px 7px; }
QListView#tikuComboPopup::item:hover:!selected { color: @text@; background: @hover@; }
QListView#tikuComboPopup::item:selected { color: @selected-text@; background: @selection@; }
QListView#tikuComboPopup::item:disabled { color: @disabled-text@; background: @disabled-surface@; }

QFrame#toolbar QPushButton, QFrame#toolbar QComboBox, QFrame#processorBar QPushButton,
QFrame#dock QPushButton, QFrame#dock QComboBox, QFrame#overlay QPushButton {
    background: #1E293B; color: #E2E8F0; border: 1px solid #475569;
}
QFrame#toolbar QPushButton:hover, QFrame#toolbar QComboBox:hover, QFrame#processorBar QPushButton:hover,
QFrame#dock QPushButton:hover, QFrame#dock QComboBox:hover, QFrame#overlay QPushButton:hover { background: #334155; color: #FFFFFF; }
QFrame#toolbar QPushButton:disabled, QFrame#toolbar QComboBox:disabled {
    color: @technical-muted@; background: #263449; border-color: #697D97;
}
QFrame#toolbar QPushButton:focus, QFrame#toolbar QComboBox:focus, QFrame#processorBar QPushButton:focus,
QFrame#dock QPushButton:focus, QFrame#dock QComboBox:focus, QFrame#overlay QPushButton:focus { border: 2px solid #FBBF24; }
QFrame#toolbar QPushButton#importProgram { color: #7DD3FC; }
QFrame#toolbar QPushButton#deleteProgram { background: #7F1D1D; border-color: #B91C1C; color: #FEE2E2; }
QFrame#toolbar QPushButton#deleteProgram:hover { background: #991B1B; }
QFrame#toolbar QPushButton#deleteProgram:disabled { background: #263449; color: @technical-muted@; border-color: #697D97; }
QFrame#toolbar QPushButton#mute[soundPop="true"] {
    background: #1E3A5F; border-color: #38BDF8;
}

QPushButton#phase0:hover, QPushButton#phase1:hover, QPushButton#phase2:hover, QPushButton#phase3:hover {
    background: #334155; color: #FFFFFF; border-color: #64748B;
}
QPushButton#phase0[phaseState="active"], QPushButton#phase1[phaseState="active"],
QPushButton#phase2[phaseState="active"], QPushButton#phase3[phaseState="active"] {
    background: #0EA5E9; color: #0F172A; border: 1px solid #38BDF8; font-weight: 800;
}
QPushButton#phase0[phaseState="active"]:hover, QPushButton#phase1[phaseState="active"]:hover,
QPushButton#phase2[phaseState="active"]:hover, QPushButton#phase3[phaseState="active"]:hover {
    background: #38BDF8; color: #0F172A; border-color: #7DD3FC;
}
QPushButton#phase0[phaseState="done"], QPushButton#phase1[phaseState="done"],
QPushButton#phase2[phaseState="done"], QPushButton#phase3[phaseState="done"] {
    background: #0C4A6E; color: #BAE6FD; border: 1px solid #0369A1;
}
QPushButton#phase0[phaseState="done"]:hover, QPushButton#phase1[phaseState="done"]:hover,
QPushButton#phase2[phaseState="done"]:hover, QPushButton#phase3[phaseState="done"]:hover {
    background: #0369A1; color: #F0F9FF; border-color: #38BDF8;
}
QFrame#processorBar QPushButton#guideSwitch:checked {
    background: #164866; color: #BAE6FD; border: 1px solid #38BDF8;
}
QFrame#processorBar QPushButton#replay { color: #BAE6FD; }
QFrame#processorBar QPushButton#fullscreen { padding: 5px 8px; }
QFrame#processorBar QPushButton#zoomOut {
    border-top-right-radius: 0; border-bottom-right-radius: 0; border-right: none; padding: 4px 7px;
}
QFrame#processorBar QPushButton#zoomReset {
    border-radius: 0; padding: 4px 7px; font-family: 'Consolas'; font-size: 10.5px;
}
QFrame#processorBar QPushButton#zoomIn {
    border-top-left-radius: 0; border-bottom-left-radius: 0; border-left: none; padding: 4px 7px;
}

QFrame#processorBar QPushButton:disabled, QFrame#dock QPushButton:disabled, QFrame#overlay QPushButton:disabled {
    color: @technical-muted@; background: #1B273B; border-color: #536782;
}

QFrame#dock QPushButton#reset {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #334155,stop:1 #1E293B);
    color: #FFFFFF; border: 1px solid #475569; border-bottom: 3px solid #0F172A;
    border-radius: 10px; padding: 5px 12px; font-weight: 700;
}
QFrame#dock QPushButton#reset:hover {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #475569,stop:1 #334155);
    border-color: #64748B;
}
QFrame#dock QPushButton#reset:pressed { border-bottom: 1px solid #0F172A; padding-top: 7px; }

QFrame#dock QPushButton#run {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #15803D,stop:1 #166534);
    color: #FFFFFF; border: 1px solid #4ADE80; border-bottom: 4px solid #14532D;
    border-radius: 11px; padding: 5px 17px; font-size: 13px; font-weight: 800;
}
QFrame#dock QPushButton#run:hover {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #137438,stop:1 #14532D);
}
QFrame#dock QPushButton#run:pressed { border-bottom: 1px solid #14532D; padding-top: 8px; }
QFrame#dock QPushButton#run[running="true"] {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #B45309,stop:1 #92400E);
    border-color: #FBBF24; border-bottom: 4px solid #78350F;
}
QFrame#dock QPushButton#run[running="true"]:hover {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #FBBF24,stop:1 #D97706);
    border-color: #FDE68A;
}
QFrame#dock QPushButton#run[running="true"]:pressed { border-bottom: 1px solid #78350F; padding-top: 8px; }

QFrame#dock QPushButton#step {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #2563EB,stop:1 #1D4ED8);
    color: #FFFFFF; border: 1px solid #60A5FA; border-bottom: 3px solid #1E3A8A;
    border-radius: 11px; padding: 5px 14px; font-weight: 800;
}
QFrame#dock QPushButton#step:hover {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #2457D6,stop:1 #1E40AF);
}
QFrame#dock QPushButton#step:pressed { border-bottom: 1px solid #1E3A8A; padding-top: 7px; }
QFrame#dock QPushButton#run:focus, QFrame#dock QPushButton#step:focus { border: 2px solid #FBBF24; }

QFrame#pcPill, QFrame#feedbackPill {
    background: #0F172A; border: 1px solid #334155; border-radius: 10px;
}
QLabel#pcValue {
    font: bold 13px 'Consolas'; color: #38BDF8; background: transparent; padding: 2px 4px;
}
QLabel#pcValue[written="true"] { color: #6EE7B7; }
QLabel#historyCounter {
    font: bold 11px 'Consolas'; color: #CBD5E1; padding: 0 4px;
}
QFrame#feedbackPill QPushButton {
    background: #1E293B; color: #E2E8F0; border: 1px solid #334155; border-radius: 6px;
    min-width: 22px; min-height: 20px; padding: 0px 4px; font-size: 14px; font-weight: 700;
}
QFrame#feedbackPill QPushButton:hover { background: #334155; color: #FFFFFF; border-color: #475569; }
QFrame#feedbackPill QPushButton:focus { border: 1px solid #60A5FA; }

QLabel#returnStrip {
    color: #FFFFFF;
    background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #9A3412,stop:1 #9F1239);
    padding: 5px 8px; font-size: 11px; font-weight: 800;
}
QLabel#emptyCue {
    background: #F8FAFC; color: #64748B; border: 2px dashed #CBD5E1;
    border-radius: 10px; padding: 8px 12px; font-weight: 600; margin-left: 62px;
}
QLabel#eraserHint { color: #9F1239; font-weight: 700; font-size: 11px; }

QFrame#builderDockBar { background: #1E293B; border-bottom: 1px solid #334155; }
QFrame#builderDockBar QPushButton {
    background: #263449; color: #E2E8F0; border-color: #536782; font-size: 11px; padding: 3px 7px;
}
QFrame#builderDockBar QPushButton:checked { background: #365276; border-color: #38BDF8; color: #FFFFFF; }
QFrame#builderDockBar QPushButton:focus { border: 2px solid #FBBF24; }
QFrame#tutorPanel {
    background: #0F172A; border-bottom-left-radius: 13px; border-bottom-right-radius: 13px;
    color: #E2E8F0;
}
QFrame#tutorPanel QLabel { color: #CBD5E1; background: transparent; }
QFrame#tutorPanel QLabel#tukitukiName { color: @agent-accent@; font-size: 14px; font-weight: 700; }
QFrame#tutorPanel QLabel#tukitukiProvider { color: @technical-muted@; font-size: 11px; }
QFrame#tutorPanel QComboBox#tukitukiMode { color: #E2E8F0; background: #1E293B; border-color: #64748B; }
QFrame#tutorPanel QComboBox#tukitukiMode::down-arrow { image: url("@chevron-light@"); }
QFrame#tutorPanel QLabel#tutorNoticePill {
    background: #131C2E; color: #E2E8F0; border: 1px solid #334155;
    border-radius: 7px; padding: 3px 8px; font-size: 11px; font-weight: 600;
}
QFrame#tutorPanel QLabel#tutorNoticePill[tone="error"] {
    background: #4C0519; color: #FECDD3; border-color: #BE123C;
}
QFrame#tutorPanel QLabel#tutorNoticePill[tone="warn"] {
    background: #451A03; color: #FDE68A; border-color: #B45309;
}
QFrame#tutorPanel QLabel#tutorNoticePill[tone="ok"] {
    background: #064E3B; color: #A7F3D0; border-color: #10B981;
}
QFrame#tutorPanel QCheckBox { color: #CBD5E1; font-size: 11px; spacing: 6px; }
QFrame#tutorPanel QCheckBox::indicator { background: #0B1220; border: 1px solid #475569; }
QFrame#tutorPanel QCheckBox::indicator:checked { background: #2563EB; border-color: #38BDF8; image: url("@check@"); }
QFrame#tutorPanel QLineEdit {
    background: #131C2E; color: #F8FAFC; border: 1px solid #657892;
    placeholder-text-color: @technical-muted@;
    border-radius: 8px; padding: 5px 9px; font-weight: 500;
}
QFrame#tutorPanel QLineEdit:focus { border: 1.5px solid #38BDF8; }
QFrame#tutorPanel QPushButton {
    background: #1E293B; color: #CBD5E1; border: 1px solid #334155;
    border-radius: 7px; padding: 3px 8px; font-size: 11px; font-weight: 600;
}
QFrame#tutorPanel QPushButton:hover { background: #263449; color: #FFFFFF; border-color: #38BDF8; }
QFrame#tutorPanel QPushButton:pressed { background: #0F172A; }
QFrame#tutorPanel QPushButton:disabled { color: @technical-muted@; background: #131C2E; border-color: #1E293B; }
QFrame#tutorPanel QPushButton:focus { border: 1.5px solid #FBBF24; }
QFrame#tutorPanel QPushButton#cancelTutor {
    background: #7F1D1D; color: #FEE2E2; border-color: #B91C1C; padding: 2px 8px; font-size: 10.5px;
}
QFrame#tutorPanel QPushButton#cancelTutor:hover { background: #991B1B; border-color: #F87171; }
QFrame#tutorSettings { background: #131C2E; border: 1px solid #334155; border-radius: 8px; }
QFrame#tutorActivityBar {
    background: #131C2E; border: 1px solid #1E3A5F; border-radius: 7px;
}
QLabel#tutorActivityText { color: #7DD3FC; font-size: 11px; font-weight: 600; }
QFrame#tutorExerciseCard {
    background: #131C2E; border: 1px solid #334155; border-left: 3px solid #38BDF8; border-radius: 8px;
}
QLabel#exerciseTitle { color: #F8FAFC; font-weight: 800; font-size: 11px; }
QLabel#exerciseGoalChip {
    background: #0B1220; color: #94A3B8; border: 1px solid #334155;
    border-radius: 5px; padding: 1px 6px; font-family: 'Consolas'; font-size: 10px; font-weight: 700;
}
QLabel#exerciseGoalChip[goalState="ok"] {
    background: #064E3B; color: #A7F3D0; border-color: #10B981;
}
QLabel#exerciseGoalChip[goalState="fail"] {
    background: #4C0519; color: #FECDD3; border-color: #FB7185;
}
QFrame#builderDiagnostic { background: #FFF1F2; border-bottom: 1px solid #FDA4AF; }
QFrame#builderDiagnostic QLabel { color: #9F1239; font-weight: bold; }
QTextBrowser#tutorHistory {
    background-color: @technical@; color: @technical-text@; border: 1px solid #657892;
    placeholder-text-color: @technical-muted@;
    border-radius: 9px; padding: 4px; selection-background-color: #1E3A8A; selection-color: #FFFFFF;
}
QTextBrowser#tutorHistory:focus { border: 1.5px solid #38BDF8; }
QFrame#tutorPanel QScrollBar::handle:vertical { background: #334155; border-radius: 3px; min-height: 24px; }
QFrame#tutorPanel QScrollBar::handle:vertical:hover { background: #475569; }
QLabel#tutorBadge { color: @technical-muted@; font-size: 10px; font-weight: 700; }
QLabel#tutorBadge[state="CONFIGURED"] { color: #BFDBFE; }
QLabel#tutorBadge[state="CONNECTED"] { color: #86EFAC; }
QLabel#tutorBadge[state="BUSY"] { color: #FDE68A; }
QLabel#tutorBadge[state="OFFLINE"] { color: #FED7AA; }
QLabel#tutorBadge[state="ERROR"] { color: #FECDD3; }
QFrame#tikuConsole { background: @technical@; }
QLabel#consoleStatus { background: transparent; color: @agent-accent@; font-weight: 600; }
QPlainTextEdit#consoleOutput { background: @technical@; color: @technical-text@;
    border: 1px solid #657892; border-radius: 7px; font-family: 'Consolas';
    selection-background-color: @selection@; selection-color: white; }
QDialog#tikuFloating { background: #172335; }
QDialog#tikuFloating > QPushButton { background: #263449; color: @technical-text@; border-color: #64748B; }
QDialog#tikuFloating > QPushButton:hover { background: #334155; color: #FFFFFF; }
QDialog#tikuFloating > QPushButton:focus { border: 2px solid #FBBF24; }
QLabel#budgetWarning { color: @danger@; }
QFrame#proposalPreview { background: #111C31; border: 1.5px dashed #38BDF8; border-radius: 10px; }
QLabel#previewTitle { color: #BAE6FD; font-weight: 800; font-size: 11px; }
QLabel#previewNote { color: #94A3B8; font-size: 10.5px; }
QFrame#tutorPreviewRows { background: #0B1220; border: 1px solid #1E293B; border-radius: 7px; }
QFrame#tutorPanel QPushButton#sendTutor, QFrame#tutorPanel QPushButton#acceptTutorProposal {
    color: #FFFFFF; background: @selection@; border: 1px solid #3B82F6; font-weight: 700;
}
QFrame#tutorPanel QPushButton#sendTutor:hover, QFrame#tutorPanel QPushButton#acceptTutorProposal:hover {
    background: #1D4ED8; border-color: #60A5FA;
}
QFrame#tutorPanel QPushButton#sendTutor:disabled, QFrame#tutorPanel QPushButton#acceptTutorProposal:disabled {
    color: @technical-muted@; background: #1E293B; border-color: #334155;
}
QFrame#tutorPanel QPushButton#sendTutor:focus, QFrame#tutorPanel QPushButton#acceptTutorProposal:focus {
    border: 2px solid #FBBF24;
}

QTableView {
    gridline-color: #F1F5F9; border: 0; background: #FFFFFF; alternate-background-color: #F8FAFC;
    color: @text@; font-family: 'Consolas'; font-size: 11px; selection-background-color: #DBEAFE; selection-color: #132B59;
    border-bottom-left-radius: 10px; border-bottom-right-radius: 10px;
}
QTableView#listing {
    background: #0F172A; alternate-background-color: #111C31; color: #E2E8F0;
    selection-background-color: #1E3A8A; selection-color: #FFFFFF;
    border-bottom-left-radius: 13px; border-bottom-right-radius: 13px;
}
QHeaderView::section {
    background: #F8FAFC; color: #475569; font-weight: bold; padding: 4px;
    border: 0; border-bottom: 1px solid #E2E8F0; font-size: 11px;
}
QTableView#listing QHeaderView::section {
    background: #1E293B; color: #94A3B8; font-size: 10px;
    border-bottom: 1px solid #334155; padding: 3px;
}

QScrollArea { border: 0; background: transparent; }
#libraryScroll, #libraryCards { background: #FFFFFF; }
QScrollBar:vertical { background: transparent; width: 7px; border: 0; margin: 2px; }
QScrollBar::handle:vertical { background: @border@; border-radius: 3px; min-height: 24px; }
QScrollBar::handle:vertical:hover { background: @secondary@; }
QScrollBar:horizontal { background: transparent; height: 7px; border: 0; margin: 2px; }
QScrollBar::handle:horizontal { background: @border@; border-radius: 3px; min-width: 24px; }
QScrollBar::handle:horizontal:hover { background: @secondary@; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }

QFrame#overlay {
    background: rgba(13, 21, 38, 244); border: 1px solid rgba(56, 189, 248, 95); border-radius: 14px;
}
QFrame#overlay[dragging="true"] {
    border: 1.5px solid rgba(56, 189, 248, 190);
}
QFrame#overlay:focus { border: 2px solid #FBBF24; }
QFrame#overlay QLabel { background: transparent; color: #E2E8F0; font-size: 11.5px; }
QFrame#overlay QLabel#overlayTitle { color: #BAE6FD; font-weight: 800; }
QFrame#overlay QLabel#overlayAsm {
    color: #CBD5E1; font-family: 'Consolas'; font-size: 10.5px; font-weight: 700;
}
QFrame#overlay QLabel#overlayStep { color: #94A3B8; font-family: 'Consolas'; font-size: 10px; font-weight: 700; }
QFrame#overlay QLabel#overlayTip { color: #94A3B8; font-size: 10.5px; }
QFrame#overlay QLabel#inspLiveBox {
    background: #0F172A; border: 1px solid #1E293B; border-radius: 8px;
    padding: 5px 8px; color: #7DD3FC; font-family: 'Consolas'; font-size: 10.5px;
}
QFrame#overlay QPushButton { padding: 2px 7px; border-radius: 6px; }
QFrame#overlay QPushButton#closeGuide { background: transparent; border: none; color: #94A3B8; font-size: 13px; }
QFrame#overlay QPushButton#closeGuide:hover { color: #FFFFFF; background: #1E293B; }

QGraphicsView { border: 0; background: #0B1220; }
QGraphicsView:focus { border: 2px solid #D69624; }
QToolTip { color: #F8FAFC; background: #0F172A; border: 1px solid #475569; border-radius: 6px; padding: 5px 7px; }

QLabel#tileAddress { font: bold 10.5px 'Consolas'; color: #64748B; }
QLabel#tileAddress[marker="next"] { color: #1D4ED8; }
QLabel#tileAddress[marker="executed"] { color: #047857; }
QLabel#tileAddress[marker="fault"] { color: #BE123C; }
QFrame#tileBody QLabel { color: white; font: bold 12px 'Consolas'; background: transparent; }
QFrame#tileBody QLabel#tileMnemonic { font: 800 12px 'Consolas'; color: white; margin-right: 2px; }
QFrame#tileBody QLabel#tilePunct { color: rgba(255,255,255,200); font: bold 11px 'Consolas'; }
QFrame#tileBody QComboBox, QFrame#tileBody QLineEdit {
    font: bold 11px 'Consolas'; padding: 1px 4px; background: rgba(255,255,255,245);
    color: #0F172A; border: 1px solid rgba(15,23,42,45); border-radius: 6px;
}
QFrame#tileBody QComboBox { padding-right: 12px; }
QFrame#tileBody QComboBox::drop-down { width: 14px; }
QFrame#tileBody QPushButton {
    color: white; background-color: rgba(0,0,0,50); border: 1px solid rgba(255,255,255,35);
    border-radius: 6px; font-weight: bold; font-size: 10.5px; padding: 2px 5px;
}
QFrame#tileBody QPushButton:hover { background-color: rgba(0,0,0,85); }
QFrame#tileBody QPushButton:focus { border: 2px solid #FDE68A; }
"""

for icon in ("chevron-down", "chevron-light", "check"):
    STYLESHEET = STYLESHEET.replace(f"@{icon}@", resource_path(f"public/icons/{icon}.svg").as_posix())
for token, value in COLORS.items():
    STYLESHEET = STYLESHEET.replace(f"@{token}@", value)


@lru_cache(maxsize=1)
def theme_palette() -> QPalette:
    palette = QPalette()
    role = QPalette.ColorRole
    for field, color in (
        (role.Window, "raised"), (role.Base, "surface"), (role.AlternateBase, "raised"),
        (role.Text, "text"), (role.WindowText, "text"), (role.ButtonText, "text"),
        (role.Button, "surface"), (role.PlaceholderText, "secondary"), (role.Highlight, "selection"),
        (role.HighlightedText, "selected-text"), (role.Link, "link"), (role.LinkVisited, "visited"),
        (role.ToolTipBase, "technical"), (role.ToolTipText, "technical-text"),
    ):
        palette.setColor(field, QColor(COLORS[color]))
    for field in (role.Text, role.WindowText, role.ButtonText, role.PlaceholderText):
        palette.setColor(QPalette.ColorGroup.Disabled, field, QColor(COLORS["disabled-text"]))
    return palette


def apply_theme(app: QApplication) -> None:
    if app.styleSheet() != STYLESHEET:
        app.setStyle("Fusion")
        app.styleHints().setColorScheme(Qt.ColorScheme.Light)
        translator = QTranslator(app)
        if translator.load("qtbase_es", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
            app.installTranslator(translator)
        app.setPalette(theme_palette())
        app.setStyleSheet(STYLESHEET)


class ComboItemDelegate(QStyledItemDelegate):
    def initStyleOption(self, option, index) -> None:
        super().initStyleOption(option, index)
        option.palette = theme_palette()


def style_combo_popup(combo) -> None:
    view = combo.view()
    view.setObjectName("tikuComboPopup")
    view.setPalette(theme_palette())
    view.setItemDelegate(ComboItemDelegate(view))


def refresh_style(widget) -> None:
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()
