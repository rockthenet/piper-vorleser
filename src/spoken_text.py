"""Spoken-Text-Normalisierung fuer Technik-Tokens (Code, URLs, Kürzel).

Die Stimme liest rohen Code unbrauchbar: Funktionsnamen als ein Wort,
Domains als Buchstabensuppe, ``URL`` als „Uhrls", ``*``/``=`` als Pause
oder Unsinn. Diese Normalisierung zerlegt solche Tokens in sprechbare
Bestandteile, bevor synthetisiert wird:

- Domains/Dateien/IPs: ``tools.wmtk.shop`` -> „Tools Punkt W M T K Punkt Shop",
  ``src/main.py`` -> „src Schrägstrich main Punkt P Y"
- snake_case/camelCase: ``ai_openrouter_reference_bytes()`` ->
  „ai openrouter reference bytes", ``OpenRouter`` -> „Open Router"
- Kürzel, die eSpeak als Wort verhunzt (URL, ID, AI, ...), und alle
  vokal-losen Grossbuchstaben-Folgen (PNG, HTTP, ...) werden buchstabiert
- Symbole: ``*`` -> „Stern", ``=`` -> „gleich", ``…`` -> „und so weiter",
  ``@`` -> „at", ``://`` faellt weg

Englische Segmente bekommen die englischen Füllwörter (dot/slash/star/
equals/and so on). Normale Prosa bleibt unverändert (Datumsangaben wie
14.12.2026 werden nicht angefasst). Geprüft gegen eSpeak-NG DE/EN.
"""

from __future__ import annotations

import re

_FILLERS = {
    "de": {
        "dot": "Punkt",
        "slash": "Schrägstrich",
        "star": "Stern",
        "equals": "gleich",
        "ellipsis": "und so weiter",
    },
    "en": {
        "dot": "dot",
        "slash": "slash",
        "star": "star",
        "equals": "equals",
        "ellipsis": "and so on",
    },
}

# Kürzel, die eSpeak-DE als Wort ausspricht ("URL" -> "Uhrls", "ID" -> "It"),
# obwohl Buchstabieren gemeint ist. Dazu alle vokal-losen Folgen (s. u.).
_ACRONYMS = {
    "URL", "ID", "AI", "IT", "API", "HTTP", "HTTPS", "IP", "DNS", "SSL",
    "TLS", "VPN", "CPU", "GPU", "SSD", "HDD", "RAM", "ROM", "BIOS", "USB",
    "HDMI", "JSON", "XML", "SQL", "UI", "UX", "OS", "PNG", "JPG", "JPEG",
    "GIF", "SVG", "PDF", "CSV",
}
_ACRONYM_EXCLUDE = {"OK", "DE", "EN", "EU", "USA", "UN"}

_VOWELS = set("AEIOUÄÖÜ")
_WORD = re.compile(r"[A-Za-zÄÖÜäöüß]+")
_DOMAIN_TOKEN = re.compile(r"[A-Za-zÄÖÜäöüß0-9]+(?:\.[A-Za-zÄÖÜäöüß0-9]+)+")
_DATE = re.compile(r"\d{1,2}\.\d{1,2}\.\d{4}")
_CAMEL_1 = re.compile(r"(?<=[a-zäöüß0-9])(?=[A-ZÄÖÜ])")
_CAMEL_2 = re.compile(r"(?<=[A-ZÄÖÜ])(?=[A-ZÄÖÜ][a-zäöüß])")


def _needs_letter_spacing(token: str) -> bool:
    """True, wenn ein Wort buchstabiert statt ausgesprochen werden soll.

    Erkennt auch Plural-Kürzel mit kleinem s: "URLs", "APIs".
    """
    if len(token) < 2 or not token.isalpha():
        return False
    base = token
    if token.endswith("s") and len(token) > 2 and token[-2].isupper():
        base = token[:-1]  # Plural-s abtrennen ("URLs" -> Kern "URL")
    if len(base) < 2 or not base.isupper():
        return False
    upper = base.upper()
    if upper in _ACRONYM_EXCLUDE:
        return False
    if upper in _ACRONYMS:
        return True
    return not any(char in _VOWELS for char in upper)


def _spell(token: str) -> str:
    return " ".join(token.upper())


