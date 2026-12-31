"""Screen renderers for the Paper2Profit walkthrough video.

Each function paints one full 1920x1080 UI state. Animation is expressed as
normalised 0..1 scalars so the timeline can drive them.
"""
from __future__ import annotations

import math

from ui import (Canvas, INK, INK2, MUTED, FAINT, LINE, LINE2, BG, WHITE, NAVY,
                NAVY2, SIDE_TXT, SIDE_FAINT, TEAL, TEAL_D, TEAL_L, TEAL_B,
                GREEN, GREEN_L, GREEN_B, AMBER, AMBER_L, AMBER_B, RED, RED_L,
                RED_B, VIOLET, VIOLET_L)

W, H = 1920, 1080
SIDEBAR = 236
TOPBAR = 68
CX = SIDEBAR + 26
CW = W - CX - 26

NAV = [
    ("Dashboard", "grid"),
    ("Document intake", "upload"),
    ("Unbilled PODs", "doc"),
    ("Corridors & margins", "route"),
    ("Analyst Q&A", "chat"),
    ("Reports", "chart"),
]


def clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def ease(v):
    v = clamp(v)
    return 3 * v * v - 2 * v * v * v


def rand(n):
    return "R " + f"{n:,}".replace(",", " ")


def route(c, x, y, a, b, size=12, weight=500, color=INK2, gap=7, alen=10, anchor="l"):
    """Draw "A -> B" with a hand-drawn arrow (Inter latin has no U+2192)."""
    aw = c.measure(a, size, weight)
    bw = c.measure(b, size, weight)
    total = aw + gap + alen + gap + bw
    if anchor == "m":
        x = x - total / 2
    elif anchor == "r":
        x = x - total
    c.text(x, y, a, size=size, weight=weight, color=color, anchor="lm")
    ax = x + aw + gap
    c.line(ax, y, ax + alen, y, fill=color, w=1.3)
    c.line(ax + alen - 3.6, y - 2.7, ax + alen, y, fill=color, w=1.3)
    c.line(ax + alen - 3.6, y + 2.7, ax + alen, y, fill=color, w=1.3)
    c.text(ax + alen + gap, y, b, size=size, weight=weight, color=color, anchor="lm")
    return total


# --------------------------------------------------------------- chrome ----
def sidebar(c, active="Dashboard"):
    c.rect(0, 0, SIDEBAR, H, fill=NAVY)
    c.rect(0, 0, SIDEBAR, 220, fill=(13, 148, 136, 14))
    c.logo(20, 24, size=34, sub=True, dark=False)

    y = 108
    for label, icon in NAV:
        if label == active:
            c.rect(14, y, SIDEBAR - 28, 42, fill=(255, 255, 255, 12), r=9)
            c.rect(14, y + 9, 3, 24, fill=TEAL, r=1.5)
            col, wt = WHITE, 600
        else:
            col, wt = SIDE_TXT, 500
        c.icon(icon, 40, y + 21, size=17, color=TEAL if label == active else SIDE_FAINT)
        c.text(62, y + 21, label, size=14.5, weight=wt, color=col, anchor="lm")
        if label == "Unbilled PODs":
            c.rect(SIDEBAR - 62, y + 12, 26, 18, fill=(245, 158, 11, 40), r=9)
            c.text(SIDEBAR - 49, y + 21, "23", size=11, weight=700, color=AMBER_B, anchor="mm")
        y += 46

    c.text(24, 424, "TODAY", size=10.5, weight=700, color=SIDE_FAINT, tracking=1.4)
    c.rect(14, 450, SIDEBAR - 28, 66, fill=(255, 255, 255, 7), r=10, outline=(255, 255, 255, 14))
    c.circle(34, 470, 3.2, fill=(52, 211, 153))
    c.text(46, 470, "Sync healthy", size=12.5, weight=600, color=SIDE_TXT, anchor="lm")
    c.text(46, 490, "Last pull 07:41 · 3 inboxes", size=11, weight=500, color=SIDE_FAINT, anchor="lm")

    c.rect(14, H - 78, SIDEBAR - 28, 54, fill=(255, 255, 255, 8), r=11)
    c.avatar(40, H - 51, 15, "RM", bg=TEAL_D, size=12)
    c.text(64, H - 58, "Roelof M.", size=13, weight=600, color=WHITE, anchor="lm")
    c.text(64, H - 40, "Jet Park depot", size=11, weight=500, color=SIDE_FAINT, anchor="lm")
    c.icon("bell", SIDEBAR - 40, H - 51, size=16, color=SIDE_FAINT)


def topbar(c, title, crumb):
    c.rect(SIDEBAR, 0, W - SIDEBAR, TOPBAR, fill=WHITE)
    c.hline(SIDEBAR, TOPBAR, W - SIDEBAR, fill=LINE)
    c.text(CX, 26, title, size=18.5, weight=700, color=INK, anchor="lm")
    c.text(CX, 47, crumb, size=11.5, weight=500, color=MUTED, anchor="lm")

    sx, sw = W - 470, 248
    c.rect(sx, 17, sw, 34, fill=(247, 249, 251), r=9, outline=LINE)
    c.icon("search", sx + 17, 34, size=14, color=FAINT)
    c.text(sx + 34, 34, "Search loads, PODs, invoices", size=12.5, weight=500,
           color=FAINT, anchor="lm")
    c.rect(W - 206, 17, 132, 34, fill=WHITE, r=9, outline=LINE)
    c.icon("clock", W - 188, 34, size=13, color=MUTED)
    c.text(W - 172, 34, "Jun 2026", size=12.5, weight=600, color=INK2, anchor="lm")
    c.avatar(W - 44, 34, 15, "RM", bg=INK, size=11.5)


