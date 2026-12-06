#!/usr/bin/env python3
"""Generate the animated card of the GitHub profile README.

The card follows the look of the hilbert6 website (https://hilbert6.org/) and of the hilbert6 LaTeX
house style (`hilbert6.sty`):

* top left, the "h6" tile of the website's browser tab and of the articles' title block: a teal
  square (#0f766e) with a white "h" and a rose "6" (#fb7185) in bold Helvetica (TeX Gyre Heros),
  set as `\\hsixlogo` sets it;
* centred, the landing page's picture of axiom 3 of algebraic quantum field theory (local
  commutativity) lifted from 1+1 to 2+1 dimensions: the causal diamonds B, B₁ and B₂ become double
  cones, and the dashed light rays of B₁ become the light cones of its two tips, cut off where they
  leave B. The picture, with its axes, turns about the time axis of B, and every fill is
  translucent, so B₁ and B₂ are seen through one another as they pass in front of and behind
  each other;
* near the bottom, centred, the website's caption of the picture, in Open Sans;
* above and below, the teal rules of the articles' title block.

The proportions are those of the website's diagram (`static_files/axiom3-diagram-light.svg`): B has
half-diagonal 170, B₁ and B₂ have half-diagonal 45 and centres 70 to either side of the centre of B.
The scene is drawn in perspective, from a camera above the plane t = 0. The outlines are exact: the
outline of a double cone runs along its tangent rays and the arcs of its rim between them, and the
curves are written as cubic Béziers.

GitHub shows README images with `<img>`, which runs no scripts, so the animation is SMIL: the shapes
are key-framed `d` attributes, linear between key frames. SVG has no depth order, so B₁ and B₂ are
each drawn twice, once behind and once in front of the other, and each copy is shown for the half
turn in which its diamond is the farther or the nearer one. The swaps happen when the two are side
by side, at equal depth and furthest apart. The text is converted to outlines, one per glyph, because
an SVG image cannot load fonts.

Writes `assets/axiom3-card-light.svg` and `assets/axiom3-card-dark.svg`, in the colours of the
website's light and dark themes. `--frame K` writes the still key frame K instead, for checking.

Requires fontTools (`pip install fonttools`) and TeX Live, which supplies the fonts (Open Sans, TeX
Gyre Heros and TeX Gyre Termes, found with `kpsewhich`).

Usage, from the repository root: `python3 scripts/gen_profile_card.py [--frame K] [--out DIR]`.
"""

from __future__ import annotations

import argparse
import math
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"

# ------------------------------------------------------------------------------------------------
# Layout and timing
# ------------------------------------------------------------------------------------------------

WIDTH, HEIGHT = 900, 620
TILE_X, TILE_Y, TILE_SIZE = 24, 24, 64
RULE = 3  # thickness of the rules at the top and the bottom of the card
# The website's caption of the picture (`diamondCaption` in web/Site/Components.lean), in two lines.
CAPTION = ["Algebraic quantum field theory's axiom 3 in one picture: the diamonds B₁ and B₂",
           "are spacelike separated inside B, so their observables commute."]
CAPTION_SIZE, CAPTION_LEADING = 16.5, 24
CAPTION_BASELINE = HEIGHT - 52  # of the first line

PERIOD = 24  # seconds per turn
FRAMES = 72  # key frames per turn, one every 5 degrees

# ------------------------------------------------------------------------------------------------
# Geometry, in units of the radius of B (half its height). Time t is up; at the start of the turn
# x is to the right and y away from the viewer.
# ------------------------------------------------------------------------------------------------

R_BIG = 1.0
R_SMALL = 45 / 170  # radius of B₁ and B₂
OFFSET = 70 / 170  # distance of their centres from the axis of B
ELEVATION = math.radians(20)  # of the camera above the plane t = 0
DISTANCE = 5.5  # from the camera to the centre of B
UNIT = 228.0  # pixels per unit at the depth of the centre of B
FILL_BIG = 0.045  # fill opacity of each of the two sheets, front and back, of B
FILL_SMALL = 0.3  # fill opacity of B₁ and B₂, as on the website

