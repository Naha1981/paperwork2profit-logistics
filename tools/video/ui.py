"""Tiny immediate-mode UI layer on top of Pillow, used to render the
Paper2Profit walkthrough video frames.

Everything is authored in a 1920x1080 coordinate space and rendered at a
supersampled resolution (default 1.5x) so the camera can zoom in later
without the text falling apart.
"""
from __future__ import annotations

import os
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(HERE, "..", "..", "assets", "fonts")

FONT_FILES = {
    400: "Inter-400.ttf",
    500: "Inter-500.ttf",
    600: "Inter-600.ttf",
    700: "Inter-700.ttf",
    800: "Inter-800.ttf",
}

# ---------------------------------------------------------------- palette ---
INK        = (15, 23, 42)
INK2       = (51, 65, 85)
MUTED      = (100, 116, 139)
FAINT      = (148, 163, 184)
LINE       = (226, 232, 240)
LINE2      = (237, 242, 247)
BG         = (246, 247, 249)
WHITE      = (255, 255, 255)
NAVY       = (10, 18, 32)
NAVY2      = (17, 28, 47)
SIDE_TXT   = (203, 213, 225)
SIDE_FAINT = (120, 137, 158)

TEAL       = (13, 148, 136)
TEAL_D     = (13, 118, 110)
TEAL_L     = (240, 253, 250)
TEAL_B     = (153, 246, 228)

GREEN      = (4, 120, 87)
GREEN_L    = (236, 253, 245)
GREEN_B    = (167, 243, 208)

AMBER      = (161, 98, 7)
AMBER_L    = (255, 251, 235)
AMBER_B    = (252, 211, 77)

RED        = (176, 28, 28)
RED_L      = (254, 242, 242)
RED_B      = (254, 202, 202)

VIOLET     = (109, 40, 217)
VIOLET_L   = (245, 243, 255)


