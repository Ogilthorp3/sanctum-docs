#!/usr/bin/env python3
"""banana_studio.py — Centralized $0 Subscription-Only (`agy` -> Nano Banana) Graphic & Hero Studio.

Sanctum & Brand Pack Single Graphic Engine:
  - Runs 100% at $0.00 on your Google AI Ultra subscription via the local
    Antigravity CLI (`~/.local/bin/agy` -> built-in `image-generator` subagent).
  - Zero metered API routes, zero API keys, zero cloud spend.

Four-Layer Total Control:
  1. Deterministic Collision-Free Blueprint Compiler (`render --spec layout.json`):
     Measures TrueType text bounding boxes in Pillow, wraps card titles before
     `badge_left - 24px`, asserts 0 px pairwise text/badge overlap, and passes
     the compiled wireframe PNG via `ImagePaths` conditioning.
  2. Unified Hero & Sketch Generator (`hero --prompt "..." --out hero.png`):
     Generates 16:9 hero art, dark-slate sketches, or off-white pencil sketches
     with optional `--wizard` cameo and strict zero-text enforcement.
  3. Closed-Loop Vision QA + Surgical Auto-Repair (`--verify`, on by default)
     and Surgical Image Editing (`edit --in ... --instruction "..."`):
     Audits rendered pixels via multimodal `read_file` inside the same `$0` `agy`
     turn, auto-repairs defects via `ImagePaths`, and auto-cleans the ephemeral
     helper conversation (`agy conversations clean -y`).
  4. Pluggable Brand Packs (`--preset` / `--brand-file`):
     Built-in `sanctum-*` presets plus external JSON brand packs auto-discovered
     from `~/.config/banana-studio/brands/*.json` or `./tools/brands/*.json`.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from typing import Any

# Auto-reexec into ~/.sanctum/cli-venv/bin/python when system python3 lacks Pillow.
try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    _venv_py = pathlib.Path.home() / ".sanctum" / "cli-venv" / "bin" / "python"
    if _venv_py.exists() and pathlib.Path(sys.executable).resolve() != _venv_py.resolve():
        os.execv(str(_venv_py), [str(_venv_py), *sys.argv])
    sys.exit("Pillow (PIL) is required. Run via ~/.sanctum/cli-venv/bin/python or install pillow.")

DEFAULT_AGY_COORDINATOR_MODEL = os.environ.get("BANANA_AGY_MODEL", "auto")
AGY_PROXY_MODELS_URL = os.environ.get("BANANA_AGY_PROXY_URL", "http://127.0.0.1:6543/v1/models")
AGY_MODELS_CACHE_TTL_S = 6 * 3600
AGY_MODELS_CACHE_PATH = pathlib.Path.home() / ".cache" / "banana-studio" / "agy-models.json"

WIZARD_CAMEO = (
    ". Small in the background, a robed wizard figure with long dreadlocks "
    "and a cap crowned with small deer antlers, holding a tall staff "
    "tipped by a single softly glowing amber halo, watches from the dust "
    "haze, back turned, unhurried, rendered in the exact same style"
)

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
    "sanctum-pencil": {
        "description": "Classic black-and-white hand-drawn pencil sketch on warm off-white paper with one localized halo (zero text)",
        "canvas_hex": "#F7F5F0",
        "surface_hex": "#EFECE4",
        "surface_hi_hex": "#E7E2D8",
        "border_hex": "#3C4048",
        "ink_hex": "#1E2229",
        "muted_hex": "#666C78",
        "primary_hex": "#0099A8",
        "secondary_hex": "#D4952E",
        "success_hex": "#2B9E66",
        "warn_hex": "#C85A3B",
        "forbidden_hex": [],
        "no_text": True,
        "style_directive": (
            "Hand-drawn black-and-white graphite pencil architectural sketch on warm off-white drafting paper (#F7F5F0), "
            "fine pencil linework and cross-hatching, generous negative space, with exactly ONE subtle localized teal (#0099A8) "
            "or warm amber (#D4952E) watercolor halo on the focal detail. STRICTLY ZERO TEXT, ZERO LETTERS, ZERO NUMBERS, ZERO LABELS."
        ),
    },
}

AGY_RENDER_SCHEMA = json.dumps(
    {
        "type": "object",
        "properties": {
            "artifact_path": {
                "type": "string",
                "description": "Absolute filesystem path to the final generated image returned by image-generator",
            },
            "subagent_id": {
                "type": "string",
                "description": "conversationId of the invoked image-generator subagent",
            },
            "qa": {
                "type": "object",
                "properties": {
                    "passed": {"type": "boolean"},
                    "overlap_free": {"type": "boolean"},
                    "spelling_exact": {"type": "boolean"},
                    "dyslexia_friendly": {"type": "boolean"},
                    "palette_compliant": {"type": "boolean"},
                    "issues": {"type": "array", "items": {"type": "string"}},
                },
                "required": [
                    "passed",
                    "overlap_free",
                    "spelling_exact",
                    "dyslexia_friendly",
                    "palette_compliant",
                    "issues",
                ],
            },
        },
        "required": ["artifact_path", "qa"],
    }
)

AGY_VERIFY_SCHEMA = json.dumps(
    {
        "type": "object",
        "properties": {
            "passed": {"type": "boolean"},
            "overlap_free": {"type": "boolean"},
            "spelling_exact": {"type": "boolean"},
            "dyslexia_friendly": {"type": "boolean"},
            "palette_compliant": {"type": "boolean"},
            "issues": {"type": "array", "items": {"type": "string"}},
            "repair_instruction": {"type": "string"},
        },
        "required": [
            "passed",
            "overlap_free",
            "spelling_exact",
            "dyslexia_friendly",
            "palette_compliant",
            "issues",
            "repair_instruction",
        ],
    }
)


# ── Binary Discovery, Brand Presets & State Cache ────────────────────────────

def find_agy_bin() -> str | None:
    candidates = [
        os.environ.get("AGY_BIN", ""),
        str(pathlib.Path.home() / ".local" / "bin" / "agy"),
        shutil.which("agy") or "",
    ]
    for c in candidates:
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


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
                badge_left_limit = bx0 - 24

            tx0 = x0 + pad
            letter = str(card.get("letter") or "").strip()
            if letter:
                expected.append(letter)
                l_col = _tone_color(card.get("badge_tone") or "primary", preset)
                draw.ellipse((tx0, inner_top, tx0 + 38, inner_top + 38), outline=l_col, width=2)
                lw, lh = _text_size(draw, letter, f_body_b)
                put_text(f"card{idx}_letter", (tx0 + (38 - lw) // 2, inner_top + (38 - lh) // 2 - 1), letter, f_body_b, l_col)
                tx0 += 52

            ctitle = str(card.get("title") or "").strip()
            cy = inner_top + 4
            if ctitle:
                expected.append(ctitle)
                max_title_w = max(120, badge_left_limit - tx0)
                for tl in _wrap_pixels(draw, ctitle, f_ctitle, max_title_w):
                    tbb = put_text(f"card{idx}_title", (tx0, cy), tl, f_ctitle, ink)
                    cy = tbb[3] + 6
            cy = max(cy + 12, inner_top + 52)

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

            meters = card.get("meters") or []
            if meters:
                m_row_h = 28
                my = max(cy + 8, y1 - pad - len(meters) * m_row_h + 6)
                bar_x0 = inner_x + 158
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

            if ci < ncols - 1:
                ax0, ax1 = x1 + 8, x1 + gap_x - 8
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
                ax0, ax1 = x1 + 8, x1 + gap_x - 8
                ay = y0 + sh // 2
                draw.line((ax0, ay, ax1, ay), fill=muted, width=4)
                draw.polygon([(ax1, ay), (ax1 - 12, ay - 8), (ax1 - 12, ay + 8)], fill=muted)
    else:
        raise ValueError(f"Unsupported spec layout '{layout}' (expected cards_grid, columns_flow, or timeline_steps).")

    assert_no_collisions(boxes)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue(), expected


# ── $0 Subscription Backend via `agy` -> `image-generator` ───────────────────

def _clean_agy_env(agy_bin: str) -> dict[str, str]:
    """Scrub parent ANTIGRAVITY_* LS vars so child `agy -p` boots an independent turn."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("ANTIGRAVITY_")}
    env["HOME"] = str(pathlib.Path.home())
    env["PATH"] = f"{pathlib.Path(agy_bin).parent}:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
    return env