# ------------------------------------------------------------ dashboard ----
KPI = [
    dict(label="UNBILLED DELIVERED PODS", value="R 486 240", sub="23 loads · oldest 14 d",
         tone="amber", spark=[28, 31, 30, 35, 39, 42, 45], delta="+R 18 200"),
    dict(label="CORRIDOR NET PROFIT", value="R 1 244 900", sub="vs quoted margin",
         tone="red", spark=[46, 45, 47, 43, 41, 40, 38], delta="−4.2%"),
    dict(label="SUBCONTRACTOR OVERRUNS", value="R 78 940", sub="6 runs flagged",
         tone="amber", spark=[12, 15, 14, 19, 17, 21, 24], delta="+R 9 480"),
    dict(label="PODS CAPTURED TODAY", value="41", sub="3 inboxes ingested",
         tone="green", spark=[8, 12, 15, 19, 23, 31, 41], delta="+12"),
]

TONE = {
    "amber": (AMBER, AMBER_L, AMBER_B),
    "red": (RED, RED_L, RED_B),
    "green": (GREEN, GREEN_L, GREEN_B),
    "teal": (TEAL_D, TEAL_L, TEAL_B),
}


def kpi_card(w, h, k, glow=0.0):
    c = Canvas(w, h, ss=1.5, bg=WHITE)
    fg, bg, border = TONE[k["tone"]]
    if glow > 0:
        for i in range(5, 0, -1):
            a = int(26 * glow * (i / 5) ** 1.6)
            c.rect(-i * 3, -i * 3, w + i * 6, h + i * 6, fill=(245, 158, 11, a), r=14 + i * 3)
    c.card(0, 0, w, h, r=14,
           outline=(245, 158, 11, int(120 * glow)) if glow > 0.02 else LINE)
    c.text(22, 20, k["label"], size=10.5, weight=700, color=MUTED, tracking=0.9)
    c.text(22, 48, k["value"], size=30, weight=700, color=INK, anchor="lm")
    pw = c.pill(22, h - 36, k["delta"], size=10.5, weight=600, fg=fg, bg=bg,
                border=border, padx=8, h=20)
    c.text(22 + pw + 9, h - 26, k["sub"], size=10.5, weight=500, color=FAINT, anchor="lm")

    pts = k["spark"]
    x0, y0, sw, sh = w - 76, 22, 54, 26
    mx, mn = max(pts), min(pts)
    rng = max(1, mx - mn)
    poly = [(x0 + sw * i / (len(pts) - 1), y0 + sh - (v - mn) / rng * sh)
            for i, v in enumerate(pts)]
    for i in range(len(poly) - 1):
        c.line(poly[i][0], poly[i][1], poly[i + 1][0], poly[i + 1][1], fill=fg, w=1.6)
    c.circle(poly[-1][0], poly[-1][1], 2.4, fill=fg)
    return c.img


CHART = [("JHB", "DBN", 41.2, 42.6),
         ("JHB", "CPT", 34.5, 28.4),
         ("JHB", "PLZ", 26.8, 27.1),
         ("DBN", "JHB", 31.4, 30.2),
         ("JHB", "NEL", 22.6, 22.9)]

ROWS = [
    ("LD-4821", "Imperial Cold Chain", ("JHB", "DBN"), "12 Jun", 14, 28450, "Unbilled"),
    ("LD-4836", "Tiger Brands", ("JHB", "CPT"), "17 Jun", 9, 34180, "Unbilled"),
    ("LD-4844", "PepsiCo SA", ("JHB", "PLZ"), "19 Jun", 7, 21900, "Unbilled"),
    ("LD-4851", "Shoprite DC", ("DBN", "JHB"), "21 Jun", 5, 26700, "Unbilled"),
    ("LD-4863", "Nampak", ("JHB", "NEL"), "23 Jun", 3, 18240, "Unbilled"),
    ("LD-4868", "Distell", ("CPT", "JHB"), "24 Jun", 2, 31560, "Ready to bill"),
    ("LD-4871", "Bidfood", ("JHB", "DBN"), "25 Jun", 1, 22400, "Unbilled"),
]

PIPELINE = [("Signed PODs", 128, 1862400, 1.00),
            ("Matched to load", 96, 1419800, 0.76),
            ("Invoiced", 73, 1006300, 0.54),
            ("Cash received", 58, 742900, 0.40)]


def dashboard(kpi_fade=(1, 1, 1, 1), kpi_glow=0.0, row_glow=None, bar_glow=0.0,
              tooltip=0.0, active_nav="Dashboard"):
    c = Canvas(W, H, ss=1.5, bg=BG)
    sidebar(c, active=active_nav)
    topbar(c, "Dashboard", "Jet Park depot · Week 27 · Mon 07:42")

    gap = 16
    w = (CW - 3 * gap) / 4
    for i, k in enumerate(KPI):
        cv = kpi_card(int(round(w)), 124, k, glow=kpi_glow if i == 0 else 0.0)
        a = clamp(kpi_fade[i])
        if a > 0.01:
            c.paste(cv, CX + i * (w + gap), 92 + (1 - a) * 8, alpha=a)

    y2, h2 = 232, 286
    chw = 1000
    _chart_card(c, CX, y2, chw, h2, bar_glow=bar_glow, tooltip=tooltip)
    _pipeline_card(c, CX + chw + gap, y2, CW - chw - gap, h2)
    _unbilled_table(c, CX, 534, CW, H - 534 - 28, row_glow=row_glow)
    return c


