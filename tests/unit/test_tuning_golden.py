"""Golden tests: the SUID tuning must reproduce the prompts as they were before the tuning folder existed.

`tests/fixtures/legacy_prompts/` holds the prompt files as of commit a2cee8a (2026-11-24). Every prompt hash feeds
stage keys and per-call checkpoint keys, so if the SUID tuning gives the same text the SUID runs keep their caches.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from mmf.components import c_ideas
from mmf.llm.prompts import _split, load_primed_prompt, load_prompt

LEGACY = Path(__file__).parents[1] / "fixtures" / "legacy_prompts"
PLAIN = [
    "a_claims",
    "a_profile",
    "b_schema_map",
    "c_gaps",
    "c_inventory",
    "codebook_extract",
    "d_strategy",
    "e_caveats",
]
PRIMED = ["c_ideas", "c_ground", "c_ground_answer", "c_importance"]
DESIGNS_SHA = "4c43b56293981520ea9c96dc4ced06b505253f8186d99208b1a7231ccff38981"


def legacy(name: str) -> str:
    return (LEGACY / f"{name}.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("name", PLAIN)
def test_plain_prompt_matches_legacy(name: str) -> None:
    p = load_prompt(name)
    system, user = _split(legacy(name))
    assert (p.system, p.user_template) == (system, user)
    assert p.sha256 == hashlib.sha256(legacy(name).encode()).hexdigest()


@pytest.mark.parametrize("name", PRIMED)
def test_primed_prompt_matches_legacy(name: str) -> None:
    p = load_primed_prompt(name, "ROLES")
    primer, task = legacy("science_primer"), legacy(name)
    assert p.sha256 == hashlib.sha256((primer + "\x00" + task).encode()).hexdigest()
    assert p.system == primer.strip().replace("$source_roles", "ROLES")


def test_designs_match_legacy() -> None:
    assert c_ideas.designs_hash(c_ideas.DESIGNS) == DESIGNS_SHA
