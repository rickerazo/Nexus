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
from mmf.tuning import LEGACY_CHECKS, load_tuning

ROOT = Path(__file__).parents[2]
LEGACY = ROOT / "tests" / "fixtures" / "legacy_prompts"
SUID = load_tuning(ROOT / "examples" / "suid" / "tuning")
SLOTS = SUID.slots()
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
    p = load_prompt(name, SLOTS)
    system, user = _split(legacy(name))
    assert (p.system, p.user_template) == (system, user)
    assert p.sha256 == hashlib.sha256(legacy(name).encode()).hexdigest()


@pytest.mark.parametrize("name", PRIMED)
def test_primed_prompt_matches_legacy(name: str) -> None:
    p = load_primed_prompt(name, "ROLES", SLOTS)
    primer, task = legacy("science_primer"), legacy(name)
    assert p.sha256 == hashlib.sha256((primer + "\x00" + task).encode()).hexdigest()
    assert p.system == primer.strip().replace("$source_roles", "ROLES")


def test_designs_match_legacy() -> None:
    assert c_ideas.designs_hash(SUID.designs) == DESIGNS_SHA
    assert c_ideas.designs_hash(c_ideas.DESIGNS) == DESIGNS_SHA  # the package defaults keep the six role designs


def test_suid_tuning_matches_the_old_config() -> None:
    assert SUID.checks == LEGACY_CHECKS
    assert len(SUID.anchors) == 6 and SUID.anchors[0].startswith("Case-case: does SUID")
    assert [p.name for p in SUID.ground_truth] == [
        "SUID_manuscript_v9_clean.docx",
        "bedsharing_ms_v7.docx",
        "suid_literature_abstracts.md",
    ]
    assert SUID.shortlist.size == 10 and SUID.shortlist.pick == 5