TAU = 2 * math.pi
Vec = tuple[float, float, float]
Pt = tuple[float, float]


@dataclass(frozen=True)
class Theme:
    name: str
    accent: str  # the diamonds
    text: str  # their labels (--color-text)
    muted: str  # light cones, axes and caption (--color-text-light)
    rule: str  # the rules (--color-primary)


LIGHT = Theme("light", "#0f766e", "#333333", "#64748b", "#0f766e")
DARK = Theme("dark", "#14b8a6", "#eeeeee", "#bbbbbb", "#0d9488")
TILE_FILL, TILE_H, TILE_SIX = "#0f766e", "#ffffff", "#fb7185"


def num(v: float, digits: int = 1) -> str:
    """A number with at most `digits` decimals and no trailing zeros."""
    s = f"{v:.{digits}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def join(nums: list[str]) -> str:
    """Numbers for path data, separated by spaces except before a minus sign."""
    return "".join(n if i == 0 or n.startswith("-") else " " + n for i, n in enumerate(nums))


# ------------------------------------------------------------------------------------------------
# Text, as outlines: each glyph is defined once and placed with <use>
# ------------------------------------------------------------------------------------------------

SUBSCRIPTS = {"₀": "0", "₁": "1", "₂": "2", "₃": "3"}
SUB_SCALE, SUB_DROP = 0.64, 0.17  # size and baseline drop of a subscript, in ems of the text


class Face:
    """A font, found by its file name with `kpsewhich`."""

    def __init__(self, filename: str, key: str):
        path = subprocess.run(["kpsewhich", filename], capture_output=True, text=True).stdout.strip()
        if not path:
            raise SystemExit(f"{filename} not found; it is part of TeX Live")
        self.key = key
        self.font = TTFont(path)
        self.glyphs = self.font.getGlyphSet()
        self.cmap = self.font.getBestCmap()
        self.upem = self.font["head"].unitsPerEm
        self.hmtx = self.font["hmtx"]
        self.cap_height = self.font["OS/2"].sCapHeight / self.upem
        self.x_height = self.font["OS/2"].sxHeight / self.upem

    def name(self, ch: str) -> str:
        return self.cmap[ord(ch)]

    def advance(self, ch: str) -> int:
        """Advance width in font units."""
        return self.hmtx[self.name(ch)][0]


class RelativePen(BasePen):
    """Glyph outlines as path data with relative commands, in whole font units."""

    def __init__(self, glyph_set) -> None:
        super().__init__(glyph_set)
        self.parts: list[str] = []
        self.current = self.start = (0, 0)

    def _emit(self, cmd: str, points) -> None:
        pts = [(round(x), round(y)) for x, y in points]
        cx, cy = self.current
        self.parts.append(cmd + join([str(v) for x, y in pts for v in (x - cx, y - cy)]))
        self.current = pts[-1]

    def _moveTo(self, p) -> None:
        self._emit("m", [p])
        self.start = self.current

    def _lineTo(self, p) -> None:
        self._emit("l", [p])

    def _curveToOne(self, p1, p2, p3) -> None:
        self._emit("c", [p1, p2, p3])

    def _qCurveToOne(self, p1, p2) -> None:
        self._emit("q", [p1, p2])

    def _closePath(self) -> None:
        self.parts.append("z")
        self.current = self.start

    def _endPath(self) -> None:
        self.current = self.start