def _chart_card(c, x, y, w, h, bar_glow=0.0, tooltip=0.0):
    c.card(x, y, w, h, r=14)
    c.text(x + 24, y + 26, "Corridor margin: quoted vs actual", size=15.5, weight=700, color=INK)
    c.text(x + 24, y + 50, "Per load, Jun 2026 · R thousand", size=11.5, weight=500, color=MUTED)
    lx = x + w - 250
    c.rect(lx, y + 26, 10, 10, fill=(203, 213, 225), r=3)
    c.text(lx + 17, y + 31, "Quoted", size=11.5, weight=600, color=MUTED, anchor="lm")
    c.rect(lx + 92, y + 26, 10, 10, fill=TEAL, r=3)
    c.text(lx + 109, y + 31, "Actual", size=11.5, weight=600, color=MUTED, anchor="lm")

    px, py, pw, ph = x + 56, y + 80, w - 96, h - 80 - 62
    base = py + ph
    for i in range(5):
        gy = base - ph * i / 4
        c.line(px, gy, px + pw, gy, fill=LINE2 if i else LINE, w=1)
        c.text(px - 12, gy, f"{i*10}", size=10, weight=500, color=FAINT, anchor="rm")

    slot = pw / len(CHART)
    bw = 26
    for i, (ra, rb, q, a) in enumerate(CHART):
        cx = px + slot * (i + 0.5)
        hq = q / 45 * ph
        ha = a / 45 * ph
        under = a < q
        c.rect(cx - bw - 5, base - hq, bw, hq, fill=(206, 216, 226), r=4)
        col = AMBER if under else TEAL
        if under and bar_glow > 0:
            g = clamp(bar_glow)
            c.rect(cx + 2, base - ha - 3, bw + 6, ha + 6, fill=(245, 158, 11, int(40 * g)), r=8)
        c.rect(cx + 5, base - ha, bw, ha, fill=col, r=4)
        route(c, cx, base + 18, ra, rb, size=10.5, weight=600, color=MUTED,
              gap=5, alen=8, anchor="m")
        if under:
            c.text(cx + 5 + bw / 2, base - ha - 11, f"−{round((1 - a / q) * 100)}%",
                   size=10.5, weight=700, color=AMBER, anchor="ms")

    if tooltip > 0.01:
        a = clamp(tooltip)
        i = 1
        cx = px + slot * (i + 0.5)
        tw, th = 250, 100
        tx, ty = min(x + w - tw - 20, cx + 34), py + 2
        bar_top = (cx + 5 + bw / 2, base - (28.4 / 45 * ph))
        c.line(cx + 5 + bw / 2, bar_top[1] - 4, tx + 6, ty + th - 6,
               fill=(180, 83, 9, int(120 * a)), w=1.2)
        c.shadow(tx, ty, tw, th, r=12, alpha=int(28 * a), dy=8)
        c.rect(tx, ty, tw, th, fill=(15, 23, 42, int(249 * a)), r=12)
        c.text(tx + 16, ty + 17, "LD-4836 · JHB → CPT".replace("→", "›"), size=10.5,
               weight=600, color=(148, 163, 184, int(255 * a)), anchor="lm")
        c.text(tx + 16, ty + 38, "Quoted R 34 500", size=11.5, weight=500,
               color=(226, 232, 240, int(255 * a)), anchor="lm")
        c.text(tx + 16, ty + 57, "Billed R 39 180", size=11.5, weight=500,
               color=(226, 232, 240, int(255 * a)), anchor="lm")
        c.hline(tx + 16, ty + 68, tw - 32, fill=(255, 255, 255, int(30 * a)))
        c.text(tx + 16, ty + 84, "Standing time +R 4 680", size=11.5, weight=700,
               color=(252, 211, 77, int(255 * a)), anchor="lm")


def _pipeline_card(c, x, y, w, h):
    c.card(x, y, w, h, r=14)
    c.text(x + 24, y + 26, "Where the cash sits", size=15.5, weight=700, color=INK)
    c.text(x + 24, y + 50, "Delivered work not yet paid", size=11.5, weight=500, color=MUTED)
    c.pill(x + w - 116, y + 22, "R 1.86 m", size=10.5, weight=700, fg=TEAL_D,
           bg=TEAL_L, border=TEAL_B, padx=10, h=22)
    by = y + 86
    for i, (label, n, amt, frac) in enumerate(PIPELINE):
        yy = by + i * 46
        c.text(x + 24, yy, label, size=12, weight=600, color=INK2, anchor="lm")
        c.text(x + w - 24, yy, rand(amt), size=12.5, weight=700, color=INK, anchor="rm")
        bx, bwid = x + 24, w - 48
        c.rect(bx, yy + 12, bwid, 7, fill=(241, 245, 249), r=3.5)
        col = [TEAL, (45, 212, 191), (110, 198, 240), (251, 191, 36)][i]
        c.rect(bx, yy + 12, bwid * frac, 7, fill=col, r=3.5)
        lab = f"{n} loads"
        lw_ = c.measure(lab, 10, 600)
        lx = bx + bwid * frac + 8
        if lx + lw_ > bx + bwid:
            lx = bx + bwid - lw_
        c.text(lx, yy + 26, lab, size=10, weight=600, color=FAINT, anchor="lm")


