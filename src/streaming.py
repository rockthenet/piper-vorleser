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
from typing import Callable, Iterable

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


def split_into_chunks(
    text: str,
    target_chars: int = DEFAULT_TARGET_CHARS,
    min_chars: int = DEFAULT_MIN_CHARS,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> list[str]:
    """Text in sprechbare Chunks packen: Satzgrenzen, ca. Zielgroesse, kein Wortverlust.

    Fragmente werden zu Chunks zusammengefuegt, bis ``target_chars`` erreicht
    ist (mindestens ``min_chars`` pro Chunk, sofern es Folgetext gibt).
    """
    max_chars = max(50, int(max_chars))
    target_chars = max(50, min(int(target_chars), max_chars))
    min_chars = max(0, min(int(min_chars), target_chars))

    fragments: list[str] = []
    for frag in _sentence_fragments(text or ""):
        if len(frag) > max_chars:
            fragments.extend(_split_long(frag, max_chars))
        else:
            fragments.append(frag)

    chunks: list[str] = []
    current = ""
    for frag in fragments:
        if not current:
            current = frag
        elif len(current) < min_chars or len(current) + 1 + len(frag) <= target_chars:
            current = f"{current} {frag}"
        else:
            chunks.append(current)
            current = frag
    if current.strip():
        chunks.append(current.strip())
    return chunks


def stream_speech(
    text_chunks: Iterable[str],
    synthesize: Callable[[str], bytes],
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
            for text in text_chunks:
                if cancelled.is_set():
                    break
                wav = synthesize(text)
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
