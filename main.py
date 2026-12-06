#!/usr/bin/env python3
"""The World Today - one-page newspaper front page for a single day's world news.

Renders a 1024x1024 PNG newspaper-style page: masthead, one lead story with an
illustrated scene, six story cards with small drawn scenes, and an "In brief"
strip. Every story names its news source and date on the page.

The renderer uses ONLY the Python standard library: a bytearray framebuffer,
hand-written drawing primitives (rectangles, ellipses, polygons, arcs,
rounded rectangles, thick lines), a pre-rendered glyph atlas in glyphs.py
(generated locally from the bundled DejaVu fonts by tools/make_glyphs.py),
and a hand-written PNG encoder (zlib + struct). No Pillow and no system
fonts are needed at runtime, so this runs in a bare python:3.13-slim image.
All artwork is drawn with the primitives in this file; no third-party
images are used.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import math
import struct
import zlib

import glyphs as _glyphs

W = H = 1024
PAPER = (247, 242, 231)
INK = (26, 26, 46)
MUTED = (90, 86, 78)
RED = (176, 42, 42)
TEAL = (20, 102, 107)
GOLD = (176, 132, 42)
RULE = (26, 26, 46)
CARD_BG = (255, 253, 247)
CARD_LINE = (205, 196, 175)

HERE = os.path.dirname(os.path.abspath(__file__))

SERIF_B = "DejaVuSerif-Bold.ttf"
SERIF = "DejaVuSerif.ttf"
SANS = "DejaVuSans.ttf"
SANS_B = "DejaVuSans-Bold.ttf"

_FONT_KEYS = {
    SERIF_B: "SERIF_B",
    SERIF: "SERIF",
    SANS: "SANS",
    SANS_B: "SANS_B",
}


# ---------------------------------------------------------------- fonts
class Font:
    """One (font, size) entry from the pre-rendered glyph atlas."""

    __slots__ = ("name", "size", "glyphs", "kern", "line_height")

    def __init__(self, name, size):
        key = _FONT_KEYS[name]
        size_x2 = int(round(size * 2))
        data = _glyphs.FONTS_DATA.get((key, size_x2))
        if data is None:  # nearest available size, should not happen
            available = [s for (k, s) in _glyphs.FONTS_DATA if k == key]
            size_x2 = min(available, key=lambda s: abs(s - size_x2))
            data = _glyphs.FONTS_DATA[(key, size_x2)]
        self.name = name
        self.size = size_x2 / 2.0
        self.glyphs = data["glyphs"]
        self.kern = data["kern"]
        self.line_height = data["line_height"]


_FONT_CACHE = {}


def F(name, size):
    cache_key = (name, int(round(size * 2)))
    font = _FONT_CACHE.get(cache_key)
    if font is None:
        font = Font(name, size)
        _FONT_CACHE[cache_key] = font
    return font


# ---------------------------------------------------------------- canvas
def _r(v):
    return int(round(v))


def _i(v):
    # PIL converts float shape coordinates with int() truncation.
    return int(v)


class Draw:
    """Minimal drawing surface with the subset of the PIL ImageDraw API
    this page uses, implemented on a bytearray RGB framebuffer."""

    def __init__(self, w, h, bg):
        self.W = w
        self.H = h
        self.buf = bytearray(bytes(bg) * (w * h))

    # -- low level -----------------------------------------------------
    def _span(self, y, x0, x1, c):
        if y < 0 or y >= self.H:
            return
        if x0 > x1:
            x0, x1 = x1, x0
        if x1 < 0 or x0 >= self.W:
            return
        x0 = max(x0, 0)
        x1 = min(x1, self.W - 1)
        off = (y * self.W + x0) * 3
        self.buf[off:off + 3 * (x1 - x0 + 1)] = bytes(c) * (x1 - x0 + 1)

    def _px(self, x, y, c):
        if 0 <= x < self.W and 0 <= y < self.H:
            off = (y * self.W + x) * 3
            self.buf[off] = c[0]
            self.buf[off + 1] = c[1]
            self.buf[off + 2] = c[2]

    # -- shapes --------------------------------------------------------
    def rectangle(self, xy, fill=None, outline=None, width=1):
        x0, y0, x1, y1 = (_i(v) for v in xy)
        if x0 > x1:
            x0, x1 = x1, x0
        if y0 > y1:
            y0, y1 = y1, y0
        if fill is not None:
            for y in range(y0, y1 + 1):
                self._span(y, x0, x1, fill)
        if outline is not None:
            for i in range(width):
                self._span(y0 + i, x0, x1, outline)
                self._span(y1 - i, x0, x1, outline)
                for y in range(y0, y1 + 1):
                    self._px(x0 + i, y, outline)
                    self._px(x1 - i, y, outline)

    def _ellipse_span(self, y, cx, cy, rx, ry):
        # PIL ellipse model: integer pixel points (x, y) satisfying
        # ((x-cx)/rx)^2 + ((y-cy)/ry)^2 <= 1 with rx = (x1-x0+1)/2.
        if rx <= 0 or ry <= 0:
            return None
        dy = (y - cy) / ry
        if dy < -1.0 or dy > 1.0:
            return None
        dx = rx * math.sqrt(max(0.0, 1.0 - dy * dy))
        xa = int(math.ceil(cx - dx))
        xb = int(math.floor(cx + dx))
        if xb < xa:
            return None
        return xa, xb

    def ellipse(self, xy, fill=None, outline=None, width=1):
        x0, y0, x1, y1 = (_i(v) for v in xy)
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        rx, ry = (x1 - x0 + 1) / 2.0, (y1 - y0 + 1) / 2.0
        for y in range(y0, y1 + 1):
            outer = self._ellipse_span(y, cx, cy, rx, ry)
            if outer is None:
                continue
            xa, xb = outer
            if fill is not None:
                self._span(y, xa, xb, fill)
            if outline is not None:
                inner = self._ellipse_span(y, cx, cy, rx - width, ry - width)
                if inner is None:
                    self._span(y, xa, xb, outline)
                else:
                    ia, ib = inner
                    if ia > xa:
                        self._span(y, xa, ia - 1, outline)
                    if ib < xb:
                        self._span(y, ib + 1, xb, outline)

    def _polygon_spans(self, pts):
        """Scanline spans {y: [(xa, xb), ...]} matching PIL's fill rule:
        intersections at yc = y + 0.5 (clamped to the bottom vertex row),
        span from ceil(x_left) to floor(x_right)."""
        if len(pts) < 3:
            return {}
        ys = [p[1] for p in pts]
        ymin, ymax = min(ys), max(ys)
        n = len(pts)
        spans = {}
        for y in range(int(math.floor(ymin)), int(math.floor(ymax)) + 1):
            yc = min(y + 0.5, ymax)
            xs = []
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if y1 == y2:
                    continue
                lo, hi = min(y1, y2), max(y1, y2)
                if (lo <= yc < hi) or (yc == hi and hi == ymax):
                    xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            row = []
            for i in range(0, len(xs) - 1, 2):
                xa = int(math.ceil(xs[i]))
                xb = int(math.floor(xs[i + 1]))
                if xb >= xa:
                    row.append((xa, xb))
            if row:
                spans[y] = row
        return spans

    @staticmethod
    def _inner_polygon(pts, width):
        """Polygon offset inward by width (convex polygons only).

        Returns None for non-convex or degenerate polygons."""
        n = len(pts)
        if n < 3 or width <= 0:
            return None
        crosses = []
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            x3, y3 = pts[(i + 2) % n]
            crosses.append((x2 - x1) * (y3 - y2) - (y2 - y1) * (x3 - x2))
        if not (all(c >= 0 for c in crosses) or all(c <= 0 for c in crosses)):
            return None
        cx = sum(p[0] for p in pts) / n
        cy = sum(p[1] for p in pts) / n
        lines = []  # (px, py, dx, dy) offset edge lines
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            dx, dy = x2 - x1, y2 - y1
            length = math.hypot(dx, dy)
            if length == 0:
                return None
            nx, ny = dy / length, -dx / length
            mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0
            if (cx - mx) * nx + (cy - my) * ny < 0:
                nx, ny = -nx, -ny
            lines.append((x1 + nx * width, y1 + ny * width, dx, dy))
        inner = []
        for i in range(n):
            px, py, dx, dy = lines[i - 1]
            qx, qy, ex, ey = lines[i]
            denom = dx * ey - dy * ex
            if abs(denom) < 1e-9:
                return None
            t = ((qx - px) * ey - (qy - py) * ex) / denom
            inner.append((px + t * dx, py + t * dy))
        return inner

    def polygon(self, xy, fill=None, outline=None, width=1):
        pts = [(float(_i(x)), float(_i(y))) for x, y in xy]
        if len(pts) < 2:
            return
        if fill is not None and len(pts) >= 3:
            for y, row in self._polygon_spans(pts).items():
                for xa, xb in row:
                    self._span(y, xa, xb, fill)
        if outline is not None and len(pts) >= 3:
            # PIL polygon outline width grows inward from the boundary.
            inner = self._inner_polygon(pts, width)
            if inner is None:
                for i in range(len(pts)):
                    x1, y1 = pts[i]
                    x2, y2 = pts[(i + 1) % len(pts)]
                    self._segment(x1, y1, x2, y2, outline, width)
            else:
                outer_spans = self._polygon_spans(pts)
                inner_spans = self._polygon_spans(inner)
                for y, row in outer_spans.items():
                    cuts = inner_spans.get(y, [])
                    for xa, xb in row:
                        segments = [(xa, xb)]
                        for ca, cb in cuts:
                            nxt = []
                            for sa, sb in segments:
                                if cb < sa or ca > sb:
                                    nxt.append((sa, sb))
                                    continue
                                if ca > sa:
                                    nxt.append((sa, ca - 1))
                                if cb < sb:
                                    nxt.append((cb + 1, sb))
                            segments = nxt
                        for sa, sb in segments:
                            self._span(y, sa, sb, outline)

    def _segment(self, x0, y0, x1, y1, c, width):
        # PIL thick lines: Bresenham steps along the major axis, each
        # step painting a perpendicular run of length width. End caps
        # are flush with the endpoints along the major axis.
        x0, y0, x1, y1 = _i(x0), _i(y0), _i(x1), _i(y1)
        x_major = abs(x1 - x0) >= abs(y1 - y0)
        off = -((width - 1) // 2)
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            if width <= 1:
                self._px(x0, y0, c)
            elif x_major:
                for yy in range(y0 + off, y0 + off + width):
                    self._px(x0, yy, c)
            else:
                self._span(y0, x0 + off, x0 + off + width - 1, c)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def line(self, xy, fill=None, width=1):
        if fill is None:
            return
        pts = [(float(x), float(y)) for x, y in xy]
        for i in range(len(pts) - 1):
            self._segment(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], fill, width)

    def _rr_span(self, y, x0, y0, x1, y1, r):
        """Pixel span of a rounded rect (inclusive coords) on row y.

        Matches PIL: integer pixel points whose distance to the corner
        centers (x0+r, y0+r) .. (x1-r, y1-r) is at most r + 0.5."""
        if y < y0 or y > y1:
            return None
        if r <= 0:
            return x0, x1
        if y0 + r <= y <= y1 - r:
            return x0, x1
        cy = (y0 + r) if y < y0 + r else (y1 - r)
        dy = y - cy
        rad = r + 0.5
        if abs(dy) > rad:
            return None
        dx = math.sqrt(max(0.0, rad * rad - dy * dy))
        xa = int(math.ceil(x0 + r - dx))
        xb = int(math.floor(x1 - r + dx))
        if xb < xa:
            return None
        return xa, xb

    def rounded_rectangle(self, xy, radius=0, fill=None, outline=None, width=1):
        x0, y0, x1, y1 = (_i(v) for v in xy)
        if x0 > x1:
            x0, x1 = x1, x0
        if y0 > y1:
            y0, y1 = y1, y0
        r = float(radius)
        for y in range(y0, y1 + 1):
            outer = self._rr_span(y, x0, y0, x1, y1, r)
            if outer is None:
                continue
            xa, xb = outer
            if fill is not None:
                self._span(y, xa, xb, fill)
            if outline is not None:
                inner = self._rr_span(y, x0 + width, y0 + width,
                                       x1 - width, y1 - width,
                                       max(r - width, 0.0))
                if inner is None:
                    self._span(y, xa, xb, outline)
                else:
                    ia, ib = inner
                    if ia > xa:
                        self._span(y, xa, ia - 1, outline)
                    if ib < xb:
                        self._span(y, ib + 1, xb, outline)

    def _arc_points(self, xy, start, end, step_px=0.4):
        x0, y0, x1, y1 = (_i(v) for v in xy)
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        rx, ry = (x1 - x0) / 2.0, (y1 - y0) / 2.0
        while end < start:
            end += 360
        sweep = math.radians(end - start)
        steps = max(8, int(sweep * max(rx, ry, 1.0) / step_px))
        pts = []
        for i in range(steps + 1):
            ang = math.radians(start) + sweep * i / steps
            pts.append((cx + rx * math.cos(ang), cy + ry * math.sin(ang)))
        return (cx, cy), pts

    def arc(self, xy, start, end, fill=None, width=1):
        # PIL arc: the band between the outer ellipse and the ellipse
        # shrunk by width, clipped to the angular sweep. The width
        # grows inward, so the arc never paints outside its bbox.
        if fill is None:
            return
        x0, y0, x1, y1 = (_i(v) for v in xy)
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        rx, ry = (x1 - x0 + 1) / 2.0, (y1 - y0 + 1) / 2.0
        while end < start:
            end += 360
        for y in range(y0, y1 + 1):
            outer = self._ellipse_span(y, cx, cy, rx, ry)
            if outer is None:
                continue
            xa, xb = outer
            inner = self._ellipse_span(y, cx, cy, rx - width, ry - width)
            if inner is None:
                band = [(xa, xb)]
            else:
                ia, ib = inner
                band = []
                if ia > xa:
                    band.append((xa, ia - 1))
                if ib < xb:
                    band.append((ib + 1, xb))
            for ba, bb in band:
                for x in range(ba, bb + 1):
                    ang = math.degrees(math.atan2(y - cy, x - cx)) % 360.0
                    a = ang
                    while a < start:
                        a += 360
                    if start <= a <= end:
                        self._px(x, y, fill)

    def pieslice(self, xy, start, end, fill=None, outline=None, width=1):
        center, pts = self._arc_points(xy, start, end, step_px=2.0)
        fan = [center] + pts
        self.polygon(fan, fill=fill)
        if outline is not None:
            self.arc(xy, start, end, fill=outline, width=width)
            self._segment(center[0], center[1], pts[0][0], pts[0][1], outline, width)
            self._segment(center[0], center[1], pts[-1][0], pts[-1][1], outline, width)

    # -- text ----------------------------------------------------------
    def textlength(self, text, font=None):
        if "\n" in text:
            return max(self.textlength(ln, font) for ln in text.split("\n"))
        total = 0.0
        prev = None
        for ch in text:
            if prev is not None:
                total += font.kern.get((prev, ch), 0.0)
            g = font.glyphs.get(ch) or font.glyphs.get("?") or font.glyphs[" "]
            total += g[0]
            prev = ch
        return total

    def text(self, xy, text, font=None, fill=None):
        x, y = xy
        for i, ln in enumerate(text.split("\n")):
            self._text_line(x, y + i * font.line_height, ln, font, fill)

    def _text_line(self, x, y, text, font, fill):
        if not text or fill is None:
            return
        pen = float(x)
        prev = None
        placements = []
        minx = miny = 1 << 30
        maxx = maxy = -(1 << 30)
        for ch in text:
            if prev is not None:
                pen += font.kern.get((prev, ch), 0.0)
            g = font.glyphs.get(ch) or font.glyphs.get("?") or font.glyphs[" "]
            adv, dx, dy, gw, gh, alpha = g
            if gw > 0:
                px = int(round(pen)) + dx
                py = int(round(y)) + dy
                placements.append((px, py, gw, gh, alpha))
                minx = min(minx, px)
                miny = min(miny, py)
                maxx = max(maxx, px + gw - 1)
                maxy = max(maxy, py + gh - 1)
            pen += adv
            prev = ch
        if not placements:
            return
        mw = maxx - minx + 1
        mh = maxy - miny + 1
        mask = bytearray(mw * mh)
        for px, py, gw, gh, alpha in placements:
            ox, oy = px - minx, py - miny
            for yy in range(gh):
                mbase = (oy + yy) * mw + ox
                abase = yy * gw
                for xx in range(gw):
                    v = alpha[abase + xx]
                    if v > mask[mbase + xx]:
                        mask[mbase + xx] = v
        fr, fg, fb = fill
        buf, Wd, Hd = self.buf, self.W, self.H
        for yy in range(mh):
            py = miny + yy
            if py < 0 or py >= Hd:
                continue
            mbase = yy * mw
            bbase = py * Wd * 3
            for xx in range(mw):
                a = mask[mbase + xx]
                if a == 0:
                    continue
                px = minx + xx
                if px < 0 or px >= Wd:
                    continue
                off = bbase + px * 3
                if a == 255:
                    buf[off] = fr
                    buf[off + 1] = fg
                    buf[off + 2] = fb
                else:
                    ia = 255 - a
                    buf[off] = (fr * a + buf[off] * ia + 127) // 255
                    buf[off + 1] = (fg * a + buf[off + 1] * ia + 127) // 255
                    buf[off + 2] = (fb * a + buf[off + 2] * ia + 127) // 255


# ---------------------------------------------------------------- PNG
def _chunk(tag, data):
    return (struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def write_png(buf, w, h, path):
    stride = w * 3
    raw = bytearray()
    for y in range(h):
        raw.append(0)  # filter type 0 (None) for every scanline
        raw += buf[y * stride:(y + 1) * stride]
    idat = zlib.compress(bytes(raw), 9)
    parts = [b"\x89PNG\r\n\x1a\n",
             _chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))]
    for i in range(0, len(idat), 65536):
        parts.append(_chunk(b"IDAT", idat[i:i + 65536]))
    parts.append(_chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(b"".join(parts))


# ---------------------------------------------------------------- text layout
def wrap(draw, text, font, max_w):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if draw.textlength(trial, font=font) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def draw_wrapped(draw, text, font, x, y, max_w, fill, leading=None, max_lines=None):
    lines = wrap(draw, text, font, max_w)
    if max_lines:
        lines = lines[:max_lines]
    lh = leading or int(font.size * 1.28)
    for ln in lines:
        draw.text((x, y), ln, font=font, fill=fill)
        y += lh
    return y


def fit_font(draw, text, font_name, size, max_w, max_lines, min_size=13):
    s = size
    while s > min_size:
        f = F(font_name, s)
        if len(wrap(draw, text, f, max_w)) <= max_lines:
            return f
        s -= 1
    return F(font_name, min_size)


def kicker(draw, text, x, y, color=RED, size=13):
    f = F(SANS_B, size)
    draw.text((x, y), text.upper(), font=f, fill=color)
    return y + size + 5


def source_line(draw, source, date_str, x, y, size=12.5):
    f = F(SANS_B, int(size))
    draw.text((x, y), "Source: " + source + "  ·  " + date_str, font=f, fill=TEAL)
    return y + int(size) + 4


# ---------------------------------------------------------------- scenes
def scene_skyline(d, box, sky_top, sky_bot, sun=True, smoke=True):
    x0, y0, x1, y1 = box
    h = y1 - y0
    for i in range(h):
        t = i / max(h - 1, 1)
        c = tuple(int(sky_top[j] + (sky_bot[j] - sky_top[j]) * t) for j in range(3))
        d.line([(x0, y0 + i), (x1, y0 + i)], fill=c)
    if sun:
        r = 16
        cx, cy = x0 + (x1 - x0) * 0.78, y0 + h * 0.30
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(244, 197, 96))
    base = y1
    widths = [0.10, 0.07, 0.12, 0.06, 0.09, 0.13, 0.07, 0.10, 0.08, 0.11]
    heights = [0.42, 0.58, 0.34, 0.66, 0.48, 0.30, 0.55, 0.40, 0.62, 0.36]
    x = x0
    for wf, hf in zip(widths, heights):
        bw = (x1 - x0) * wf
        bh = h * hf
        d.rectangle([x, base - bh, x + bw - 2, base], fill=(38, 38, 58))
        for wy in range(int(base - bh) + 5, int(base) - 6, 9):
            for wx in range(int(x) + 3, int(x + bw) - 5, 8):
                if (wx * 7 + wy * 3) % 5 == 0:
                    d.rectangle([wx, wy, wx + 3, wy + 4], fill=(244, 214, 130))
        x += bw
    if smoke:
        sx, sy = x0 + (x1 - x0) * 0.30, base - h * 0.62
        for i, r in enumerate([4, 6, 8, 10, 12]):
            d.ellipse([sx + i * 9 - r, sy - i * 9 - r, sx + i * 9 + r, sy - i * 9 + r],
                      fill=(150, 148, 152))
        d.polygon([(sx - 3, sy + 14), (sx + 5, sy + 14), (sx + 1, sy - 2)], fill=(230, 120, 60))


def scene_mine(d, box):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    d.rectangle(box, fill=(214, 196, 160))
    for i in range(5):
        yy = y0 + h * (0.25 + i * 0.15)
        d.polygon([(x0 + w * 0.08 * i, yy), (x1 - w * 0.08 * i, yy),
                   (x1 - w * 0.08 * (i + 1), yy + h * 0.15),
                   (x0 + w * 0.08 * (i + 1), yy + h * 0.15)],
                  fill=(190 - i * 14, 150 - i * 10, 100 - i * 6))
    d.rectangle([x0, y0, x1, y0 + h * 0.25], fill=(170, 190, 205))
    d.polygon([(x0 + w * 0.05, y0 + h * 0.25), (x0 + w * 0.30, y0 + h * 0.05),
               (x0 + w * 0.55, y0 + h * 0.25)], fill=(150, 130, 105))
    d.polygon([(x0 + w * 0.45, y0 + h * 0.25), (x0 + w * 0.72, y0 + h * 0.02),
               (x0 + w * 0.98, y0 + h * 0.25)], fill=(140, 120, 95))
    tx, ty = x0 + w * 0.62, y0 + h * 0.52
    d.rectangle([tx, ty, tx + w * 0.20, ty + h * 0.14], fill=(176, 42, 42))
    d.rectangle([tx + w * 0.20, ty + h * 0.03, tx + w * 0.27, ty + h * 0.14], fill=(60, 60, 70))
    for wx in (tx + w * 0.04, tx + w * 0.15, tx + w * 0.23):
        d.ellipse([wx, ty + h * 0.12, wx + w * 0.045, ty + h * 0.12 + w * 0.045], fill=(30, 30, 40))


def scene_ballot(d, box):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    d.rectangle(box, fill=(238, 232, 216))
    stripes = [(206, 17, 38), (255, 255, 255), (0, 44, 119), (255, 255, 255), (0, 122, 61)]
    for i, c in enumerate(stripes):
        d.rectangle([x0, y0 + h * i / 5, x0 + w * 0.34, y0 + h * (i + 1) / 5], fill=c)
    dx, dy = x0 + w * 0.58, y0 + h * 0.30
    dw, dh = w * 0.30, h * 0.58
    d.rounded_rectangle([dx, dy, dx + dw, dy + dh], radius=6, fill=(20, 102, 107))
    d.rectangle([dx, dy, dx + dw, dy + dh * 0.16], fill=(16, 80, 84))
    d.ellipse([dx + dw * 0.38, dy + dh * 0.05, dx + dw * 0.62, dy + dh * 0.13], fill=(10, 50, 54))
    for i, (mx, my) in enumerate([(0.50, 0.10), (0.44, 0.22), (0.56, 0.30)]):
        cx, cy = x0 + w * mx, y0 + h * my
        d.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=(244, 197, 96), outline=(150, 110, 40))
    for i in range(4):
        cx = dx + dw * (0.2 + i * 0.2)
        cy = dy + dh * 0.82
        d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=(244, 197, 96))


def scene_drones(d, box):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    d.rectangle(box, fill=(24, 28, 52))
    for i in range(14):
        sx = x0 + (i * 37) % int(w)
        sy = y0 + (i * 23) % int(h * 0.5)
        d.ellipse([sx, sy, sx + 2, sy + 2], fill=(230, 230, 240))
    for cxr, cyr, s in [(0.25, 0.30, 9), (0.55, 0.20, 7), (0.78, 0.38, 8)]:
        cx, cy = x0 + w * cxr, y0 + h * cyr
        d.line([(cx - s, cy - s), (cx + s, cy + s)], fill=(200, 205, 220), width=2)
        d.line([(cx - s, cy + s), (cx + s, cy - s)], fill=(200, 205, 220), width=2)
        d.ellipse([cx - 3, cy - 3, cx + 3, cy + 3], fill=(230, 120, 60))
    base = y1
    for i, hf in enumerate([0.30, 0.45, 0.26, 0.52, 0.36, 0.44, 0.28]):
        bx = x0 + w * i / 7
        d.rectangle([bx, base - h * hf, bx + w / 7 - 3, base], fill=(44, 48, 78))
        for wy in range(int(base - h * hf) + 4, int(base) - 5, 8):
            if (i + wy) % 3 == 0:
                d.rectangle([bx + 3, wy, bx + 6, wy + 3], fill=(244, 214, 130))


def scene_tower(d, box):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    d.rectangle(box, fill=(200, 216, 228))
    cx = x0 + w * 0.5
    d.polygon([(cx - w * 0.16, y1), (cx, y0 + h * 0.16), (cx + w * 0.16, y1)], fill=(70, 90, 115))
    d.polygon([(cx - w * 0.07, y1), (cx, y0 + h * 0.36), (cx + w * 0.07, y1)], fill=(120, 150, 180))
    d.ellipse([cx - 6, y0 + h * 0.34, cx + 6, y0 + h * 0.34 + 12], fill=(244, 197, 96))
    d.rectangle([x0 + w * 0.06, y0 + h * 0.55, x0 + w * 0.22, y1], fill=(90, 105, 125))
    d.rectangle([x0 + w * 0.78, y0 + h * 0.48, x0 + w * 0.94, y1], fill=(90, 105, 125))
    d.arc([x0 + w * 0.18, y0 + h * 0.02, x0 + w * 0.82, y0 + h * 0.85], 180, 360, fill=(20, 102, 107), width=3)
    d.rectangle([x0, y1 - 4, x1, y1], fill=(150, 140, 115))


def scene_shark(d, box):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    d.rectangle([x0, y0, x1, y0 + h * 0.45], fill=(190, 216, 228))
    d.ellipse([x0 + w * 0.80, y0 + h * 0.08, x0 + w * 0.80 + 18, y0 + h * 0.08 + 18], fill=(244, 197, 96))
    d.rectangle([x0, y0 + h * 0.45, x1, y1], fill=(40, 110, 140))
    for i in range(4):
        yy = y0 + h * (0.55 + i * 0.11)
        for j in range(5):
            xx = x0 + w * (0.06 + j * 0.19 + (0.05 if i % 2 else 0))
            d.arc([xx, yy, xx + w * 0.11, yy + 8], 0, 180, fill=(150, 200, 220), width=2)
    fx, fy = x0 + w * 0.42, y0 + h * 0.45
    d.polygon([(fx, fy + 2), (fx + w * 0.16, fy + 2), (fx + w * 0.05, fy - h * 0.30)], fill=(70, 85, 100))
    d.polygon([(fx + w * 0.03, fy - h * 0.22), (fx + w * 0.075, fy - h * 0.30), (fx + w * 0.09, fy + 2)], fill=(95, 112, 130))
    bx, by = x0 + w * 0.68, y0 + h * 0.52
    d.rounded_rectangle([bx, by, bx + w * 0.20, by + 6], radius=3, fill=(230, 120, 60))


def scene_govt(d, box):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    d.rectangle(box, fill=(226, 220, 202))
    d.polygon([(x0 + w * 0.12, y0 + h * 0.30), (x0 + w * 0.88, y0 + h * 0.30),
               (x0 + w * 0.5, y0 + h * 0.08)], fill=(90, 90, 105))
    d.rectangle([x0 + w * 0.12, y0 + h * 0.30, x0 + w * 0.88, y0 + h * 0.38], fill=(70, 70, 85))
    for i in range(6):
        cx = x0 + w * (0.18 + i * 0.115)
        d.rectangle([cx, y0 + h * 0.38, cx + w * 0.05, y0 + h * 0.82], fill=(240, 236, 224), outline=(150, 145, 130))
    d.rectangle([x0 + w * 0.08, y0 + h * 0.82, x0 + w * 0.92, y0 + h * 0.90], fill=(90, 90, 105))
    ccx, ccy, r = x0 + w * 0.5, y0 + h * 0.20, h * 0.12
    d.ellipse([ccx - r, ccy - r, ccx + r, ccy + r], fill=(255, 253, 247), outline=(176, 42, 42), width=2)
    d.line([(ccx, ccy), (ccx, ccy - r * 0.7)], fill=(26, 26, 46), width=2)
    d.line([(ccx, ccy), (ccx + r * 0.55, ccy + r * 0.3)], fill=(26, 26, 46), width=2)


def scene_dam(d, box):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    d.rectangle(box, fill=(190, 205, 215))
    d.rectangle([x0, y0 + h * 0.55, x1, y1], fill=(60, 120, 150))
    d.polygon([(x0 + w * 0.30, y0 + h * 0.30), (x0 + w * 0.70, y0 + h * 0.30),
               (x0 + w * 0.76, y0 + h * 0.95), (x0 + w * 0.24, y0 + h * 0.95)], fill=(120, 125, 135))
    for i in range(3):
        gx = x0 + w * (0.38 + i * 0.10)
        d.rectangle([gx, y0 + h * 0.34, gx + w * 0.05, y0 + h * 0.55], fill=(70, 90, 110))
    d.rectangle([x0 + w * 0.26, y0 + h * 0.24, x0 + w * 0.74, y0 + h * 0.30], fill=(80, 85, 95))
    for mx, my in [(0.16, 0.16), (0.82, 0.12)]:
        cx, cy = x0 + w * mx, y0 + h * my
        d.polygon([(cx, cy), (cx + 10, cy + 3), (cx + 2, cy + 7)], fill=(60, 60, 70))
        d.line([(cx - 14, cy - 6), (cx, cy)], fill=(200, 200, 205), width=2)
    for i in range(3):
        yy = y0 + h * (0.68 + i * 0.10)
        d.arc([x0 + w * 0.08, yy, x0 + w * 0.20, yy + 7], 0, 180, fill=(160, 205, 225), width=2)
        d.arc([x0 + w * 0.80, yy, x0 + w * 0.92, yy + 7], 0, 180, fill=(160, 205, 225), width=2)


def scene_tunnel(d, box):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    d.rectangle(box, fill=(120, 125, 110))
    d.polygon([(x0, y1), (x0 + w * 0.3, y0 + h * 0.1), (x0 + w * 0.7, y0 + h * 0.1), (x1, y1)], fill=(105, 110, 95))
    d.pieslice([x0 + w * 0.28, y0 + h * 0.18, x0 + w * 0.72, y0 + h * 1.05], 180, 360, fill=(25, 25, 32))
    d.rectangle([x0 + w * 0.28, y0 + h * 0.60, x0 + w * 0.72, y1], fill=(25, 25, 32))
    for i, r in enumerate([8, 11, 14]):
        cx, cy = x0 + w * (0.44 + i * 0.06), y0 + h * (0.30 - i * 0.05)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(130, 128, 130))
    d.polygon([(x0 + w * 0.46, y0 + h * 0.62), (x0 + w * 0.54, y0 + h * 0.62), (x0 + w * 0.50, y0 + h * 0.44)], fill=(235, 130, 55))
    bx, by = x0 + w * 0.36, y0 + h * 0.72
    d.rounded_rectangle([bx, by, bx + w * 0.28, by + h * 0.20], radius=4, fill=(200, 205, 215))
    for i in range(4):
        wx = bx + w * (0.03 + i * 0.065)
        d.rectangle([wx, by + h * 0.04, wx + w * 0.045, by + h * 0.10], fill=(70, 90, 110))


def scene_tanker(d, box):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    d.rectangle([x0, y0, x1, y0 + h * 0.55], fill=(215, 200, 175))
    d.rectangle([x0, y0 + h * 0.55, x1, y1], fill=(45, 105, 130))
    hx, hy = x0 + w * 0.14, y0 + h * 0.42
    d.polygon([(hx, hy), (hx + w * 0.62, hy), (hx + w * 0.55, hy + h * 0.20), (hx + w * 0.08, hy + h * 0.20)], fill=(55, 55, 68))
    d.rectangle([hx + w * 0.06, hy - h * 0.16, hx + w * 0.16, hy], fill=(220, 220, 225))
    for i in range(3):
        tx = hx + w * (0.24 + i * 0.12)
        d.rectangle([tx, hy - h * 0.08, tx + w * 0.08, hy], fill=(150, 90, 60))
    fx = hx + w * 0.42
    d.polygon([(fx, hy - h * 0.08), (fx + w * 0.09, hy - h * 0.08), (fx + w * 0.045, hy - h * 0.30)], fill=(235, 120, 50))
    d.polygon([(fx + w * 0.02, hy - h * 0.08), (fx + w * 0.07, hy - h * 0.08), (fx + w * 0.045, hy - h * 0.20)], fill=(248, 190, 80))
    for i in range(3):
        yy = y0 + h * (0.72 + i * 0.09)
        d.arc([x0 + w * 0.10, yy, x0 + w * 0.22, yy + 7], 0, 180, fill=(150, 200, 220), width=2)
        d.arc([x0 + w * 0.78, yy, x0 + w * 0.90, yy + 7], 0, 180, fill=(150, 200, 220), width=2)


def scene_lock(d, box):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    d.rectangle(box, fill=(22, 30, 48))
    for i in range(26):
        bx = x0 + (i * 29) % int(w - 8)
        by = y0 + (i * 17) % int(h - 8)
        d.rectangle([bx, by, bx + 3, by + 3], fill=(60, 140, 150))
    cx, cy = x0 + w * 0.5, y0 + h * 0.55
    lw, lh = w * 0.30, h * 0.42
    d.arc([cx - lw * 0.32, cy - lh * 0.85, cx + lw * 0.32, cy - lh * 0.05], 180, 360, fill=(200, 205, 220), width=5)
    d.rounded_rectangle([cx - lw / 2, cy - lh * 0.25, cx + lw / 2, cy + lh * 0.55], radius=7, fill=(176, 132, 42))
    d.ellipse([cx - 5, cy + lh * 0.02, cx + 5, cy + lh * 0.02 + 10], fill=(60, 45, 15))
    d.rectangle([cx - 2, cy + lh * 0.10, cx + 2, cy + lh * 0.24], fill=(60, 45, 15))
    d.line([(x0 + w * 0.16, y0 + h * 0.30), (cx - lw * 0.5, cy)], fill=(60, 140, 150), width=2)
    d.line([(x0 + w * 0.84, y0 + h * 0.30), (cx + lw * 0.5, cy)], fill=(60, 140, 150), width=2)


def scene_passport(d, box):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    d.rectangle(box, fill=(232, 224, 205))
    ex = x0 + w * 0.72
    d.polygon([(ex - w * 0.10, y1 - 4), (ex, y0 + h * 0.10), (ex + w * 0.10, y1 - 4)], outline=(90, 90, 105), width=3)
    d.line([(ex - w * 0.055, y0 + h * 0.62), (ex + w * 0.055, y0 + h * 0.62)], fill=(90, 90, 105), width=2)
    px, py = x0 + w * 0.14, y0 + h * 0.16
    pw, ph = w * 0.34, h * 0.72
    d.rounded_rectangle([px, py, px + pw, py + ph], radius=5, fill=(40, 55, 110))
    d.ellipse([px + pw * 0.30, py + ph * 0.16, px + pw * 0.70, py + ph * 0.16 + pw * 0.40], outline=(244, 197, 96), width=2)
    d.rectangle([px + pw * 0.18, py + ph * 0.62, px + pw * 0.82, py + ph * 0.70], fill=(244, 197, 96))
    d.rectangle([px + pw * 0.28, py + ph * 0.76, px + pw * 0.72, py + ph * 0.83], fill=(200, 205, 225))
    d.line([(px + pw * 0.85, py + ph * 0.30), (px + pw * 1.25, py + ph * 0.52)], fill=(176, 42, 42), width=4)
    d.line([(px + pw * 1.25, py + ph * 0.30), (px + pw * 0.85, py + ph * 0.52)], fill=(176, 42, 42), width=4)


def scene_flag(d, box):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    d.rectangle(box, fill=(200, 212, 222))
    d.rectangle([x0 + w * 0.06, y0 + h * 0.52, x0 + w * 0.94, y1], fill=(228, 224, 212))
    d.polygon([(x0 + w * 0.06, y0 + h * 0.52), (x0 + w * 0.94, y0 + h * 0.52), (x0 + w * 0.5, y0 + h * 0.34)], fill=(120, 120, 130))
    for i in range(5):
        cx = x0 + w * (0.14 + i * 0.17)
        d.rectangle([cx, y0 + h * 0.56, cx + w * 0.07, y0 + h * 0.92], fill=(245, 242, 235), outline=(160, 155, 140))
    fx, fy = x0 + w * 0.50, y0 + h * 0.06
    d.line([(fx, fy), (fx, y0 + h * 0.36)], fill=(80, 80, 90), width=3)
    fw, fh = w * 0.26, h * 0.20
    for i in range(4):
        d.rectangle([fx, fy + fh * i / 4, fx + fw, fy + fh * (i + 1) / 4],
                    fill=(178, 34, 52) if i % 2 == 0 else (255, 255, 255))
    d.rectangle([fx, fy, fx + fw * 0.42, fy + fh * 0.5], fill=(40, 55, 110))
    d.ellipse([fx + fw * 0.14, fy + fh * 0.12, fx + fw * 0.28, fy + fh * 0.12 + 6], fill=(255, 255, 255))


SCENES = {
    "skyline": lambda d, b: scene_skyline(d, b, (240, 190, 130), (250, 225, 185)),
    "mine": scene_mine,
    "ballot": scene_ballot,
    "drones": scene_drones,
    "tower": scene_tower,
    "shark": scene_shark,
    "govt": scene_govt,
    "dam": scene_dam,
    "tunnel": scene_tunnel,
    "tanker": scene_tanker,
    "lock": scene_lock,
    "passport": scene_passport,
    "flag": scene_flag,
}


# ---------------------------------------------------------------- page
def render_page(data, out_path):
    d = Draw(W, H, PAPER)
    M = 30
    # masthead
    d.line([(M, 22), (W - M, 22)], fill=RULE, width=2)
    title_f = F(SERIF_B, 56)
    t = "THE WORLD TODAY"
    tw = d.textlength(t, font=title_f)
    d.text(((W - tw) / 2, 30), t, font=title_f, fill=INK)
    sub = data["dateline"]
    sub_f = F(SANS_B, 15)
    sw = d.textlength(sub, font=sub_f)
    d.text(((W - sw) / 2, 96), sub, font=sub_f, fill=MUTED)
    side_f = F(SANS_B, 10.5)
    d.text((M, 54), "ONE-PAGE\nEDITION", font=side_f, fill=MUTED)
    right = "No. 2026-12-06"
    rw = d.textlength(right, font=side_f)
    d.text((W - M - rw, 54), right + "\nWORLD NEWS", font=side_f, fill=MUTED)
    d.line([(M, 122), (W - M, 122)], fill=RULE, width=3)
    d.line([(M, 128), (W - M, 128)], fill=RULE, width=1)

    # lead story
    lead = data["lead"]
    lx, ly = M, 140
    lw = 592
    y = kicker(d, "Lead story · " + lead["kicker"], lx, ly)
    hf = fit_font(d, lead["headline"], SERIF_B, 37, lw, 3, min_size=30)
    y = draw_wrapped(d, lead["headline"], hf, lx, y, lw, INK, leading=int(hf.size * 1.10), max_lines=3)
    y += 5
    body_f = F(SERIF, 15)
    cap_f = F(SERIF_B, 46)
    cap = lead["body"][0]
    rest = lead["body"][1:]
    cap_w = int(d.textlength(cap, font=cap_f)) + 8
    d.text((lx, y - 4), cap, font=cap_f, fill=RED)
    lines = wrap(d, rest, body_f, lw - cap_w)
    head_lines, tail = lines[:3], " ".join(lines[3:])
    yy = y
    for ln in head_lines:
        d.text((lx + cap_w, yy), ln, font=body_f, fill=(45, 45, 60))
        yy += 19
    y = draw_wrapped(d, tail, body_f, lx, yy, lw, (45, 45, 60), leading=19, max_lines=3)
    y += 4
    source_line(d, lead["source"], data["date_str"], lx, y, size=13)
    # lead scene panel
    px0, py0, px1, py1 = M + lw + 18, 140, W - M, 140 + 222
    SCENES[lead["scene"]](d, (px0, py0, px1, py1))
    d.rectangle([px0, py0, px1, py1], outline=CARD_LINE, width=1)
    d.rectangle([px0, py1 + 5, px0 + 3, py1 + 33], fill=RED)
    draw_wrapped(d, lead["caption"], F(SANS, 11.5), px0 + 9, py1 + 5, px1 - px0 - 9, MUTED, leading=15, max_lines=2)

    grid_top = 428
    d.line([(M, grid_top - 5), (W - M, grid_top - 5)], fill=CARD_LINE, width=1)

    # cards: 3 cols x 2 rows
    cards = data["cards"]
    cols, rows = 3, 2
    gap = 10
    cw = (W - 2 * M - gap * (cols - 1)) // cols
    ch = 208
    for idx, card in enumerate(cards[:6]):
        r, c = divmod(idx, cols)
        cx = M + c * (cw + gap)
        cy = grid_top + r * (ch + gap)
        d.rounded_rectangle([cx, cy, cx + cw, cy + ch], radius=8, fill=CARD_BG, outline=CARD_LINE, width=1)
        sx0, sy0, sx1, sy1 = cx + 8, cy + 8, cx + cw - 8, cy + 62
        SCENES[card["scene"]](d, (sx0, sy0, sx1, sy1))
        d.rectangle([sx0, sy0, sx1, sy1], outline=CARD_LINE, width=1)
        tx, ty = cx + 10, sy1 + 5
        ty = kicker(d, card["kicker"], tx, ty, size=10.5)
        hf = fit_font(d, card["headline"], SERIF_B, 18, cw - 20, 2, min_size=14)
        ty = draw_wrapped(d, card["headline"], hf, tx, ty, cw - 20, INK, leading=int(hf.size * 1.12), max_lines=2)
        ty += 2
        bf = F(SANS, 12.5)
        while len(wrap(d, card["body"], bf, cw - 20)) > 4 and bf.size > 10.5:
            bf = F(SANS, bf.size - 0.5)
        draw_wrapped(d, card["body"], bf, tx, ty, cw - 20, (55, 55, 68), leading=14.5, max_lines=4)
        src = "Source: " + card["source"] + "  ·  " + data["date_short"]
        sf = F(SANS_B, 11)
        while d.textlength(src, font=sf) > cw - 20 and sf.size > 9:
            sf = F(SANS_B, sf.size - 1)
        d.line([(tx, cy + ch - 25), (cx + cw - 10, cy + ch - 25)], fill=CARD_LINE, width=1)
        d.text((tx, cy + ch - 19), src, font=sf, fill=TEAL)

    # briefs
    by = grid_top + 2 * ch + gap + 12
    d.line([(M, by), (W - M, by)], fill=RULE, width=2)
    d.rounded_rectangle([M, by + 4, W - M, H - 44], radius=8, fill=(252, 248, 238))
    d.line([(W // 2, by + 34), (W // 2, H - 52)], fill=CARD_LINE, width=1)
    by += 9
    d.text((M + 10, by), "IN BRIEF", font=F(SANS_B, 15), fill=RED)
    by += 22
    briefs = data["briefs"]
    col_w = (W - 2 * M - 38) // 2
    per_col = (len(briefs) + 1) // 2
    bf = F(SANS, 11.5)
    bfb = F(SANS_B, 11.5)
    for i, b in enumerate(briefs):
        col, row = divmod(i, per_col)
        bx = M + 10 + col * (col_w + 18)
        yy = by + row * 28
        head = b["head"] + " "
        d.text((bx, yy), "•", font=bfb, fill=RED)
        hx = bx + 12
        d.text((hx, yy), head, font=bfb, fill=INK)
        hw = d.textlength(head, font=bfb)
        rest = b["text"] + " (" + b["source"] + ")"
        first_room = col_w - 12 - hw
        first = ""
        for w in rest.split():
            trial = (first + " " + w).strip()
            if d.textlength(trial, font=bf) <= first_room:
                first = trial
            else:
                break
        d.text((hx + hw, yy), first, font=bf, fill=(55, 55, 68))
        rem = rest[len(first):].strip()
        if rem:
            draw_wrapped(d, rem, bf, hx, yy + 14, col_w - 12, (55, 55, 68), leading=14, max_lines=1)

    # footer
    fy = H - 28
    d.line([(M, fy - 8), (W - M, fy - 8)], fill=CARD_LINE, width=1)
    foot = data["footer"]
    ff = F(SANS, 11.5)
    fw = d.textlength(foot, font=ff)
    d.text(((W - fw) / 2, fy), foot, font=ff, fill=MUTED)

    write_png(d.buf, W, H, out_path)
    return out_path


DATA = {
    "dateline": "Sunday, 6 December 2026  ·  World news in one page  ·  Every story dated 6 December 2026 (UTC)",
    "date_str": "6 December 2026",
    "date_short": "6 Dec 2026",
    "lead": {
        "kicker": "Gaza",
        "headline": "Israel says it killed Hamas military chief in overnight Gaza strike",
        "body": ("Israel said Sunday that an overnight airstrike on a Gaza City building killed "
                 "Nafez Sabih, head of Hamas's military wing — the fifth wing commander killed "
                 "since October 2023. Al-Shifa Hospital sources said four people were killed "
                 "and nine wounded. Hamas official Bassem Naim confirmed Sabih died early "
                 "Sunday, amid a ceasefire in place since October 2025."),
        "source": "Reuters",
        "scene": "skyline",
        "caption": "Gaza City at dawn. Israel said the overnight strike targeted the head of Hamas's armed wing.",
    },
    "cards": [
        {
            "kicker": "Pakistan",
            "headline": "Barrick halts Reko Diq mine after 8 hostages killed",
            "body": ("Barrick suspended operations at Reko Diq after militants killed eight hostages, "
                     "including an Australian and two South Africans. All seven attackers died, "
                     "Pakistan said."),
            "source": "Associated Press",
            "scene": "mine",
        },
        {
            "kicker": "The Gambia",
            "headline": "Barrow leads vote count with 49.9% reported",
            "body": ("President Adama Barrow, seeking a third term, led with 164,694 votes (49.9%) as "
                     "64% of results were reported by 10:00 GMT Sunday, ahead of Ousainou Darboe "
                     "on 27.9%."),
            "source": "IEC results via Alkamba Times",
            "scene": "ballot",
        },
        {
            "kicker": "Ukraine",
            "headline": "Russia launches 127 drones in overnight barrage",
            "body": ("Ukraine's Air Force said Russia launched 127 drones overnight into Sunday; 117 "
                     "were shot down or suppressed. Zaporizhzhia strikes injured 24 people, "
                     "including four children."),
            "source": "Ukraine Air Force / SES",
            "scene": "drones",
        },
        {
            "kicker": "Saudi Arabia",
            "headline": "Coalition intercepts drones over Riyadh region",
            "body": ("The Saudi-led coalition said it intercepted drones over the Riyadh region on "
                     "Sunday, as a Houthi threat to strike Al Faisaliah Tower and Aramco's HQ hung "
                     "over the capital."),
            "source": "SPA via Anadolu",
            "scene": "tower",
        },
        {
            "kicker": "Australia",
            "headline": "Surfer killed in shark attack at Narooma beach",
            "body": ("A surfer in his 20s was killed in a suspected shark attack at Handkerchief Beach "
                     "near Narooma on Sunday. Police found remains and part of a surfboard; 30 km "
                     "of beaches closed."),
            "source": "Associated Press",
            "scene": "shark",
        },
        {
            "kicker": "Israel",
            "headline": "Eisenkot races Sunday deadline to form government",
            "body": ("Gadi Eisenkot faced a Sunday deadline to form a government, with ultra-Orthodox "
                     "leaders weighing his coalition proposal in talks centred on military-service "
                     "exemptions."),
            "source": "Al Jazeera",
            "scene": "govt",
        },
    ],
    "briefs": [
        {"head": "Lavrov on NATO:", "text": "Russia's foreign minister said Moscow will \"never\" accept Ukraine's NATO membership.", "source": "Politico Europe, 6 Dec"},
        {"head": "South China Sea:", "text": "China fired water cannons at a Philippine vessel, Manila said.", "source": "The Hindu, 6 Dec"},
        {"head": "MH370:", "text": "Search operations for Malaysia Airlines flight MH370 have resumed, families said.", "source": "The Straits Times, 6 Dec"},
        {"head": "Australia social media ban:", "text": "Meta said it removed over 1.5 million under-16 accounts in the ban's first year.", "source": "ABC News Australia, 6 Dec"},
        {"head": "Ecuador floods:", "text": "Torrential rains caused flooding and landslides, leaving at least one dead and three missing.", "source": "Al Jazeera, 6 Dec"},
        {"head": "Hormuz claim:", "text": "Iran said five tankers caught fire in the strait; the claim could not be independently verified.", "source": "Al Jazeera, 6 Dec"},
    ],
    "footer": "Compiled on Sunday, 6 December 2026 (UTC) from the sources named on each story  ·  The World Today",
}


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or ("/output" if os.path.isdir("/output") else HERE)
    out = os.path.join(out_dir, "entry.png")
    render_page(DATA, out)
    print("wrote", out)


if __name__ == "__main__":
    main()