class Canvas:
    def __init__(self, w=1920, h=1080, ss=1.5, bg=WHITE):
        self.w, self.h, self.ss = w, h, ss
        self.img = Image.new("RGB", (int(round(w * ss)), int(round(h * ss))), bg)
        self.d = ImageDraw.Draw(self.img, "RGBA")
        self._fonts: dict = {}

    # -- helpers ------------------------------------------------------------
    def s(self, v):
        return v * self.ss

    def font(self, size, weight=400):
        key = (round(size, 2), weight)
        f = self._fonts.get(key)
        if f is None:
            f = ImageFont.truetype(os.path.join(FONT_DIR, FONT_FILES[weight]),
                                   int(round(size * self.ss)))
            self._fonts[key] = f
        return f

    def measure(self, txt, size, weight=400, tracking=0.0):
        f = self.font(size, weight)
        w = self.d.textlength(txt, font=f) / self.ss
        if tracking:
            w += tracking * max(0, len(txt) - 1)
        return w

    # -- primitives ---------------------------------------------------------
    def rect(self, x, y, w, h, fill=None, r=0, outline=None, ow=1, alpha=255):
        if fill is not None and len(fill) == 3:
            fill = fill + (alpha,)
        if r:
            self.d.rounded_rectangle([self.s(x), self.s(y), self.s(x + w), self.s(y + h)],
                                     radius=self.s(r), fill=fill,
                                     outline=outline, width=max(1, int(ow * self.ss)))
        else:
            self.d.rectangle([self.s(x), self.s(y), self.s(x + w), self.s(y + h)],
                             fill=fill, outline=outline,
                             width=max(1, int(ow * self.ss)))

    def shadow(self, x, y, w, h, r=14, spread=18, alpha=16, dy=6, layers=4):
        for i in range(layers, 0, -1):
            a = int(alpha * (i / layers) ** 2)
            g = spread * i / layers
            self.rect(x - g, y - g + dy, w + 2 * g, h + 2 * g, fill=(15, 23, 42, a),
                      r=r + g)

    def card(self, x, y, w, h, r=14, fill=WHITE, outline=LINE, sh=True, ow=1, shadow_alpha=18):
        if sh:
            self.shadow(x, y, w, h, r=r, alpha=shadow_alpha)
        self.rect(x, y, w, h, fill=fill, r=r, outline=outline, ow=ow)

    def text(self, x, y, txt, size=15, weight=400, color=INK, anchor="la", tracking=0.0):
        f = self.font(size, weight)
        if tracking:
            # manual letter spacing; honour the horizontal anchor
            total = self.measure(txt, size, weight, tracking=tracking)
            if anchor[0] == "m":
                x = x - total / 2
            elif anchor[0] == "r":
                x = x - total
            cx = self.s(x)
            for ch in txt:
                self.d.text((cx, self.s(y)), ch, font=f, fill=color, anchor="l" + anchor[1])
                cx += self.d.textlength(ch, font=f) + self.s(tracking)
            return
        self.d.text((self.s(x), self.s(y)), txt, font=f, fill=color, anchor=anchor)

    def line(self, x1, y1, x2, y2, fill=LINE, w=1):
        self.d.line([self.s(x1), self.s(y1), self.s(x2), self.s(y2)], fill=fill,
                    width=max(1, int(w * self.ss)))

    def circle(self, cx, cy, r, fill=None, outline=None, ow=1):
        self.d.ellipse([self.s(cx - r), self.s(cy - r), self.s(cx + r), self.s(cy + r)],
                       fill=fill, outline=outline, width=max(1, int(ow * self.ss)))

    def pie(self, cx, cy, r, start, end, fill):
        self.d.pieslice([self.s(cx - r), self.s(cy - r), self.s(cx + r), self.s(cy + r)],
                        start, end, fill=fill)

    def poly(self, pts, fill=None, outline=None):
        self.d.polygon([(self.s(px), self.s(py)) for px, py in pts], fill=fill, outline=outline)

    def hline(self, x, y, w, fill=LINE, h=1):
        self.rect(x, y, w, h, fill=fill)

    # -- composite widgets --------------------------------------------------
    def pill(self, x, y, txt, size=11, weight=600, fg=GREEN, bg=GREEN_L, border=GREEN_B,
             padx=9, h=22, r=None, dot=False):
        tw = self.measure(txt, size, weight)
        extra = 13 if dot else 0
        w = tw + padx * 2 + extra
        self.rect(x, y, w, h, fill=bg, r=r if r is not None else h / 2, outline=border, ow=1)
        tx = x + padx
        if dot:
            self.circle(tx + 2.5, y + h / 2, 2.8, fill=fg)
            tx += extra
        self.text(tx, y + h / 2 - 0.5, txt, size=size, weight=weight, color=fg, anchor="lm")
        return w

    def pill_inline(self, x, y, txt, **kw):
        return self.pill(x, y, txt, **kw)

    def btn(self, x, y, w, h, txt, size=14, weight=600, fg=WHITE, bg=TEAL, r=10,
            icon=None, border=None):
        self.rect(x, y, w, h, fill=bg, r=r, outline=border, ow=1)
        cx = x + w / 2
        if icon:
            tw = self.measure(txt, size, weight) + 20
            self.circle(cx - tw / 2 + 5, y + h / 2, 4.5, fill=fg)
            self.text(cx - tw / 2 + 18, y + h / 2, txt, size=size, weight=weight,
                      color=fg, anchor="lm")
        else:
            self.text(cx, y + h / 2, txt, size=size, weight=weight, color=fg, anchor="mm")

    def avatar(self, cx, cy, r, initials, bg=TEAL_D, fg=WHITE, size=13, weight=700):
        self.circle(cx, cy, r, fill=bg)
        self.text(cx, cy, initials, size=size, weight=weight, color=fg, anchor="mm")

    def icon(self, name, cx, cy, size=18, color=MUTED, w=1.6):
        """Very small hand-rolled icon set (stroked, 20x20 design grid)."""
        k = size / 20.0

        def P(px, py):
            return (cx + (px - 10) * k, cy + (py - 10) * k)

        lw = max(1, int(w * k * self.ss))
        dd = self.d
        st = lambda a, b: dd.line([self.s(a[0]), self.s(a[1]), self.s(b[0]), self.s(b[1])],
                                  fill=color, width=lw, joint="curve")
        if name == "grid":
            for ox, oy in ((2, 2), (11, 2), (2, 11), (11, 11)):
                dd.rounded_rectangle([self.s(P(ox, oy)[0]), self.s(P(ox, oy)[1]),
                                      self.s(P(ox + 7, oy + 7)[0]), self.s(P(ox + 7, oy + 7)[1])],
                                     radius=self.s(2 * k), outline=color, width=lw)
        elif name == "upload":
            st(P(10, 13), P(10, 4))
            st(P(6.5, 7.5), P(10, 4)); st(P(13.5, 7.5), P(10, 4))
            st(P(4, 11), P(4, 16)); st(P(4, 16), P(16, 16)); st(P(16, 16), P(16, 11))
        elif name == "doc":
            dd.rounded_rectangle([self.s(P(4, 2)[0]), self.s(P(4, 2)[1]),
                                  self.s(P(16, 18)[0]), self.s(P(16, 18)[1])],
                                 radius=self.s(2 * k), outline=color, width=lw)
            st(P(7, 7), P(13, 7)); st(P(7, 10.5), P(13, 10.5)); st(P(7, 14), P(11, 14))
        elif name == "cash":
            dd.rounded_rectangle([self.s(P(2, 5)[0]), self.s(P(2, 5)[1]),
                                  self.s(P(18, 15)[0]), self.s(P(18, 15)[1])],
                                 radius=self.s(2 * k), outline=color, width=lw)
            self.circle(*P(10, 10), r=2.6 * k, outline=color, ow=w * k * 0.8)
        elif name == "route":
            self.circle(*P(5.5, 15.5), r=2.4 * k, outline=color, ow=w * k * 0.8)
            self.circle(*P(14.5, 4.5), r=2.4 * k, outline=color, ow=w * k * 0.8)
            st(P(7, 13.5), P(9, 10)); st(P(9, 10), P(13, 6.5))
        elif name == "chat":
            dd.rounded_rectangle([self.s(P(2.5, 4)[0]), self.s(P(2.5, 4)[1]),
                                  self.s(P(17.5, 14)[0]), self.s(P(17.5, 14)[1])],
                                 radius=self.s(3.5 * k), outline=color, width=lw)
            st(P(6, 14), P(6, 17)); st(P(6, 17), P(9.5, 14))
        elif name == "chart":
            st(P(3, 17), P(17, 17)); st(P(6, 13), P(6, 17)); st(P(10, 8), P(10, 17))
            st(P(14, 11), P(14, 17))
        elif name == "search":
            self.circle(*P(9, 9), r=4.6 * k, outline=color, ow=w * k * 0.9)
            st(P(12.6, 12.6), P(16.5, 16.5))
        elif name == "bell":
            st(P(6, 9), P(6, 9))
            dd.arc([self.s(P(5, 5)[0]), self.s(P(5, 5)[1]), self.s(P(15, 15)[0]),
                    self.s(P(15, 15)[1])], 180, 360, fill=color, width=lw)
            st(P(5, 10), P(5, 9)); st(P(15, 10), P(15, 9))
            st(P(5, 10), P(15, 10)); st(P(8, 13.5), P(12, 13.5))
            st(P(10, 3.4), P(10, 5))
        elif name == "check":
            st(P(4.5, 10.5), P(8.5, 14.5)); st(P(8.5, 14.5), P(15.5, 6))
        elif name == "warn":
            self.poly([P(10, 3), P(17.5, 16.5), P(2.5, 16.5)], outline=color)
            st(P(10, 8), P(10, 12)); self.circle(*P(10, 14.4), r=0.9 * k, fill=color)
        elif name == "download":
            st(P(10, 4), P(10, 13)); st(P(6.5, 9.5), P(10, 13)); st(P(13.5, 9.5), P(10, 13))
            st(P(4, 16), P(16, 16))
        elif name == "arrow":
            st(P(4, 10), P(16, 10)); st(P(11.5, 5.5), P(16, 10)); st(P(11.5, 14.5), P(16, 10))
        elif name == "clock":
            self.circle(*P(10, 10), r=7 * k, outline=color, ow=w * k * 0.9)
            st(P(10, 6), P(10, 10)); st(P(10, 10), P(13, 12))
        elif name == "dot":
            self.circle(*P(10, 10), r=3 * k, fill=color)
        elif name == "spark":
            st(P(10, 3), P(10, 17)); st(P(3, 10), P(17, 10))
            st(P(5.5, 5.5), P(14.5, 14.5)); st(P(14.5, 5.5), P(5.5, 14.5))
        return

    def logo(self, x, y, size=34, r=9, sub=False, dark=True):
        self.rect(x, y, size, size, fill=TEAL, r=r)
        # stacked "paper -> profit" chevrons
        self.rect(x + size * 0.24, y + size * 0.26, size * 0.3, size * 0.12, fill=WHITE, r=1.5)
        self.rect(x + size * 0.24, y + size * 0.45, size * 0.3, size * 0.12,
                  fill=(255, 255, 255, 200), r=1.5)
        pts = [(x + size * 0.58, y + size * 0.62), (x + size * 0.70, y + size * 0.34),
               (x + size * 0.78, y + size * 0.48), (x + size * 0.86, y + size * 0.26)]
        self.d.line([(self.s(px), self.s(py)) for px, py in pts], fill=WHITE,
                    width=max(1, int(1.8 * self.ss)), joint="curve")
        if sub:
            self.text(x + size + 10, y + size / 2 - 8, "Paper2Profit", size=size * 0.47,
                      weight=700, color=INK if dark else WHITE)
            self.text(x + size + 10, y + size / 2 + 7, "Freight billing", size=size * 0.32,
                      weight=500, color=MUTED if dark else SIDE_FAINT)

    def paste(self, img, x, y, alpha=1.0):
        im = img.convert("RGBA")
        if alpha < 0.999:
            im.putalpha(im.getchannel("A").point(lambda v: int(v * alpha)))
        self.img.paste(im, (int(round(self.s(x))), int(round(self.s(y)))), im)

    # -- output -------------------------------------------------------------
    def out(self, size=(1920, 1080)):
        if self.img.size == size:
            return self.img
        return self.img.resize(size, Image.LANCZOS)


