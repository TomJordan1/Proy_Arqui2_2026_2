"""Punto de arranque y composición de las dependencias de TIKU."""
import sys
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication

from app.backend.session.session_manager import SessionManager
from app.backend.storage.programs import ProgramRepository
from app.frontend.audio.engine import ProceduralAudioEngine
from app.frontend.main_window import MainWindow


def create_window(directory: Path | None = None, sound: bool = True) -> MainWindow:
    if directory is None:
        data = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
        directory = Path(data) / "programs"
    return MainWindow(SessionManager(ProgramRepository(directory)), ProceduralAudioEngine(sound))


def main() -> int:
    application = QApplication(sys.argv)
    application.setApplicationName("TIKU")
    application.setApplicationVersion("1.0.0")
    application.setStyle("Fusion")
    window = create_window()
    window.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
