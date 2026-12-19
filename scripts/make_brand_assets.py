#!/usr/bin/env python3
"""Draw SpikeOut's brand art: wordmark, hero, feature cards, OG card, favicon,
Linux icon, the app icon (.icns) and the UI screenshots used in the README.

Everything is drawn from the same palette and geometry, so a colour or mark
change is one edit away instead of a re-shoot. Inter (assets/fonts, SIL OFL)
is used when present, DejaVu otherwise. Requires Pillow only:

    python -m pip install pillow
    python scripts/make_brand_assets.py

Real screenshots still come from a Mac build (app/scripts/ui-shots.sh); the
ones made here are honest placeholders in SpikeOut's own livery.
"""

from __future__ import annotations

import struct
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent

# --- palette ---------------------------------------------------------------
ORANGE = (255, 97, 50)
ORANGE_DEEP = (226, 74, 30)
ORANGE_LIGHT = (255, 169, 140)
INK = (18, 20, 25)
INK_SOFT = (74, 81, 96)
PAPER = (246, 244, 241)
CARD = (255, 255, 255)
NIGHT = (14, 16, 20)
NIGHT_CARD = (23, 26, 32)
NIGHT_SOFT = (152, 160, 176)

SS = 4  # supersampling factor for smooth edges

FONT_FILES = {
    600: "Inter-600.ttf",
    700: "Inter-700.ttf",
    800: "Inter-800.ttf",
}
FONT_DIRS = [
    ROOT / "assets" / "fonts",
    Path("/usr/share/fonts/truetype/dejavu"),
]
FALLBACK = {600: "DejaVuSans.ttf", 700: "DejaVuSans-Bold.ttf", 800: "DejaVuSans-Bold.ttf"}


def font(size: int, weight: int = 700) -> ImageFont.FreeTypeFont:
    for d in FONT_DIRS:
        p = d / FONT_FILES[weight]
        if p.exists():
            return ImageFont.truetype(str(p), size)
    for d in FONT_DIRS:
        p = d / FALLBACK[weight]
        if p.exists():
            return ImageFont.truetype(str(p), size)
    raise SystemExit("no usable font found")


# --- primitives ------------------------------------------------------------
def mix(base, color, alpha: float):
    """A solid stand-in for a translucent colour (Pillow does not blend on RGBA)."""
    return tuple(round(b + (c - b) * alpha) for b, c in zip(base, color))


def gradient(size, top, bottom, horizontal=False) -> Image.Image:
    w, h = size
    img = Image.new("RGB", size)
    d = ImageDraw.Draw(img)
    n = w if horizontal else h
    for i in range(n):
        t = i / max(1, n - 1)
        col = tuple(round(a + (b - a) * t) for a, b in zip(top, bottom))
        if horizontal:
            d.line([(i, 0), (i, h)], fill=col)
        else:
            d.line([(0, i), (w, i)], fill=col)
    return img


def rounded_mask(size, radius) -> Image.Image:
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, size[0] - 1, size[1] - 1], radius=batch_r(radius), fill=255)
    return m


def batch_r(radius):
    return radius


def rounded(draw: ImageDraw.ImageDraw, box, radius, fill=None, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def text(draw, xy, s, f, fill, anchor="la", tracking=0.0):
    """Draw text with optional letter spacing (tracking in px)."""
    if not tracking:
        draw.text(xy, s, font=f, fill=fill, anchor=anchor)
        return
    x, y = xy
    for ch in s:
        draw.text((x, y), ch, font=f, fill=fill, anchor=anchor)
        x += draw.textlength(ch, font=f) + tracking


def text_width(draw, s, f, tracking=0.0):
    if not tracking:
        return draw.textlength(s, font=f)
    return sum(draw.textlength(c, font=f) for c in s) + tracking * (len(s) - 1)


# --- the mark --------------------------------------------------------------
def draw_mark(size: int, color=ORANGE, tile: bool = False, gap: float = 1.0) -> Image.Image:
    """A spike firing out: a bold wedge with the spark that left it."""
    S = size * SS
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    if tile:
        g = gradient((S, S), ORANGE_LIGHT, ORANGE_DEEP).convert("RGBA")
        g.putalpha(rounded_mask((S, S), int(S * 0.235)))
        img.alpha_composite(g)
        color = (255, 255, 255)

    fg = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fg)
    # the spike: tall wedge, sharply notched at the base
    fd.polygon(
        [(S * 0.500, S * 0.300), (S * 0.795, S * 0.885), (S * 0.500, S * 0.735), (S * 0.205, S * 0.885)],
        fill=color,
    )
    # the spark that flew out
    r = S * 0.062
    cy = S * 0.240
    fd.ellipse([S * 0.5 - r, cy - r, S * 0.5 + r, cy + r], fill=color)

    img.alpha_composite(fg)
    return img.resize((size, size), Image.LANCZOS)


