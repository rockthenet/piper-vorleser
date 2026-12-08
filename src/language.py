"""Leichtgewichtige Spracherkennung fuer den markierten Text.

langid wird verwendet, wenn es installiert ist. Zusaetzlich gibt es eine
deterministische Heuristik als Fallback (und fuer sehr kurze Texte), damit das
Tool auch ohne zusaetzliches Modell zuverlaessig DE/EN unterscheidet.
"""

from __future__ import annotations

import re

_WORD = re.compile(r"[A-Za-zÄÖÜäöüß]+")
_GERMAN_WORDS = {
    "der", "die", "das", "den", "dem", "des", "und", "ist", "nicht", "ich",
    "ein", "eine", "einer", "für", "mit", "auf", "sich", "werden", "wird",
    "kann", "aus", "bei", "dass", "sie", "zu", "im", "am", "es", "man",
    "oder", "aber", "wie", "was", "wenn", "dann", "noch", "nur", "hat",
    "haben", "sorry", "danke", "bitte", "hier", "dort", "bitten",
}
_ENGLISH_WORDS = {
    "the", "and", "is", "not", "i", "you", "of", "to", "are", "this",
    "that", "with", "for", "it", "in", "on", "was", "be", "have", "has",
    "but", "your", "from", "we", "they", "he", "she", "his", "her", "as",
    "at", "by", "or", "if", "then", "so", "please", "thanks", "hello",
    "would", "could", "should", "there", "their", "what", "how", "when",
}
_GERMAN_CHARS = "äöüßÄÖÜ"


def heuristic(text: str) -> str:
    """Heuristik: 'de' oder 'en'."""
    words = {w.lower() for w in _WORD.findall(text)}
    de = len(words & _GERMAN_WORDS)
    en = len(words & _ENGLISH_WORDS)
    # Umlaute und Eszett sind starke deutsche Indikatoren.
    de += sum(text.count(c) for c in _GERMAN_CHARS) * 2
    # Typisch deutsche Konsonantenverbindungen, wenn sonst nichts hilft.
    if de == 0 and en == 0:
        lowered = text.lower()
        if "sch" in lowered or "ch" in lowered or "ung" in lowered:
            de += 1
        if "th" in lowered or "sh" in lowered:
            en += 1
    if de > en:
        return "de"
    if en > de:
        return "en"
    return "de"  # Default: deutscher Anwendungsfall


def detect_language(text: str, mode: str = "auto") -> str:
    """Erkennt 'de' oder 'en'. 'mode' kann auto/de/en sein."""
    mode = (mode or "auto").lower()
    if mode in ("de", "en"):
        return mode
    if not text or len(text.strip()) < 8:
        return heuristic(text)

    try:
        import langid  # type: ignore

        lang, _confidence = langid.classify(text)
        if lang == "de" or lang.startswith("de_"):
            return "de"
        if lang == "en" or lang.startswith("en_"):
            return "en"
        # Andere Sprachen: Heuristik als naheliegender Fallback.
        return heuristic(text)
    except Exception:
        return heuristic(text)
