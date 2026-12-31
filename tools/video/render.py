"""Render the Paper2Profit walkthrough: narration + animated UI + camera moves.

Usage
-----
    python render.py                 # full render -> out/paper2profit-walkthrough.mp4
    python render.py --stills 3,12   # dump preview PNGs at given seconds
    python render.py --preview       # fast low-fps sanity render
"""
from __future__ import annotations

import math
import os
import re
import subprocess
import sys
import time

import imageio_ffmpeg
from PIL import Image, ImageDraw

import screens
from screens import CX, CW, W, H, clamp, ease
from ui import pointer, NAVY, WHITE

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
AUDIO = os.path.join(ROOT, "media", "audio")
OUT = os.path.join(ROOT, "out")
FF = imageio_ffmpeg.get_ffmpeg_exe()
FPS = 30
SS = 1.5  # supersample factor used by Canvas

# ------------------------------------------------------------------ timing --
CLIPS = ["s1.mp3", "s2.mp3", "s3.mp3", "s4.mp3", "s5.mp3"]


def media_duration(path):
    p = subprocess.run([FF, "-i", path], capture_output=True, text=True)
    m = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", p.stderr)
    if not m:
        raise RuntimeError(f"cannot read duration of {path}")
    h, mnt, s = int(m.group(1)), int(m.group(2)), float(m.group(3))
    return h * 3600 + mnt * 60 + s


TEMPO = 1.07


def build_timeline():
    d = [media_duration(os.path.join(AUDIO, c)) / TEMPO for c in CLIPS]
    lead = 0.7
    gap = 0.45
    t = lead
    starts = []
    for i, dd in enumerate(d):
        starts.append(t)
        t += dd + gap
    s5_start = starts[4]
    dash_end = s5_start + 8.6          # dashboard stays up for the first line of S5
    tail = 3.4                          # hold the end card
    total = s5_start + d[4] + tail
    return dict(d=d, starts=starts, total=total, dash_end=dash_end,
                s5_end=s5_start + d[4])


TL = build_timeline()
S = TL["starts"]

# ---------------------------------------------------------------- captions --
CAPTIONS = [
    [(0.04, "Monday morning in Jet Park: PODs sit in three inboxes —\n"
            "and nobody knows what is actually billable."),
     (0.52, "Paper2Profit shows exactly where the cash is stuck.")],
    [(0.04, "Drop the POD, the subbie invoice and the fuel slip in.\nNo retyping."),
     (0.50, "Every Rand figure extracted in seconds —\n"
            "one blurry row flagged for a human.")],
    [(0.04, "A signed JHB–DBN POD, still unbilled: R 28 450\nalready earned."),
     (0.50, "JHB–CPT looked profitable on the quote —\n"
            "standing time ate the margin.")],
    [(0.04, "Ask in plain English. Get a prioritised action list."),
     (0.52, "Export the billing checklist: 23 loads · R 486 240.")],
    [(0.04, "One unbilled load pays for this system many times over."),
     (0.46, "Send 10 sample PDFs + 1 waybill sheet.\nSnapshot in 48 hours.")],
]


def caption_for(i, frac):
    cues = CAPTIONS[i]
    text = None
    for f, t in cues:
        if frac >= f:
            text = t
    return text


# ------------------------------------------------------------------ camera --
# keyframes: (fraction of scene, zoom, x framing, y framing)
# framing 0 = flush left/top, 0.5 = centred, 1 = flush right/bottom
CAM = {
    0: [(0.00, 1.00, 0.00, 0.00), (0.45, 1.00, 0.00, 0.00), (0.72, 1.30, 0.00, 0.00),
        (1.00, 1.50, 0.00, 0.00)],
    1: [(0.00, 1.00, 0.00, 0.00), (0.18, 1.20, 0.00, 0.00), (0.42, 1.04, 0.00, 0.00),
        (0.66, 1.00, 0.00, 0.00), (1.00, 1.26, 1.00, 0.35)],
    2: [(0.00, 1.00, 0.00, 0.00), (0.24, 1.30, 0.00, 0.00), (0.46, 1.26, 0.00, 0.00),
        (0.64, 1.14, 0.00, 0.00), (0.82, 1.34, 0.00, 0.00), (1.00, 1.42, 0.00, 0.00)],
    3: [(0.00, 1.00, 0.00, 0.00), (0.50, 1.00, 0.00, 0.00), (1.00, 1.03, 0.50, 0.50)],
    4: [(0.00, 1.00, 0.00, 0.00), (1.00, 1.00, 0.00, 0.00)],
}