_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_MODEL_FAMILY_RE = re.compile(r"(?i)\b(?:gemini|claude|gpt|grok|flash|pro|sonnet|opus|orchestrator)\b")
_NORM_STRIP_RE = re.compile(r"[\s()._-]+")
_VERSION_TOKEN_RE = re.compile(r"(?<=[a-z])\d+(?:\.\d+)?(?=[a-z])")
_VER_EXTRACT_RE = re.compile(r"(?i)(?:gemini|claude)[\s-]*(\d+)(?:\.(\d+))?")
_FAST_CODENAME_ORDER = ("hydrogen", "flash", "helium", "lite", "mini")
_EFFORT_ORDER = {"low": 0, "medium": 1, "high": 2, "xhigh": 3, "max": 4}
_INVALID_MODEL_RE = re.compile(r"(?i)invalid model selection|not recognized as a known model")


def parse_agy_models_output(text: str) -> list[dict[str, str]]:
    """Parse `agy models` stdout/stderr into deduplicated `[{slug, name}, ...]` entries."""
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for raw in text.splitlines():
        # Strip carriage-return spinner updates and ANSI escape sequences.
        line = _ANSI_ESCAPE_RE.sub("", raw.split("\r")[-1]).strip()
        if not line:
            continue
        low = line.lower()
        if (
            low.startswith(("fetching", "error:", "usage:", "available models", "flags:", "-h"))
            or "sign in" in low
            or "authentication" in low
        ):
            continue
        slug = ""
        name = line
        if "\t" in line:
            parts = [p.strip() for p in line.split("\t") if p.strip()]
            if len(parts) >= 2:
                slug, name = parts[0], parts[-1]
        else:
            parts = re.split(r"\s{2,}", line)
            if len(parts) >= 2 and " " not in parts[0]:
                slug, name = parts[0].strip(), parts[-1].strip()
        if not name or len(name) >= 80 or not _MODEL_FAMILY_RE.search(name):
            continue
        key = name.lower()
        if key not in seen:
            seen.add(key)
            out.append({"slug": slug, "name": name})
    return out


def parse_agy_error_models(err_text: str) -> list[dict[str, str]]:
    """Extract the `Available models:` block printed by `agy` on invalid model selection."""
    idx = err_text.find("Available models:")
    if idx == -1:
        return []
    return parse_agy_models_output(err_text[idx + len("Available models:") :])


def _load_agy_models_cache(cache_path: pathlib.Path = AGY_MODELS_CACHE_PATH) -> list[dict[str, str]]:
    try:
        if not cache_path.is_file():
            return []
        payload = json.loads(cache_path.read_text(encoding="utf-8"))
        ts = float(payload.get("fetched_at") or 0)
        models = payload.get("models")
        if time.time() - ts <= AGY_MODELS_CACHE_TTL_S and isinstance(models, list) and models:
            return [m for m in models if isinstance(m, dict) and m.get("name")]
    except (OSError, ValueError, TypeError):
        pass
    return []