def _unbilled_table(c, x, y, w, h, row_glow=None):
    c.card(x, y, w, h, r=14)
    c.text(x + 24, y + 28, "Unbilled delivered PODs", size=15.5, weight=700, color=INK,
           anchor="lm")
    c.pill(x + 262, y + 17, "23 loads · R 486 240", size=10.5, weight=600,
           fg=AMBER, bg=AMBER_L, border=AMBER_B, padx=10, h=22)
    c.btn(x + w - 196, y + 16, 172, 34, "Export checklist", size=12.5, weight=600,
          fg=INK2, bg=WHITE, border=LINE, r=9)

    cols = [("LOAD", 24, "l"), ("CUSTOMER", 150, "l"), ("ROUTE", 452, "l"),
            ("POD SIGNED", 620, "l"), ("AGE", 760, "l"), ("VALUE", 860, "l"),
            ("STATUS", 1010, "l")]
    hy = y + 74
    c.hline(x, hy + 14, w, fill=LINE)
    for label, ox, _ in cols:
        c.text(x + ox, hy, label, size=10, weight=700, color=FAINT, tracking=0.8)

    ry = hy + 34
    rh = 44
    for i, (load, cust, rte, pod, age, amt, status) in enumerate(ROWS):
        yy = ry + i * rh
        glow = row_glow.get(load, 0.0) if row_glow else 0.0
        if glow > 0.02:
            c.rect(x + 10, yy - 9, w - 20, rh - 5, fill=(245, 158, 11, int(34 * glow)), r=8,
                   outline=(245, 158, 11, int(110 * glow)))
        elif i % 2 == 1:
            c.rect(x + 10, yy - 9, w - 20, rh - 5, fill=(250, 251, 252), r=8)
        c.text(x + 24, yy, load, size=12, weight=700, color=INK, anchor="lm")
        c.text(x + 150, yy, cust, size=12, weight=500, color=INK, anchor="lm")
        route(c, x + 452, yy, rte[0], rte[1], size=12, weight=500, color=INK2, gap=6, alen=9)
        c.text(x + 620, yy, pod, size=12, weight=500, color=INK, anchor="lm")
        c.text(x + 760, yy, f"{age} d", size=12, weight=700 if age >= 9 else 500,
               color=AMBER if age >= 9 else INK2, anchor="lm")
        c.text(x + 860, yy, rand(amt), size=12, weight=600, color=INK, anchor="lm")
        if status == "Ready to bill":
            c.pill(x + 1010, yy - 10, status, size=10.5, weight=600, fg=TEAL_D,
                   bg=TEAL_L, border=TEAL_B, padx=9, h=20, dot=True)
        else:
            c.pill(x + 1010, yy - 10, status, size=10.5, weight=600, fg=AMBER,
                   bg=AMBER_L, border=AMBER_B, padx=9, h=20, dot=True)
        c.hline(x + 24, yy + 32, w - 48, fill=(243, 246, 249))

    fy = y + h - 34
    c.hline(x, fy - 16, w, fill=LINE)
    c.text(x + 24, fy, "Showing 7 of 23 unbilled loads", size=11, weight=500, color=MUTED,
           anchor="lm")
    c.text(x + w - 24, fy, "Oldest first · updated 07:41", size=11, weight=500,
           color=FAINT, anchor="rm")


# ------------------------------------------------------------- intake ------
INTAKE_FILES = [
    ("Signed_POD_JHB_DBN.pdf", "Proof of delivery", "12 fields", "ok", "Matched LD-4821"),
    ("Linehaul_Subcontractor_Inv.pdf", "Tax invoice", "8 fields", "ok", "Supplier matched"),
    ("Diesel_Toll_Scan.pdf", "Fuel & toll slip", "21 fields", "warn", "1 field to verify"),
]

EXTRACT = [
    ("Load reference", "LD-4821", 99),
    ("Customer", "Imperial Cold Chain", 97),
    ("Route", "JHB → Durban".replace("→", "›"), 99),
    ("Delivered on", "12 Jun 2026", 96),
    ("Signed by", "J. Mokoena", 92),
    ("Cartons", "240", 98),
    ("Rate", "R 28 450.00", 98),
    ("Fuel surcharge", "R 1 240.00", 94),
    ("Diesel purchased", "412 litres · R 9 486.60", 58),
]

NEXT_STEPS = [
    ("Match to load", "LD-4821 already on the board · no re-typing", "done"),
    ("Check rate vs quote", "R 28 450 matches the quoted lane rate", "done"),
    ("Queue for invoicing", "Added to today's billing run · 23 in queue", "wait"),
]