# cursor: (fraction, ui x, ui y)
CURSOR = {
    0: [(0.00, 1420, 690), (0.36, 1180, 560), (0.52, 620, 300), (0.70, CX + 210, 158),
        (0.88, CX + 210, 158)],
    1: [(0.00, 900, 470), (0.10, CX + 230, 250), (0.24, CX + 330, 470),
        (0.46, 1200, 520), (0.62, 1300, 560), (0.78, 1560, 500), (0.92, 1560, 500)],
    2: [(0.00, 1280, 720), (0.22, 700, 656), (0.34, 700, 656), (0.60, 980, 470),
        (0.80, 520, 300), (0.94, 520, 300)],
    3: [(0.00, 820, 300), (0.30, 700, 250), (0.55, 780, 520), (0.78, 1000, 720),
        (0.95, 1000, 720)],
    4: [(0.00, 1300, 800), (0.35, 1200, 760), (1.00, 1180, 700)],
}
CLICKS = {0: [0.66], 1: [0.18, 0.90], 2: [0.30, 0.86], 3: [0.60], 4: []}


def interp(kfs, f):
    f = clamp(f)
    if f <= kfs[0][0]:
        return kfs[0][1:]
    if f >= kfs[-1][0]:
        return kfs[-1][1:]
    for a, b in zip(kfs, kfs[1:]):
        if a[0] <= f <= b[0]:
            span = (b[0] - a[0]) or 1
            t = ease((f - a[0]) / span)
            return tuple(av + (bv - av) * t for av, bv in zip(a[1:], b[1:]))
    return kfs[-1][1:]


def camera(i, frac):
    """Return (zoom, origin_x, origin_y) in UI space for scene i."""
    z, xf, yf = interp(CAM[i], frac)
    win_w, win_h = W / z, H / z
    x0 = clamp(xf) * (W - win_w)
    y0 = clamp(yf) * (H - win_h)
    return z, x0, y0


def crop_to_frame(img, z, x0, y0):
    """Crop the camera window from the supersampled image."""
    win_w = W / z * SS
    win_h = H / z * SS
    box = (int(round(x0 * SS)), int(round(y0 * SS)),
           int(round(x0 * SS + win_w)), int(round(y0 * SS + win_h)))
    box = (max(0, box[0]), max(0, box[1]),
           min(img.size[0], box[2]), min(img.size[1], box[3]))
    return img.crop(box).resize((W, H), Image.LANCZOS), (x0 * SS, y0 * SS, win_w)


def place(ui_pt, origin, win_w):
    """Map a UI coordinate to output pixels for the current camera window."""
    scale = W / win_w
    return ((ui_pt[0] * SS - origin[0]) * scale, (ui_pt[1] * SS - origin[1]) * scale), scale


def cursor_state(i, frac):
    pts = CURSOR[i]
    if frac <= pts[0][0]:
        x, y = pts[0][1], pts[0][2]
    elif frac >= pts[-1][0]:
        x, y = pts[-1][1], pts[-1][2]
    else:
        x = y = None
        for a, b in zip(pts, pts[1:]):
            if a[0] <= frac <= b[0]:
                t = ease((frac - a[0]) / ((b[0] - a[0]) or 1))
                x = a[1] + (b[1] - a[1]) * t
                y = a[2] + (b[2] - a[2]) * t
                break
    press = 0.0
    for ct in CLICKS[i]:
        dt = (frac - ct) * 1.0
        if 0 <= dt < 0.10:
            press = max(press, dt / 0.10)
    return x, y, press


# ------------------------------------------------------------ frame source --
class ScreenCache:
    """Small LRU: consecutive frames usually share the same quantised params."""

    def __init__(self, size=10):
        self.size = size
        self.data = {}

    def get(self, key, build):
        if key in self.data:
            img = self.data.pop(key)
            self.data[key] = img
            return img
        img = build()
        self.data[key] = img
        while len(self.data) > self.size:
            self.data.pop(next(iter(self.data)))
        return img


CACHE = ScreenCache(12)
Q = lambda v, s=0.04: round(v / s) * s


