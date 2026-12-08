"""Tray-Icon und Kontextmenue (pystray).

Weisses Sprechblasen-Icon im Ruhezustand, orange Sende-Icon, solange
Synthese oder Wiedergabe laeuft. Beide Bilder werden aus den SVGs in
resources/ erzeugt und stecken auch in der Exe.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import pystray
from PIL import Image, ImageDraw
from pystray import MenuItem as item

from paths import APP_NAME, resource_path

if TYPE_CHECKING:
    from app import AppController

log = logging.getLogger(__name__)

WHITE = (255, 255, 255, 255)
ORANGE = (217, 139, 26, 255)


def _fallback_icon(speaking: bool) -> Image.Image:
    """Einfaches Ersatz-Icon, falls die PNG-Ressource fehlt."""
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    color = ORANGE if speaking else WHITE
    if speaking:
        draw.arc((10, 14, 54, 44), start=200, end=340, fill=color, width=4)
        draw.arc((19, 22, 45, 38), start=200, end=340, fill=color, width=4)
        draw.polygon([(12, 40), (52, 40), (32, 57)], fill=color)
    else:
        draw.rounded_rectangle((4, 8, 60, 45), radius=16, outline=color, width=4)
        draw.line((18, 22, 46, 22), fill=color, width=4)
        draw.line((18, 32, 38, 32), fill=color, width=4)
        draw.line((26, 45, 22, 56, 38, 45), fill=color, width=4, joint="curve")
    return image


def _load_icon(name: str, speaking: bool) -> Image.Image:
    path = resource_path(name)
    if path.exists():
        log.info("Tray-Icon geladen: %s", path)
        return Image.open(path).convert("RGBA")
    log.warning("Tray-Icon-Ressource fehlt, verwende Fallback: %s", path)
    return _fallback_icon(speaking)


class TrayApp:
    def __init__(self, controller: "AppController") -> None:
        self.controller = controller
        self._idle = _load_icon("icon.png", speaking=False)
        self._speaking = _load_icon("icon_speaking.png", speaking=True)
        self._active = False
        self.icon = pystray.Icon(
            "PiperTray", self._idle, APP_NAME, menu=self._build_menu()
        )

    def set_active(self, active: bool) -> None:
        """Wechselt zwischen weissem und orangem Icon."""
        if active == self._active:
            return
        self._active = active
        self.icon.icon = self._speaking if active else self._idle
        log.info("Tray-Icon: %s", "spricht" if active else "bereit")

    def _build_menu(self) -> pystray.Menu:
        c = self.controller
        return pystray.Menu(
            item("Auswahl vorlesen", lambda _icon, _item: c.read_selection(), default=True),
            item("Wiedergabe stoppen", lambda _icon, _item: c.stop()),
            pystray.Menu.SEPARATOR,
            item("Einstellungen …", lambda _icon, _item: c.open_settings()),
            item("Status anzeigen", lambda _icon, _item: c.show_status()),
            item(
                "Mit Windows starten",
                lambda _icon, _item: c.toggle_autostart(),
                checked=lambda _item: c.settings.autostart,
            ),
            pystray.Menu.SEPARATOR,
            item("Beenden", lambda _icon, _item: c.quit()),
        )

    def run(self) -> None:
        log.info("Tray-Icon gestartet")
        self.icon.run()

    def stop(self) -> None:
        try:
            self.icon.stop()
        except Exception:
            log.debug("Tray stop", exc_info=True)
