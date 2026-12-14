"""Streaming fuer lange Texte: erst in Satz-Chunks schneiden, dann pipelinen.

Synthese und Wiedergabe laufen als Producer/Consumer: Der Producer erzeugt
Chunks voraus (begrenzte Queue = Backpressure, wenig RAM), der Consumer spielt
Chunk 1, sobald er da ist – waehrenddessen wird schon an Chunk 2/3 gearbeitet.
So startet die Stimme nach ~1-2 s statt nach der Synthese des Gesamttextes.

Abbruch: ``cancelled`` setzen (und Audio stoppen) genuegt – Producer bricht
zwischen Chunks ab, Consumer nach dem gerade laufenden Chunk.
"""

from __future__ import annotations

import logging
import queue
import re
import threading
from typing import Any, Callable, Iterable

from pronunciation import apply_anglicism_lexicon
from spoken_text import normalize_spoken_text

log = logging.getLogger(__name__)

# Zielgroesse eines Chunks: ~240 Zeichen ≈ 15 s Sprache bei Tempo 1.0.
# Klein genug fuer schnellen Start, gross genug, dass die Satzmelodie
# (Prosodie) nicht bei jedem Teilsatz neu ansetzt.
DEFAULT_TARGET_CHARS = 240
DEFAULT_MIN_CHARS = 140
DEFAULT_MAX_CHARS = 400

# Ein-Punkt-Abkuerzungen, nach denen kein Satzende gesucht wird.
_ABBREVIATIONS = {
    "z", "b", "d", "h", "u", "a", "z.b", "d.h", "u.a", "bzw", "ca", "etc",
    "dr", "prof", "inkl", "evtl", "ggf", "bspw", "v.a", "s.o", "i.a",
}
_SENTENCE_END = ".!?…"


def _sentence_fragments(text: str) -> list[str]:
    """Zeilen an Satzenden (inkl. Schutz fuer Abkuerzungen) in Fragmente schneiden."""
    fragments: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        start = 0
        i = 0
        while i < len(line):
            if line[i] in _SENTENCE_END:
                j = i
                while j < len(line) and line[j] in _SENTENCE_END:
                    j += 1
                # Abschliessende Anfuehrungs-/Klammerzeichen mitnehmen.
                k = j
                while k < len(line) and line[k] in "\"'”’)]":
                    k += 1
                word = re.search(r"[\w.]+$", line[start:i].rstrip())
                abbrev = word.group(0).lower().strip(".") if word else ""
                is_abbrev = abbrev in _ABBREVIATIONS or len(abbrev) <= 1
                if not is_abbrev and (k >= len(line) or line[k].isspace()):
                    frag = line[start:k].strip()
                    if frag:
                        fragments.append(frag)
                    start = k
                    i = k
                    continue
                i = j
                continue
            i += 1
        tail = line[start:].strip()
        if tail:
            fragments.append(tail)
    return fragments