class Typesetter:
    """Sets text as <use> elements of glyph outlines collected in `defs`."""

    def __init__(self) -> None:
        self.sans = Face("OpenSans-Regular.ttf", "r")
        self.sans_semibold = Face("OpenSans-SemiBold.ttf", "s")
        self.helvetica_bold = Face("texgyreheros-bold.otf", "h")
        self.times_italic = Face("texgyretermes-italic.otf", "i")
        self.ids: dict[tuple[str, str], str] = {}
        self.defs: list[str] = []

    def glyph(self, face: Face, ch: str) -> str:
        key = (face.key, face.name(ch))
        if key not in self.ids:
            pen = RelativePen(face.glyphs)
            face.glyphs[key[1]].draw(pen)
            gid = f"{face.key}{len(self.ids)}"
            self.defs.append(f'<path id="{gid}" d="{"".join(pen.parts)}"/>')
            self.ids[key] = gid
        return self.ids[key]

    @staticmethod
    def runs(text: str, size: float) -> list[tuple[str, float, float]]:
        """Runs of (text, size, baseline drop); subscript digits become small digits."""
        out: list[tuple[str, float, float]] = []
        for ch in text:
            sub = ch in SUBSCRIPTS
            ch, s, drop = (SUBSCRIPTS[ch], size * SUB_SCALE, size * SUB_DROP) if sub else (ch, size, 0.0)
            if out and out[-1][1] == s:
                out[-1] = (out[-1][0] + ch, s, drop)
            else:
                out.append((ch, s, drop))
        return out

    def width(self, face: Face, text: str, size: float, kern: float = 0.0) -> float:
        return sum(sum(face.advance(c) for c in t) * s / face.upem + kern * len(t)
                   for t, s, _ in self.runs(text, size)) - kern

    def set(self, face: Face, text: str, size: float, x: float, y: float, anchor: str = "start",
            kern: float = 0.0) -> str:
        """`text` in `face` at `size` with its baseline at `y`, anchored at `x` (start, middle or
        end); `kern` is added between letters, in pixels."""
        x -= {"start": 0.0, "middle": 0.5, "end": 1.0}[anchor] * self.width(face, text, size, kern)
        out = []
        for run, s, drop in self.runs(text, size):
            k = s / face.upem
            uses, pos = [], 0.0
            for ch in run:
                if ch != " ":
                    xa = f' x="{num(pos, 0)}"' if round(pos) else ""
                    uses.append(f'<use href="#{self.glyph(face, ch)}"{xa}/>')
                pos += face.advance(ch) + kern / k
            out.append(f'<g transform="matrix({k:.6g} 0 0 {-k:.6g} {num(x, 2)} {num(y + drop, 2)})">'
                       + "".join(uses) + "</g>")
            x += pos * k
        return "".join(out)

    def label(self, face: Face, text: str, size: float) -> str:
        """`text` centred on (0, 0): horizontally, and vertically on its capitals."""
        return self.set(face, text, size, 0.0, face.cap_height * size / 2, "middle")


# ------------------------------------------------------------------------------------------------
# The camera
# ------------------------------------------------------------------------------------------------

def sub(a: Vec, b: Vec) -> Vec:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def turn(p: Vec, theta: float) -> Vec:
    """`p` turned by `theta` about the time axis, anticlockwise seen from above."""
    c, s = math.cos(theta), math.sin(theta)
    return (c * p[0] - s * p[1], s * p[0] + c * p[1], p[2])


class Camera:
    """A pinhole camera at elevation ELEVATION and distance DISTANCE, aimed at the centre of B."""

    def __init__(self) -> None:
        c, s = math.cos(ELEVATION), math.sin(ELEVATION)
        self.pos: Vec = (0.0, -DISTANCE * c, DISTANCE * s)
        self.up = (s, c)  # (y, t) components; the right vector is the x axis
        self.fwd = (c, -s)
        self.focal = UNIT * DISTANCE

    def _view(self, v: Vec) -> Vec:
        return (v[0], v[1] * self.up[0] + v[2] * self.up[1], v[1] * self.fwd[0] + v[2] * self.fwd[1])

    def depth(self, p: Vec) -> float:
        return self._view(sub(p, self.pos))[2]

    def project(self, p: Vec) -> Pt:
        x, y, z = self._view(sub(p, self.pos))
        return (self.focal * x / z, -self.focal * y / z)

    def project_d(self, p: Vec, dp: Vec) -> tuple[Pt, Pt]:
        """The image of `p` and the derivative of the image along `dp`."""
        x, y, z = self._view(sub(p, self.pos))
        dx, dy, dz = self._view(dp)
        f = self.focal
        return (f * x / z, -f * y / z), (f * (dx * z - x * dz) / z ** 2, -f * (dy * z - y * dz) / z ** 2)