def draw_lockup(height: int, color, mark_color=ORANGE) -> Image.Image:
    """Mark + wordmark, tightly spaced, on a transparent background."""
    k = SS * 2
    mark_px = int(height * k * 0.80)
    fs = int(height * k * 0.74)
    f = font(fs, 800)
    probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    label = "SpikeOut"
    text_w = probe.textlength(label, font=f)
    gap = int(height * k * 0.13)
    pad_r = int(height * k * 0.10)
    W = mark_px + gap + int(text_w) + pad_r
    S = (W, int(height * k * 1.06))
    img = Image.new("RGBA", S, (0, 0, 0, 0))

    mark = draw_mark(mark_px, color=mark_color)
    img.alpha_composite(mark, (0, (S[1] - mark_px) // 2))

    d = ImageDraw.Draw(img)
    bbox = d.textbbox((0, 0), label, font=f)
    y = (S[1] - (bbox[3] - bbox[1])) / 2 - bbox[1]
    d.text((mark_px + gap, y), label, font=f, fill=color)

    trimmed = img.crop(img.getbbox())
    pad = int(height * k * 0.09)
    framed = Image.new("RGBA", (trimmed.size[0] + 2 * pad, trimmed.size[1] + 2 * pad), (0, 0, 0, 0))
    framed.alpha_composite(trimmed, (pad, pad))
    return framed.resize((framed.size[0] // k, framed.size[1] // k), Image.LANCZOS)


# --- wordmark files --------------------------------------------------------
def wordmark(out: Path, height, color, width=1836):
    lock = draw_lockup(height, color)
    canvas = Image.new("RGBA", (width, int(width * lock.size[1] / lock.size[0])), (0, 0, 0, 0))
    canvas.alpha_composite(lock, (0, 0))
    canvas.save(out)
    print("wrote", out.relative_to(ROOT), canvas.size)


def make_logos():
    target_h = 412
    for name, color in (("light", INK), ("dark", (255, 255, 255))):
        lock = draw_lockup(target_h, color)
        canvas = Image.new("RGBA", (1836, 412), (0, 0, 0, 0))
        scale = min(1.0, (1836 - 0) / lock.size[0], (412 - 0) / lock.size[1])
        if scale != 1.0:
            lock = lock.resize((int(lock.size[0] * scale), int(lock.size[1] * scale)), Image.LANCZOS)
        canvas.alpha_composite(lock, ((1836 - lock.size[0]) // 2, (412 - lock.size[1]) // 2))
        for p in (
            ROOT / "assets" / f"spikeout-logo-{name}.png",
            ROOT / "docs" / "assets" / f"spikeout-logo-{name}.png",
        ):
            canvas.save(p)
            print("wrote", p.relative_to(ROOT), canvas.size)


# --- hero ------------------------------------------------------------------
def make_hero(dark: bool):
    W, H = 1600, 800
    bg_top, bg_bottom = ((22, 25, 32), (11, 12, 16)) if dark else ((252, 250, 247), (238, 234, 228))
    img = gradient((W, H), bg_top, bg_bottom).convert("RGBA")

    # soft brand glow
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([-300, -420, 900, 520], fill=ORANGE + (46,))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(120)))

    d = ImageDraw.Draw(img)
    lock = draw_lockup(64, (255, 255, 255) if dark else INK)
    img.alpha_composite(lock, (96, 84))

    f_big = font(104, 800)
    headline = "Talk. It clicks."
    d.text((96, 250), headline, font=f_big, fill=(255, 255, 255) if dark else INK)

    f_sub = font(34, 600)
    sub = "The open-source, model-agnostic voice and screen agent."
    d.text((96, 392), sub, font=f_sub, fill=NIGHT_SOFT if dark else INK_SOFT)

    f_chip = font(25, 700)
    y = 468
    x = 96
    for label in ("MIT licensed", "Any model", "macOS · Windows · Linux"):
        w = text_width(d, label, f_chip)
        box = [x, y, x + w + 56, y + 52]
        if dark:
            rounded(
                d,
                box,
                26,
                fill=mix((22, 24, 31), (255, 255, 255), 0.07),
                outline=mix((22, 24, 31), (255, 255, 255), 0.20),
                width=2,
            )
            col = (232, 236, 244)
        else:
            rounded(d, box, 26, fill=(255, 255, 255), outline=mix((246, 242, 236), INK, 0.11), width=2)
            col = INK
        d.text((x + 28, y + 12), label, font=f_chip, fill=col)
        x = box[2] + 16

    # a prompt bar, the one thing you actually touch
    bar = [96, 580, W - 96, 700]
    if dark:
        rounded(
            d,
            bar,
            26,
            fill=mix((20, 22, 28), (255, 255, 255), 0.07),
            outline=mix((20, 22, 28), (255, 255, 255), 0.18),
            width=2,
        )
        txt_col, hint_col = (236, 240, 246), (130, 138, 155)
    else:
        rounded(d, bar, 26, fill=(255, 255, 255), outline=mix((247, 244, 239), INK, 0.10), width=2)
        txt_col, hint_col = INK, (128, 134, 146)
    d.text((132, 618), "Ask SpikeOut to do it…", font=font(30, 600), fill=txt_col)
    d.text((W - 400, 622), "Ctrl+Space  to talk", font=font(24, 600), fill=hint_col)

    out = ROOT / "assets" / f"spikeout-readme-hero-{'dark' if dark else 'light'}.png"
    img.convert("RGB").save(out)
    print("wrote", out.relative_to(ROOT), img.size)


# --- feature cards ---------------------------------------------------------
def card(d, box, title, body, dark, accent=ORANGE):
    if dark:
        rounded(
            d,
            box,
            28,
            fill=mix((16, 18, 23), (255, 255, 255), 0.06),
            outline=mix((16, 18, 23), (255, 255, 255), 0.14),
            width=2,
        )
        title_col, body_col = (244, 246, 250), (150, 158, 174)
    else:
        rounded(d, box, 28, fill=(255, 255, 255), outline=mix((252, 250, 247), INK, 0.08), width=2)
        title_col, body_col = INK, INK_SOFT
    d.text((box[0] + 36, box[1] + 40), title, font=font(38, 800), fill=title_col)
    y = box[1] + 40 + 58
    for line in body:
        d.text((box[0] + 36, y), line, font=font(26, 600), fill=body_col)
        y += 40
    d.line([box[0] + 36, box[3] - 44, box[0] + 108, box[3] - 44], fill=accent, width=8)


def make_feature(name: str, headline: str, subtitle: str, cards, dark=False):
    W, H = 1600, 900
    bg = gradient((W, H), (18, 20, 25), (10, 11, 14)) if dark else gradient((W, H), (250, 248, 245), (236, 232, 226))
    img = bg.convert("RGBA")
    d = ImageDraw.Draw(img)

    img.alpha_composite(draw_lockup(46, (255, 255, 255) if dark else INK), (88, 64))
    d.text((88, 170), headline, font=font(64, 800), fill=(255, 255, 255) if dark else INK)
    d.text((88, 262), subtitle, font=font(30, 600), fill=NIGHT_SOFT if dark else INK_SOFT)

    top, bottom = 360, 820
    gap = 32
    w = (W - 176 - gap * (len(cards) - 1)) // len(cards)
    for i, (title, body) in enumerate(cards):
        x = 88 + i * (w + gap)
        card(d, [x, top, x + w, bottom], title, body, dark)

    out = ROOT / "assets" / f"spikeout-feature-{name}.png"
    img.convert("RGB").save(out)
    print("wrote", out.relative_to(ROOT), img.size)


# --- social card -----------------------------------------------------------
def make_og():
    W, H = 1200, 630
    img = gradient((W, H), (24, 27, 35), (10, 11, 15)).convert("RGBA")
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([-200, -260, 760, 380], fill=ORANGE + (60,))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(90)))
    d = ImageDraw.Draw(img)
    img.alpha_composite(draw_lockup(110, (255, 255, 255)), (80, 96))
    d.text((80, 286), "Talk. It clicks.", font=font(86, 800), fill=(255, 255, 255))
    d.text((84, 424), "Voice and screen agent for macOS, Windows and Linux.", font=font(30, 600), fill=NIGHT_SOFT)
    d.text((84, 530), "github.com/CodeExpertX/SpikeOut", font=font(28, 700), fill=ORANGE)
    out = ROOT / "docs" / "og.png"
    img.convert("RGB").save(out)
    print("wrote", out.relative_to(ROOT), img.size)


# --- vector marks ----------------------------------------------------------
SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" role="img" aria-label="SpikeOut">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#ffa98c"/>
      <stop offset="1" stop-color="#e24a1e"/>
    </linearGradient>
  </defs>
  <rect width="64" height="64" rx="15" fill="url(#g)"/>
  <path d="M32 18 L51 57 L32 47 L13 57 Z" fill="#fff"/>
  <circle cx="32" cy="11.5" r="4.6" fill="#fff"/>
</svg>
"""


def make_svg():
    for p in (ROOT / "docs" / "favicon.svg", ROOT / "clients" / "linux" / "packaging" / "spikeout.svg"):
        p.write_text(SVG)
        print("wrote", p.relative_to(ROOT))


# --- app icon --------------------------------------------------------------
ICNS_SIZES = [
    (16, b"icp4"),
    (32, b"icp5"),
    (64, b"icp6"),
    (128, b"ic07"),
    (256, b"ic08"),
    (512, b"ic09"),
    (1024, b"ic10"),
]


def make_icns():
    from io import BytesIO

    icon1024 = draw_mark(1024, tile=True)
    chunks = b""
    for size, kind in ICNS_SIZES:
        buf = BytesIO()
        icon1024.resize((size, size), Image.LANCZOS).save(buf, format="PNG")
        data = buf.getvalue()
        chunks += kind + struct.pack(">I", len(data) + 8) + data
    icns = b"icns" + struct.pack(">I", len(chunks) + 8) + chunks
    out = ROOT / "app" / "Resources" / "AppIcon.icns"
    out.write_bytes(icns)
    # keep a PNG next to it for the docs and the Linux side
    icon1024.resize((512, 512), Image.LANCZOS).save(ROOT / "docs" / "icon-512.png")
    print("wrote", out.relative_to(ROOT), len(icns), "bytes")


# --- placeholder UI shots --------------------------------------------------
def panel(size, dark, radius=26):
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(
        [0, 0, size[0] - 1, size[1] - 1],
        radius=radius,
        fill=NIGHT_CARD if dark else CARD,
        outline=mix(NIGHT_CARD, (255, 255, 255), 0.12) if dark else mix(CARD, INK, 0.08),
        width=2,
    )
    return img, d


def pill(d, box, dark, label, f, fill_orange=False):
    if fill_orange:
        rounded(d, box, (box[3] - box[1]) // 2, fill=ORANGE)
        d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), label, font=f, fill=(255, 255, 255), anchor="mm")
    else:
        rounded(
            d,
            box,
            (box[3] - box[1]) // 2,
            fill=mix(NIGHT_CARD, (255, 255, 255), 0.06) if dark else mix(CARD, INK, 0.03),
            outline=mix(NIGHT_CARD, (255, 255, 255), 0.15) if dark else mix(CARD, INK, 0.10),
            width=2,
        )
        d.text(
            ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2),
            label,
            font=f,
            fill=(238, 242, 248) if dark else INK,
            anchor="mm",
        )


def make_popover(dark: bool):
    W, H = 720, 762
    img, d = panel((W, H), dark)
    img.alpha_composite(draw_lockup(34, (255, 255, 255) if dark else INK), (32, 28))
    d.ellipse([W - 74, 30, W - 46, 58], fill=mix(NIGHT_CARD, (255, 255, 255), 0.14) if dark else mix(CARD, INK, 0.10))

    # the talk button
    rounded(d, [32, 96, W - 32, 226], 24, fill=ORANGE, outline=None)
    d.text((W / 2, 148), "Hold to talk", font=font(42, 800), fill=(255, 255, 255), anchor="mm")
    d.text((W / 2, 194), "Ctrl+Space", font=font(26, 600), fill=(255, 236, 228), anchor="mm")

    d.text((32, 256), "Recent", font=font(24, 700), fill=NIGHT_SOFT if dark else INK_SOFT)
    f = font(26, 600)
    rows = [
        ("Open Notes and write hello", "2m ago"),
        ("Search for the invoice", "18m ago"),
        ("Scroll to the pricing table", "1h ago"),
    ]
    y = 300
    for title, when in rows:
        rounded(
            d,
            [32, y, W - 32, y + 96],
            18,
            fill=mix(NIGHT_CARD, (255, 255, 255), 0.05) if dark else mix(CARD, INK, 0.02),
            outline=mix(NIGHT_CARD, (255, 255, 255), 0.10) if dark else mix(CARD, INK, 0.07),
            width=2,
        )
        d.text((56, y + 24), title, font=f, fill=(238, 242, 248) if dark else INK)
        d.text((56, y + 58), when, font=font(21, 600), fill=NIGHT_SOFT if dark else INK_SOFT)
        y += 112

    pill(d, [32, 664, 216, 716], dark, "Settings", font(23, 700))
    pill(d, [232, 664, 396, 716], dark, "History", font(23, 700))
    pill(d, [412, 664, W - 32, 716], dark, "Quit", font(23, 700))
    out = ROOT / "assets" / f"spikeout-app-popover-{'dark' if dark else 'light'}.png"
    img.save(out)
    print("wrote", out.relative_to(ROOT), img.size)


def make_onboarding():
    W, H = 1080, 1004
    img = gradient((W, H), (250, 248, 245), (233, 229, 223)).convert("RGBA")
    img.alpha_composite(draw_lockup(40, INK), (72, 64))
    d = ImageDraw.Draw(img)
    d.text((72, 150), "Welcome to SpikeOut", font=font(56, 800), fill=INK)
    d.text((72, 226), "Three permissions, one model, nothing else to set up.", font=font(27, 600), fill=INK_SOFT)

    rows = [
        ("Screen & system audio", "So SpikeOut can see what you ask about.", True),
        ("Accessibility", "So it can click and type for you.", True),
        ("Microphone", "Only while you hold the talk key.", False),
    ]
    y = 306
    for title, body, granted in rows:
        rounded(d, [72, y, W - 72, y + 132], 22, fill=(255, 255, 255), outline=mix(CARD, INK, 0.08), width=2)
        d.text((104, y + 28), title, font=font(30, 800), fill=INK)
        d.text((104, y + 74), body, font=font(24, 600), fill=INK_SOFT)
        if granted:
            d.ellipse([W - 186, y + 48, W - 150, y + 84], fill=ORANGE)
            d.line([W - 178, y + 66, W - 168, y + 76], fill=(255, 255, 255), width=6)
            d.line([W - 168, y + 76, W - 158, y + 56], fill=(255, 255, 255), width=6)
        else:
            pill(d, [W - 216, y + 42, W - 104, y + 92], False, "Allow", font(22, 700))
        y += 152

    rounded(d, [72, 780, W - 72, 908], 22, fill=(255, 255, 255), outline=mix(CARD, INK, 0.08), width=2)
    d.text((104, 806), "Model", font=font(26, 800), fill=INK)
    d.text((104, 846), "OpenAI · Anthropic · Gemini · local", font=font(23, 600), fill=INK_SOFT)
    pill(d, [W - 300, 820, W - 104, 870], False, "Change", font(22, 700))

    rounded(d, [72, 916, W - 72, 968], 26, fill=ORANGE)
    d.text((W / 2, 942), "Run a dry run", font=font(26, 800), fill=(255, 255, 255), anchor="mm")
    out = ROOT / "assets" / "spikeout-app-onboarding-light.png"
    img.convert("RGB").save(out)
    print("wrote", out.relative_to(ROOT), img.size)


def make_confirm():
    W, H = 1200, 722
    img = gradient((W, H), (246, 244, 241), (228, 224, 218)).convert("RGBA")
    d = ImageDraw.Draw(img)
    box = [180, 96, W - 180, H - 96]
    rounded(d, box, 28, fill=(255, 255, 255), outline=mix((252, 250, 247), INK, 0.08), width=2)
    img.alpha_composite(draw_lockup(38, INK), (box[0] + 48, box[1] + 44))
    d.text((box[0] + 48, box[1] + 132), "Send this email?", font=font(46, 800), fill=INK)
    d.text((box[0] + 48, box[1] + 200), "To: ada@example.com", font=font(26, 600), fill=INK_SOFT)
    d.text((box[0] + 48, box[1] + 240), "Subject: weekly report", font=font(26, 600), fill=INK_SOFT)
    rounded(
        d,
        [box[0] + 48, box[1] + 292, box[2] - 48, box[1] + 436],
        18,
        fill=mix(CARD, INK, 0.025),
        outline=mix(CARD, INK, 0.07),
        width=2,
    )
    for i, line in enumerate(["Hi Ada,", "", "The report is attached. Anything else, tell me."]):
        d.text((box[0] + 76, box[1] + 320 + i * 34), line, font=font(24, 600), fill=INK)
    pill(d, [box[0] + 48, box[3] - 96, box[0] + 260, box[3] - 40], False, "Cancel", font(24, 700))
    pill(d, [box[2] - 292, box[3] - 96, box[2] - 48, box[3] - 40], False, "Send once", font(24, 700), True)
    out = ROOT / "assets" / "spikeout-app-confirm-light.png"
    img.convert("RGB").save(out)
    print("wrote", out.relative_to(ROOT), img.size)


def make_states():
    W, H = 2308, 424
    img = Image.new("RGBA", (W, H), NIGHT)
    d = ImageDraw.Draw(img)
    labels = [
        ("Idle", "Nothing is captured", ORANGE),
        ("Listening", "You are holding Ctrl+Space", ORANGE),
        ("Thinking", "Planning the next step", ORANGE),
        ("Acting", "Clicking where you said", ORANGE),
    ]
    w = (W - 96 * 2 - 32 * 3) // 4
    for i, (title, body, accent) in enumerate(labels):
        x = 96 + i * (w + 32)
        rounded(d, [x, 96, x + w, H - 96], 24, fill=NIGHT_CARD, outline=mix(NIGHT_CARD, (255, 255, 255), 0.11), width=2)
        d.ellipse([x + 32, 132, x + 76, 176], fill=accent)
        d.text((x + 32, 204), title, font=font(36, 800), fill=(244, 246, 250))
        d.text((x + 32, 258), body, font=font(23, 600), fill=NIGHT_SOFT)
    out = ROOT / "assets" / "spikeout-app-states-dark.png"
    img.convert("RGB").save(out)
    print("wrote", out.relative_to(ROOT), img.size)


def make_gif():
    W = 600
    frames = []
    steps = [
        ("Ask SpikeOut…", None, None),
        ("open Notes and write hello", None, None),
        ("open Notes and write hello", (350, 360), None),
        ("open Notes and write hello", (350, 360), "click"),
        ("open Notes and write hello", None, "done"),
    ]
    for typed, cursor, action in steps:
        img = gradient((W, W), (20, 22, 28), (12, 13, 17)).convert("RGBA")
        d = ImageDraw.Draw(img)
        img.alpha_composite(draw_lockup(34, (255, 255, 255)), (36, 36))
        rounded(
            d,
            [36, 470, W - 36, 552],
            24,
            fill=mix((16, 18, 23), (255, 255, 255), 0.08),
            outline=mix((16, 18, 23), (255, 255, 255), 0.20),
            width=2,
        )
        d.text((64, 496), typed, font=font(24, 600), fill=(238, 242, 248))
        if action == "click":
            rounded(d, [150, 300, 400, 372], 18, fill=ORANGE)
            d.text((275, 336), "Click", font=font(30, 800), fill=(255, 255, 255), anchor="mm")
        if action == "done":
            rounded(
                d,
                [150, 300, 450, 372],
                18,
                fill=(34, 38, 46),
                outline=mix((16, 18, 23), (255, 255, 255), 0.12),
                width=2,
            )
            d.text((300, 336), 'done  "typed"', font=font(28, 700), fill=(238, 242, 248), anchor="mm")
        if cursor:
            x, y = cursor
            d.ellipse([x - 40, y - 40, x + 40, y + 40], outline=mix((16, 18, 23), ORANGE, 0.55), width=3)
            d.ellipse([x - 13, y - 13, x + 13, y + 13], fill=ORANGE, outline=(255, 255, 255), width=3)
        frames.append(img.convert("RGB").quantize(colors=64, method=Image.MEDIANCUT))
    out = ROOT / "assets" / "spikeout-hook-talk-small.gif"
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=900, loop=0, optimize=True)
    (ROOT / "docs" / "assets" / "spikeout-hook-talk-small.gif").write_bytes(out.read_bytes())
    print("wrote", out.relative_to(ROOT), W, "x", W, "frames:", len(frames), out.stat().st_size, "bytes")


def clean_sponsors():
    for p in sorted((ROOT / "assets" / "sponsors").glob("*")):
        p.unlink()
        print("removed", p.relative_to(ROOT))
    d = ROOT / "assets" / "sponsors"
    if d.exists() and not any(d.iterdir()):
        d.rmdir()


def main():
    make_logos()
    make_hero(False)
    make_hero(True)
    make_feature(
        "compare",
        "How SpikeOut compares",
        "Open source, model-agnostic, on the machine you already have.",
        [
            ("MIT licensed", ["No seat, no lock-in.", "Fork it, ship it."]),
            ("Any model", ["OpenAI, Anthropic, Gemini,", "OpenRouter, or local."]),
            ("Three platforms", ["macOS today.", "Windows and Linux in preview."]),
        ],
    )
    make_feature(
        "how-it-works",
        "Talk, plan, act",
        "It starts working while you are still speaking.",
        [
            ("1 · Talk", ["Hold Ctrl+Space and say it.", "Live mode keeps listening."]),
            ("2 · Plan", ["The big model plans.", "A fast model judges each step."]),
            ("3 · Act", ["Dry run first if you like.", "It clicks, types and checks."]),
        ],
    )
    make_feature(
        "modes",
        "Three ways to run",
        "Dry run, Background, Drive: you choose how much it touches.",
        [
            ("Dry run", ["Shows where it would act.", "Posts nothing at all."]),
            ("Background", ["Works in your apps.", "Your pointer stays put."]),
            ("Drive", ["Real clicks and keys.", "Esc twice stops everything."]),
        ],
    )
    make_og()
    make_svg()
    make_icns()
    make_popover(False)
    make_popover(True)
    make_onboarding()
    make_confirm()
    make_states()
    make_gif()
    clean_sponsors()


if __name__ == "__main__":
    main()
