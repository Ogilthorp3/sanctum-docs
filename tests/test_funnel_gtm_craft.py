"""Regression gate for the sanctum.run top-of-funnel GTM & craft contract.

Keeps all 33 top-of-funnel landing, getting-started, Quebecois, core architecture,
and Astro component files permanently free of:
  1. AI-tell em dashes (U+2014) and en dashes (U+2013) in prose
  2. Public consumer-subscription ToS pitches or internal OAuth bridge ports
  3. Pre-1.0.17 fact drift (Homebrew 5.x, zip studio bundle, 32 Rust binaries, Mac Docker)
  4. Missing Seed #1 invite CTA, 80ms curl dare, ConstitutionalBreaker, or 1200x630 OG card
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[1]

FUNNEL_PREFIXES = (
    "src/content/docs/index.mdx",
    "src/content/docs/index-qc.mdx",
    "src/content/docs/qc.mdx",
    "src/content/docs/getting-started/",
    "src/content/docs/qc/",
    "src/content/docs/architecture/constitution.mdx",
    "src/content/docs/architecture/tcc-identity-anchors.mdx",
    "src/content/docs/architecture/sanctum-bridge.mdx",
    "src/content/docs/architecture/overview.mdx",
    "src/components/",
)

TOS_PATTERNS = (
    r"flat-rate subscriptions you already pay for|abonnements fixes",
    r"frontier AI you already pay for|AI de pointe que tu payes",
    r"Claude\s+Max\s*/\s*Grok\s*/\s*Gemini|Max/Pro subscription",
    r"through subscriptions rather than a metered API",
    r":(?:3456|6543|4200)\b",
)

DRIFT_PATTERNS = (
    r"Homebrew\s+5\.x",
    r"studio bundle|\./yoda\.sh|\./chat\.sh|\./council\.sh",
    r"\b32\s+(?:Apple\s+Developer-ID|binaires\s+Rust)",
    r"Home Assistant,\s*Docker,\s*Tailscale",
)


def _is_funnel(rel: str) -> bool:
    return any(rel == p or (p.endswith("/") and rel.startswith(p)) for p in FUNNEL_PREFIXES)


def _strip_code(raw: str) -> str:
    no_fences = re.sub(r"```.*?```", "", raw, flags=re.DOTALL)
    no_inline = re.sub(r"`[^`\n]+`", "", no_fences)
    no_comments = re.sub(r"<!--.*?-->", "", no_inline, flags=re.DOTALL)
    no_style = re.sub(r"<style\b[^>]*>.*?</style>", "", no_comments, flags=re.DOTALL)
    no_script = re.sub(r"<script\b[^>]*>.*?</script>", "", no_style, flags=re.DOTALL)
    lines = [
        ln
        for ln in no_script.splitlines()
        if not ln.lstrip().startswith(("heroPrompt:", "import ", "export "))
    ]
    return "\n".join(lines)


class TestFunnelGtmCraft(unittest.TestCase):
    def _iter_funnel_files(self) -> list[Path]:
        src = REPO_ROOT / "src"
        files = sorted([*src.rglob("*.mdx"), *src.rglob("*.astro")])
        return [fp for fp in files if _is_funnel(fp.relative_to(REPO_ROOT).as_posix())]

    def test_zero_em_and_en_dashes_across_funnel(self) -> None:
        funnel_files = self._iter_funnel_files()
        self.assertGreaterEqual(len(funnel_files), 33)
        offenders: list[str] = []
        for fp in funnel_files:
            prose = _strip_code(fp.read_text(encoding="utf-8"))
            em = prose.count("\u2014")
            en = prose.count("\u2013")
            if em or en:
                offenders.append(f"{fp.relative_to(REPO_ROOT).as_posix()} (em={em}, en={en})")
        self.assertEqual(offenders, [], f"Em/en dashes found in funnel prose: {offenders}")

    def test_zero_tos_exposures_and_fact_drift_in_funnel(self) -> None:
        violations: list[str] = []
        for fp in self._iter_funnel_files():
            rel = fp.relative_to(REPO_ROOT).as_posix()
            for lineno, line in enumerate(fp.read_text(encoding="utf-8").splitlines(), start=1):
                for pat in (*TOS_PATTERNS, *DRIFT_PATTERNS):
                    if re.search(pat, line, re.IGNORECASE):
                        violations.append(f"{rel}:{lineno}: {line.strip()[:100]}")
        self.assertEqual(violations, [], f"Funnel ToS/drift violations: {violations}")

    def test_landing_seed_one_breaker_and_og_card_contract(self) -> None:
        og = REPO_ROOT / "public" / "og-image.png"
        self.assertTrue(og.is_file())
        with Image.open(og) as im:
            self.assertEqual(im.size, (1200, 630))

        astro_cfg = (REPO_ROOT / "astro.config.mjs").read_text(encoding="utf-8")
        self.assertNotIn("Your haus, wittily managed.", astro_cfg)
        self.assertIn("66 Lean 4 theorems", astro_cfg)

        hive = (REPO_ROOT / "src/components/HiveCounter.astro").read_text(encoding="utf-8")
        self.assertIn("curl -s https://hive.sanctum.run/analytics", hive)
        self.assertIn("Claim Seed #1", hive)
        self.assertIn("SANCTUM_HIVE_INVITE", hive)

        for landing in ("src/content/docs/index.mdx", "src/content/docs/index-qc.mdx"):
            txt = (REPO_ROOT / landing).read_text(encoding="utf-8")
            self.assertIn("ConstitutionalBreaker", txt)
            self.assertIn("66", txt)


if __name__ == "__main__":
    unittest.main()
