# Paper2Profit — 1:46 product walkthrough

`walkthrough/paper2profit-walkthrough.mp4` — 1920×1080, 30 fps, H.264 + AAC, English narration
with burned-in captions.

> **Read this first:** the app at `paperwork2profit-rmgz.zai-ai.site` could not be reached
> from the machine that built this video (no network path to that host, no browser), so the
> UI shown here is a **faithful reconstruction** built from the product story in your script,
> not a screen capture of your live dashboard. Every figure (R 486 240 · 23 loads · LD-4821 ·
> JHB → CPT −18%) is illustrative sample data. The end card says so on screen.
> Swap in real screenshots (see "Making it a true capture" below) and this becomes a
> pixel-accurate product video.

## Shot list & narration

| # | Time | Screen | Narration |
|---|------|--------|-----------|
| 1 | 0:00–0:19 | Dashboard overview, camera pushes into the *Unbilled delivered PODs* KPI | "It's Monday morning in Jet Park. Three inboxes are chasing proof of delivery PDFs, drivers are dropping off diesel slips, and subcontractor invoices land all week. On paper the trucks look busy — but until today, you couldn't see where cash was stuck between a signed POD and the bank." |
| 2 | 0:19–0:42 | Document intake: three PDFs dropped, fields extracted, one blurry diesel row flagged amber | "Instead of a clerk spending two hours retyping PDFs into Excel, watch what happens when we drop a scanned POD, a subcontractor invoice and a fuel slip straight into Paper2Profit. In seconds it pulls out every Rand figure — and flags the one blurry scan, so a human checks it in five seconds instead of guessing." |
| 3 | 0:42–1:07 | Back to the dashboard: unbilled row LD-4821 highlighted, then the JHB–CPT corridor bar with a standing-time tooltip | "Two things jump straight off the dashboard. First — a signed Johannesburg to Durban POD, sitting unbilled. Money already earned, that simply hadn't been invoiced before month end. Second — the Johannesburg to Cape Town corridor. It looked profitable on our quote, until standing time surcharges on the subcontractor's PDF ate the margin." |
| 4 | 1:07–1:22 | Analyst Q&A: question typed, answer cards, draft billing checklist + CSV export | "The owner doesn't have to dig through five spreadsheets for an answer. Ask a plain English question, get a prioritised action list, and export the exact unbilled loads for your billing clerk — so you stop paying for surcharges you never quoted." |
| 5 | 1:22–1:46 | Wide dashboard, then the brand end card | "Finding one unbilled load, or one overbilled subcontractor run, covers this system many times over. If you want to see your own numbers on this screen, send ten sample PDFs and one waybill export — and you'll have your free Paper2Profit snapshot within forty-eight hours." |

## Files

| Path | What it is |
|---|---|
| `walkthrough/paper2profit-walkthrough.mp4` | The video (regenerate with `tools/video/render.py`) |
| `walkthrough/paper2profit-walkthrough.srt` | Captions as a subtitle sidecar (YouTube / LinkedIn / Loom) |
| `tools/video/ui.py` | Tiny Pillow UI toolkit (cards, pills, icons, pointer) |
| `tools/video/screens.py` | The four screens: dashboard, document intake, Analyst Q&A, end card |
| `tools/video/render.py` | Timeline, camera moves, captions, ffmpeg encode |
| `assets/fonts/Inter-*.ttf` | Inter (converted from the npm `@fontsource/inter` package) |

## Re-rendering

```bash
python3 -m venv /tmp/vidvenv && /tmp/vidvenv/bin/pip install pillow numpy imageio-ffmpeg
/tmp/vidvenv/bin/python tools/video/render.py            # full video (~4 min)
/tmp/vidvenv/bin/python tools/video/render.py --stills 12,39,63,84   # spot-check frames
```

Narration clips live in `media/audio/s1…s5.mp3` (git-ignored, like all generated media).
Change the copy, re-record the clips with the same names, and the timeline re-flows
automatically — scene lengths are derived from the audio durations.

## Making it a true capture (recommended before sending to a client)

1. Send 4–6 screenshots of the real app: `#/dashboard`, the upload/intake screen, an
   unbilled PODs list, the Q&A/answer screen.
2. The screen functions in `screens.py` get repainted from those images (either composited
   as the base layer with the same animated highlights, or rebuilt to match your real
   labels, tab names and Rand values).
3. Re-render: same narration, same camera moves, real UI.

## Editing notes

- Swap the contact line in `screens.py` → `endcard()` (`hello@paper2profit.co.za`).
- Every Rand figure lives in `screens.py` as plain module constants (`KPI`, `ROWS`,
  `CHART`, `PIPELINE`, `EXTRACT`, `CHECKLIST`) — change them and re-render.
- Captions are in `render.py` (`CAPTIONS`); scene camera moves in `CAM`.
- Cut length by editing the audio clips, not the code.
- The video is intentionally free of music so it works as a silent autoplay loop with
  captions, and so narration stays intelligible on phone speakers.