def _label_spoken(label: str) -> str:
    """Ein Domain-/Datei-Label sprechbar machen."""
    if label.isdigit() or not label.isalpha():
        return label
    upper = label.upper()
    if upper in _ACRONYM_EXCLUDE:
        return label
    # Bekannte Kürzel und vokal-lose Labels (wmtk, vm, py) buchstabieren –
    # egal, ob sie im Text klein- oder grossgeschrieben sind.
    if (
        upper in _ACRONYMS
        or (upper.endswith("S") and upper[:-1] in _ACRONYMS)
        or not any(c in _VOWELS for c in upper)
    ):
        return _spell(label)
    return label


def normalize_spoken_text(text: str, lang: str = "de") -> str:
    """Technik-Tokens in einen sprechbaren Text verwandeln (s. Modul-Doku)."""
    lang = "en" if (lang or "").lower().startswith("en") else "de"
    fill = _FILLERS[lang]
    out = text or ""

    # Ellipsen zuerst (sonst frisst die Domain-Regel die Punkte).
    out = re.sub(r"…|\.\.\.+", f" {fill['ellipsis']} ", out)
    # Schema-Trenner und Klammern von Funktionsaufrufen fallen weg.
    out = out.replace("://", " ")
    out = out.replace("()", "")
    out = re.sub(r"@(?=[A-Za-zÄÖÜäöüß0-9])", " at ", out)
    # Markdown-Sterne weg, einzelne Sterne (Wildcard/Multiplikation) benennen.
    out = out.replace("**", "")
    out = out.replace("*.", f" {fill['star']} ")  # "*.vm.…"-Wildcards
    out = out.replace("*", f" {fill['star']} ")
    out = out.replace("=", f" {fill['equals']} ")
    # snake_case: Unterstriche sind Wortgrenzen.
    out = out.replace("_", " ")
    # camelCase: Wortgrenzen an Grossbuchstaben-Uebergaengen. Komplett
    # grossgeschriebene Tokens (URLs, HTTP) nicht zerlegen – die behandelt
    # der Kürzel-Durchlauf unten.
    def _camel_repl(match: re.Match[str]) -> str:
        word = match.group(0)
        if word.isupper() or _needs_letter_spacing(word):
            return word
        word = _CAMEL_1.sub(" ", word)
        return _CAMEL_2.sub(" ", word)

    out = _WORD.sub(_camel_repl, out)

    # Domains, Dateien, IPs, Versionen: Punkte als Fuellwort sprechen.
    # Deutsche Datumsangaben (14.12.2026) bleiben unberuehrt.
    def _domain_repl(match: re.Match[str]) -> str:
        token = match.group(0)
        if _DATE.fullmatch(token):
            return token
        return f" {fill['dot']} ".join(_label_spoken(p) for p in token.split("."))

    out = _DOMAIN_TOKEN.sub(_domain_repl, out)
    # Schrägstriche zwischen Woertern benennen (Brüche wie 1/2 bleiben).
    out = re.sub(
        r"(?<=[A-Za-zÄÖÜäöüß])\s*/\s*(?=[A-Za-zÄÖÜäöüß])",
        f" {fill['slash']} ",
        out,
    )
    # Kürzel buchstabieren (URL -> U R L, PNG -> P N G ...). In deutschen
    # Segmenten zählen auch die kleingeschriebenen Varianten dazu (http,
    # https, png) – im Englischen wäre "it" ein normales Wort, daher dort
    # nur die grossgeschriebenen.
    lower_acronyms = {a.lower() for a in _ACRONYMS}

    def _acronym_repl(match: re.Match[str]) -> str:
        token = match.group(0)
        if _needs_letter_spacing(token):
            return _spell(token)
        lowered = token.lower()
        if (
            lang == "de"
            and token.islower()
            and (lowered in lower_acronyms or lowered[:-1] in lower_acronyms)
        ):
            return _spell(token)
        return token

    out = _WORD.sub(_acronym_repl, out)
    # Markdown-Ueberschriften: fuehrendes "# " verschlucken (#63 bleibt:
    # eSpeak macht daraus schon "Nummer 63").
    out = re.sub(r"^#\s+", "", out.strip())
    return re.sub(r" {2,}", " ", out).strip()