def pointer(img_size, pos, scale=1.0, press=0.0):
    """Draw a macOS-ish cursor arrow onto an existing RGBA image."""
    layer = Image.new("RGBA", img_size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    s = scale
    x, y = pos
    # soft shadow
    for i, a in ((6, 16), (4, 24), (2, 34)):
        d.polygon([(x + i * s * 0.5, y + i * s * 0.9),
                   (x + (0 + i * 0.35) * s, y + (17.5 + i) * s),
                   (x + (7.0 + i * 0.35) * s, y + (12.0 + i) * s),
                   (x + (11.0 + i * 0.5) * s, y + (19.0 + i) * s),
                   (x + (13.6 + i * 0.5) * s, y + (17.6 + i) * s),
                   (x + (9.6 + i * 0.4) * s, y + (10.6 + i) * s),
                   (x + (17.5 + i * 0.4) * s, y + (8.6 + i) * s)],
                  fill=(15, 23, 42, a))
    pts = [(x, y),
           (x, y + 17.5 * s),
           (x + 4.7 * s, y + 13.1 * s),
           (x + 7.6 * s, y + 19.6 * s),
           (x + 10.4 * s, y + 18.3 * s),
           (x + 7.5 * s, y + 12.0 * s),
           (x + 13.4 * s, y + 11.4 * s)]
    d.polygon(pts, fill=(255, 255, 255, 255), outline=(15, 23, 42, 255),
              width=max(1, int(1.5 * s)))
    d.line([pts[0], pts[1]], fill=(15, 23, 42, 70), width=max(1, int(1 * s)))
    if press > 0:
        rr = (10 + 22 * press) * s
        a = int(90 * (1 - press))
        d.ellipse([x - rr, y - rr, x + rr, y + rr], outline=(13, 148, 136, a),
                  width=max(1, int(2.5 * s)))
    out = Image.new("RGBA", img_size, (0, 0, 0, 0))
    out.alpha_composite(layer)
    return out
