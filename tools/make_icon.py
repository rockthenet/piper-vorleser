"""Erzeugt resources/icon.png und resources/icon.ico aus resources/bubble.svg.

Minimaler SVG-Pfad-Parser (M/L/H/V/C/A/Z, absolut und relativ) mit
Kreisbogen-Sampling, gezeichnet mit Pillow in 8x-Aufloesung und danach
heruntergerechnet. Es werden nur Pillow-Abhaengigkeiten benoetigt.
"""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import List, Tuple

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "resources"

Point = Tuple[float, float]
PathPoints = List[Point]

_NUMBER = re.compile(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")
_COMMAND = re.compile(r"[MmLlHhVvCcAaZz]")



def _tokens(path_data: str) -> List[str]:
    result: List[str] = []
    for match in re.finditer(rf"{_COMMAND.pattern}|{_NUMBER.pattern}", path_data):
        result.append(match.group(0))
    return result


def _arc_points(
    x1: float,
    y1: float,
    rx: float,
    ry: float,
    phi_deg: float,
    large_arc: bool,
    sweep: bool,
    x2: float,
    y2: float,
    steps: int = 28,
) -> List[Point]:
    """SVG-Arc-Endpunkt-Parameter in Mittelpunktform umrechnen und sampeln."""
    if rx == 0 or ry == 0 or (x1 == x2 and y1 == y2):
        return [(x2, y2)]

    phi = math.radians(phi_deg)
    cos_phi, sin_phi = math.cos(phi), math.sin(phi)
    dx2, dy2 = (x1 - x2) / 2.0, (y1 - y2) / 2.0
    x1p = cos_phi * dx2 + sin_phi * dy2
    y1p = -sin_phi * dx2 + cos_phi * dy2

    scale = (x1p / rx) ** 2 + (y1p / ry) ** 2
    if scale > 1:
        factor = math.sqrt(scale)
        rx *= factor
        ry *= factor

    numerator = rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p
    denominator = rx * rx * y1p * y1p + ry * ry * x1p * x1p
    coefficient = math.sqrt(max(0.0, numerator / denominator)) if denominator else 0.0
    if large_arc == sweep:
        coefficient = -coefficient

    cxp = coefficient * rx * y1p / ry
    cyp = -coefficient * ry * x1p / rx
    center_x = cos_phi * cxp - sin_phi * cyp + (x1 + x2) / 2.0
    center_y = sin_phi * cxp + cos_phi * cyp + (y1 + y2) / 2.0

    theta1 = math.atan2((y1p - cyp) / ry, (x1p - cxp) / rx)
    theta2 = math.atan2((-y1p - cyp) / ry, (-x1p - cxp) / rx)
    delta = theta2 - theta1
    if sweep and delta < 0:
        delta += 2 * math.pi
    elif not sweep and delta > 0:
        delta -= 2 * math.pi

    points: List[Point] = []
    for index in range(1, steps + 1):
        angle = theta1 + delta * (index / steps)
        cos_a, sin_a = math.cos(angle), math.sin(angle)
        x = center_x + rx * cos_a * cos_phi - ry * sin_a * sin_phi
        y = center_y + rx * cos_a * sin_phi + ry * sin_a * cos_phi
        points.append((x, y))
    return points


def _cubic_points(
    p0: Point, c1: Point, c2: Point, p1: Point, steps: int = 16
) -> List[Point]:
    out: List[Point] = []
    for index in range(1, steps + 1):
        t = index / steps
        u = 1 - t
        x = u**3 * p0[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t**3 * p1[0]
        y = u**3 * p0[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t**3 * p1[1]
        out.append((x, y))
    return out


def parse_path(data: str) -> List[PathPoints]:
    tokens = _tokens(data)
    subpaths: List[PathPoints] = []
    current: PathPoints = []
    x = y = start_x = start_y = 0.0
    index = 0
    command = ""
    relative = False

    def number() -> float:
        nonlocal index
        value = float(tokens[index])
        index += 1
        return value

    while index < len(tokens):
        if _COMMAND.fullmatch(tokens[index]):
            command = tokens[index]
            relative = command.islower()
            command = command.upper()
            index += 1
            if command == "Z":
                if current:
                    current.append((start_x, start_y))
                    subpaths.append(current)
                    current = []
                x, y = start_x, start_y
            continue

        if command == "M":
            nx, ny = number(), number()
            x, y = (x + nx, y + ny) if relative else (nx, ny)
            if current:
                subpaths.append(current)
            current = [(x, y)]
            start_x, start_y = x, y
            command = "l" if relative else "L"
        elif command == "L":
            nx, ny = number(), number()
            x, y = (x + nx, y + ny) if relative else (nx, ny)
            current.append((x, y))
        elif command == "H":
            nx = number()
            x = x + nx if relative else nx
            current.append((x, y))
        elif command == "V":
            ny = number()
            y = y + ny if relative else ny
            current.append((x, y))
        elif command == "C":
            c1x, c1y, c2x, c2y, nx, ny = (number() for _ in range(6))
            if relative:
                c1x, c1y = x + c1x, y + c1y
                c2x, c2y = x + c2x, y + c2y
                nx, ny = x + nx, y + ny
            current.extend(_cubic_points((x, y), (c1x, c1y), (c2x, c2y), (nx, ny)))
            x, y = nx, ny
        elif command == "A":
            rx, ry, rotation = number(), number(), number()
            large, sweep = bool(number()), bool(number())
            nx, ny = number(), number()
            target = (x + nx, y + ny) if relative else (nx, ny)
            current.extend(
                _arc_points(x, y, rx, ry, rotation, large, sweep, *target)
            )
            x, y = target
        else:
            raise ValueError(f"Nicht unterstuetzter SVG-Befehl: {command}")

    if current:
        subpaths.append(current)
    return subpaths


def build_icon(
    svg_path: Path, color: Tuple[int, int, int, int], size: int = 64, supersample: int = 8
) -> Image.Image:
    svg = svg_path.read_text(encoding="utf-8")
    paths: List[PathPoints] = []
    for match in re.finditer(r"<path[^>]*\bd=\"([^\"]+)\"", svg):
        paths.extend(parse_path(match.group(1)))

    canvas = size * supersample
    scale = canvas / 24.0
    image = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    width = max(1, round(2.0 * scale))

    for points in paths:
        scaled = [(px * scale, py * scale) for px, py in points]
        if len(scaled) == 1:
            draw.ellipse(
                [scaled[0][0] - width / 2, scaled[0][1] - width / 2,
                 scaled[0][0] + width / 2, scaled[0][1] + width / 2],
                fill=color,
            )
        else:
            draw.line(scaled, fill=color, width=width, joint="curve")
            radius = width / 2
            for px, py in (scaled[0], scaled[-1]):
                draw.ellipse(
                    [px - radius, py - radius, px + radius, py + radius], fill=color
                )

    return image.resize((size, size), Image.Resampling.LANCZOS)


ICONS = [
    ("bubble.svg", (255, 255, 255, 255), "icon.png", "icon.ico"),
    ("speaking.svg", (217, 139, 26, 255), "icon_speaking.png", "icon_speaking.ico"),
]


if __name__ == "__main__":
    for svg_name, color, png_name, ico_name in ICONS:
        base = build_icon(OUT / svg_name, color, size=256)
        base.resize((64, 64), Image.Resampling.LANCZOS).save(OUT / png_name)
        base.save(
            OUT / ico_name,
            sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64)],
        )
        print(f"Icon geschrieben: {OUT / png_name}, {OUT / ico_name}")