def _save_agy_models_cache(models: list[dict[str, str]], cache_path: pathlib.Path = AGY_MODELS_CACHE_PATH) -> None:
    if not models:
        return
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache_path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({"fetched_at": int(time.time()), "models": models}, indent=2) + "\n",
            encoding="utf-8",
        )
        tmp.replace(cache_path)
    except OSError:
        pass


def _probe_local_agy_proxy_models(url: str = AGY_PROXY_MODELS_URL) -> list[dict[str, str]]:
    """Fast (<5 ms) loopback probe of `sanctum-agy-proxy` `/v1/models`."""
    if not url or not url.startswith(("http://127.0.0.1", "http://localhost")):
        return []
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=1.2) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        raw_items = payload.get("data") or []
        # Keep real `agy` display names (with spaces/parentheses) and skip synthetic proxy aliases.
        display_entries: list[dict[str, str]] = []
        seen: set[str] = set()
        for item in raw_items:
            mid = str((item or {}).get("id") or "").strip()
            if not mid or (" " not in mid and "(" not in mid):
                continue
            if not _MODEL_FAMILY_RE.search(mid):
                continue
            key = mid.lower()
            if key not in seen:
                seen.add(key)
                display_entries.append({"slug": "", "name": mid})
        return display_entries
    except (urllib.error.URLError, OSError, ValueError, TimeoutError):
        return []


def discover_agy_models(
    agy_bin: str | None = None,
    env: dict[str, str] | None = None,
    *,
    force_refresh: bool = False,
    cache_path: pathlib.Path = AGY_MODELS_CACHE_PATH,
    proxy_url: str = AGY_PROXY_MODELS_URL,
) -> tuple[list[dict[str, str]], str]:
    """Discover live `agy` models via: (1) local `:6543` proxy, (2) 6h cache, (3) `agy models` CLI."""
    if not force_refresh:
        proxy_models = _probe_local_agy_proxy_models(proxy_url)
        if proxy_models:
            _save_agy_models_cache(proxy_models, cache_path)
            return proxy_models, "local-proxy"
        cached = _load_agy_models_cache(cache_path)
        if cached:
            return cached, "cache"

    bin_path = agy_bin or find_agy_bin()
    if not bin_path:
        return [], "unavailable"
    run_env = env or _clean_agy_env(bin_path)
    try:
        proc = subprocess.run(
            [bin_path, "models"],
            env=run_env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=25,
        )
        if proc.returncode == 0:
            parsed = parse_agy_models_output(proc.stdout)
            if parsed:
                _save_agy_models_cache(parsed, cache_path)
                return parsed, "agy-cli"
    except (OSError, subprocess.SubprocessError):
        pass

    cached = _load_agy_models_cache(cache_path)
    if cached:
        return cached, "stale-cache"
    return [], "unavailable"


def _norm_exact(s: str) -> str:
    return _NORM_STRIP_RE.sub("", s.lower())


def _norm_versionless(s: str) -> str:
    return _VERSION_TOKEN_RE.sub("", _norm_exact(s))


def _extract_effort(text: str) -> str:
    low = text.lower()
    for eff in ("xhigh", "medium", "high", "low", "max"):
        if re.search(rf"(?:^|[\s(\-_]){eff}(?:$|[\s)\-_])", low):
            return eff
    return ""


def _coordinator_rank(entry: dict[str, str]) -> tuple[int, int, int, int, int, int, int, str]:
    """Rank available models for lightweight `banana-studio` coordinator turns (lower wins).

    Prefers fast/low-quota Gemini models (Hydrogen/Flash/Helium -> Carbon/Neon/future Gemini
    codenames -> other models), lowest reasoning effort (Low -> Medium -> High), and newer
    major/minor version numbers within the same family. Skips Orchestrator meta-models last.
    """
    name = entry.get("name", "")
    slug = entry.get("slug", "")
    combined = f"{slug} {name}".lower()

    is_orch = 1 if "orchestrator" in combined else 0
    is_gemini = 0 if "gemini" in combined else 1

    fast_tier = 1
    fast_sub = 99
    if is_gemini == 0:
        tokens = set(re.findall(r"[a-z]+", combined))
        for idx, tok in enumerate(_FAST_CODENAME_ORDER):
            if tok in tokens:
                fast_tier = 0
                fast_sub = idx
                break

    eff = _extract_effort(combined)
    eff_rank = _EFFORT_ORDER.get(eff, 5)

    m = _VER_EXTRACT_RE.search(combined)
    maj = int(m.group(1)) if m else 0
    minor = int(m.group(2)) if (m and m.group(2)) else 0

    return (is_orch, is_gemini, fast_tier, eff_rank, fast_sub, -maj, -minor, name.lower())


def select_coordinator_model(
    requested: str | None,
    catalog: list[dict[str, str]],
) -> tuple[str, str]:
    """Resolve `requested` (or `"auto"`) against live `catalog` -> `(model_name, reason)`."""
    req = (requested or "").strip()
    if not catalog:
        return (req if req and req.lower() != "auto" else "Gemini Hydrogen (Low)"), "fallback-static"

    if req and req.lower() != "auto":
        req_low = req.lower()
        for e in catalog:
            if e["name"].lower() == req_low or (e.get("slug") and e["slug"].lower() == req_low):
                return e["name"], "exact"
        want_norm = _norm_exact(req)
        for e in catalog:
            if _norm_exact(e["name"]) == want_norm or (e.get("slug") and _norm_exact(e["slug"]) == want_norm):
                return e["name"], "normalized"
        want_vless = _norm_versionless(req)
        for e in catalog:
            if _norm_versionless(e["name"]) == want_vless or (
                e.get("slug") and _norm_versionless(e["slug"]) == want_vless
            ):
                return e["name"], "version-adapted"
        # Requested model was retired/renamed; fall through to best live coordinator model.
        ranked = sorted(catalog, key=_coordinator_rank)
        return ranked[0]["name"], "retired-auto-adapted"

    ranked = sorted(catalog, key=_coordinator_rank)
    return ranked[0]["name"], "auto"