Curve = Callable[[float], tuple[Vec, Vec]]  # parameter -> (point, derivative)


class Trace:
    """Path data of images of points and curves, in canvas coordinates (offset by `origin`), with
    relative commands. Points are rounded to tenths of a pixel before they are differenced, so the
    rounding does not accumulate. Key frames of a SMIL animation must have the same commands, which
    they do when they are traced by the same calls."""

    def __init__(self, cam: Camera, origin: Pt):
        self.cam, self.ox, self.oy, self.parts = cam, origin[0], origin[1], []
        self.current = self.start = (0, 0)  # in tenths of a pixel

    def _emit(self, cmd: str, points: list[Pt]) -> None:
        pts = [(round(10 * (x + self.ox)), round(10 * (y + self.oy))) for x, y in points]
        cx, cy = self.current
        self.parts.append(cmd + join([num((v - c) / 10) for x, y in pts for v, c in ((x, cx), (y, cy))]))
        self.current = pts[-1]

    def move(self, p: Vec) -> Trace:
        self._emit("m", [self.cam.project(p)])
        self.start = self.current
        return self

    def line(self, p: Vec) -> Trace:
        self._emit("l", [self.cam.project(p)])
        return self

    def curve(self, f: Curve, a0: float, a1: float, n: int) -> Trace:
        """The image of `f` on [a0, a1], from the current point, as `n` cubic Bézier curves."""
        h = (a1 - a0) / n
        p0, d0 = self.cam.project_d(*f(a0))
        for i in range(1, n + 1):
            p1, d1 = self.cam.project_d(*f(a0 + i * h))
            c1 = (p0[0] + h / 3 * d0[0], p0[1] + h / 3 * d0[1])
            c2 = (p1[0] - h / 3 * d1[0], p1[1] - h / 3 * d1[1])
            self._emit("c", [c1, c2, p1])
            p0, d0 = p1, d1
        return self

    def close(self) -> Trace:
        self.parts.append("z")
        self.current = self.start
        return self

    def d(self) -> str:
        return "".join(self.parts)


# ------------------------------------------------------------------------------------------------
# Double cones and light cones
# ------------------------------------------------------------------------------------------------

def rim(c: Vec, r: float) -> Curve:
    """The rim, the circle t = t_c, of the double cone with centre `c` and radius `r`."""
    return lambda a: ((c[0] + r * math.cos(a), c[1] + r * math.sin(a), c[2]),
                      (-r * math.sin(a), r * math.cos(a), 0.0))


def tangent_azimuths(cam: Camera, c: Vec, r: float) -> tuple[float, float, float, float]:
    """Azimuths of the rim points where the outline of the double cone with centre `c` and radius `r`
    leaves the rim, increasing: upper left, lower left, lower right, upper right.

    Along a ray of a cone from its tip a, the plane tangent to the cone does not change, so the ray
    is on the outline when that plane contains the camera: (a - camera) . (u, ±1) = 0 at azimuth u.
    From the upper left to the upper right azimuth, through the front, the upper cone faces the
    camera and the rim is in front; the rest of the rim is behind the double cone.
    """
    wu = sub((c[0], c[1], c[2] + r), cam.pos)
    wl = sub((c[0], c[1], c[2] - r), cam.pos)
    bu, du = math.atan2(wu[1], wu[0]), math.acos(-wu[2] / math.hypot(wu[0], wu[1]))
    bl, dl = math.atan2(wl[1], wl[0]), math.acos(wl[2] / math.hypot(wl[0], wl[1]))
    return bu + du, bl + dl, bl - dl + TAU, bu - du + TAU


def double_cone(cam: Camera, c: Vec, r: float, origin: Pt) -> tuple[str, str, str]:
    """Path data of the outline, the front of the rim and the back of the rim of a double cone."""
    ul, ll, lr, ur = tangent_azimuths(cam, c, r)
    f = rim(c, r)
    top, bottom = (c[0], c[1], c[2] + r), (c[0], c[1], c[2] - r)
    outline = (Trace(cam, origin).move(top).line(f(ul)[0]).curve(f, ul, ll, 1).line(bottom)
               .line(f(lr)[0]).curve(f, lr, ur, 1).close())
    front = Trace(cam, origin).move(f(ul)[0]).curve(f, ul, ur, 5)
    back = Trace(cam, origin).move(f(ur - TAU)[0]).curve(f, ur - TAU, ul, 3)
    return outline.d(), front.d(), back.d()