def scene_screen(i, frac, T):
    """Return the (un-camerad) UI image for scene i at local fraction frac."""
    if i == 0:
        fade = tuple(clamp(0.35 + frac * 6 - k * 0.25) for k in range(4))
        glow = clamp((frac - 0.62) / 0.22)
        key = ("dash", fade, Q(glow))
        return key, lambda: screens.dashboard(kpi_fade=fade, kpi_glow=glow).img

    if i == 1:
        prog = clamp(0.22 + frac / 0.45)
        flag = clamp((frac - 0.58) / 0.20)
        files = 1.0
        key = ("intake", Q(prog, 0.1), Q(flag), Q(files, 0.1))
        return key, lambda: screens.intake(progress=prog, flag=flag, files_in=files).img

    if i == 2:
        rowglow = {"LD-4821": clamp((frac - 0.14) / 0.14)}
        tt = clamp((frac - 0.74) / 0.08)
        bar = tt
        key = ("dash2", Q(rowglow["LD-4821"]), Q(tt), Q(bar))
        return key, lambda: screens.dashboard(
            row_glow=rowglow, tooltip=tt, bar_glow=bar).img

    if i == 3:
        typed = clamp(frac / 0.30) * len(screens.QUESTION)
        ans = clamp((frac - 0.24) / 0.34)
        chk = clamp((frac - 0.62) / 0.20)
        key = ("qa", int(typed), Q(ans), Q(chk))
        return key, lambda: screens.qa(typed_chars=typed, answer=ans, checklist=chk).img

    key = ("dash3",)
    return key, lambda: screens.dashboard(kpi_fade=(1, 1, 1, 1)).img


_SCRIM = None


def _scrim(img):
    """Subtle dark gradient at the bottom so captions always sit cleanly."""
    global _SCRIM
    if _SCRIM is None:
        h = 260
        grad = Image.new("L", (1, h))
        for y in range(h):
            grad.putpixel((0, y), int(150 * (y / h) ** 1.7))
        mask = grad.resize((img.size[0], h))
        scrim = Image.new("RGBA", (img.size[0], h), (6, 12, 22, 255))
        scrim.putalpha(mask)
        _SCRIM = scrim
    out = img.convert("RGBA")
    out.alpha_composite(_SCRIM, (0, img.size[1] - _SCRIM.size[1]))
    return out.convert("RGB")


def draw_caption(img, text, alpha=1.0):
    if not text:
        return img
    img = _scrim(img)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    from ui import Canvas  # reuse the font loader
    tmp = Canvas(10, 10, ss=1.0, bg=WHITE)
    size, weight = 23, 500
    lines = text.split("\n")
    lh = int(size * 1.42)
    widths = [tmp.measure(ln, size, weight) for ln in lines]
    tw = max(widths)
    pad_x, pad_y = 30, 20
    bw = tw + pad_x * 2
    bh = lh * len(lines) + pad_y * 2 - 8
    bx = (W - bw) / 2
    by = H - bh - 40
    a = int(255 * alpha)
    d.rounded_rectangle([bx, by, bx + bw, by + bh], radius=12, fill=(10, 18, 32, int(186 * alpha)))
    for i, ln in enumerate(lines):
        f = tmp.font(size, weight)
        d.text(((W - widths[i]) / 2, by + pad_y + i * lh - 6), ln, font=f,
               fill=(241, 245, 249, a))
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