def intake(progress=1.0, flag=0.0, files_in=1.0, active_nav="Document intake"):
    c = Canvas(W, H, ss=1.5, bg=BG)
    sidebar(c, active=active_nav)
    topbar(c, "Document intake", "3 documents · 41 line items · captured 07:41")

    gap = 16
    lw = 616
    y = 92
    hh = H - y - 28

    c.card(CX, y, lw, hh, r=14)
    c.text(CX + 24, y + 26, "Drop it in, we read it", size=15.5, weight=700, color=INK)
    c.text(CX + 24, y + 50, "PODs, subcontractor invoices, fuel and toll slips",
           size=11.5, weight=500, color=MUTED)

    dz_y, dz_h = y + 74, 190
    c.rect(CX + 24, dz_y, lw - 48, dz_h, fill=(247, 252, 251), r=12)
    _dashed_rect(c, CX + 24, dz_y, lw - 48, dz_h, r=12, col=(13, 148, 136, 120), dash=10, gap=6)
    icx = CX + lw / 2
    c.rect(icx - 26, dz_y + 26, 52, 52, fill=TEAL_L, r=14, outline=TEAL_B)
    c.icon("upload", icx, dz_y + 52, size=24, color=TEAL_D, w=1.9)
    c.text(icx, dz_y + 102, "Drop PDFs, photos or scanned slips here", size=14,
           weight=600, color=INK, anchor="mm")
    c.text(icx, dz_y + 124, "or browse files · PDF, JPG, PNG up to 20 MB",
           size=11.5, weight=500, color=MUTED, anchor="mm")
    c.btn(icx - 74, dz_y + 142, 148, 34, "Browse files", size=12.5, weight=600,
          fg=WHITE, bg=TEAL)

    sy = dz_y + dz_h + 18
    c.rect(CX + 24, sy, lw - 48, 44, fill=(240, 253, 250), r=10, outline=TEAL_B)
    c.icon("check", CX + 44, sy + 22, size=15, color=TEAL_D, w=1.9)
    pct = int(round(progress * 41))
    ndocs = int(round(progress * 3))
    c.text(CX + 60, sy + 22,
           f"{ndocs} document{'s' if ndocs != 1 else ''} processed · {pct} of 41 line items",
           size=11.5, weight=600, color=TEAL_D, anchor="lm")
    c.text(CX + lw - 44, sy + 22, "6.2 s", size=11, weight=600, color=TEAL_D, anchor="rm")

    c.text(CX + 24, sy + 76, "FILES", size=10, weight=700, color=FAINT, tracking=1.1)
    fy = sy + 96
    for i, (name, kind, fields, state, note) in enumerate(INTAKE_FILES):
        a = clamp(files_in * 1.6 - i * 0.28)
        yy = fy + i * 66
        if a <= 0.02:
            continue
        c.rect(CX + 24, yy, lw - 48, 56, fill=WHITE, r=10, outline=LINE)
        c.rect(CX + 36, yy + 11, 34, 34, fill=(244, 247, 250), r=8)
        c.icon("doc", CX + 53, yy + 28, size=16, color=MUTED)
        c.text(CX + 82, yy + 20, name, size=12, weight=600, color=INK, anchor="lm")
        c.text(CX + 82, yy + 38, f"{kind} · {fields}", size=10.5, weight=500,
               color=MUTED, anchor="lm")
        if state == "ok":
            c.pill(CX + lw - 152, yy + 17, note, size=10, weight=600, fg=TEAL_D,
                   bg=TEAL_L, border=TEAL_B, padx=8, h=19, dot=True)
        else:
            g = clamp(flag)
            if g > 0.02:
                c.rect(CX + 22, yy - 2, lw - 44, 60, fill=(245, 158, 11, int(26 * g)),
                       r=11, outline=(245, 158, 11, int(120 * g)))
            c.pill(CX + lw - 152, yy + 17, note, size=10, weight=600, fg=AMBER,
                   bg=AMBER_L, border=AMBER_B, padx=8, h=19, dot=True)

    # what we do next
    ny = fy + 3 * 66 + 24
    c.text(CX + 24, ny, "WHAT WE DO WITH IT", size=10, weight=700, color=FAINT, tracking=1.1)
    for i, (label, desc, state) in enumerate(NEXT_STEPS):
        yy = ny + 26 + i * 62
        c.rect(CX + 24, yy, lw - 48, 52, fill=(250, 251, 252), r=10, outline=LINE2)
        ok = state == "done" and progress > 0.9
        c.circle(CX + 48, yy + 26, 11, fill=TEAL_L if ok else (241, 245, 249),
                 outline=TEAL_B if ok else LINE)
        c.icon("check" if ok else "clock", CX + 48, yy + 26, size=12,
               color=TEAL_D if ok else FAINT, w=1.8)
        c.text(CX + 68, yy + 19, label, size=12, weight=600, color=INK, anchor="lm")
        c.text(CX + 68, yy + 36, desc, size=10.5, weight=500, color=MUTED, anchor="lm")

    c.hline(CX + 24, y + hh - 46, lw - 48, fill=LINE2)
    c.text(CX + 24, y + hh - 24, "Engine: OCR + field extraction · 6.2 s per document",
           size=10.5, weight=500, color=FAINT, anchor="lm")
    c.text(CX + lw - 24, y + hh - 24, "Sample data shown", size=10.5,
           weight=600, color=FAINT, anchor="rm")

    # ---------------- right: extraction
    rx = CX + lw + gap
    rw = CW - lw - gap
    c.card(rx, y, rw, hh, r=14)
    c.text(rx + 24, y + 26, "Extracted fields", size=15.5, weight=700, color=INK)
    c.text(rx + 24, y + 50, "Signed_POD_JHB_DBN.pdf · page 1 of 1", size=11.5,
           weight=500, color=MUTED)
    c.btn(rx + rw - 168, y + 16, 144, 32, "Confirm 8 fields", size=12, weight=600,
          fg=WHITE, bg=TEAL, r=9)

    ty = y + 74
    c.rect(rx + 24, ty, rw - 48, 34, fill=(248, 250, 252), r=8)
    c.text(rx + 40, ty + 17, "FIELD", size=9.5, weight=700, color=FAINT, tracking=1.0,
           anchor="lm")
    c.text(rx + rw / 2 - 40, ty + 17, "VALUE READ FROM DOCUMENT", size=9.5, weight=700,
           color=FAINT, tracking=1.0, anchor="lm")
    c.text(rx + rw - 42, ty + 17, "CONFIDENCE", size=9.5, weight=700, color=FAINT,
           tracking=1.0, anchor="rm")

    ry = ty + 46
    for i, (field, val, conf) in enumerate(EXTRACT):
        yy = ry + i * 48
        low = conf < 70
        shown = progress >= 0.985 or (i / len(EXTRACT)) < progress
        if low and flag > 0.02:
            c.rect(rx + 18, yy - 13, rw - 36, 44, fill=(245, 158, 11, int(30 * flag)),
                   r=8, outline=(245, 158, 11, int(110 * flag)))
        elif i % 2 == 1:
            c.rect(rx + 18, yy - 13, rw - 36, 44, fill=(250, 251, 252), r=8)
        c.text(rx + 40, yy, field, size=12, weight=600, color=INK2, anchor="lm")
        if shown:
            c.text(rx + rw / 2 - 40, yy, val, size=12.5, weight=600,
                   color=AMBER if low else INK, anchor="lm")
            barx, barw = rx + rw - 210, 118
            c.rect(barx, yy - 3, barw, 6, fill=(241, 245, 249), r=3)
            c.rect(barx, yy - 3, barw * conf / 100, 6, fill=AMBER if low else TEAL, r=3)
            c.text(rx + rw - 42, yy, f"{conf}%", size=11.5, weight=700,
                   color=AMBER if low else MUTED, anchor="rm")
        else:
            c.rect(rx + rw / 2 - 40, yy - 6, 120, 10, fill=(237, 242, 247), r=5)

    if flag > 0.02:
        a = clamp(flag)
        cy = ry + len(EXTRACT) * 48 + 6
        c.rect(rx + 24, cy, rw - 48, 76, fill=(255, 251, 235, int(255 * a)), r=12,
               outline=(252, 211, 77, int(255 * a)))
        c.icon("warn", rx + 50, cy + 26, size=17, color=AMBER, w=1.8)
        c.text(rx + 70, cy + 26, "1 field needs a quick human check", size=12.5,
               weight=700, color=AMBER, anchor="lm")
        c.text(rx + 70, cy + 48, "Blurry diesel row — read as 412 litres at R 9 486.60. "
               "Type over it or accept.", size=11, weight=500, color=(146, 100, 30),
               anchor="lm")
        c.btn(rx + rw - 150, cy + 23, 118, 30, "Review field", size=11.5, weight=600,
              fg=WHITE, bg=(180, 83, 9), r=8)

    # extraction trail
    ty2 = ry + len(EXTRACT) * 48 + 104
    c.text(rx + 24, ty2, "CAPTURE TRAIL", size=10, weight=700, color=FAINT, tracking=1.1)
    trail = [("07:41:02", "Email attachment received", "3 files"),
             ("07:41:04", "OCR + field extraction", "41 line items"),
             ("07:41:07", "Matched to load board", "LD-4821"),
             ("07:41:08", "Rate checked against quote", "no variance")]
    for i, (ts, what, note) in enumerate(trail):
        yy = ty2 + 24 + i * 40
        if yy > y + hh - 24:
            break
        c.text(rx + 40, yy, ts, size=10.5, weight=600, color=FAINT, anchor="lm")
        c.circle(rx + 132, yy, 3, fill=TEAL if i < 3 else (251, 191, 36))
        if i < len(trail) - 1:
            c.line(rx + 132, yy + 6, rx + 132, yy + 34, fill=LINE, w=1)
        c.text(rx + 148, yy, what, size=11.5, weight=500, color=INK2, anchor="lm")
        c.text(rx + rw - 42, yy, note, size=10.5, weight=600, color=MUTED, anchor="rm")
    return c