def light_cones(cam: Camera, c: Vec, r: float, theta: float, origin: Pt) -> tuple[str, str]:
    """The light cones of the tips of the double cone with centre `c` (at t = 0) and radius `r`, inside
    B: the future cone of its lower tip and the past cone of its upper tip, up to the boundary of B.
    Returns path data of their tangent rays, which continue the outline of the double cone, and of
    the curves in which they meet the boundary of B, which turn with the picture (`theta`).

    The ray from the lower tip (X, -r) in the direction (u, 1) meets the future boundary
    |x| + t = R of B at parameter ((R + r)^2 - |X|^2) / (2 (X.u + R + r)); the past cone of the upper
    tip is its mirror image in the plane t = 0.
    """
    cx, cy = c[0], c[1]
    k = (R_BIG + r) ** 2 - (cx * cx + cy * cy)

    def cone(sign: float) -> Curve:
        def f(a: float) -> tuple[Vec, Vec]:
            ca, sa = math.cos(a), math.sin(a)
            den = 2 * (cx * ca + cy * sa + R_BIG + r)
            p, dp = k / den, -2 * k * (cy * ca - cx * sa) / den ** 2
            return ((cx + p * ca, cy + p * sa, sign * (p - r)),
                    (dp * ca - p * sa, dp * sa + p * ca, sign * dp))
        return f

    future, past = cone(1.0), cone(-1.0)
    ul, ll, lr, ur = tangent_azimuths(cam, c, r)
    rays = Trace(cam, origin)
    for a in (ll, lr):
        rays.move((cx, cy, -r)).line(future(a)[0])
    for a in (ul, ur):
        rays.move((cx, cy, r)).line(past(a)[0])
    edges = Trace(cam, origin)
    for f in (future, past):
        edges.move(f(theta)[0]).curve(f, theta, theta + TAU, 6).close()
    return rays.d(), edges.d()


# ------------------------------------------------------------------------------------------------
# SMIL
# ------------------------------------------------------------------------------------------------

def key_times(times: list[float]) -> str:
    return ";".join(num(t, 4) for t in times)


def animate(attr: str, values: list[str], times: list[float] | None = None) -> str:
    kt = f' keyTimes="{key_times(times)}"' if times else ""
    return (f'<animate attributeName="{attr}" dur="{PERIOD}s" repeatCount="indefinite"{kt} '
            f'values="{";".join(values)}"/>')


def animate_transform(kind: str, values: list[str], times: list[float] | None,
                      additive: bool = False) -> str:
    kt = f' keyTimes="{key_times(times)}"' if times else ""
    add = ' additive="sum"' if additive else ""
    return (f'<animateTransform attributeName="transform" type="{kind}" dur="{PERIOD}s" '
            f'repeatCount="indefinite"{kt}{add} values="{";".join(values)}"/>')


def half_turn(seq: list[str], half: int) -> tuple[list[float], list[str]]:
    """Key times and values for a copy shown only in half `half` (0 or 1) of the turn; in the other
    half it is hidden and holds its value."""
    n = len(seq) - 1
    m = n // 2
    if half == 0:
        return [k / n for k in range(m + 1)] + [1.0], seq[: m + 1] + [seq[m]]
    return [0.0] + [k / n for k in range(m, n + 1)], [seq[m]] + seq[m:]


def shown_in_half(half: int) -> str:
    values = "visible;hidden" if half == 0 else "hidden;visible"
    return (f'<animate attributeName="visibility" dur="{PERIOD}s" repeatCount="indefinite" '
            f'calcMode="discrete" keyTimes="0;0.5" values="{values}"/>')


# ------------------------------------------------------------------------------------------------
# The card
# ------------------------------------------------------------------------------------------------