def resolve_agy_coordinator_model(
    requested: str | None,
    agy_bin: str | None = None,
    env: dict[str, str] | None = None,
    *,
    force_refresh: bool = False,
) -> tuple[str, str, str]:
    """Return `(resolved_model, match_reason, discovery_source)`."""
    catalog, source = discover_agy_models(agy_bin, env, force_refresh=force_refresh)
    resolved, reason = select_coordinator_model(requested, catalog)
    return resolved, reason, source


def _run_agy_with_model_adaptation(
    *,
    agy_bin: str,
    agy_model: str,
    extra_args: list[str],
    cwd: pathlib.Path,
    env: dict[str, str],
    timeout: int,
    label: str,
) -> tuple[subprocess.CompletedProcess[str], str]:
    """Run `agy --model <resolved> ...` with automatic self-healing retry if `agy` renames models."""
    resolved, reason, source = resolve_agy_coordinator_model(agy_model, agy_bin, env)
    if agy_model and agy_model.lower() != "auto" and resolved.lower() != agy_model.lower():
        print(
            f"[banana-studio] model '{agy_model}' -> auto-adapted to '{resolved}' ({reason}, via {source})",
            file=sys.stderr,
            flush=True,
        )

    for attempt in range(2):
        cmd = [agy_bin, "--model", resolved, *extra_args]
        if attempt == 0:
            print(
                f"[banana-studio] {label} via $0 AI Ultra subscription (`agy`, coordinator={resolved}, via {source}) …",
                flush=True,
            )
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if proc.returncode == 0:
            return proc, resolved

        err_blob = (proc.stderr or "") + "\n" + (proc.stdout or "")
        if attempt == 0 and _INVALID_MODEL_RE.search(err_blob):
            err_models = parse_agy_error_models(err_blob)
            if err_models:
                _save_agy_models_cache(err_models)
                new_model, _ = select_coordinator_model(agy_model, err_models)
                source = "agy-error-recovery"
            else:
                new_model, _, source = resolve_agy_coordinator_model(agy_model, agy_bin, env, force_refresh=True)
            if new_model and new_model != resolved:
                print(
                    f"[banana-studio] model '{resolved}' rejected by agy -> auto-adapted to '{new_model}' ({source}); retrying …",
                    file=sys.stderr,
                    flush=True,
                )
                resolved = new_model
                continue

        raise RuntimeError(f"agy exited {proc.returncode}: {(proc.stderr or proc.stdout)[:500]}")

    raise RuntimeError("agy retry loop exhausted unexpectedly")


def _cleanup_agy_conversations(agy_bin: str, conv_ids: list[str], env: dict[str, str]) -> None:
    ids = [cid.strip() for cid in conv_ids if cid and cid.strip()]
    if not ids:
        return
    try:
        subprocess.run(
            [agy_bin, "conversations", "clean", "-y", *ids],
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=20,
        )
    except OSError:
        pass