def _dashed_rect(c, x, y, w, h, r=12, col=(13, 148, 136, 90), dash=9, gap=7):
    def dline(x1, y1, x2, y2):
        length = math.hypot(x2 - x1, y2 - y1)
        if length == 0:
            return
        ux, uy = (x2 - x1) / length, (y2 - y1) / length
        pos = 0.0
        while pos < length:
            e = min(pos + dash, length)
            c.line(x1 + ux * pos, y1 + uy * pos, x1 + ux * e, y1 + uy * e, fill=col, w=1.4)
            pos = e + gap
    dline(x + r, y, x + w - r, y)
    dline(x + r, y + h, x + w - r, y + h)
    dline(x, y + r, x, y + h - r)
    dline(x + w, y + r, x + w, y + h - r)
    for cx, cy, a0 in ((x + r, y + r, 180), (x + w - r, y + r, 270),
                       (x + w - r, y + h - r, 0), (x + r, y + h - r, 90)):
        c.d.arc([c.s(cx - r), c.s(cy - r), c.s(cx + r), c.s(cy + r)], a0, a0 + 90,
                fill=col, width=max(1, int(1.4 * c.ss)))


# ---------------------------------------------------------------- Q&A ------
QUESTION = ("Which delivered loads have a signed POD with no invoice, and which "
            "corridors lost money after diesel and subcontractor bills?")

CHECKLIST = [
    ("LD-4821", "Imperial Cold Chain", ("JHB", "DBN"), 28450, "14 d"),
    ("LD-4836", "Tiger Brands", ("JHB", "CPT"), 34180, "9 d"),
    ("LD-4844", "PepsiCo SA", ("JHB", "PLZ"), 21900, "7 d"),
    ("LD-4851", "Shoprite DC", ("DBN", "JHB"), 26700, "5 d"),
]


