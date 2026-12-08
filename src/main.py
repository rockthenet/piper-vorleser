"""Einstiegspunkt: Piper Vorleser (Tray-Tool)."""

from __future__ import annotations

import argparse
import logging
import logging.handlers
import sys
from pathlib import Path

# Bei direkter Ausführung liegt src/ im sys.path; PyInstaller erledigt das selbst.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app import AppController  # noqa: E402
from paths import log_path  # noqa: E402
from tray_app import TrayApp  # noqa: E402

log = logging.getLogger("piper_tray")


def setup_logging() -> None:
    path = log_path()
    handler = logging.handlers.RotatingFileHandler(
        path, maxBytes=512 * 1024, backupCount=2, encoding="utf-8"
    )
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)-7s %(threadName)-10s %(message)s")
    )
    handlers: list[logging.Handler] = [handler]
    if not getattr(sys, "frozen", False):
        stream = logging.StreamHandler(sys.stdout)
        stream.setFormatter(logging.Formatter("%(levelname)-7s %(threadName)-10s %(message)s"))
        handlers.append(stream)
    logging.basicConfig(level=logging.INFO, handlers=handlers)

    def handle_exception(exc_type, exc_value, exc_traceback) -> None:
        log.critical("Unbehandelter Fehler", exc_info=(exc_type, exc_value, exc_traceback))

    sys.excepthook = handle_exception


def main() -> int:
    parser = argparse.ArgumentParser(description="Piper Vorleser")
    parser.add_argument(
        "--minimized", action="store_true", help="nur Tray-Icon (Standardverhalten)"
    )
    parser.parse_args()

    setup_logging()
    log.info("=== Start ===")

    controller = AppController()
    controller.start()

    tray = TrayApp(controller)
    controller.tray = tray
    try:
        tray.run()
    except KeyboardInterrupt:
        log.info("Strg+C – beende")
    finally:
        controller.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
