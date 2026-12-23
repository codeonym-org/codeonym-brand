"""Build the codeonym-oss and codeonym-org logos: isometric floating screens.

    pip install shapely fonttools brotli cairosvg
    python orgs/source/build_orgs.py

Writes orgs/svg (masters, pure paths) and orgs/export (PNG).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import cairosvg
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from shapely.affinity import affine_transform, translate
from shapely.geometry import LineString, Point, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

ORGS = Path(__file__).resolve().parents[1]
FONT = TTFont(Path(__file__).parent / "fonts" / "geist-sans-500.woff2")

INK, PAPER = "#141416", "#fafafa"
Tone = Literal["near", "near_edge", "mid", "mid_edge", "far", "far_edge"]
Palette = dict[Tone, str]
ON_DARK: Palette = {
    "near": "#fafafa", "near_edge": "#b4b4bb",
    "mid": "#a0a0a8", "mid_edge": "#66666e",
    "far": "#505058", "far_edge": "#303036",
}
ON_LIGHT: Palette = {
    "near": "#141416", "near_edge": "#55555c",
    "mid": "#74747c", "mid_edge": "#a0a0a8",
    "far": "#b4b4bb", "far_edge": "#d6d6da",
}

COS30 = math.sqrt(3) / 2
Plane = Literal["top", "left"]
PLANES: dict[Plane, tuple[float, float, float, float]] = {
    "top": (COS30, -COS30, 0.5, 0.5),
    "left": (COS30, 0, 0.5, 1),
}
DEPTH = (9 * COS30, -4.5)  # how thick an upright screen is, going back


def rounded(w: float, h: float, r: float) -> BaseGeometry:
    return box(-w / 2 + r, -h / 2 + r, w / 2 - r, h / 2 - r).buffer(r, 64)


def stroke(points: list[tuple[float, float]], width: float) -> BaseGeometry:
    return LineString(points).buffer(width / 2, 64)


def letter_c(cx: float, cy: float, r: float, width: float, mouth: float = 42) -> BaseGeometry:
    angles = (math.radians(mouth + (360 - 2 * mouth) * i / 160) for i in range(161))
    return stroke([(cx + r * math.cos(a), cy + r * math.sin(a)) for a in angles], width)


def window_dots(w: float, h: float, r: float = 5) -> BaseGeometry:
    return unary_union([Point(-w / 2 + 20 + i * 17, -h / 2 + 20).buffer(r, 48) for i in range(3)])


def path_data(shape: BaseGeometry) -> str:
    rings = [
        ring
        for part in getattr(shape, "geoms", [shape])
        if part.geom_type == "Polygon" and part.area >= 0.5
        for ring in (part.exterior, *part.interiors)
    ]
    return "".join(
        "M" + "L".join(f"{x:.2f} {y:.2f}" for x, y in list(ring.simplify(0.012).coords)[:-1]) + "Z"
        for ring in rings
    )


@dataclass
class Mark:
    """Screens painted back to front. Each one cuts a real gap out of those behind it."""

    layers: list[tuple[BaseGeometry, Tone]] = field(default_factory=list)

    def screen(
        self, plane: Plane, at: tuple[float, float], size: tuple[float, float], radius: float,
        tone: Literal["near", "mid", "far"], depth: tuple[float, float], gap: float,
        cutout: BaseGeometry | None = None,
    ) -> None:
        matrix = [*PLANES[plane], *at]
        face = affine_transform(rounded(*size, radius), matrix)
        body = face.union(translate(face, *depth)).convex_hull
        behind = body.buffer(gap, 64)
        self.layers = [(shape.difference(behind), t) for shape, t in self.layers]
        edge: Tone = f"{tone}_edge"  # type: ignore[assignment]
        self.layers.append((body.difference(face), edge))
        self.layers.append((face.difference(affine_transform(cutout, matrix)) if cutout else face, tone))

    def fitted(self, size: float, canvas: float = 256) -> Mark:
        x0, y0, x1, y1 = unary_union([shape for shape, _ in self.layers]).bounds
        k = size / max(x1 - x0, y1 - y0)
        matrix = [k, 0, 0, k, canvas / 2 - k * (x0 + x1) / 2, canvas / 2 - k * (y0 + y1) / 2]
        return Mark([(affine_transform(shape, matrix), tone) for shape, tone in self.layers])

    def svg(self, palette: Palette) -> str:
        return "".join(
            f'<path fill="{palette[tone]}" fill-rule="evenodd" d="{path_data(shape)}"/>'
            for shape, tone in self.layers
        )


def oss_mark() -> Mark:
    """Three floating terminals. The front one is typing `C_`."""
    mark, size = Mark(), (156, 124)
    mark.screen("left", (50, -58), size, 19, "far", DEPTH, 7, window_dots(*size))
    mark.screen("left", (12, -14), size, 19, "mid", DEPTH, 7, window_dots(*size))
    typed = unary_union([window_dots(*size), letter_c(-22, 13, 29, 16.5), stroke([(24, 42), (54, 42)], 16.5)])
    mark.screen("left", (-26, 30), size, 19, "near", DEPTH, 7, typed)
    return mark.fitted(204)


def oss_small() -> Mark:
    mark, size, depth = Mark(), (156, 124), (12 * COS30, -6)
    mark.screen("left", (26, -32), size, 24, "mid", depth, 10)
    typed = letter_c(-24, 0, 33, 21).union(stroke([(34, 33), (54, 33)], 21))
    mark.screen("left", (-18, 20), size, 24, "near", depth, 10, typed)
    return mark.fitted(212)


def _room(side: float, height: float, thickness: float, gap: float, cutout: Callable[[float], BaseGeometry] | None) -> Mark:
    """Roof, floor and front screen: together they read as a C."""
    mark, down = Mark(), (0, thickness)
    mark.screen("top", (0, height / 2), (side, side), 24, "mid", down, gap)
    mark.screen("top", (0, -height / 2), (side, side), 24, "near", down, gap)
    wall = height - thickness - 2 * gap - 2
    at = (-side / 2 * COS30 - 3, side / 4 + thickness / 2)
    mark.screen("left", at, (side - 6, wall), 20, "near", DEPTH, gap, cutout(wall) if cutout else None)
    return mark


def org_mark() -> Mark:
    prompt = unary_union([stroke([(-34, -14), (-8, 12), (-34, 38)], 15.5), stroke([(8, 38), (38, 38)], 15.5)])
    return _room(136, 150, 11, 8, lambda wall: unary_union([window_dots(136, wall, 4.8), prompt])).fitted(206)


def org_small() -> Mark:
    return _room(136, 140, 14, 10, None).fitted(214)


def text(value: str, size: float, x: float, y: float, fill: str) -> tuple[str, float]:
    glyphs, cmap, em = FONT.getGlyphSet(), FONT.getBestCmap(), FONT["head"].unitsPerEm
    paths, advance, k = [], 0.0, size / em
    for char in value:
        pen = SVGPathPen(glyphs)
        glyph = glyphs[cmap[ord(char)]]
        glyph.draw(pen)
        paths.append(f'<path transform="translate({advance:.0f} 0)" d="{pen.getCommands()}"/>')
        advance += glyph.width - 0.02 * em
    group = f'<g fill="{fill}" transform="translate({x} {y}) scale({k:.5f} {-k:.5f})">{"".join(paths)}</g>'
    return group, advance * k


def document(width: float, height: float, body: str, title: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:g} {height:g}" role="img" aria-label="{title}">'
        f"<title>{title}</title>{body}</svg>\n"
    )


def tile(mark: Mark, radius: float = 0) -> str:
    return f'<rect width="256" height="256" rx="{radius:g}" fill="{INK}"/>{mark.svg(ON_DARK)}'


def banner(mark: Mark, name: str, line: str) -> str:
    art = f'<g transform="translate(96 20) scale(1.40625)">{mark.svg(ON_DARK)}</g>'
    return document(
        1600, 400,
        f'<rect width="1600" height="400" rx="28" fill="{INK}"/>{art}'
        + text(name, 116, 540, 214, PAPER)[0] + text(line, 37, 546, 286, "#a0a0a8")[0],
        f"{name}: {line}",
    )


@dataclass(frozen=True)
class Org:
    name: str
    line: str
    mark: Callable[[], Mark]
    small: Callable[[], Mark]


ORG_LIST = (
    Org("codeonym-oss", "Open source for the agentic era", oss_mark, oss_small),
    Org("codeonym-org", "Software and AI agent systems, engineered for production", org_mark, org_small),
)


def main() -> None:
    svg_dir, png_dir = ORGS / "svg", ORGS / "export"
    svg_dir.mkdir(exist_ok=True)
    png_dir.mkdir(exist_ok=True)

    def save(name: str, svg: str, width: int) -> None:
        (svg_dir / f"{name}.svg").write_text(svg, encoding="utf-8")
        cairosvg.svg2png(bytestring=svg.encode(), write_to=str(png_dir / f"{name}.png"), output_width=width)

    for org in ORG_LIST:
        mark = org.mark()
        save(f"{org.name}-avatar", document(256, 256, tile(mark), org.name), 1024)
        save(f"{org.name}-favicon", document(256, 256, tile(org.small(), 52), org.name), 512)
        for suffix, palette, ink in (("on-dark", ON_DARK, PAPER), ("on-light", ON_LIGHT, INK)):
            save(f"{org.name}-mark-{suffix}", document(256, 256, mark.svg(palette), org.name), 1024)
            word, width = text(org.name, 140, 280, 176, ink)
            save(f"{org.name}-logo-{suffix}", document(round(292 + width), 256, mark.svg(palette) + word, org.name), 1800)
        save(f"{org.name}-banner", banner(mark, org.name, org.line), 1600)
    save("codeonym-banner", banner(oss_mark(), "codeonym", "AI agents engineer and software engineer"), 1600)


if __name__ == "__main__":
    main()