def qa(typed_chars=0, answer=0.0, checklist=0.0, active_nav="Analyst Q&A"):
    c = Canvas(W, H, ss=1.5, bg=BG)
    sidebar(c, active=active_nav)
    topbar(c, "Analyst Q&A", "Plain-English questions · answers only from your own documents")

    gap = 16
    lw = 1150
    y = 92
    hh = H - y - 28

    c.card(CX, y, lw, hh, r=14)
    c.text(CX + 24, y + 26, "Monday morning question", size=15.5, weight=700, color=INK)
    c.text(CX + 24, y + 50, "Roelof M. · Jet Park depot · 07:44", size=11.5,
           weight=500, color=MUTED)

    qx, qw = CX + 24, lw - 130
    qy = y + 74
    shown = QUESTION[:int(typed_chars)]
    lines = _wrap(c, shown, 13.5, 500, qw - 40)
    bh = 30 + len(lines) * 22 + 6
    c.rect(qx, qy, qw + 40, bh, fill=(240, 253, 250), r=12, outline=TEAL_B)
    for i, ln in enumerate(lines):
        c.text(qx + 20, qy + 20 + i * 22, ln, size=13.5, weight=500, color=INK)
    if typed_chars < len(QUESTION):
        caret_x = qx + 20 + (c.measure(lines[-1], 13.5, 500) if lines else 0) + 2
        caret_y = qy + 12 + (len(lines) - 1) * 22
        c.rect(caret_x, caret_y, 1.6, 17, fill=TEAL)
    else:
        tick = c.measure("", 9)
        c.pill(qx + qw - 4, qy + 10, "asked", size=9.5, weight=600, fg=TEAL_D,
               bg=WHITE, border=TEAL_B, padx=8, h=18)

    ay = qy + bh + 14
    if answer > 0.02:
        a = clamp(answer)
        c.avatar(CX + 40, ay + 16, 13, "AI", bg=INK, size=9.5)
        c.text(CX + 60, ay + 10, "Paper2Profit analyst", size=12.5, weight=700, color=INK)
        c.text(CX + 60, ay + 27,
               f"Read 128 PODs, 96 invoices, 41 fuel slips · {1.8 + 2.4 * a:.1f} s",
               size=10.5, weight=500, color=FAINT)

        by = ay + 46
        b1h = 104
        c.rect(CX + 24, by, lw - 48, b1h, fill=AMBER_L, r=12, outline=AMBER_B)
        c.icon("warn", CX + 48, by + 26, size=17, color=AMBER, w=1.8)
        c.text(CX + 68, by + 26, "23 delivered loads have a signed POD but no invoice",
               size=13.5, weight=700, color=AMBER, anchor="lm")
        c.text(CX + 68, by + 48, "R 486 240 of earned revenue is not yet on a customer invoice. "
               "Oldest: LD-4821, JHB → DBN, 14 days.".replace("→", "›"), size=11.5,
               weight=500, color=(120, 78, 12), anchor="lm")
        c.btn(CX + lw - 190, by + 18, 144, 30, "Export checklist", size=11.5,
              weight=600, fg=WHITE, bg=(180, 83, 9), r=8)

        by2 = by + b1h + 14
        if a > 0.25:
            c.rect(CX + 24, by2, lw - 48, 186, fill=(254, 242, 242), r=12, outline=RED_B)
            c.icon("chart", CX + 48, by2 + 26, size=17, color=RED, w=1.8)
            c.text(CX + 68, by2 + 26, "2 corridors lost money after diesel and subbie bills",
                   size=13.5, weight=700, color=RED, anchor="lm")
            items = [("JHB", "CPT", "LD-4836 · billed R 39 180 vs quoted R 34 500", "−R 4 680"),
                     ("DBN", "JHB", "LD-4849 · fuel surcharge never recovered", "−R 2 140"),
                     ("JHB", "CPT", "LD-4858 · subbie added a second drop fee", "−R 1 320")]
            for i, (ra, rb, desc, amt) in enumerate(items):
                ry = by2 + 52 + i * 40
                c.rect(CX + 40, ry, lw - 80, 34, fill=(255, 255, 255, 200), r=8)
                route(c, CX + 56, ry + 17, ra, rb, size=11.5, weight=700, color=INK,
                      gap=5, alen=8)
                c.text(CX + 168, ry + 17, desc, size=11, weight=500, color=INK2, anchor="lm")
                c.text(CX + lw - 60, ry + 17, amt, size=11.5, weight=700, color=RED,
                       anchor="rm")
            c.text(CX + 44, by2 + 172, "Suggested action: query the two subbie invoices "
                   "before settling, and add standing time to the CPT lane quote.",
                   size=11, weight=500, color=(140, 40, 40), anchor="lm")

        # ---- draft checklist
        if checklist > 0.02:
            cy = by2 + 200
            ch = min(268, y + hh - cy - 24)
            c.rect(CX + 24, cy, lw - 48, ch, fill=(250, 251, 252), r=12, outline=LINE)
            c.text(CX + 44, cy + 24, "Billing checklist · draft", size=13, weight=700, color=INK)
            c.pill(CX + 246, cy + 14, "23 loads · R 486 240", size=10, weight=600,
                   fg=AMBER, bg=AMBER_L, border=AMBER_B, padx=9, h=20)
            c.btn(CX + lw - 186, cy + 12, 142, 28, "Download CSV", size=11, weight=600,
                  fg=WHITE, bg=TEAL, r=8)
            hx = [("LOAD", 44), ("CUSTOMER", 150), ("ROUTE", 400), ("VALUE", 560),
                  ("AGE", 700), ("ACTION", 790)]
            for label, ox in hx:
                c.text(CX + ox, cy + 54, label, size=9.5, weight=700, color=FAINT,
                       tracking=0.9)
            for i, (load, cust, rte, amt, age) in enumerate(CHECKLIST):
                ry = cy + 80 + i * 38
                c.text(CX + 44, ry, load, size=11.5, weight=700, color=INK, anchor="lm")
                c.text(CX + 150, ry, cust, size=11.5, weight=500, color=INK2, anchor="lm")
                route(c, CX + 400, ry, rte[0], rte[1], size=11.5, weight=500,
                      color=INK2, gap=5, alen=8)
                c.text(CX + 560, ry, rand(amt), size=11.5, weight=600, color=INK, anchor="lm")
                c.text(CX + 700, ry, age, size=11.5, weight=600, color=AMBER, anchor="lm")
                c.text(CX + 790, ry, "Invoice now", size=11, weight=600, color=TEAL_D,
                       anchor="lm")
                c.hline(CX + 44, ry + 18, lw - 88, fill=(240, 243, 247))
            c.text(CX + 44, cy + ch - 18, "PDF + CSV · ready to send to your billing clerk",
                   size=10.5, weight=500, color=FAINT, anchor="lm")

        c.hline(CX + 24, y + hh - 54, lw - 48, fill=LINE2)
        c.text(CX + 24, y + hh - 30, "Every figure links back to the scanned document it came from",
               size=10.5, weight=500, color=FAINT, anchor="lm")
        c.text(CX + lw - 24, y + hh - 30, "Export: CSV · PDF · accounting package",
               size=10.5, weight=600, color=TEAL_D, anchor="rm")

    # ---- right rail
    rx = CX + lw + gap
    rw = CW - lw - gap
    c.card(rx, y, rw, 250, r=14)
    c.text(rx + 20, y + 26, "Try asking", size=13, weight=700, color=INK)
    qs = ["Which PODs are older than 7 days?", "Where did fuel eat the margin?",
          "Which customer owes us the most?", "Show loads with no rate on file"]
    for i, q in enumerate(qs):
        yy = y + 44 + i * 46
        c.rect(rx + 16, yy, rw - 32, 38, fill=(248, 250, 252), r=9, outline=LINE)
        c.text(rx + 30, yy + 19, q, size=11, weight=500, color=INK2, anchor="lm")
        c.icon("arrow", rx + rw - 34, yy + 19, size=13, color=FAINT)

    c.card(rx, y + 266, rw, 210, r=14)
    c.text(rx + 20, y + 292, "Answer quality", size=13, weight=700, color=INK)
    stats = [("Documents read", "265"), ("Fields extracted", "3 812"),
             ("Flagged for review", "7"), ("Source links", "every line")]
    for i, (k, v) in enumerate(stats):
        yy = y + 318 + i * 36
        c.text(rx + 20, yy, k, size=11.5, weight=500, color=MUTED, anchor="lm")
        c.text(rx + rw - 20, yy, v, size=12, weight=700, color=INK, anchor="rm")
        c.hline(rx + 20, yy + 16, rw - 40, fill=(243, 246, 249))

    c.rect(rx, y + 492, rw, 92, fill=(240, 253, 250), r=14, outline=TEAL_B)
    c.text(rx + 20, y + 518, "Every answer is traceable", size=12, weight=700, color=TEAL_D)
    c.text(rx + 20, y + 540, "Tap any figure to open the scanned", size=11, weight=500,
           color=(15, 118, 110))
    c.text(rx + 20, y + 558, "document it came from.", size=11, weight=500,
           color=(15, 118, 110))

    c.card(rx, y + 610, rw, 210, r=14)
    c.text(rx + 20, y + 636, "Data window", size=13, weight=700, color=INK)
    win = [("Period", "Jun 2026"), ("Inboxes watched", "3"),
           ("Last sync", "07:41"), ("Sample data", "no")]
    for i, (k, v) in enumerate(win):
        yy = y + 656 + i * 30
        c.text(rx + 20, yy, k, size=11.5, weight=500, color=MUTED, anchor="lm")
        c.text(rx + rw - 20, yy, v, size=12, weight=700, color=INK, anchor="rm")
    c.btn(rx + 16, y + 764, rw - 32, 30, "Re-run this answer", size=11.5, weight=600,
          fg=INK2, bg=WHITE, border=LINE, r=8)
    return c


