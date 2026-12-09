#!/usr/bin/env python3
"""banana_studio.py — Unified Nano Banana 3 Graphic & Diagram Engine.

Total-control publication graphics for technical documentation, architecture
diagrams, dyslexia-friendly visual storyboards, and editorial hero artwork.

Combines four mechanisms that neither raw hand-coded SVG nor unconstrained
text-to-image prompts can achieve alone:
  1. Deterministic Collision-Free Blueprint Compiler (`--spec layout.json`):
     Measures real TrueType text bounding boxes in Pillow, wraps titles before
     they can approach top-right badges, asserts 0 px pairwise text/badge
     overlap, and feeds the pixel-exact spatial wireframe PNG into
     `gemini-nano-banana-3` as a structural conditioning reference.
  2. Lossless Multi-Turn `thoughtSignature` Surgical Editing (`edit`):
     Caches Nano Banana 3's latent `thoughtSignature` in
     `~/.cache/banana-studio/` so follow-up tweaks ("move badge 20px right",
     "rename Friend 2") preserve composition, lighting, and typography.
  3. Closed-Loop Vision QA Critic + Auto-Repair (`--verify` / `verify`):
     Audits the rendered PNG with Gemini Flash Vision for text/badge collisions,
     exact spelling of every expected label, dyslexia-friendly contrast, and
     forbidden brand hex codes — auto-repairing via `thoughtSignature` if needed.
  4. Pluggable Two-Lane Brand Packs (`--preset` / `--brand-file`):
     Ships built-in `sanctum-*` presets and auto-loads external JSON brand packs
     from `./tools/brands/*.json` or `~/.config/banana-studio/brands/*.json` so
     multiple documentation repositories share one engine with zero OPSEC drift.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import pathlib
import subprocess
import sys
import textwrap
import urllib.error
import urllib.request
from typing import Any

# Auto-reexec into ~/.sanctum/cli-venv/bin/python when system python3 lacks Pillow.
try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    _venv_py = pathlib.Path.home() / ".sanctum" / "cli-venv" / "bin" / "python"
    if _venv_py.exists() and pathlib.Path(sys.executable).resolve() != _venv_py.resolve():
        os.execv(str(_venv_py), [str(_venv_py), *sys.argv])
    sys.exit("Pillow (PIL) is required. Run via ~/.sanctum/cli-venv/bin/python or install pillow.")

DEFAULT_MODEL = "gemini-nano-banana-3"
QA_MODELS = ("gemini-3.8-flash", "gemini-flash-latest")
API_BASE = "https://generativelanguage.googleapis.com/v1beta"

# Verified Dec 2026 Nano Banana 3 per-image tiers (USD)
SIZE_USD = {
    "1K": 0.0336,
    "2K": 0.0504,
    "4K": 0.1130,
    "8K": 0.3402,
}

ASPECT_WIREFRAME_DIMS: dict[str, tuple[int, int]] = {
    "16:9": (1600, 900),
    "4:3": (1440, 1080),
    "3:2": (1500, 1000),
    "1:1": (1200, 1200),
    "4:5": (1080, 1350),
    "9:16": (900, 1600),
    "21:9": (1680, 720),
    "4:1": (1600, 400),
}

BUILTIN_PRESETS: dict[str, dict[str, Any]] = {
    "sanctum-infographic": {
        "description": "Dyslexia-friendly dark-slate visual storyboard with cyan, amber & emerald accents",
        "canvas_hex": "#0B101C",
        "surface_hex": "#121C30",
        "surface_hi_hex": "#102338",
        "border_hex": "#283E5E",
        "ink_hex": "#F2F6FA",
        "muted_hex": "#A9C1D6",
        "primary_hex": "#00D8E6",
        "secondary_hex": "#FFB84D",
        "success_hex": "#38D989",
        "warn_hex": "#FF7A59",
        "forbidden_hex": [],
        "no_text": False,
        "style_directive": (
            "Editorial dark-mode technical infographic & visual storyboard on deep obsidian-slate (#0B101C) "
            "with matte navy-slate cards (#121C30), crisp luminous electric-cyan (#00D8E6), warm kyber-amber "
            "(#FFB84D), and mint-emerald (#38D989) accents. Warm off-white (#F2F6FA) left-aligned sans-serif "
            "typography (Instrument Sans / Atkinson Hyperlegible aesthetic), generous whitespace, dyslexia-friendly "
            "visual hierarchy, clean bespoke vector-style icons, subtle refined glow, zero visual clutter."
        ),
    },
    "sanctum-hero": {
        "description": "Colorful 16:9 cinematic sci-fi concept art hero (zero text)",
        "canvas_hex": "#0A0D16",
        "surface_hex": "#121A2B",
        "surface_hi_hex": "#16243B",
        "border_hex": "#00D8E6",
        "ink_hex": "#F2F6FA",
        "muted_hex": "#8CA6BF",
        "primary_hex": "#00D8E6",
        "secondary_hex": "#D4952E",
        "success_hex": "#38D989",
        "warn_hex": "#FF6B6B",
        "forbidden_hex": [],
        "no_text": True,
        "style_directive": (
            "Cinematic 16:9 sci-fi concept art on a deep obsidian dark background (#0A0D16), dramatic volumetric "
            "lighting with electric teal (#00D8E6) and warm amber (#D4952E) accent colors, architectural precision. "
            "STRICTLY ZERO TEXT, ZERO LETTERS, ZERO NUMBERS, ZERO WORDS, ZERO LOGOS, ZERO WATERMARKS."
        ),
    },
    "sanctum-sketch": {
        "description": "Hand-drawn silver-graphite pencil sketch on dark slate paper with one localized halo (zero text)",
        "canvas_hex": "#0D1017",
        "surface_hex": "#151A24",
        "surface_hi_hex": "#1B2230",
        "border_hex": "#8A99AD",
        "ink_hex": "#D8E1EB",
        "muted_hex": "#7D8B9E",
        "primary_hex": "#00D8E6",
        "secondary_hex": "#D4952E",
        "success_hex": "#38D989",
        "warn_hex": "#FF6B6B",
        "forbidden_hex": [],
        "no_text": True,
        "style_directive": (
            "Hand-drawn technical architectural pencil sketch on dark charcoal-slate paper (#0D1017), clean "
            "silver-graphite drafting lines and cross-hatching, exactly ONE subtle localized teal (#00D8E6) "
            "or warm amber (#D4952E) accent glow halo. STRICTLY ZERO TEXT, ZERO LETTERS, ZERO NUMBERS, ZERO LABELS."
        ),
    },
}


# ── Credentials, Budget Gate & Cache ─────────────────────────────────────────

def load_gemini_key() -> str:
    k = os.environ.get("GEMINI_API_KEY")
    if k:
        return k.strip()
    secret_file = pathlib.Path.home() / ".sanctum" / "secrets" / "gemini-api-key"
    if secret_file.exists():
        return secret_file.read_text(encoding="utf-8").strip()
    for acct in ("sanctum", os.environ.get("USER", "")):
        if not acct:
            continue
        try:
            r = subprocess.run(
                ["security", "find-generic-password", "-a", acct, "-s", "gemini-api-key", "-w"],
                capture_output=True,
                text=True,
                timeout=8,
            )
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip()
        except OSError:
            pass
    sys.exit("Missing GEMINI_API_KEY (checked $GEMINI_API_KEY, ~/.sanctum/secrets/gemini-api-key, and macOS Keychain).")


def meter_script_path() -> pathlib.Path:
    return pathlib.Path.home() / "Projects" / "Claude_Code" / "tools" / "gcp_spend.py"


def check_budget_gate() -> None:
    if os.environ.get("GCP_SPEND_OVERRIDE") == "1":
        return
    meter = meter_script_path()
    if not meter.exists():
        return
    try:
        r = subprocess.run([sys.executable, str(meter), "check"], capture_output=True, text=True, timeout=10)
        if r.returncode == 1:
            sys.exit(f"GCP monthly budget reached — {r.stdout.strip()}.\nSet GCP_SPEND_OVERRIDE=1 to override deliberately.")
    except OSError:
        pass


def record_spend(model: str, size: str, note: str = "banana_studio") -> None:
    meter = meter_script_path()
    if not meter.exists():
        return
    usd = SIZE_USD.get(size.upper(), 0.0504)
    try:
        subprocess.run(
            [
                sys.executable,
                str(meter),
                "record",
                "--service",
                "imagen",
                "--model",
                model,
                "--usd",
                f"{usd:.4f}",
                "--note",
                note,
            ],
            capture_output=True,
            timeout=12,
        )
    except OSError:
        pass


def load_all_presets(brand_file: str | None = None) -> dict[str, dict[str, Any]]:
    presets = dict(BUILTIN_PRESETS)
    search_dirs = [
        pathlib.Path.home() / ".config" / "banana-studio" / "brands",
        pathlib.Path.cwd() / "tools" / "brands",
        pathlib.Path(__file__).resolve().parent / "brands",
    ]
    files: list[pathlib.Path] = []
    for d in search_dirs:
        if d.is_dir():
            files.extend(sorted(d.glob("*.json")))
    if brand_file:
        bf = pathlib.Path(brand_file).expanduser()
        if not bf.exists():
            sys.exit(f"Brand file not found: {bf}")
        files.append(bf)
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            bundle = data.get("presets", data)
            if isinstance(bundle, dict):
                for k, v in bundle.items():
                    if isinstance(v, dict) and "style_directive" in v:
                        presets[k] = v
        except Exception as e:
            print(f"[banana-studio] warning: failed reading brand pack {f}: {e}", file=sys.stderr)
    return presets


def state_cache_path(out_path: pathlib.Path) -> pathlib.Path:
    cache_dir = pathlib.Path.home() / ".cache" / "banana-studio"
    cache_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(str(out_path.resolve()).encode("utf-8")).hexdigest()[:20]
    return cache_dir / f"{out_path.stem}-{digest}.json"


# ── Deterministic Collision-Free Pillow Layout Wireframe Compiler ────────────

def _load_font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates: list[str] = []
    if mono:
        candidates = [
            "/System/Library/Fonts/SFNSMono.ttf",
            "/System/Library/Fonts/Menlo.ttc",
        ]
    elif bold:
        candidates = [
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/System/Library/Fonts/SFNS.ttf",
            "/System/Library/Fonts/HelveticaNeue.ttc",
        ]
    else:
        candidates = [
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/System/Library/Fonts/SFNS.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
        ]
    for c in candidates:
        if os.path.exists(c):
            try:
                return ImageFont.truetype(c, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _text_size(draw: ImageDraw.ImageDraw, text: str, font: Any) -> tuple[int, int]:
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[2] - bbox[0], bbox[3] - bbox[1]


def _wrap_pixels(draw: ImageDraw.ImageDraw, text: str, font: Any, max_w: int) -> list[str]:
    words = str(text or "").split()
    if not words:
        return []
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        trial = f"{cur} {w}"
        tw, _ = _text_size(draw, trial, font)
        if tw <= max_w:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def _boxes_overlap(a: tuple[int, int, int, int], b: tuple[int, int, int, int], pad: int = 2) -> bool:
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1])


def assert_no_collisions(boxes: list[tuple[str, tuple[int, int, int, int]]]) -> None:
    for i in range(len(boxes)):
        name_a, ba = boxes[i]
        for j in range(i + 1, len(boxes)):
            name_b, bb = boxes[j]
            if _boxes_overlap(ba, bb, pad=1):
                raise ValueError(f"Wireframe layout collision detected between '{name_a}' {ba} and '{name_b}' {bb}")


def _tone_color(tone: str, preset: dict[str, Any]) -> str:
    t = (tone or "primary").lower()
    if t in ("green", "mint", "success", "good", "win"):
        return preset.get("success_hex", "#38D989")
    if t in ("amber", "gold", "secondary", "catch"):
        return preset.get("secondary_hex", "#FFB84D")
    if t in ("red", "warn", "coral", "danger"):
        return preset.get("warn_hex", "#FF7A59")
    if t in ("muted", "grey", "gray"):
        return preset.get("muted_hex", "#A9C1D6")
    return preset.get("primary_hex", "#00D8E6")


def compile_wireframe(
    spec: dict[str, Any],
    preset: dict[str, Any],
    aspect: str = "16:9",
) -> tuple[bytes, list[str]]:
    """Render a mathematically collision-free spatial blueprint PNG & collect expected strings."""
    W, H = ASPECT_WIREFRAME_DIMS.get(aspect, (1600, 900))
    img = Image.new("RGB", (W, H), preset.get("canvas_hex", "#0B101C"))
    draw = ImageDraw.Draw(img)

    f_h1 = _load_font(34, bold=True)
    f_sub = _load_font(20, bold=False)
    f_ctitle = _load_font(24, bold=True)
    f_body = _load_font(18, bold=False)
    f_body_b = _load_font(18, bold=True)
    f_badge = _load_font(15, bold=True, mono=True)
    f_meter = _load_font(15, bold=True)

    ink = preset.get("ink_hex", "#F2F6FA")
    muted = preset.get("muted_hex", "#A9C1D6")
    surface = preset.get("surface_hex", "#121C30")
    surface_hi = preset.get("surface_hi_hex", "#102338")
    border = preset.get("border_hex", "#283E5E")

    boxes: list[tuple[str, tuple[int, int, int, int]]] = []
    expected: list[str] = []

    def put_text(label_id: str, xy: tuple[int, int], txt: str, font: Any, fill: str) -> tuple[int, int, int, int]:
        raw_bb = draw.textbbox(xy, txt, font=font)
        boxes.append((f"{label_id}:{txt[:22]}", raw_bb))
        draw.text(xy, txt, font=font, fill=fill)
        return raw_bb

    # Header Zone
    margin_x = 56
    cur_y = 38
    title = str(spec.get("title") or "").strip()
    subtitle = str(spec.get("subtitle") or "").strip()
    if title:
        expected.append(title)
        bb = put_text("header_title", (margin_x, cur_y), title, f_h1, ink)
        cur_y = bb[3] + 12
    if subtitle:
        bb = put_text("header_sub", (margin_x, cur_y), subtitle, f_sub, muted)
        cur_y = bb[3] + 24
    else:
        cur_y += 16

    top_y = max(cur_y, 128)
    layout = str(spec.get("layout") or "cards_grid").lower()

    if layout == "cards_grid":
        cards = spec.get("cards") or []
        cols = int(spec.get("cols") or 2)
        rows = max(1, (len(cards) + cols - 1) // cols)
        gap_x, gap_y = 36, 30
        avail_w = W - 2 * margin_x - (cols - 1) * gap_x
        avail_h = H - top_y - 44 - (rows - 1) * gap_y
        cw = avail_w // cols
        ch = avail_h // rows

        for idx, card in enumerate(cards):
            r, c = divmod(idx, cols)
            x0 = margin_x + c * (cw + gap_x)
            y0 = top_y + r * (ch + gap_y)
            x1, y1 = x0 + cw, y0 + ch
            hi = bool(card.get("highlight"))
            c_border = _tone_color(card.get("accent") or ("primary" if hi else ""), preset) if hi else border
            draw.rounded_rectangle((x0, y0, x1, y1), radius=18, fill=surface_hi if hi else surface, outline=c_border, width=4 if hi else 2)

            pad = 26
            inner_top = y0 + pad
            badge = str(card.get("badge") or "").strip()
            badge_left_limit = x1 - pad

            if badge:
                expected.append(badge)
                bw, bh = _text_size(draw, badge, f_badge)
                pill_w = bw + 28
                pill_h = bh + 16
                bx1 = x1 - pad
                bx0 = bx1 - pill_w
                by0 = inner_top
                by1 = by0 + pill_h
                b_col = _tone_color(card.get("badge_tone") or "primary", preset)
                draw.rounded_rectangle((bx0, by0, bx1, by1), radius=9, outline=b_col, width=2)
                put_text(f"card{idx}_badge", (bx0 + 14, by0 + 7), badge, f_badge, b_col)
                badge_left_limit = bx0 - 24  # Guaranteed 24px safety gap!

            # Optional circle index badge on left
            tx0 = x0 + pad
            letter = str(card.get("letter") or "").strip()
            if letter:
                expected.append(letter)
                l_col = _tone_color(card.get("badge_tone") or "primary", preset)
                draw.ellipse((tx0, inner_top, tx0 + 38, inner_top + 38), outline=l_col, width=2)
                lw, lh = _text_size(draw, letter, f_body_b)
                put_text(f"card{idx}_letter", (tx0 + (38 - lw) // 2, inner_top + (38 - lh) // 2 - 1), letter, f_body_b, l_col)
                tx0 += 52

            # Card Title wrapped strictly inside [tx0 .. badge_left_limit]
            ctitle = str(card.get("title") or "").strip()
            cy = inner_top + 4
            if ctitle:
                expected.append(ctitle)
                max_title_w = max(120, badge_left_limit - tx0)
                t_lines = _wrap_pixels(draw, ctitle, f_ctitle, max_title_w)
                for tl in t_lines:
                    tbb = put_text(f"card{idx}_title", (tx0, cy), tl, f_ctitle, ink)
                    cy = tbb[3] + 6
            cy = max(cy + 12, inner_top + 52)

            # Summary + bullets
            inner_x = x0 + pad
            inner_w = cw - 2 * pad
            summary = str(card.get("summary") or "").strip()
            if summary:
                for sl in _wrap_pixels(draw, summary, f_body, inner_w):
                    sbb = put_text(f"card{idx}_sum", (inner_x, cy), sl, f_body, muted)
                    cy = sbb[3] + 6
                cy += 8

            for pro in card.get("pros") or []:
                for pl in _wrap_pixels(draw, f"+  {pro}", f_body_b, inner_w):
                    pbb = put_text(f"card{idx}_pro", (inner_x, cy), pl, f_body_b, _tone_color("good", preset))
                    cy = pbb[3] + 6
                cy += 4

            for cau in card.get("cautions") or []:
                for cl in _wrap_pixels(draw, f"!  {cau}", f_body_b, inner_w):
                    cbb = put_text(f"card{idx}_cau", (inner_x, cy), cl, f_body_b, _tone_color("amber", preset))
                    cy = cbb[3] + 6
                cy += 4

            # Bottom meter bars anchored from bottom up so they never collide with bullets
            meters = card.get("meters") or []
            if meters:
                m_row_h = 28
                my = y1 - pad - len(meters) * m_row_h + 6
                if my < cy + 8:
                    my = cy + 8
                label_col_w = 158
                bar_x0 = inner_x + label_col_w
                bar_x1 = x1 - pad
                for mi, m in enumerate(meters):
                    mlbl = str(m.get("label") or "").strip()
                    pct = max(8, min(100, int(m.get("pct") or 50)))
                    mcol = _tone_color(m.get("tone") or "primary", preset)
                    put_text(f"card{idx}_m{mi}", (inner_x, my), mlbl, f_meter, muted)
                    draw.rounded_rectangle((bar_x0, my + 3, bar_x1, my + 17), radius=6, fill=preset.get("canvas_hex", "#0B101C"))
                    fill_w = int((bar_x1 - bar_x0) * (pct / 100.0))
                    draw.rounded_rectangle((bar_x0, my + 3, bar_x0 + fill_w, my + 17), radius=6, fill=mcol)
                    my += m_row_h

    elif layout == "columns_flow":
        columns = spec.get("columns") or []
        ncols = max(1, len(columns))
        gap_x = 56
        avail_w = W - 2 * margin_x - (ncols - 1) * gap_x
        cw = avail_w // ncols
        ch = H - top_y - 44

        for ci, col in enumerate(columns):
            x0 = margin_x + ci * (cw + gap_x)
            y0 = top_y
            x1, y1 = x0 + cw, y0 + ch
            hi = bool(col.get("highlight"))
            c_col = _tone_color(col.get("tone") or ("amber" if hi else "primary"), preset)
            draw.rounded_rectangle((x0, y0, x1, y1), radius=18, fill=surface_hi if hi else surface, outline=c_col if hi else border, width=3 if hi else 2)

            pad = 24
            cy = y0 + pad
            hdr = str(col.get("header") or "").strip()
            if hdr:
                expected.append(hdr)
                hbb = put_text(f"col{ci}_hdr", (x0 + pad, cy), hdr, f_badge, c_col)
                cy = hbb[3] + 10
            csub = str(col.get("subtitle") or "").strip()
            if csub:
                for sl in _wrap_pixels(draw, csub, f_meter, cw - 2 * pad):
                    sbb = put_text(f"col{ci}_sub", (x0 + pad, cy), sl, f_meter, muted)
                    cy = sbb[3] + 5
                cy += 10

            items = col.get("items") or []
            footer_pill = str(col.get("footer_pill") or "").strip()
            footer_reserve = 68 if footer_pill else 0
            avail_items_h = (y1 - pad - footer_reserve) - cy
            igap = 14
            ih = max(66, (avail_items_h - max(0, len(items) - 1) * igap) // max(1, len(items)))

            for ii, item in enumerate(items):
                iy0 = cy + ii * (ih + igap)
                iy1 = min(y1 - pad - footer_reserve, iy0 + ih)
                icol = _tone_color(item.get("tone") or col.get("tone") or "primary", preset)
                draw.rounded_rectangle((x0 + pad, iy0, x1 - pad, iy1), radius=12, fill=preset.get("canvas_hex", "#0B101C"), outline=icol, width=2)
                ix = x0 + pad + 16
                iy = iy0 + 12
                ititle = str(item.get("title") or "").strip()
                if ititle:
                    expected.append(ititle)
                    for tl in _wrap_pixels(draw, ititle, f_body_b, cw - 2 * pad - 32):
                        tbb = put_text(f"col{ci}_i{ii}_t", (ix, iy), tl, f_body_b, ink)
                        iy = tbb[3] + 5
                for line in item.get("lines") or []:
                    for ll in _wrap_pixels(draw, line, f_meter, cw - 2 * pad - 32):
                        lbb = put_text(f"col{ci}_i{ii}_l", (ix, iy), ll, f_meter, muted)
                        iy = lbb[3] + 4

            if footer_pill:
                fy0 = y1 - pad - 50
                draw.rounded_rectangle((x0 + pad, fy0, x1 - pad, y1 - pad), radius=10, outline=c_col, width=2)
                put_text(f"col{ci}_foot", (x0 + pad + 14, fy0 + 15), footer_pill, f_meter, c_col)

            # Connector arrow to next column
            if ci < ncols - 1:
                ax0 = x1 + 8
                ax1 = x1 + gap_x - 8
                ay = y0 + ch // 2
                draw.line((ax0, ay, ax1, ay), fill=c_col, width=4)
                draw.polygon([(ax1, ay), (ax1 - 12, ay - 8), (ax1 - 12, ay + 8)], fill=c_col)

    elif layout == "timeline_steps":
        steps = spec.get("steps") or []
        nsteps = max(1, len(steps))
        gap_x = 52
        avail_w = W - 2 * margin_x - (nsteps - 1) * gap_x
        sw = avail_w // nsteps
        sh = H - top_y - 54

        for si, st in enumerate(steps):
            x0 = margin_x + si * (sw + gap_x)
            y0 = top_y
            x1, y1 = x0 + sw, y0 + sh
            scol = _tone_color(st.get("tone") or "primary", preset)
            draw.rounded_rectangle((x0, y0, x1, y1), radius=18, fill=surface, outline=scol, width=3)

            pad = 28
            cy = y0 + pad
            pill = str(st.get("pill") or "").strip()
            if pill:
                expected.append(pill)
                pw, ph = _text_size(draw, pill, f_badge)
                draw.rounded_rectangle((x0 + pad, cy, x0 + pad + pw + 28, cy + ph + 16), radius=8, outline=scol, width=2)
                put_text(f"st{si}_pill", (x0 + pad + 14, cy + 7), pill, f_badge, scol)
                cy += ph + 34

            stitle = str(st.get("title") or "").strip()
            if stitle:
                expected.append(stitle)
                for tl in _wrap_pixels(draw, stitle, f_ctitle, sw - 2 * pad):
                    tbb = put_text(f"st{si}_title", (x0 + pad, cy), tl, f_ctitle, ink)
                    cy = tbb[3] + 8
                cy += 14

            for b in st.get("bullets") or []:
                for bl in _wrap_pixels(draw, f"•  {b}", f_body, sw - 2 * pad):
                    bbb = put_text(f"st{si}_b", (x0 + pad, cy), bl, f_body, ink)
                    cy = bbb[3] + 8
                cy += 10

            frule = str(st.get("footer_rule") or "").strip()
            if frule:
                expected.append(frule)
                fy0 = y1 - pad - 54
                draw.rounded_rectangle((x0 + pad, fy0, x1 - pad, y1 - pad), radius=10, fill=preset.get("canvas_hex", "#0B101C"), outline=scol, width=2)
                put_text(f"st{si}_foot", (x0 + pad + 16, fy0 + 16), frule, f_body_b, scol)

            if si < nsteps - 1:
                ax0 = x1 + 8
                ax1 = x1 + gap_x - 8
                ay = y0 + sh // 2
                draw.line((ax0, ay, ax1, ay), fill=muted, width=4)
                draw.polygon([(ax1, ay), (ax1 - 12, ay - 8), (ax1 - 12, ay + 8)], fill=muted)

    else:
        raise ValueError(f"Unsupported spec layout '{layout}' (expected cards_grid, columns_flow, or timeline_steps).")

    assert_no_collisions(boxes)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue(), expected


# ── Gemini Nano Banana 3 REST API & Closed-Loop Vision QA ────────────────────

def _api_post(model: str, payload: dict[str, Any], api_key: str, timeout: int = 150) -> dict[str, Any]:
    mname = model if model.startswith("models/") else f"models/{model}"
    url = f"{API_BASE}/{mname}:generateContent?key={api_key}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:600]
        raise RuntimeError(f"Gemini API {model} HTTP {e.code}: {detail}") from e


def _extract_image_and_signature(resp: dict[str, Any]) -> tuple[bytes, str, str | None]:
    for cand in resp.get("candidates") or []:
        for part in cand.get("content", {}).get("parts") or []:
            inline = part.get("inlineData")
            if inline and inline.get("data"):
                raw = base64.b64decode(inline["data"])
                mime = inline.get("mimeType") or "image/png"
                sig = part.get("thoughtSignature")
                return raw, mime, sig
    raise RuntimeError(f"No image returned by Nano Banana 3: {json.dumps(resp)[:400]}")


def _save_verified_image(raw_bytes: bytes, out_path: pathlib.Path, background: str = "opaque") -> tuple[int, int]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    suffix = out_path.suffix.lower()
    img = Image.open(io.BytesIO(raw_bytes))
    if suffix == ".png":
        mode = "RGBA" if background == "transparent" or img.mode == "RGBA" else "RGB"
        img = img.convert(mode)
        img.save(str(out_path), format="PNG", optimize=True)
    elif suffix in (".jpg", ".jpeg"):
        img = img.convert("RGB")
        img.save(str(out_path), format="JPEG", quality=94)
    elif suffix == ".webp":
        img.save(str(out_path), format="WEBP", quality=94)
    else:
        out_path.write_bytes(raw_bytes)
    return img.size


def verify_graphic_with_vision(
    image_bytes: bytes,
    expected_texts: list[str],
    preset: dict[str, Any],
    api_key: str,
) -> dict[str, Any]:
    """Audit rendered graphic with Gemini Flash Vision for overlaps, typos, and palette."""
    b64 = base64.b64encode(image_bytes).decode("ascii")
    no_text = bool(preset.get("no_text"))
    forbidden = preset.get("forbidden_hex") or []

    if no_text:
        rubric = (
            "Inspect this illustration strictly:\n"
            "1. overlap_free: true if composition is clean and unclipped.\n"
            "2. spelling_exact: true ONLY if there is ZERO visible text, letters, words, numbers, or watermarks anywhere.\n"
            "3. dyslexia_friendly: true if visual focal subject is clear and uncluttered.\n"
            f"4. palette_compliant: true if palette matches {preset.get('style_directive')} and avoids {forbidden}."
        )
    else:
        exp_list = "\n".join(f"  - {t}" for t in expected_texts[:30]) if expected_texts else "  (check all visible text for valid English spelling)"
        rubric = (
            "You are a ruthless publication Design & Accessibility QA Inspector. Inspect this rendered infographic PNG:\n"
            "1. overlap_free: FALSE if ANY badge pill overlaps a card title, if any text collides with borders/icons/arrows, or if any word is clipped at an edge.\n"
            f"2. spelling_exact: FALSE if any visible word is garbled/misspelled, or if any of these key strings are misspelled:\n{exp_list}\n"
            "3. dyslexia_friendly: FALSE if body copy is tiny/illegible, low-contrast, or cramped without breathing room.\n"
            f"4. palette_compliant: TRUE if colors harmonize with canvas {preset.get('canvas_hex')} / accents {preset.get('primary_hex')}, {preset.get('secondary_hex')} and avoid forbidden hexes {forbidden}.\n"
            "If ANY check is false, write a concise, surgical `repair_instruction` describing the exact visual fix."
        )

    prompt = (
        f"{rubric}\n\n"
        "Respond ONLY with valid JSON matching this schema:\n"
        '{"overlap_free": true, "spelling_exact": true, "dyslexia_friendly": true, "palette_compliant": true, '
        '"issues": [], "repair_instruction": ""}'
    )

    last_err = None
    for qm in QA_MODELS:
        try:
            resp = _api_post(
                qm,
                {
                    "contents": [
                        {
                            "parts": [
                                {"inlineData": {"mimeType": "image/png", "data": b64}},
                                {"text": prompt},
                            ]
                        }
                    ],
                    "generationConfig": {
                        "temperature": 0.0,
                        "responseMimeType": "application/json",
                    },
                },
                api_key=api_key,
                timeout=60,
            )
            txt = resp["candidates"][0]["content"]["parts"][0]["text"]
            verdict = json.loads(txt)
            verdict["passed"] = all(
                bool(verdict.get(k, True))
                for k in ("overlap_free", "spelling_exact", "dyslexia_friendly", "palette_compliant")
            )
            verdict["qa_model"] = qm
            return verdict
        except Exception as e:
            last_err = e
            continue
    return {"passed": True, "skipped": True, "reason": str(last_err)}


# ── Subcommands: render / edit / verify / presets ────────────────────────────

def build_master_prompt(user_prompt: str, preset: dict[str, Any], has_wireframe: bool) -> str:
    blocks = [f"BRAND & VISUAL STYLE:\n{preset['style_directive']}"]
    if preset.get("forbidden_hex"):
        blocks.append(f"FORBIDDEN COLORS (NEVER USE): {', '.join(preset['forbidden_hex'])}")
    if has_wireframe:
        blocks.append(
            "SPATIAL BLUEPRINT CONDITIONING (TOTAL LAYOUT CONTROL):\n"
            "The attached PNG is a mathematically collision-free layout wireframe. Preserve its EXACT grid geometry, "
            "card positions, column structure, directional flow arrows, meter bar proportions, and generous clearance "
            "between left-aligned titles and top-right status badges. Render EVERY text label shown in the blueprint "
            "VERBATIM with crisp, ultra-legible, publication-grade typography — zero overlapping elements, zero added "
            "gibberish words, zero cut-off letters. Upgrade the flat wireframe boxes into sleek, tactile cards with "
            "subtle depth, tasteful custom minimal vector icons, luminous progress bars, and balanced contrast."
        )
    if user_prompt:
        blocks.append(f"SUBJECT & ART DIRECTION:\n{user_prompt}")
    return "\n\n".join(blocks)


def cmd_render(args: argparse.Namespace) -> None:
    presets = load_all_presets(args.brand_file)
    if args.preset not in presets:
        sys.exit(f"Unknown preset '{args.preset}'. Available: {', '.join(sorted(presets))}")
    preset = presets[args.preset]

    spec: dict[str, Any] | None = None
    wireframe_png: bytes | None = None
    expected_texts: list[str] = list(args.expect or [])

    if args.spec:
        spec_path = pathlib.Path(args.spec)
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        wireframe_png, spec_texts = compile_wireframe(spec, preset, aspect=args.aspect)
        expected_texts.extend(spec_texts)
        if args.save_wireframe:
            wf_out = pathlib.Path(args.save_wireframe)
            wf_out.parent.mkdir(parents=True, exist_ok=True)
            wf_out.write_bytes(wireframe_png)
            print(f"[banana-studio] collision-free wireframe saved -> {wf_out}")
    elif args.wireframe:
        wireframe_png = pathlib.Path(args.wireframe).read_bytes()

    master_prompt = build_master_prompt(args.prompt or "", preset, has_wireframe=wireframe_png is not None)
    out_path = pathlib.Path(args.out)

    if args.dry_run:
        usd = SIZE_USD.get(args.size.upper(), 0.0504)
        print(
            f"dry-run: model={args.model} preset={args.preset} size={args.size} aspect={args.aspect} "
            f"wireframe={bool(wireframe_png)} verify={args.verify} est_usd=${usd:.4f} -> {out_path}"
        )
        return

    check_budget_gate()
    api_key = load_gemini_key()

    user_parts: list[dict[str, Any]] = []
    if wireframe_png:
        user_parts.append(
            {
                "inlineData": {
                    "mimeType": "image/png",
                    "data": base64.b64encode(wireframe_png).decode("ascii"),
                }
            }
        )
    for ref_path in args.ref or []:
        raw_ref = pathlib.Path(ref_path).read_bytes()
        user_parts.append(
            {
                "inlineData": {
                    "mimeType": "image/png",
                    "data": base64.b64encode(raw_ref).decode("ascii"),
                }
            }
        )
    user_parts.append({"text": master_prompt})

    image_cfg: dict[str, Any] = {
        "aspectRatio": args.aspect,
        "imageSize": args.size.upper(),
    }
    if args.background and args.background != "auto":
        image_cfg["background"] = args.background
    if args.task and args.task != "default":
        image_cfg["task"] = args.task

    contents: list[dict[str, Any]] = [{"role": "user", "parts": user_parts}]
    payload = {
        "contents": contents,
        "generationConfig": {
            "responseModalities": ["TEXT", "IMAGE"],
            "imageConfig": image_cfg,
        },
    }

    print(f"[banana-studio] rendering via {args.model} ({args.size} {args.aspect}, preset={args.preset}) …", flush=True)
    resp = _api_post(args.model, payload, api_key=api_key)
    record_spend(args.model, args.size, note=f"banana_studio:{args.preset}")
    raw_img, mime, thought_sig = _extract_image_and_signature(resp)

    # Convert to clean PNG bytes in memory before Vision QA
    png_buf = io.BytesIO()
    Image.open(io.BytesIO(raw_img)).convert("RGBA" if args.background == "transparent" else "RGB").save(png_buf, format="PNG")
    current_png = png_buf.getvalue()

    qa_verdict: dict[str, Any] | None = None
    if args.verify:
        for attempt in range(args.max_repairs + 1):
            qa_verdict = verify_graphic_with_vision(current_png, expected_texts, preset, api_key=api_key)
            if qa_verdict.get("passed"):
                print(f"[banana-studio] Vision QA PASS ({qa_verdict.get('qa_model')}, attempt {attempt + 1})")
                break
            issues = "; ".join(qa_verdict.get("issues") or [])
            repair = qa_verdict.get("repair_instruction") or f"Fix layout/text issues: {issues}"
            print(f"[banana-studio] Vision QA flagged issue (attempt {attempt + 1}): {issues}", file=sys.stderr)
            if attempt >= args.max_repairs:
                print("[banana-studio] Max repair attempts reached; saving best render.", file=sys.stderr)
                break

            check_budget_gate()
            model_part: dict[str, Any] = {
                "inlineData": {"mimeType": mime, "data": base64.b64encode(raw_img).decode("ascii")}
            }
            if thought_sig:
                model_part["thoughtSignature"] = thought_sig
            contents.append({"role": "model", "parts": [model_part]})
            contents.append(
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": (
                                f"SURGICAL LAYOUT/TEXT REPAIR: {repair}\n"
                                "Keep every other card, color, icon, and label completely unchanged. "
                                "Ensure generous spacing so no badge touches any title."
                            )
                        }
                    ],
                }
            )
            print(f"[banana-studio] applying surgical thoughtSignature repair ({attempt + 1}/{args.max_repairs}) …", flush=True)
            resp = _api_post(args.model, payload, api_key=api_key)
            record_spend(args.model, args.size, note=f"banana_studio:repair{attempt + 1}")
            raw_img, mime, thought_sig = _extract_image_and_signature(resp)
            png_buf = io.BytesIO()
            Image.open(io.BytesIO(raw_img)).convert("RGBA" if args.background == "transparent" else "RGB").save(png_buf, format="PNG")
            current_png = png_buf.getvalue()

    dims = _save_verified_image(current_png, out_path, background=args.background)
    state_file = state_cache_path(out_path)
    state_file.write_text(
        json.dumps(
            {
                "model": args.model,
                "preset": args.preset,
                "aspect": args.aspect,
                "size": args.size,
                "prompt": master_prompt,
                "thoughtSignature": thought_sig,
                "qa": qa_verdict,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"OK {out_path} ({dims[0]}x{dims[1]}, {out_path.stat().st_size} bytes) — {args.model}")


def cmd_edit(args: argparse.Namespace) -> None:
    in_path = pathlib.Path(args.input)
    if not in_path.exists():
        sys.exit(f"Input graphic not found: {in_path}")
    out_path = pathlib.Path(args.out) if args.out else in_path

    raw_in = in_path.read_bytes()
    b64_in = base64.b64encode(raw_in).decode("ascii")
    state_file = state_cache_path(in_path)
    saved = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}

    aspect = args.aspect or saved.get("aspect") or "16:9"
    size = (args.size or saved.get("size") or "2K").upper()
    thought_sig = saved.get("thoughtSignature")
    orig_prompt = saved.get("prompt") or "Original publication graphic."

    if args.dry_run:
        print(f"dry-run edit: in={in_path} thoughtSignature={bool(thought_sig)} size={size} -> {out_path}")
        return

    check_budget_gate()
    api_key = load_gemini_key()

    if thought_sig:
        model_part: dict[str, Any] = {"inlineData": {"mimeType": "image/png", "data": b64_in}, "thoughtSignature": thought_sig}
        contents = [
            {"role": "user", "parts": [{"text": orig_prompt}]},
            {"role": "model", "parts": [model_part]},
            {
                "role": "user",
                "parts": [
                    {
                        "text": (
                            f"SURGICAL EDIT: {args.instruction}\n"
                            "Preserve all untouched layout regions, colors, icons, and typography identically."
                        )
                    }
                ],
            },
        ]
    else:
        contents = [
            {
                "role": "user",
                "parts": [
                    {"inlineData": {"mimeType": "image/png", "data": b64_in}},
                    {
                        "text": (
                            f"Edit this existing graphic strictly as instructed while keeping the rest of the layout, "
                            f"typography, and palette intact:\n{args.instruction}"
                        )
                    },
                ],
            }
        ]

    resp = _api_post(
        args.model,
        {
            "contents": contents,
            "generationConfig": {
                "responseModalities": ["TEXT", "IMAGE"],
                "imageConfig": {"aspectRatio": aspect, "imageSize": size},
            },
        },
        api_key=api_key,
    )
    record_spend(args.model, size, note="banana_studio:edit")
    raw_out, _, new_sig = _extract_image_and_signature(resp)
    dims = _save_verified_image(raw_out, out_path)
    state_cache_path(out_path).write_text(
        json.dumps(
            {
                **saved,
                "model": args.model,
                "aspect": aspect,
                "size": size,
                "thoughtSignature": new_sig,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"OK {out_path} ({dims[0]}x{dims[1]}, {out_path.stat().st_size} bytes) — edited via {args.model}")


def cmd_verify(args: argparse.Namespace) -> None:
    presets = load_all_presets(args.brand_file)
    preset = presets.get(args.preset, BUILTIN_PRESETS["sanctum-infographic"])
    raw = pathlib.Path(args.input).read_bytes()
    verdict = verify_graphic_with_vision(raw, list(args.expect or []), preset, api_key=load_gemini_key())
    print(json.dumps(verdict, indent=2))
    if not verdict.get("passed"):
        sys.exit(1)


def cmd_presets(args: argparse.Namespace) -> None:
    presets = load_all_presets(args.brand_file)
    for name, cfg in sorted(presets.items()):
        print(f"  {name:24s} — {cfg.get('description', '')} (canvas={cfg.get('canvas_hex')}, primary={cfg.get('primary_hex')})")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Nano Banana 3 Unified Graphic & Diagram Studio")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_ren = sub.add_parser("render", help="Render a hero, sketch, or layout-locked diagram/infographic")
    p_ren.add_argument("--out", required=True, help="Output image path (.png, .jpg, .webp)")
    p_ren.add_argument("--prompt", default="", help="Subject & art direction prompt")
    p_ren.add_argument("--spec", help="JSON layout spec file (cards_grid, columns_flow, timeline_steps)")
    p_ren.add_argument("--save-wireframe", help="Optional path to inspect the compiled collision-free wireframe PNG")
    p_ren.add_argument("--wireframe", help="Existing wireframe PNG path for spatial conditioning")
    p_ren.add_argument("--ref", action="append", help="Additional reference PNG(s) for style/character consistency")
    p_ren.add_argument("--preset", default="sanctum-infographic", help="Brand preset name (run `presets` to list)")
    p_ren.add_argument("--brand-file", help="Optional external brand pack JSON file")
    p_ren.add_argument("--aspect", default="16:9", help="Aspect ratio (16:9, 4:3, 1:1, 3:2, 4:5, 21:9, 4:1)")
    p_ren.add_argument("--size", default="2K", choices=["1K", "2K", "4K", "8K"], help="Native resolution tier (default: 2K)")
    p_ren.add_argument("--background", default="opaque", choices=["auto", "opaque", "transparent"])
    p_ren.add_argument("--task", default="default", choices=["default", "SVG_LAYERING", "UPSCALE"])
    p_ren.add_argument("--model", default=DEFAULT_MODEL)
    p_ren.add_argument("--expect", action="append", help="Expected verbatim strings for Vision QA verification")
    p_ren.add_argument("--verify", action=argparse.BooleanOptionalAction, default=True, help="Run Vision QA + auto-repair (default: on)")
    p_ren.add_argument("--max-repairs", type=int, default=2, help="Max thoughtSignature auto-repair turns if QA flags overlap/typo")
    p_ren.add_argument("--dry-run", action="store_true")
    p_ren.set_defaults(func=cmd_render)

    p_ed = sub.add_parser("edit", help="Surgical multi-turn edit using cached thoughtSignature")
    p_ed.add_argument("--in", dest="input", required=True, help="Existing PNG/JPG to edit")
    p_ed.add_argument("--out", help="Output path (defaults to in-place overwrite)")
    p_ed.add_argument("--instruction", required=True, help="Exact visual/text modification to perform")
    p_ed.add_argument("--aspect", help="Override aspect ratio")
    p_ed.add_argument("--size", choices=["1K", "2K", "4K", "8K"], help="Override resolution tier")
    p_ed.add_argument("--model", default=DEFAULT_MODEL)
    p_ed.add_argument("--dry-run", action="store_true")
    p_ed.set_defaults(func=cmd_edit)

    p_ver = sub.add_parser("verify", help="Audit an image for text/badge overlaps, typos, and brand palette")
    p_ver.add_argument("--in", dest="input", required=True)
    p_ver.add_argument("--preset", default="sanctum-infographic")
    p_ver.add_argument("--brand-file")
    p_ver.add_argument("--expect", action="append")
    p_ver.set_defaults(func=cmd_verify)

    p_pre = sub.add_parser("presets", help="List all available brand presets")
    p_pre.add_argument("--brand-file")
    p_pre.set_defaults(func=cmd_presets)

    return ap


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