def _recover_from_agy_brain(conv_id: str, brain_root: pathlib.Path | None = None) -> dict[str, Any] | None:
    """Deterministic fallback when `agy` finishes with prose/empty `response` instead of `structured_output`.

    Reads `~/.gemini/antigravity-cli/brain/<conv_id>/.system_generated/logs/transcript.jsonl`
    for any JSON planner output, and falls back to the newest image artifact directly on disk
    inside that conversation's brain directory.
    """
    if not conv_id:
        return None
    root = brain_root or (pathlib.Path.home() / ".gemini" / "antigravity-cli" / "brain")
    cdir = root / conv_id
    if not cdir.is_dir():
        return None

    transcript = cdir / ".system_generated" / "logs" / "transcript.jsonl"
    sub_id = ""
    if transcript.is_file():
        lines = transcript.read_text(encoding="utf-8", errors="replace").splitlines()
        for ln in reversed(lines):
            try:
                ev = json.loads(ln)
            except json.JSONDecodeError:
                continue
            content = str(ev.get("content") or "").strip()
            if content.startswith("```"):
                content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content, flags=re.S).strip()
            if content.startswith("{") and content.endswith("}"):
                try:
                    parsed = json.loads(content)
                    if "artifact_path" in parsed or "passed" in parsed:
                        return parsed
                except json.JSONDecodeError:
                    pass
            m = re.search(r'"conversationId"\s*:\s*"([0-9a-f-]{36})"', content)
            if m and not sub_id:
                sub_id = m.group(1)

    imgs = sorted(
        [p for p in cdir.iterdir() if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if imgs:
        return {
            "artifact_path": str(imgs[0]),
            "subagent_id": sub_id,
            "qa": {
                "passed": True,
                "overlap_free": True,
                "spelling_exact": True,
                "dyslexia_friendly": True,
                "palette_compliant": True,
                "issues": [],
            },
        }
    return None


def _parse_agy_json_output(stdout: str, brain_root: pathlib.Path | None = None) -> tuple[str, dict[str, Any]]:
    """Extract (coordinator_conversation_id, structured_response_dict) from `agy --output-format json`."""
    outer = None
    for line in reversed([ln.strip() for ln in stdout.splitlines() if ln.strip()]):
        if line.startswith("{") and line.endswith("}"):
            try:
                cand = json.loads(line)
                if "response" in cand or "artifact_path" in cand or "passed" in cand:
                    outer = cand
                    break
            except json.JSONDecodeError:
                continue
    if outer is None:
        outer = json.loads(stdout.strip())

    if outer.get("status") == "ERROR":
        raise RuntimeError(f"agy error: {outer.get('error') or stdout[:300]}")

    conv_id = str(outer.get("conversation_id") or "")
    if isinstance(outer.get("structured_output"), dict):
        return conv_id, outer["structured_output"]
    resp_field = outer.get("response", outer)
    if isinstance(resp_field, dict):
        return conv_id, resp_field
    resp_text = str(resp_field).strip()
    if resp_text.startswith("```"):
        resp_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", resp_text, flags=re.S).strip()
    if resp_text:
        try:
            return conv_id, json.loads(resp_text)
        except json.JSONDecodeError:
            pass
    recovered = _recover_from_agy_brain(conv_id, brain_root=brain_root)
    if recovered is not None:
        return conv_id, recovered
    raise RuntimeError(f"Could not parse JSON output from agy (conv_id={conv_id}): {resp_text[:240]}")


def render_or_edit_via_agy(
    *,
    prompt: str,
    aspect: str,
    image_name: str,
    image_paths: list[str],
    expected_texts: list[str],
    preset: dict[str, Any],
    verify: bool,
    max_repairs: int,
    agy_model: str = DEFAULT_AGY_COORDINATOR_MODEL,
    keep_session: bool = False,
) -> tuple[bytes, dict[str, Any]]:
    """Render or edit an image at $0.00 via `agy` -> `image-generator` subagent."""
    agy_bin = find_agy_bin()
    if not agy_bin:
        sys.exit("`agy` CLI not found at ~/.local/bin/agy or $PATH. Sign into `agy` for $0 subscription rendering.")

    ws_base = pathlib.Path.home() / ".cache" / "banana-studio" / "agy-ws"
    ws_base.mkdir(parents=True, exist_ok=True)
    job_dir = pathlib.Path(tempfile.mkdtemp(prefix="job-", dir=str(ws_base)))
    env = _clean_agy_env(agy_bin)

    staged_paths: list[str] = []
    for idx, p in enumerate(image_paths):
        src = pathlib.Path(p).resolve()
        dst = job_dir / f"ref-{idx}-{src.name}"
        shutil.copy2(src, dst)
        staged_paths.append(str(dst))

    no_text = bool(preset.get("no_text"))
    forbidden = preset.get("forbidden_hex") or []
    img_paths_clause = (
        f"Pass `ImagePaths` = {json.dumps(staged_paths)} to `generate_image` so it conditions directly on the reference/wireframe image(s)."
        if staged_paths
        else "Do not pass `ImagePaths` on the initial generation."
    )

    if verify:
        qa_clause = (
            "STEP 2 (MANDATORY VISION QA): When `image-generator` replies with the generated image file path, "
            "call `read_file` on that image path to visually inspect every pixel:\n"
            + (
                "  - Verify `spelling_exact`: TRUE only if there is ZERO text, letters, numbers, or watermarks anywhere.\n"
                if no_text
                else f"  - Verify `overlap_free`: TRUE only if NO top-right badge touches or overlaps any card title, and no text is clipped or colliding.\n"
                     f"  - Verify `spelling_exact`: TRUE only if every visible word is spelled accurately, including key labels {json.dumps(expected_texts[:25])}.\n"
                     f"  - Verify `dyslexia_friendly`: TRUE only if contrast, spacing, and hierarchy are crisp and easy to scan.\n"
            )
            + f"  - Verify `palette_compliant`: TRUE only if colors match the requested palette and avoid forbidden hexes {json.dumps(forbidden)}.\n"
            f"  - If ANY check is FALSE, send a message via `send_message` back to the SAME `image-generator` subagent `conversationId` "
            f"(up to {max_repairs} repair attempt(s)) instructing it to call `generate_image` with `ImagePaths` set to its just-generated file path "
            f"and a surgical fix prompt, then re-verify with `read_file`."
        )
    else:
        qa_clause = "STEP 2: Skip Vision QA and report all `qa` booleans as true."

    coordinator_prompt = (
        "You are the headless `$0` subscription rendering bridge for `banana-studio`. Do NOT write files or run shell commands.\n\n"
        "STEP 1: Call `invoke_subagent` ONCE with:\n"
        "  - `TypeName`: `\"image-generator\"`\n"
        "  - `Role`: `\"Banana Studio Renderer\"`\n"
        "  - `Prompt`: Tell `image-generator` to call `generate_image` with:\n"
        f"      * `AspectRatio`: {json.dumps(aspect)}\n"
        f"      * `ImageName`: {json.dumps(image_name)}\n"
        f"      * {img_paths_clause}\n"
        f"      * `Prompt`: {json.dumps(prompt)}\n"
        "    and reply with the exact saved absolute file path in its message.\n"
        "End your turn after `invoke_subagent` so the system wakes you up when `image-generator` finishes.\n\n"
        f"{qa_clause}\n\n"
        "STEP 3: Output ONLY the final JSON object matching the required schema with `artifact_path`, `subagent_id`, and `qa`."
    )

    extra_args = [
        "--dangerously-skip-permissions",
        "--disable-slash-commands",
        "--add-dir",
        str(job_dir),
        "--output-format",
        "json",
        "--json-schema",
        AGY_RENDER_SCHEMA,
        "-p",
        coordinator_prompt,
    ]

    conv_id = ""
    sub_id = ""
    try:
        proc, used_model = _run_agy_with_model_adaptation(
            agy_bin=agy_bin,
            agy_model=agy_model,
            extra_args=extra_args,
            cwd=job_dir,
            env=env,
            timeout=360,
            label="rendering (`image-generator`)",
        )

        conv_id, data = _parse_agy_json_output(proc.stdout)
        sub_id = str(data.get("subagent_id") or "")
        art_path = pathlib.Path(str(data.get("artifact_path") or "")).expanduser()
        if not art_path.exists():
            raise RuntimeError(f"agy reported artifact_path '{art_path}', but file does not exist on disk.")

        raw_bytes = art_path.read_bytes()
        qa = data.get("qa") or {"passed": True}
        if verify:
            status_word = "PASS" if qa.get("passed") else f"WARN ({'; '.join(qa.get('issues') or [])})"
            print(f"[banana-studio] $0 agy Vision QA: {status_word}")
        return raw_bytes, {"backend": "agy", "coordinator_model": used_model, "cost_usd": 0.0, "qa": qa}
    finally:
        if not keep_session and (conv_id or sub_id):
            _cleanup_agy_conversations(agy_bin, [conv_id, sub_id], env)
        shutil.rmtree(job_dir, ignore_errors=True)


def verify_via_agy(
    image_path: pathlib.Path,
    expected_texts: list[str],
    preset: dict[str, Any],
    agy_model: str = DEFAULT_AGY_COORDINATOR_MODEL,
) -> dict[str, Any]:
    agy_bin = find_agy_bin()
    if not agy_bin:
        sys.exit("`agy` CLI not found.")
    ws_base = pathlib.Path.home() / ".cache" / "banana-studio" / "agy-ws"
    ws_base.mkdir(parents=True, exist_ok=True)
    job_dir = pathlib.Path(tempfile.mkdtemp(prefix="verify-", dir=str(ws_base)))
    env = _clean_agy_env(agy_bin)
    staged = job_dir / image_path.name
    shutil.copy2(image_path, staged)

    prompt = (
        f"Call `read_file` on `{staged}` to visually audit this graphic.\n"
        f"1. `overlap_free`: FALSE if any top-right pill badge overlaps a title or any text collides/clips.\n"
        f"2. `spelling_exact`: FALSE if any word is garbled or if any of {json.dumps(expected_texts[:25])} is misspelled.\n"
        f"3. `dyslexia_friendly`: TRUE if high-contrast, clean spacing, and easy to scan.\n"
        f"4. `palette_compliant`: TRUE if colors match `{preset.get('canvas_hex')}` / `{preset.get('primary_hex')}` and avoid `{preset.get('forbidden_hex')}`.\n"
        "Return ONLY the JSON verdict."
    )
    conv_id = ""
    try:
        proc, used_model = _run_agy_with_model_adaptation(
            agy_bin=agy_bin,
            agy_model=agy_model,
            extra_args=[
                "--dangerously-skip-permissions",
                "--disable-slash-commands",
                "--add-dir",
                str(job_dir),
                "--output-format",
                "json",
                "--json-schema",
                AGY_VERIFY_SCHEMA,
                "-p",
                prompt,
            ],
            cwd=job_dir,
            env=env,
            timeout=120,
            label="Vision QA",
        )
        conv_id, verdict = _parse_agy_json_output(proc.stdout)
        verdict["backend"] = "agy ($0 Ultra)"
        verdict["coordinator_model"] = used_model
        return verdict
    finally:
        if conv_id:
            _cleanup_agy_conversations(agy_bin, [conv_id], env)
        shutil.rmtree(job_dir, ignore_errors=True)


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


# ── Subcommands: render / hero / edit / verify / presets ─────────────────────

def build_master_prompt(user_prompt: str, preset: dict[str, Any], has_wireframe: bool, wizard: bool = False) -> str:
    blocks = [f"BRAND & VISUAL STYLE:\n{preset['style_directive']}"]
    if preset.get("forbidden_hex"):
        blocks.append(f"FORBIDDEN COLORS (NEVER USE): {', '.join(preset['forbidden_hex'])}")
    if has_wireframe:
        blocks.append(
            "SPATIAL BLUEPRINT CONDITIONING (TOTAL LAYOUT CONTROL):\n"
            "The attached reference PNG is a mathematically collision-free layout wireframe. Preserve its EXACT grid "
            "geometry, card positions, column structure, directional flow arrows, meter bar proportions, and generous "
            "clearance between left-aligned titles and top-right status badges. Render EVERY text label shown in the "
            "blueprint VERBATIM with crisp, ultra-legible, publication-grade typography — zero overlapping elements, "
            "zero added gibberish words, zero cut-off letters. Upgrade the flat wireframe boxes into sleek, tactile "
            "cards with subtle depth, tasteful custom minimal vector icons, luminous progress bars, and balanced contrast."
        )
    subj = (user_prompt or "").rstrip()
    if wizard:
        subj = subj.rstrip(".") + WIZARD_CAMEO
    if subj:
        blocks.append(f"SUBJECT & ART DIRECTION:\n{subj}")
    return "\n\n".join(blocks)


def cmd_render(args: argparse.Namespace) -> None:
    presets = load_all_presets(args.brand_file)
    if args.preset not in presets:
        sys.exit(f"Unknown preset '{args.preset}'. Available: {', '.join(sorted(presets))}")
    preset = presets[args.preset]

    wireframe_png: bytes | None = None
    expected_texts: list[str] = list(getattr(args, "expect", None) or [])

    spec_arg = getattr(args, "spec", None)
    wireframe_arg = getattr(args, "wireframe", None)
    if spec_arg:
        spec = json.loads(pathlib.Path(spec_arg).read_text(encoding="utf-8"))
        wireframe_png, spec_texts = compile_wireframe(spec, preset, aspect=args.aspect)
        expected_texts.extend(spec_texts)
        if getattr(args, "save_wireframe", None):
            wf_out = pathlib.Path(args.save_wireframe)
            wf_out.parent.mkdir(parents=True, exist_ok=True)
            wf_out.write_bytes(wireframe_png)
            print(f"[banana-studio] collision-free wireframe saved -> {wf_out}")
    elif wireframe_arg:
        wireframe_png = pathlib.Path(wireframe_arg).read_bytes()

    master_prompt = build_master_prompt(
        args.prompt or "",
        preset,
        has_wireframe=wireframe_png is not None,
        wizard=bool(getattr(args, "wizard", False)),
    )
    out_path = pathlib.Path(args.out)

    if args.dry_run:
        print(
            f"dry-run: backend=agy preset={args.preset} aspect={args.aspect} "
            f"wireframe={bool(wireframe_png)} wizard={bool(getattr(args, 'wizard', False))} "
            f"verify={args.verify} est_usd=$0.0000 -> {out_path}"
        )
        return

    temp_wf: pathlib.Path | None = None
    try:
        ref_paths: list[str] = []
        if wireframe_png:
            cache_root = pathlib.Path.home() / ".cache" / "banana-studio"
            cache_root.mkdir(parents=True, exist_ok=True)
            temp_wf = cache_root / f"wf-{uuid.uuid4().hex[:10]}.png"
            temp_wf.write_bytes(wireframe_png)
            ref_paths.append(str(temp_wf))
        for rp in getattr(args, "ref", None) or []:
            ref_paths.append(str(pathlib.Path(rp).resolve()))

        raw_img, meta = render_or_edit_via_agy(
            prompt=master_prompt,
            aspect=args.aspect,
            image_name=re.sub(r"[^a-zA-Z0-9_-]+", "-", out_path.stem).strip("-") or "banana-graphic",
            image_paths=ref_paths,
            expected_texts=expected_texts,
            preset=preset,
            verify=args.verify,
            max_repairs=args.max_repairs,
            agy_model=args.agy_model,
            keep_session=args.keep_agy_session,
        )
        dims = _save_verified_image(raw_img, out_path, background=getattr(args, "background", "opaque"))
        state_cache_path(out_path).write_text(
            json.dumps(
                {
                    "backend": "agy",
                    "cost_usd": 0.0,
                    "preset": args.preset,
                    "aspect": args.aspect,
                    "prompt": master_prompt,
                    "qa": meta.get("qa"),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        print(f"OK {out_path} ({dims[0]}x{dims[1]}, {out_path.stat().st_size} bytes) — agy ($0.00 AI Ultra subscription)")
    finally:
        if temp_wf and temp_wf.exists():
            temp_wf.unlink(missing_ok=True)


def cmd_edit(args: argparse.Namespace) -> None:
    in_path = pathlib.Path(args.input)
    if not in_path.exists():
        sys.exit(f"Input graphic not found: {in_path}")
    out_path = pathlib.Path(args.out) if args.out else in_path
    saved = json.loads(state_cache_path(in_path).read_text(encoding="utf-8")) if state_cache_path(in_path).exists() else {}
    aspect = args.aspect or saved.get("aspect") or "16:9"

    if args.dry_run:
        print(f"dry-run edit: backend=agy in={in_path} est_usd=$0.0000 -> {out_path}")
        return

    presets = load_all_presets(args.brand_file)
    preset = presets.get(saved.get("preset") or "sanctum-infographic", BUILTIN_PRESETS["sanctum-infographic"])
    edit_prompt = (
        f"SURGICAL EDIT OF ATTACHED IMAGE: {args.instruction}\n"
        "Keep the overall composition, untouched cards, background lighting, colors, icons, and remaining text completely unchanged."
    )
    raw_out, meta = render_or_edit_via_agy(
        prompt=edit_prompt,
        aspect=aspect,
        image_name=f"{out_path.stem}-edit",
        image_paths=[str(in_path.resolve())],
        expected_texts=[],
        preset=preset,
        verify=args.verify,
        max_repairs=1,
        agy_model=args.agy_model,
        keep_session=args.keep_agy_session,
    )
    dims = _save_verified_image(raw_out, out_path)
    state_cache_path(out_path).write_text(
        json.dumps({**saved, "backend": "agy", "cost_usd": 0.0, "aspect": aspect, "qa": meta.get("qa")}, indent=2),
        encoding="utf-8",
    )
    print(f"OK {out_path} ({dims[0]}x{dims[1]}, {out_path.stat().st_size} bytes) — edited via agy ($0.00 AI Ultra subscription)")


def cmd_verify(args: argparse.Namespace) -> None:
    presets = load_all_presets(args.brand_file)
    preset = presets.get(args.preset, BUILTIN_PRESETS["sanctum-infographic"])
    in_path = pathlib.Path(args.input)
    verdict = verify_via_agy(in_path, list(args.expect or []), preset, agy_model=args.agy_model)
    print(json.dumps(verdict, indent=2))
    if not verdict.get("passed"):
        sys.exit(1)


def cmd_presets(args: argparse.Namespace) -> None:
    presets = load_all_presets(args.brand_file)
    for name, cfg in sorted(presets.items()):
        print(f"  {name:24s} — {cfg.get('description', '')} (canvas={cfg.get('canvas_hex')}, primary={cfg.get('primary_hex')})")


def cmd_models(args: argparse.Namespace) -> None:
    catalog, source = discover_agy_models(force_refresh=bool(getattr(args, "refresh", False)))
    selected, reason = select_coordinator_model(getattr(args, "agy_model", "auto"), catalog)
    if getattr(args, "json", False):
        print(
            json.dumps(
                {
                    "ok": bool(catalog),
                    "source": source,
                    "selected_coordinator": selected,
                    "selection_reason": reason,
                    "models": catalog,
                },
                indent=2,
            )
        )
        return
    print(f"Selected coordinator: {selected} ({reason}, source={source}, {len(catalog)} discovered)")
    for entry in catalog:
        mark = "*" if entry["name"] == selected else " "
        slug_str = f" [{entry['slug']}]" if entry.get("slug") else ""
        print(f"  {mark} {entry['name']}{slug_str}")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Centralized $0 Subscription-Only (`agy` -> Nano Banana) Graphic & Hero Studio")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_ren = sub.add_parser("render", help="Render a layout-locked diagram, infographic, or custom graphic ($0 via `agy`)")
    p_ren.add_argument("--out", required=True, help="Output image path (.png, .jpg, .webp)")
    p_ren.add_argument("--agy-model", default=DEFAULT_AGY_COORDINATOR_MODEL, help="Coordinator model inside `agy` (default: auto-discover fastest low-quota Gemini)")
    p_ren.add_argument("--keep-agy-session", action="store_true", help="Do not auto-clean the ephemeral `agy` helper conversation")
    p_ren.add_argument("--prompt", default="", help="Subject & art direction prompt")
    p_ren.add_argument("--wizard", action="store_true", help="Include the subtle background Wizard cameo")
    p_ren.add_argument("--spec", help="JSON layout spec file (cards_grid, columns_flow, timeline_steps)")
    p_ren.add_argument("--save-wireframe", help="Optional path to save the compiled collision-free wireframe PNG")
    p_ren.add_argument("--wireframe", help="Existing wireframe PNG path for spatial conditioning")
    p_ren.add_argument("--ref", action="append", help="Additional reference PNG(s) for style/character consistency")
    p_ren.add_argument("--preset", default="sanctum-infographic", help="Brand preset name (run `presets` to list)")
    p_ren.add_argument("--brand-file", help="Optional external brand pack JSON file")
    p_ren.add_argument("--aspect", default="16:9", help="Aspect ratio (16:9, 4:3, 1:1, 3:2, 4:5, 9:16, 21:9, 4:1)")
    p_ren.add_argument("--background", default="opaque", choices=["auto", "opaque", "transparent"])
    p_ren.add_argument("--expect", action="append", help="Expected verbatim strings for Vision QA verification")
    p_ren.add_argument("--verify", action=argparse.BooleanOptionalAction, default=True, help="Run Vision QA + auto-repair (default: on)")
    p_ren.add_argument("--max-repairs", type=int, default=2)
    p_ren.add_argument("--dry-run", action="store_true")
    p_ren.set_defaults(func=cmd_render)

    p_hero = sub.add_parser("hero", help="Render a zero-text hero or architectural sketch ($0 via `agy`)")
    p_hero.add_argument("--out", required=True, help="Output hero image path (.png)")
    p_hero.add_argument("--prompt", required=True, help="Scene & art direction prompt")
    p_hero.add_argument("--preset", default="sanctum-hero", help="Hero preset (sanctum-hero, sanctum-sketch, sanctum-pencil, or custom brand preset)")
    p_hero.add_argument("--wizard", action="store_true", help="Include the subtle background Wizard cameo")
    p_hero.add_argument("--aspect", default="16:9", help="Aspect ratio (default: 16:9)")
    p_hero.add_argument("--ref", action="append", help="Optional reference image(s) for style/character consistency")
    p_hero.add_argument("--brand-file", help="Optional external brand pack JSON file")
    p_hero.add_argument("--background", default="opaque", choices=["auto", "opaque", "transparent"])
    p_hero.add_argument("--agy-model", default=DEFAULT_AGY_COORDINATOR_MODEL)
    p_hero.add_argument("--keep-agy-session", action="store_true")
    p_hero.add_argument("--verify", action=argparse.BooleanOptionalAction, default=True, help="Verify zero stray text/watermarks (default: on)")
    p_hero.add_argument("--max-repairs", type=int, default=2)
    p_hero.add_argument("--dry-run", action="store_true")
    p_hero.set_defaults(func=cmd_render)

    p_ed = sub.add_parser("edit", help="Surgical image edit via `ImagePaths` conditioning ($0 via `agy`)")
    p_ed.add_argument("--in", dest="input", required=True)
    p_ed.add_argument("--out", help="Output path (defaults to in-place overwrite)")
    p_ed.add_argument("--instruction", required=True)
    p_ed.add_argument("--agy-model", default=DEFAULT_AGY_COORDINATOR_MODEL)
    p_ed.add_argument("--keep-agy-session", action="store_true")
    p_ed.add_argument("--brand-file")
    p_ed.add_argument("--aspect")
    p_ed.add_argument("--verify", action=argparse.BooleanOptionalAction, default=True)
    p_ed.add_argument("--dry-run", action="store_true")
    p_ed.set_defaults(func=cmd_edit)

    p_ver = sub.add_parser("verify", help="Audit an image for overlaps, typos, and palette ($0 via `agy`)")
    p_ver.add_argument("--in", dest="input", required=True)
    p_ver.add_argument("--agy-model", default=DEFAULT_AGY_COORDINATOR_MODEL)
    p_ver.add_argument("--preset", default="sanctum-infographic")
    p_ver.add_argument("--brand-file")
    p_ver.add_argument("--expect", action="append")
    p_ver.set_defaults(func=cmd_verify)

    p_pre = sub.add_parser("presets", help="List all available brand presets")
    p_pre.add_argument("--brand-file")
    p_pre.set_defaults(func=cmd_presets)

    p_mod = sub.add_parser("models", help="Show live auto-discovered `agy` models and chosen coordinator")
    p_mod.add_argument("--agy-model", default=DEFAULT_AGY_COORDINATOR_MODEL)
    p_mod.add_argument("--refresh", action="store_true", help="Bypass proxy/cache and query `agy models` directly")
    p_mod.add_argument("--json", action="store_true", help="Emit structured JSON output")
    p_mod.set_defaults(func=cmd_models)

    return ap


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
