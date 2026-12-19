"""Tests for tools/banana_studio.py ($0 subscription-only engine, wireframe compiler, and agy bridge)."""
from __future__ import annotations

import importlib.util
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools" / "banana_studio.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("banana_studio", TOOL)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def test_long_title_never_collides_with_top_right_badge():
    """Regression test for the exact top-right badge-over-title collision bug."""
    bs = _load_module()
    preset = bs.BUILTIN_PRESETS["sanctum-infographic"]
    spec = {
        "title": "4 WAYS OUR 5-PERSON CREW CAN BUILD THIS",
        "subtitle": "Compare setup effort, live hangout energy, and fairness for non-coders at a glance",
        "layout": "cards_grid",
        "cols": 2,
        "cards": [
            {
                "letter": "A",
                "title": "1. One Friend Runs All Five Personal AI Sidekicks Locally",
                "badge": "1 PERSON PAYS",
                "badge_tone": "amber",
                "summary": "One coder collects prompts and runs 5 models on 1 laptop.",
                "pros": ["Super fast for 1 person to test alone"],
                "cautions": ["1 friend pays the whole token bill"],
                "meters": [
                    {"label": "EASY FOR ALL 5", "pct": 35, "tone": "amber"},
                    {"label": "LIVE FUN VIBE", "pct": 25, "tone": "red"},
                ],
            },
            {
                "letter": "D",
                "title": "4. Discord Switchboard + Shared GitHub Memory Vault",
                "badge": "SWEET SPOT",
                "badge_tone": "primary",
                "highlight": True,
                "summary": "1 host bot in Discord. Friends paste 1 sentence into any AI.",
                "pros": ["30-second join for coders and non-coders alike"],
                "cautions": ["1 friend runs the switchboard on vote night"],
                "meters": [
                    {"label": "EASY FOR ALL 5", "pct": 96, "tone": "green"},
                    {"label": "LIVE FUN VIBE", "pct": 96, "tone": "primary"},
                ],
            },
        ],
    }
    png_bytes, expected = bs.compile_wireframe(spec, preset, aspect="16:9")
    assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    assert "SWEET SPOT" in expected
    assert "1 PERSON PAYS" in expected


def test_columns_flow_and_timeline_steps_compile_collision_free():
    bs = _load_module()
    preset = bs.BUILTIN_PRESETS["sanctum-infographic"]

    flow_png, flow_exp = bs.compile_wireframe(
        {
            "title": "5 FRIENDS, 5 DIFFERENT AIs",
            "layout": "columns_flow",
            "columns": [
                {"header": "1. LAPTOPS", "items": [{"title": "Bert · RAZOR", "lines": ["Claude / Antigravity"]}]},
                {"header": "2. REFEREE", "highlight": True, "items": [{"title": "Checks GitHub Names", "lines": ["Blocks taken URLs"]}]},
                {"header": "3. SURFACES", "items": [{"title": "Discord + GitHub", "lines": ["Live poll + saved shards"]}]},
            ],
        },
        preset,
    )
    assert flow_png.startswith(b"\x89PNG\r\n\x1a\n")
    assert "Bert · RAZOR" in flow_exp

    tl_png, tl_exp = bs.compile_wireframe(
        {
            "title": "20-MINUTE NAMING GAME",
            "layout": "timeline_steps",
            "steps": [
                {"pill": "5 MIN", "tone": "primary", "title": "Round 1: Pitch", "bullets": ["Pitch 2 free names"], "footer_rule": "Taken names blocked"},
                {"pill": "10 MIN", "tone": "amber", "title": "Round 2: Cross-Fire", "bullets": ["Cheer 1 friend's idea"], "footer_rule": "Must back a friend"},
                {"pill": "5 MIN", "tone": "green", "title": "Round 3: Vote", "bullets": ["Top 3 -> Human Poll"], "footer_rule": "Humans click winner"},
            ],
        },
        preset,
    )
    assert tl_png.startswith(b"\x89PNG\r\n\x1a\n")
    assert "Round 1: Pitch" in tl_exp


def test_collision_detector_rejects_overlapping_boxes():
    bs = _load_module()
    with pytest.raises(ValueError, match="collision"):
        bs.assert_no_collisions([
            ("card0_title", (100, 120, 430, 155)),
            ("card0_badge", (404, 125, 550, 155)),
        ])


