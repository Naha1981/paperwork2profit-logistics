# Paper2Profit — freight billing walkthrough video

A 1:46 narrated product walkthrough for Paper2Profit (POD capture → unbilled-load
recovery → corridor margin → plain-English billing questions), built entirely in code so
it can be re-cut whenever the product copy or the Rand figures change.

**[▶ Watch the walkthrough](walkthrough/paper2profit-walkthrough.mp4)** ·
[script & shot list](walkthrough/README.md) · [captions](walkthrough/paper2profit-walkthrough.srt)

## What's here

```
tools/video/
  ui.py        pill/card/icon/pointer toolkit on top of Pillow (1920x1080 design space)
  screens.py   the four screens: dashboard · document intake · analyst Q&A · end card
  render.py    timeline, camera moves, burn-in captions, ffmpeg encode
assets/fonts/  Inter (converted from the npm @fontsource/inter package, latin subset)
walkthrough/   the delivered video, narration script/shot list, SRT captions
media/audio/   narration clips (git-ignored, regenerated per render)
out/           render scratch (git-ignored)
```

## Render it

```bash
python3 -m venv /tmp/vidvenv
/tmp/vidvenv/bin/pip install pillow numpy imageio-ffmpeg     # static ffmpeg, no system deps
/tmp/vidvenv/bin/python tools/video/render.py                # ~6 min for 3172 frames
/tmp/vidvenv/bin/python tools/video/render.py --stills 12,39,63,84
```

Output: `out/paper2profit-walkthrough.mp4` (the delivered copy lives at
`walkthrough/paper2profit-walkthrough.mp4`) — 1920×1080, 30 fps, H.264 High + AAC 192k,
faststart, ~32 MB for 1:46.

Scene lengths are derived from the narration clips in `media/audio/`, so replacing the
voiceover re-flows the whole timeline; camera keyframes and captions are fractions of a
scene, not absolute seconds.

## Important note on the footage

`paperwork2profit-rmgz.zai-ai.site` was not reachable from the build environment (no route
to that host, no browser), so the UI in this video is a **reconstruction** of the product
story — not a screen capture. All Rand values, load numbers and document names are sample
data, and the end card says so. To turn it into a true capture, drop real screenshots into
`screens.py` (see "Making it a true capture" in [walkthrough/README.md](walkthrough/README.md)).
