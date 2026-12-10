"""Punto de arranque y composición de las dependencias de TIKU."""
import sys
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication

from app.backend.assistant.controller import AssistantController
from app.backend.assistant.credentials import CredentialStore
from app.backend.assistant.deepseek_client import DeepSeekClient
from app.backend.session.session_manager import SessionManager, SimulationFacade
from app.backend.storage.programs import ProgramRepository
from app.frontend.audio.engine import ProceduralAudioEngine
from app.frontend.main_window import MainWindow
from app.frontend.simulator_actions import SimulatorActions
from app.frontend.styles.theme import apply_theme


def create_window(directory: Path | None = None, sound: bool = True, *,
                  tutor_client: DeepSeekClient | None = None) -> MainWindow:
    apply_theme(QApplication.instance())
    if directory is None:
        data = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
        directory = Path(data) / "programs"
    session = SessionManager(ProgramRepository(directory))
    assistant = AssistantController(SimulationFacade(session), tutor_client if tutor_client is not None else DeepSeekClient(),
                                    CredentialStore(directory.parent / "deepseek.dpapi"))
    window = MainWindow(session, ProceduralAudioEngine(sound), assistant)
    assistant.bind_actions(SimulatorActions(window), session.run_completed, session.pause, window.track.flush_edits)
    return window


def main() -> int:
    application = QApplication(sys.argv)
    application.setApplicationName("TIKU")
    application.setApplicationVersion("3.0.0")
    window = create_window()
    window.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