def compose_frame(t):
    """Full frame at time t (seconds)."""
    starts = S
    d = TL["d"]

    # which scene owns t?
    if t < starts[1] - 0.35:
        i, lf = 0, (t - starts[0] + 0.7) / d[0]
    elif t < starts[2] - 0.35:
        i, lf = 1, (t - starts[1] + 0.25) / d[1]
    elif t < starts[3] - 0.35:
        i, lf = 2, (t - starts[2] + 0.25) / d[2]
    elif t < starts[4] - 0.35:
        i, lf = 3, (t - starts[3] + 0.25) / d[3]
    else:
        i, lf = 4, (t - starts[4]) / d[4]
    lf = clamp(lf, 0.0, 1.0)

    z, x0, y0 = camera(i, lf)
    key, build = scene_screen(i, lf, t)
    ui = CACHE.get(key, build)
    frame, (ox, oy, win_w) = crop_to_frame(ui, z, x0, y0)

    # cursor overlay
    cx, cy, press = cursor_state(i, lf)
    if cx is not None:
        pos, scale = place((cx, cy), (ox, oy), win_w)
        if -40 < pos[0] < W + 40 and -40 < pos[1] < H + 40:
            ov = pointer(frame.size, pos, scale=scale * 1.8, press=press)
            frame = Image.alpha_composite(frame.convert("RGBA"), ov).convert("RGB")

    # captions
    cap_a = 1.0
    if t < starts[0] + 0.35:
        cap_a = clamp((t - starts[0] + 0.7) / 0.4)
    frame = draw_caption(frame, caption_for(i, lf), cap_a)

    # cross-fade transitions between scenes
    for j in range(1, 5):
        boundary = starts[j] - 0.25
        if abs(t - boundary) < 0.28:
            prev = _plain_frame(j - 1, 1.0)
            a = clamp((t - (boundary - 0.28)) / 0.56)
            frame = Image.blend(prev, frame, ease(a))
            break

    # end card
    if t > TL["dash_end"] - 0.5:
        end = CACHE.get(("end",), lambda: screens.endcard().img)
        endf, _ = crop_to_frame(end, 1.0, 0, 0)
        a = clamp((t - (TL["dash_end"] - 0.5)) / 0.7)
        frame = Image.blend(frame, endf, ease(a))
        if a > 0.55:
            frame = draw_caption(frame, None)

    # final fade to black
    remain = TL["total"] - t
    if remain < 0.9:
        k = clamp(remain / 0.9)
        frame = Image.blend(Image.new("RGB", frame.size, (0, 0, 0)), frame, k)
    return frame


def _plain_frame(i, frac):
    z, x0, y0 = camera(i, frac)
    key, build = scene_screen(i, frac, 0)
    ui = CACHE.get(key, build)
    frame, _ = crop_to_frame(ui, z, x0, y0)
    return frame


# ------------------------------------------------------------------- audio --
def build_audio(path):
    ins = []
    filt = []
    for i, clip in enumerate(CLIPS):
        ins += ["-i", os.path.join(AUDIO, clip)]
        delay = int(round((S[i] - 0.05) * 1000))
        filt.append(f"[{i}:a]atempo={TEMPO},aresample=48000,"
                    f"adelay={delay}|{delay}[a{i}]")
    mix = "".join(f"[a{i}]" for i in range(len(CLIPS)))
    filt.append(f"{mix}amix=inputs={len(CLIPS)}:normalize=0:dropout_transition=0,"
                f"apad=pad_dur={TL['total']},volume=1.0[mix]")
    cmd = [FF, "-y"] + ins + ["-filter_complex", ";".join(filt), "-map", "[mix]",
                              "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", path]
    subprocess.run(cmd, check=True, capture_output=True)


# ------------------------------------------------------------------ render --
def render(path, fps=FPS, limit=None):
    build_audio(os.path.join(OUT, "narration.wav"))
    total = TL["total"] if limit is None else limit
    n = int(round(total * fps))
    cmd = [FF, "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(fps), "-i", "-",
           "-i", os.path.join(OUT, "narration.wav"),
           "-c:v", "libx264", "-preset", "medium", "-crf", "19",
           "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.1",
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
           "-shortest", path]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                         stderr=subprocess.PIPE)
    t0 = time.time()
    for k in range(n):
        frame = compose_frame(k / fps)
        p.stdin.write(frame.tobytes())
        if k % 60 == 0:
            el = time.time() - t0
            print(f"  frame {k}/{n}  {el:.1f}s elapsed  eta {el / max(1, k) * (n - k):.0f}s",
                  flush=True)
    p.stdin.close()
    err = p.stderr.read().decode()[-2000:]
    p.wait()
    print("ffmpeg:", p.returncode)
    if p.returncode:
        print(err)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    if "--stills" in sys.argv:
        secs = [float(x) for x in sys.argv[sys.argv.index("--stills") + 1].split(",")]
        os.makedirs(os.path.join(ROOT, "media", "preview"), exist_ok=True)
        for s_ in secs:
            fr = compose_frame(s_)
            fp = os.path.join(ROOT, "media", "preview", f"t{s_:05.1f}.png")
            fr.save(fp)
            print("wrote", fp)
    else:
        print(f"narration {sum(TL['d']):.1f}s · total video {TL['total']:.1f}s")
        for i, s_ in enumerate(S):
            print(f"  scene {i+1}: {s_:.1f}s -> {s_+TL['d'][i]:.1f}s")
        render(os.path.join(OUT, "paper2profit-walkthrough.mp4"))
