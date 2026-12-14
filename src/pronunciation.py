"""Aussprache-Lexikon fuer Anglizismen in deutschen Saetzen.

Die deutsche Stimme phonemisiert englische Woerter mit deutschen Regeln –
manche werden dabei verhunzt (aus "Deadline" wird "Deh-ad-Liine").
Dieses Lexikon ersetzt eine kurze, gepruefte Liste haeufiger Tech-/Business-
Anglizismen durch eine eingedeutschte Schreibweise, die eSpeak-DE so
ausspricht, dass es moeglichst wie Englisch klingt (mit eSpeak-NG
DE vs. EN gegengecheckt, z. B. "Deadline" -> "Dedlein",
"Upgrade" -> "Appgreid", "Cloud" -> "Klaud").

Bewusst klein: Woerter, die eSpeak-DE schon englisch-nah spricht
(Download, Meeting-Umfeld, Browser, Server, Chat, Team ...), stehen
nicht drin. Es wird nur auf deutschsprachige Segmente angewandt –
englische Saetze bekommen ohnehin die EN-Stimme (s. streaming.py).
Die Ersetzung veraendert nur den gesprochenen Text, nie die Auswahl
des Nutzers.
"""

from __future__ import annotations

import re

# Wort (kleingeschrieben) -> eingedeutschte Aussprache-Schreibweise.
ANGLIZISMEN: dict[str, str] = {
    "upgrade": "Appgreid",
    "streaming": "Striiming",
    "cloud": "Klaud",
    "sales": "Seils",
    "support": "Sepport",
    "homeoffice": "Homeoffis",
    "livestream": "Leivstriim",
    "blog": "Blogg",
    "vlog": "Wilogg",
    "hub": "Habb",
    "feedback": "Fiidbeck",
    "smartphone": "Smartfaun",
    "password": "Pässwörd",
    "creator": "Kriejter",
    "influencer": "Influenser",
    "interview": "Interwju",
    "deadline": "Dedlein",
    "headline": "Hedlein",
    "remote": "Rimaut",
    "consulting": "Konsalting",
    "meeting": "Mieting",
}

_WORD_RE = re.compile(r"[A-Za-zÄÖÜäöüß]+")


def apply_anglicism_lexicon(text: str) -> str:
    """Ersetzt bekannte Anglizismen durch aussprachefreundliche Schreibweisen.

    Erhaelt Grossschreibung am Wortanfang und einfache Plural-s am Ende
    ("Deadlines" -> "Dedleins"). Alles andere bleibt unveraendert.
    """

    def _replace(match: re.Match[str]) -> str:
        word = match.group(0)
        lowered = word.lower()
        replacement = ANGLIZISMEN.get(lowered)
        suffix = ""
        if replacement is None and lowered.endswith("s"):
            base = ANGLIZISMEN.get(lowered[:-1])
            if base is not None:
                replacement = base
                suffix = "s"
        if replacement is None:
            return word
        replacement += suffix
        if word[:1].isupper():
            replacement = replacement[:1].upper() + replacement[1:]
        return replacement

    return _WORD_RE.sub(_replace, text)