def _wrap(c, text, size, weight, maxw):
    words, lines, cur = text.split(" "), [], ""
    for wd in words:
        trial = (cur + " " + wd).strip()
        if c.measure(trial, size, weight) <= maxw or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines


# ------------------------------------------------------------- end card ----
def endcard():
    c = Canvas(W, H, ss=1.5, bg=NAVY)
    for i in range(26, 0, -1):
        r = 200 + i * 26
        a = int(3 * (i / 26) ** 1.5)
        c.circle(W * 0.5, H * 0.40, r, fill=(13, 148, 136, a))
    for gx in range(0, W, 60):
        c.line(gx, 0, gx, H, fill=(255, 255, 255, 6))
    for gy in range(0, H, 60):
        c.line(0, gy, W, gy, fill=(255, 255, 255, 6))

    c.logo(W / 2 - 34, 236, size=68, r=18)
    c.text(W / 2, 344, "Paper2Profit", size=44, weight=700, color=WHITE, anchor="mm")
    c.text(W / 2, 386, "Freight billing that finds the money you already earned",
           size=17, weight=500, color=(148, 163, 184), anchor="mm")

    bw, bh = 800, 138
    bx, by = W / 2 - bw / 2, 450
    c.rect(bx, by, bw, bh, fill=(255, 255, 255, 10), r=18, outline=(255, 255, 255, 30))
    c.text(W / 2, by + 40, "Send 10 sample PDFs  +  1 waybill sheet",
           size=21, weight=700, color=WHITE, anchor="mm")
    c.text(W / 2, by + 74, "and you get your own Paper2Profit snapshot in 48 hours",
           size=15, weight=500, color=TEAL_B, anchor="mm")
    c.text(W / 2, by + 104, "Free · no integration · we work from your existing paperwork",
           size=12, weight=500, color=(148, 163, 184), anchor="mm")

    c.btn(W / 2 - 132, 634, 264, 48, "See your own numbers", size=15, weight=600,
          fg=NAVY, bg=TEAL_B, r=12)
    c.text(W / 2, 728, "hello@paper2profit.co.za      ·      Jet Park, Johannesburg",
           size=13, weight=500, color=(120, 137, 158), anchor="mm")
    c.hline(W / 2 - 300, 828, 600, fill=(255, 255, 255, 18))
    c.text(W / 2, 856, "Walkthrough recorded on the Paper2Profit pilot · figures shown are sample data",
           size=11.5, weight=500, color=(86, 102, 122), anchor="mm")
    return c