ROUND = 'fill="none" stroke-linecap="round" stroke-linejoin="round"'
AXIS_LEN, HEAD_LEN, HEAD_HALF = 56.0, 10.0, 4.5
AXIS_FADE = 0.55  # opacity lost by the x or y axis when it points straight away from the viewer


def arrow(o: Pt, d: Pt) -> tuple[str, str]:
    """Path data of a shaft from `o` along `d` and of its arrowhead."""
    tip = (o[0] + d[0], o[1] + d[1])
    n = math.hypot(*d)
    ux, uy = d[0] / n, d[1] / n
    bx, by = tip[0] - HEAD_LEN * ux, tip[1] - HEAD_LEN * uy
    shaft = f"M{join([num(o[0]), num(o[1])])}L{join([num(bx + ux), num(by + uy)])}"
    head = (f"M{join([num(tip[0]), num(tip[1])])}L{join([num(bx - HEAD_HALF * uy), num(by + HEAD_HALF * ux)])}"
            f"L{join([num(bx + HEAD_HALF * uy), num(by - HEAD_HALF * ux)])}Z")
    return shaft, head


class Card:
    def __init__(self, theme: Theme, ts: Typesetter, frame: int | None = None):
        self.theme, self.ts, self.frame = theme, ts, frame
        self.cam = Camera()
        top = self.cam.project((0, 0, R_BIG))[1]
        bottom = self.cam.project((0, 0, -R_BIG))[1]
        self.o: Pt = (WIDTH / 2, HEIGHT / 2 - (top + bottom) / 2)  # centre of B on the canvas
        frames = range(FRAMES + 1) if frame is None else [frame]
        self.thetas = [TAU * k / FRAMES for k in frames]

    def path(self, attrs: str, ds: list[str]) -> str:
        """A path, key-framed if there is more than one frame."""
        anim = animate("d", ds) if len(ds) > 1 else ""
        return f'<path {attrs} d="{ds[0]}">{anim}</path>' if anim else f'<path {attrs} d="{ds[0]}"/>'

    def tile(self) -> str:
        """The "h6" tile, as \\hsixlogo draws it: the text 0.48 of the tile, kerned by -0.02 em, its
        box (height of the "h", depth of the "6") centred."""
        ts, face = self.ts, self.ts.helvetica_bold
        size = 0.48 * TILE_SIZE
        kern = -0.02 * size
        w_h = face.advance("h") * size / face.upem
        x = TILE_X + (TILE_SIZE - ts.width(face, "h6", size, kern)) / 2
        charstrings = face.font["CFF "].cff.topDictIndex[0].CharStrings
        height = charstrings[face.name("h")].calcBounds(charstrings)[3] * size / face.upem
        depth = -charstrings[face.name("6")].calcBounds(charstrings)[1] * size / face.upem
        baseline = TILE_Y + TILE_SIZE / 2 + (height - depth) / 2
        return (f'<rect x="{TILE_X}" y="{TILE_Y}" width="{TILE_SIZE}" height="{TILE_SIZE}" '
                f'fill="{TILE_FILL}"/>'
                f'<g fill="{TILE_H}">{ts.set(face, "h", size, x, baseline)}</g>'
                f'<g fill="{TILE_SIX}">{ts.set(face, "6", size, x + w_h + kern, baseline)}</g>')

    def caption(self) -> str:
        lines = "".join(self.ts.set(self.ts.sans, line, CAPTION_SIZE, WIDTH / 2,
                                    CAPTION_BASELINE + i * CAPTION_LEADING, "middle")
                        for i, line in enumerate(CAPTION))
        return f'<g fill="{self.theme.muted}">{lines}</g>'

    def small(self, name: str, start: float, half: int | None) -> str:
        """The diamond `name`, centred at (start, 0, 0) at the start of the turn; for the animation, a
        copy shown in half `half` of the turn."""
        th, cam, o = self.theme, self.cam, self.o
        shapes, moves, scales = [], [], []
        for theta in self.thetas:
            c = turn((start, 0, 0), theta)
            shapes.append(double_cone(cam, c, R_SMALL, o))
            p = cam.project(c)
            moves.append(f"{num(p[0] + o[0], 2)},{num(p[1] + o[1], 2)}")
            scales.append(num(DISTANCE / cam.depth(c), 4))
        outline, front, back = (list(x) for x in zip(*shapes))

        def path(attrs: str, ds: list[str]) -> str:
            if half is None:
                return f'<path {attrs} d="{ds[0]}"/>'
            times, values = half_turn(ds, half)
            return f'<path {attrs} d="{values[0]}">{animate("d", values, times)}</path>'

        g = [path(f'{ROUND} stroke="{th.accent}" stroke-opacity="0.5" stroke-width="1.2"', back),
             path(f'fill="{th.accent}" fill-opacity="{FILL_SMALL}" stroke="{th.accent}" '
                  f'stroke-width="2" stroke-linejoin="round"', outline),
             path(f'{ROUND} stroke="{th.accent}" stroke-width="1.6"', front)]
        # The label lies in the plane t = 0, at the centre of the diamond.
        text = self.ts.label(self.ts.sans_semibold, name, 18)
        if half is None:
            g.append(f'<g fill="{th.text}" transform="translate({moves[0].replace(",", " ")}) '
                     f'scale({scales[0]})">{text}</g>')
            return "<g>" + "".join(g) + "</g>"
        times, mv = half_turn(moves, half)
        sc = half_turn(scales, half)[1]
        g.append(f'<g fill="{th.text}" transform="translate({mv[0].replace(",", " ")}) scale({sc[0]})">'
                 f'{animate_transform("translate", mv, times)}'
                 f'{animate_transform("scale", sc, times, additive=True)}{text}</g>')
        hidden = ' visibility="hidden"' if half == 1 else ""
        return f"<g{hidden}>{shown_in_half(half)}" + "".join(g) + "</g>"

    def axes(self) -> str:
        """The axes, below left of B, as on the website: t up, and x and y in the plane t = 0,
        turning with the picture (x points from B₁ to B₂) and seen from the camera's elevation.

        An axis that points away from the viewer lies along the t axis when it points straight
        away, so it fades as it turns away, and its label moves off the t axis to the right."""
        th, ts = self.theme, self.ts
        face, size = ts.times_italic, 17.0
        line, fill = f'{ROUND} stroke="{th.muted}" stroke-width="1.5"', f'fill="{th.muted}"'
        o = (self.o[0] - 1.22 * UNIT, self.o[1] + 0.84 * UNIT)
        t_len = AXIS_LEN * math.cos(ELEVATION)
        shaft, head = arrow(o, (0.0, -t_len))
        t_label = ts.set(face, "t", size, o[0] + 5, o[1] - t_len - 9 + face.x_height * size)
        out = [f'<path {line} d="{shaft}"/><path {fill} d="{head}"/><g {fill}>{t_label}</g>']
        for name, phase in (("x", 0.0), ("y", math.pi / 2)):
            shafts, heads, moves, fades = [], [], [], []
            for theta in self.thetas:
                a = theta + phase
                d = (AXIS_LEN * math.cos(a), -AXIS_LEN * math.sin(a) * math.sin(ELEVATION))
                shaft, head = arrow(o, d)
                shafts.append(shaft)
                heads.append(head)
                n = math.hypot(*d)
                ux, uy = d[0] / n, d[1] / n
                side = 9.0 * max(0.0, -uy) * (1.0 - abs(ux))
                moves.append(f"{num(o[0] + d[0] + 10 * ux + side, 2)},{num(o[1] + d[1] + 10 * uy, 2)}")
                fades.append(num(1 - AXIS_FADE * max(0.0, math.sin(a)), 3))
            label = ts.set(face, name, size, 1.5, face.x_height * size / 2, "middle")
            moving = len(self.thetas) > 1
            out.append(f'<g opacity="{fades[0]}">{animate("opacity", fades) if moving else ""}'
                       f'{self.path(line, shafts)}{self.path(fill, heads)}'
                       f'<g {fill} transform="translate({moves[0].replace(",", " ")})">'
                       f'{animate_transform("translate", moves, None) if moving else ""}{label}</g></g>')
        return "".join(out)

    def diagram(self) -> str:
        th, cam, o = self.theme, self.cam, self.o
        out = []
        # B is still: it is symmetric about the axis it turns about.
        outline, front, back = double_cone(cam, (0, 0, 0), R_BIG, o)
        # Back sheet of B and the back of its rim.
        out.append(f'<path fill="{th.accent}" fill-opacity="{FILL_BIG}" d="{outline}"/>')
        out.append(f'<path {ROUND} stroke="{th.accent}" stroke-opacity="0.45" stroke-width="1.5" '
                   f'd="{back}"/>')
        # The light cones of B₁, dashed as on the website.
        cones = [light_cones(cam, turn((-OFFSET, 0, 0), t), R_SMALL, t, o) for t in self.thetas]
        dash = f'{ROUND} stroke="{th.muted}" stroke-width="1.5" stroke-dasharray="5 5"'
        out.append(self.path(dash, [c[0] for c in cones]))
        out.append(self.path(f'{dash} stroke-opacity="0.7"', [c[1] for c in cones]))
        # B₁ and B₂, the farther first. B₁ is the nearer in the first half of the turn.
        if self.frame is None:
            out += [self.small("B₁", -OFFSET, 1), self.small("B₂", OFFSET, 0),
                    self.small("B₁", -OFFSET, 0), self.small("B₂", OFFSET, 1)]
        else:
            pair = [("B₁", -OFFSET), ("B₂", OFFSET)]
            b1_near = math.sin(self.thetas[0]) > 0
            for name, start in (pair[::-1] if b1_near else pair):
                out.append(self.small(name, start, None))
        # Front sheet of B, its outline and the front of its rim.
        out.append(f'<path fill="{th.accent}" fill-opacity="{FILL_BIG}" stroke="{th.accent}" '
                   f'stroke-width="2" stroke-linejoin="round" d="{outline}"/>')
        out.append(f'<path {ROUND} stroke="{th.accent}" stroke-width="1.6" d="{front}"/>')
        # The label of B, on its axis near the top tip, as on the website.
        lx, ly = cam.project((0, 0, 0.73))
        size = 24
        out.append(f'<g fill="{th.text}">'
                   f'{self.ts.set(self.ts.sans_semibold, "B", size, lx + o[0], ly + o[1] + self.ts.sans_semibold.cap_height * size / 2, "middle")}</g>')
        out.append(self.axes())
        return "\n".join(out)

    def svg(self) -> str:
        title = "h6: axiom 3 of algebraic quantum field theory, in two dimensions of space and one of time"
        desc = ("A causal diamond B, a translucent double cone, turns about its time axis. Inside it two "
                "smaller diamonds B₁ and B₂ circle the axis, passing in front of and behind one "
                "another, and the dashed light cones of the tips of B₁ never reach B₂. "
                + " ".join(CAPTION))
        rules = "".join(f'<rect x="0" y="{y}" width="{WIDTH}" height="{RULE}" fill="{self.theme.rule}"/>'
                        for y in (0, HEIGHT - RULE))
        body = "\n".join([rules, self.tile(), self.diagram(), self.caption()])
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" '
                f'width="{WIDTH}" height="{HEIGHT}" role="img" aria-labelledby="title desc">\n'
                f'<title id="title">{title}</title>\n<desc id="desc">{desc}</desc>\n'
                f'<defs>{"".join(self.ts.defs)}</defs>\n{body}\n</svg>\n')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--frame", type=int, help="write the still key frame FRAME (0 to 71) instead")
    parser.add_argument("--out", type=Path, default=ASSETS, help="output directory")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for theme in (LIGHT, DARK):
        ts = Typesetter()
        svg = Card(theme, ts, args.frame).svg()
        suffix = "" if args.frame is None else f"-{args.frame:03d}"
        path = args.out / f"axiom3-card-{theme.name}{suffix}.svg"
        path.write_text(svg, encoding="utf-8")
        print(f"wrote {path} ({len(svg.encode()) / 1024:.1f} KiB)")


if __name__ == "__main__":
    main()