def _split_long(fragment: str, max_chars: int) -> list[str]:
    """Ueberlangen Satz (kein Satzende) an Nebensätzen/Leerzeichen schneiden."""
    pieces: list[str] = []
    rest = fragment
    while len(rest) > max_chars:
        window = rest[:max_chars]
        # Bevorzugt: letzte Klauselgrenze (, ; :) in der zweiten Fensterhaelfte.
        cut = -1
        for sep in (",", ";", ":"):
            pos = window.rfind(sep, max_chars // 2)
            if pos > cut:
                cut = pos + 1
        if cut < 0:
            cut = window.rfind(" ")
        if cut <= 0:
            cut = max_chars  # Wort ohne Leerzeichen (z. B. URL) – hart schneiden.
        pieces.append(rest[:cut].strip())
        rest = rest[cut:].strip()
    if rest:
        pieces.append(rest)
    return [p for p in pieces if p]


# Kurze Fragmente erben die Sprache ihrer Umgebung (Hysterese): Ein
# Einsprengsel wie "Thank you very much." in einem deutschen Text soll die
# Stimme nicht fuer einen Satz hin- und herwerfen – dafuer schlaegt dann
# das Aussprache-Lexikon (pronunciation.py) fuer die Anglizismen an.
_SHORT_FRAGMENT_CHARS = 50


def _normalize_lang(value: object) -> str:
    lang = str(value or "").lower()[:2]
    return lang if lang in ("de", "en") else "de"


def split_into_segments(
    text: str,
    language_mode: str = "auto",
    detect_language_fn: Callable[[str, str], str] | None = None,
    target_chars: int = DEFAULT_TARGET_CHARS,
    min_chars: int = DEFAULT_MIN_CHARS,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> list[tuple[str, str]]:
    """Text in (Chunk, Sprache)-Segmente schneiden – Code-Switching auf Satzebene.

    Jeder Satz bekommt seine Sprache (``language_mode`` erzwingt eine,
    sonst ``detect_language_fn`` aus ``language.py`` mit Hysterese fuer
    kurze Fragmente). Gepackt wird nur innerhalb gleicher Sprache, sodass
    englische Saetze in einem deutschen Text mit der EN-Stimme gesprochen
    werden und umgekehrt. Deutsche Segmente laufen durch das
    Anglizismen-Lexikon (``pronunciation.py``). Kein Wortverlust.
    """
    max_chars = max(50, int(max_chars))
    target_chars = max(50, min(int(target_chars), max_chars))
    min_chars = max(0, min(int(min_chars), target_chars))
    mode = (language_mode or "auto").lower()
    if mode not in ("de", "en"):
        mode = "auto"

    fragments: list[str] = []
    for frag in _sentence_fragments(text or ""):
        if len(frag) > max_chars:
            fragments.extend(_split_long(frag, max_chars))
        else:
            fragments.append(frag)

    if mode != "auto":
        langs = [mode] * len(fragments)
    elif detect_language_fn is None:
        langs = ["de"] * len(fragments)
    else:
        raw = [_normalize_lang(detect_language_fn(f, "auto")) for f in fragments]
        langs = []
        for i, frag in enumerate(fragments):
            if len(frag) >= _SHORT_FRAGMENT_CHARS:
                langs.append(raw[i])
            elif langs:
                langs.append(langs[-1])
            else:
                # Erstes Fragment ist kurz: Sprache vom naechsten langen nehmen.
                lookahead = next(
                    (raw[j] for j in range(i + 1, len(fragments))
                     if len(fragments[j]) >= _SHORT_FRAGMENT_CHARS),
                    raw[i],
                )
                langs.append(lookahead)

    segments: list[tuple[str, str]] = []
    current = ""
    current_lang = ""
    for frag, lang in zip(fragments, langs):
        # Technik-Tokens sprechbar machen (Domains, snake_case, Kürzel …),
        # danach das Anglizismen-Lexikon nur für deutsche Segmente.
        frag = normalize_spoken_text(frag, lang)
        if lang == "de":
            frag = apply_anglicism_lexicon(frag)
        if not current:
            current, current_lang = frag, lang
        elif lang != current_lang:
            segments.append((current, current_lang))
            current, current_lang = frag, lang
        elif len(current) < min_chars or len(current) + 1 + len(frag) <= target_chars:
            current = f"{current} {frag}"
        else:
            segments.append((current, current_lang))
            current, current_lang = frag, lang
    if current.strip():
        segments.append((current.strip(), current_lang or "de"))
    return segments


def split_into_chunks(
    text: str,
    target_chars: int = DEFAULT_TARGET_CHARS,
    min_chars: int = DEFAULT_MIN_CHARS,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> list[str]:
    """Nur die Chunk-Texte (kompatibel zu frueheren Aufrufern): einsprachig DE.

    Fragmente werden zu Chunks zusammengefuegt, bis ``target_chars`` erreicht
    ist (mindestens ``min_chars`` pro Chunk, sofern es Folgetext gibt).
    """
    return [
        chunk
        for chunk, _lang in split_into_segments(
            text,
            language_mode="de",
            target_chars=target_chars,
            min_chars=min_chars,
            max_chars=max_chars,
        )
    ]


def stream_speech(
    segments: Iterable[Any],
    synthesize: Callable[[Any], bytes],
    play_chunk: Callable[[bytes], object],
    cancelled: threading.Event,
    on_first_audio: Callable[[], None] | None = None,
    *,
    queue_size: int = 2,
) -> int:
    """Chunks parallel synthesieren und der Reihe nach abspielen (Producer/Consumer).

    ``synthesize`` laeuft in einem Thread und fuellt eine begrenzte Queue,
    ``play_chunk`` (blockierend bis Chunk-Ende) laeuft im aufrufenden Thread.
    Gibt die Anzahl gespielter Chunks zurueck. Synthese-/Wiedergabefehler
    werden weitergereicht – ausser der Abbruch kam von aussen (``cancelled``),
    dann ist Stille angesagt (z. B. ``SND_PURGE`` beim Stoppen).
    """
    buffer: queue.Queue[bytes | None] = queue.Queue(maxsize=max(1, queue_size))
    errors: list[BaseException] = []

    def _put(item: bytes | None) -> bool:
        while not cancelled.is_set():
            try:
                buffer.put(item, timeout=0.05)
                return True
            except queue.Full:
                continue
        return False

    def producer() -> None:
        try:
            for segment in segments:
                if cancelled.is_set():
                    break
                wav = synthesize(segment)
                if not _put(wav):
                    break
        except BaseException as exc:  # noqa: BLE001 - wird im Consumer ausgewertet
            errors.append(exc)
        finally:
            _put(None)  # Sentinel; ohne Erfolg, wenn der Consumer schon weg ist.

    worker = threading.Thread(target=producer, name="tts-producer", daemon=True)
    worker.start()

    played = 0
    try:
        while not cancelled.is_set():
            try:
                wav = buffer.get(timeout=0.05)
            except queue.Empty:
                continue
            if wav is None:
                break
            if cancelled.is_set():
                break
            if played == 0 and on_first_audio is not None:
                on_first_audio()
            play_chunk(wav)
            played += 1
    except BaseException:
        if cancelled.is_set():
            return played
        raise
    finally:
        user_cancelled = cancelled.is_set()
        cancelled.set()  # Producer auf jeden Fall entblocken.
        worker.join(timeout=2.0)
    if errors and not user_cancelled:
        raise errors[0]
    return played