def test_render_and_hero_dry_run_always_zero_dollar_agy(tmp_path):
    out = tmp_path / "out.png"
    r = subprocess.run(
        [sys.executable, str(TOOL), "render", "--dry-run", "--prompt", "test", "--out", str(out)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "dry-run:" in r.stdout
    assert "backend=agy" in r.stdout
    assert "est_usd=$0.0000" in r.stdout
    assert not out.exists()

    hero_out = tmp_path / "hero.png"
    rh = subprocess.run(
        [sys.executable, str(TOOL), "hero", "--dry-run", "--wizard", "--prompt", "observatory", "--out", str(hero_out)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "backend=agy" in rh.stdout
    assert "preset=sanctum-hero" in rh.stdout
    assert "wizard=True" in rh.stdout
    assert "est_usd=$0.0000" in rh.stdout
    assert not hero_out.exists()


def test_wizard_cameo_appended_when_requested():
    bs = _load_module()
    p = bs.build_master_prompt("A quiet workshop", bs.BUILTIN_PRESETS["sanctum-sketch"], has_wireframe=False, wizard=True)
    assert "robed wizard figure with long dreadlocks" in p


def test_parse_agy_json_output_prefers_structured_output_when_response_empty():
    """Multi-turn `agy --json-schema` puts the finish payload in `structured_output` with empty `response`."""
    bs = _load_module()
    sample = (
        '{"conversation_id":"conv-123","status":"SUCCESS","response":"",'
        '"structured_output":{"artifact_path":"/tmp/a.jpg","subagent_id":"sub-456",'
        '"qa":{"passed":true,"overlap_free":true,"spelling_exact":true,"dyslexia_friendly":true,"palette_compliant":true,"issues":[]}}}'
    )
    cid, data = bs._parse_agy_json_output(sample)
    assert cid == "conv-123"
    assert data["artifact_path"] == "/tmp/a.jpg"
    assert data["qa"]["passed"] is True


def test_parse_agy_json_recovers_from_brain_transcript_when_finish_omitted(tmp_path):
    """If the coordinator writes JSON in transcript content instead of calling `finish`, recover deterministically."""
    bs = _load_module()
    cdir = tmp_path / "conv-abc"
    logs = cdir / ".system_generated" / "logs"
    logs.mkdir(parents=True)
    img = cdir / "render_123.jpg"
    img.write_bytes(b"fake-jpg")
    (logs / "transcript.jsonl").write_text(
        '{"step_index":1,"content":"{\\"artifact_path\\": \\"' + str(img) + '\\", \\"subagent_id\\": \\"sub-9\\", \\"qa\\": {\\"passed\\": true}}"}\n',
        encoding="utf-8",
    )
    sample = '{"conversation_id":"conv-abc","status":"SUCCESS","response":""}'
    cid, data = bs._parse_agy_json_output(sample, brain_root=tmp_path)
    assert cid == "conv-abc"
    assert data["artifact_path"] == str(img)
    assert data["subagent_id"] == "sub-9"


def test_zero_paid_api_routes_or_keys_in_banana_studio():
    """Subscription-only invariant: no paid Gemini/xAI/OpenRouter endpoints or API keys may exist in banana_studio.py."""
    src = TOOL.read_text(encoding="utf-8")
    for forbidden in (
        "generativelanguage.googleapis.com",
        "api.x.ai",
        "openrouter.ai",
        "GEMINI_API_KEY",
        "XAI_API_KEY",
        "--allow-metered",
        "--backend",
    ):
        assert forbidden not in src, f"Forbidden paid-route token found in banana_studio.py: {forbidden}"


def test_parse_agy_models_output_and_error_list():
    bs = _load_module()
    raw = (
        "\r⠋ Fetching available models...\rgemini-4-neon-high\tGemini Neon (High)\n"
        "gemini-4-carbon-low\tGemini Carbon (Low)\n"
        "gemini-helium-low\tGemini Helium (Low)\n"
        "gemini-4-hydrogen-low\tGemini Hydrogen (Low)\n"
        "gemini-pro-orchestrator\tOrchestrator (Carbon)\n"
    )
    parsed = bs.parse_agy_models_output(raw)
    names = [m["name"] for m in parsed]
    assert names == [
        "Gemini Neon (High)",
        "Gemini Carbon (Low)",
        "Gemini Helium (Low)",
        "Gemini Hydrogen (Low)",
        "Orchestrator (Carbon)",
    ]
    assert parsed[3]["slug"] == "gemini-4-hydrogen-low"

    err_txt = (
        'error: invalid model selection (--model "Gemini 4 Hydrogen (Low)" --effort ""): '
        "model Gemini 4 Hydrogen (Low) is not recognized as a known model\n"
        "Available models:\n"
        "  Gemini Neon (High)\n"
        "  Gemini Helium (Low)\n"
        "  Gemini Hydrogen (Low)\n"
    )
    err_parsed = bs.parse_agy_error_models(err_txt)
    assert [m["name"] for m in err_parsed] == [
        "Gemini Neon (High)",
        "Gemini Helium (Low)",
        "Gemini Hydrogen (Low)",
    ]


def test_select_coordinator_model_adapts_across_renames_and_future_codenames():
    bs = _load_module()
    live_catalog = [
        {"slug": "gemini-pro-orchestrator", "name": "Orchestrator (Carbon)"},
        {"slug": "gemini-4-neon-high", "name": "Gemini Neon (High)"},
        {"slug": "gemini-4-carbon-low", "name": "Gemini Carbon (Low)"},
        {"slug": "gemini-helium-low", "name": "Gemini Helium (Low)"},
        {"slug": "gemini-4-hydrogen-high", "name": "Gemini Hydrogen (High)"},
        {"slug": "gemini-4-hydrogen-low", "name": "Gemini Hydrogen (Low)"},
        {"slug": "claude-sonnet-5-5-low", "name": "Claude Sonnet 5.5 (Low)"},
    ]

    # Auto picks fastest low-quota Gemini coordinator, never Orchestrator or Claude
    sel, reason = bs.select_coordinator_model("auto", live_catalog)
    assert sel == "Gemini Hydrogen (Low)"
    assert reason == "auto"

    # Legacy hardcoded name ("Gemini 4 Hydrogen (Low)") matches via slug (normalized) AND without slugs (version-adapted)
    sel_legacy, reason_legacy = bs.select_coordinator_model("Gemini 4 Hydrogen (Low)", live_catalog)
    assert sel_legacy == "Gemini Hydrogen (Low)"
    assert reason_legacy == "normalized"

    slugless_catalog = [{"slug": "", "name": m["name"]} for m in live_catalog]
    sel_vless, reason_vless = bs.select_coordinator_model("Gemini 4 Hydrogen (Low)", slugless_catalog)
    assert sel_vless == "Gemini Hydrogen (Low)"
    assert reason_vless == "version-adapted"

    # Future major version upgrade wins automatically within the same family
    future_catalog = live_catalog + [{"slug": "gemini-5-hydrogen-low", "name": "Gemini 5 Hydrogen (Low)"}]
    sel_v5, _ = bs.select_coordinator_model("auto", future_catalog)
    assert sel_v5 == "Gemini 5 Hydrogen (Low)"

    # Retired codename falls back smoothly to next fast low-quota Gemini (Helium -> future Lithium)
    no_hydrogen = [m for m in live_catalog if "hydrogen" not in m["name"].lower()]
    sel_retired, reason_retired = bs.select_coordinator_model("Gemini 4 Hydrogen (Low)", no_hydrogen)
    assert sel_retired == "Gemini Helium (Low)"
    assert reason_retired == "retired-auto-adapted"

    unknown_future = [
        {"slug": "gemini-pro-orchestrator", "name": "Orchestrator (Carbon)"},
        {"slug": "gemini-6-lithium-high", "name": "Gemini 6 Lithium (High)"},
        {"slug": "gemini-6-lithium-low", "name": "Gemini 6 Lithium (Low)"},
        {"slug": "claude-opus-6-low", "name": "Claude Opus 6 (Low)"},
    ]
    sel_fut, _ = bs.select_coordinator_model("auto", unknown_future)
    assert sel_fut == "Gemini 6 Lithium (Low)"

    # Token-boundary guard: "gemini" must NOT falsely match the fast token "mini"
    mini_vs_pro = [
        {"slug": "gemini-6-carbon-low", "name": "Gemini 6 Carbon (Low)"},
        {"slug": "gemini-6-mini-low", "name": "Gemini 6 Mini (Low)"},
    ]
    sel_mini, _ = bs.select_coordinator_model("auto", mini_vs_pro)
    assert sel_mini == "Gemini 6 Mini (Low)"


def test_runtime_self_healing_retry_on_invalid_model_selection(monkeypatch, tmp_path):
    bs = _load_module()
    calls: list[list[str]] = []

    monkeypatch.setattr(bs, "AGY_MODELS_CACHE_PATH", tmp_path / "models.json")
    monkeypatch.setattr(
        bs,
        "discover_agy_models",
        lambda *a, **k: ([{"slug": "", "name": "Gemini 4 Hydrogen (Low)"}], "stale-cache"),
    )

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        if len(calls) == 1:
            return subprocess.CompletedProcess(
                cmd,
                1,
                stdout="",
                stderr=(
                    'error: invalid model selection (--model "Gemini 4 Hydrogen (Low)"): '
                    "not recognized as a known model\n"
                    "Available models:\n"
                    "  Gemini Neon (High)\n"
                    "  Gemini Hydrogen (Low)\n"
                ),
            )
        return subprocess.CompletedProcess(cmd, 0, stdout='{"conversation_id":"c1","status":"SUCCESS","response":"{}"}', stderr="")

    monkeypatch.setattr(bs.subprocess, "run", fake_run)
    proc, used = bs._run_agy_with_model_adaptation(
        agy_bin="/fake/agy",
        agy_model="auto",
        extra_args=["-p", "hi"],
        cwd=tmp_path,
        env={},
        timeout=30,
        label="test",
    )
    assert proc.returncode == 0
    assert used == "Gemini Hydrogen (Low)"
    assert len(calls) == 2
    assert calls[0][2] == "Gemini 4 Hydrogen (Low)"
    assert calls[1][2] == "Gemini Hydrogen (Low)"
