"""The tuning folder: loading and fallbacks, prompt slots, `mmf init`, papers, and the future-directions flow."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from tests.unit.test_c_ideas import ROLES, _dec, _idea, _inv
from tests.unit.test_structured import FakeClient
from typer.testing import CliRunner

from mmf.cli import app
from mmf.components import c_ideas
from mmf.config import RunConfig, SourceSpec
from mmf.llm.prompts import PRIMER, PROMPT_DIR, load_primed_prompt, load_prompt
from mmf.schemas.dataset import DataSource
from mmf.schemas.ideas import IdeaBatch
from mmf.schemas.manuscript import Claim, ClaimKind, ManuscriptDecomposition
from mmf.tuning import Checks, activated, default_tuning, init_project, load_tuning

ROOT = Path(__file__).parents[2]
SLOT = re.compile(r"\$((?:tuning|example|check|opt)_[a-z_]+)")


def test_every_prompt_slot_has_a_value_and_every_value_a_slot():
    used = {m for f in PROMPT_DIR.iterdir() if f.name.endswith(".md") for m in SLOT.findall(f.read_text())}
    assert used == set(default_tuning().slots(True))


@pytest.mark.parametrize("name", [f.name[:-3] for f in PROMPT_DIR.iterdir() if f.name.endswith(".md")])
def test_no_slot_is_left_unfilled(name: str):
    if name == PRIMER:
        return
    for directions in (False, True):
        with activated(default_tuning(), directions):
            p = load_primed_prompt(name, "R") if "## system" not in (PROMPT_DIR / f"{name}.md").read_text() else None
            p = p or load_prompt(name)
        assert not SLOT.search(p.system + p.user_template)


def test_defaults_are_neutral():
    t = default_tuning()
    text = " ".join([t.primer, *t.examples.model_dump().values(), t.reviewer]).lower()
    for word in ("infant", "death", "suid", "prams", "postconceptional", "epidemiolog"):
        assert word not in text
    assert t.checks == Checks() and not t.checks.years_not_a_limitation
    assert t.goals == t.assumptions == "" and t.anchors == []


def test_partial_folder_falls_back_file_by_file_and_key_by_key(tmp_path: Path):
    (tmp_path / "goals.md").write_text("<!-- guidance, removed -->\nPrevent the outcome.\n")
    (tmp_path / "tuning.yaml").write_text("checks:\n  years_not_a_limitation: true\nshortlist:\n  pick: 2\n")
    (tmp_path / "importance_anchors.md").write_text("<!--\n- not an anchor\n-->\n- First idea\n- Second idea\n")
    t = load_tuning(tmp_path)
    d = default_tuning()
    assert t.goals == "Prevent the outcome."
    assert t.checks.years_not_a_limitation and t.checks.survey_weight_required  # merged with the defaults
    assert t.shortlist.pick == 2 and t.shortlist.size is None
    assert t.anchors == ["First idea", "Second idea"]
    assert (t.primer, t.designs, t.examples) == (d.primer, d.designs, d.examples)
    slots = t.slots()
    assert "The investigator's goals for this research:\nPrevent the outcome." in slots["tuning_investigator"]
    with activated(t):
        assert "Prevent the outcome." in load_primed_prompt("c_ideas", "R").system
        assert "Prevent the outcome." not in load_prompt("a_profile").system  # goals never reach extraction
        assert load_primed_prompt("c_ideas", "R").sha256 != load_primed_prompt("c_ideas", "R", d.slots()).sha256


def test_assumptions_reach_the_primer_and_d(tmp_path: Path):
    (tmp_path / "assumptions.md").write_text("- Use the underlying cause only.\n")
    with activated(load_tuning(tmp_path)):
        assert "take them as given):\n- Use the underlying cause only." in load_primed_prompt("c_ground", "R").system
        assert "assumptions as given:\n- Use the underlying cause only." in load_prompt("d_strategy").system


def test_bad_tuning_is_refused(tmp_path: Path):
    (tmp_path / "goals.md").write_text("Use $text here.")
    with pytest.raises(ValueError, match="reserved for prompt placeholders"):
        load_tuning(tmp_path)
    (tmp_path / "goals.md").write_text("Costs under $5 are fine.")
    assert load_tuning(tmp_path).goals == "Costs under $5 are fine."
    (tmp_path / "designs.yaml").write_text("x:\n  instruction: compare\n  needs: {cases: 1}\n")
    with pytest.raises(ValueError, match="roles must be"):
        load_tuning(tmp_path)
    (tmp_path / "designs.yaml").unlink()
    (tmp_path / "tuning.yaml").write_text("reviewers: x\n")
    with pytest.raises(ValueError, match="unknown keys"):
        load_tuning(tmp_path)
    with pytest.raises(ValueError, match="does not exist"):
        load_tuning(tmp_path / "missing")


def test_papers_are_found_in_order_and_hidden_files_skipped(tmp_path: Path):
    gt = tmp_path / "papers" / "ground_truth"
    gt.mkdir(parents=True)
    for n in ("b.md", "a.pdf", ".gitkeep", "_notes.md", "c.txt"):
        (gt / n).write_text("x")
    assert [p.name for p in load_tuning(tmp_path).ground_truth] == ["a.pdf", "b.md", "c.txt"]
    (tmp_path / "tuning.yaml").write_text("papers:\n  ground_truth: [c.txt]\n")
    assert [p.name for p in load_tuning(tmp_path).ground_truth] == ["c.txt", "a.pdf", "b.md"]
    (tmp_path / "tuning.yaml").write_text("papers:\n  ground_truth: [missing.pdf]\n")
    with pytest.raises(ValueError, match="lists files not in"):
        load_tuning(tmp_path)


def _cfg(**kw: object) -> RunConfig:
    return RunConfig.model_validate({"codebooks": [SourceSpec(id="s", path=Path("x"))], **kw})


def test_config_papers_and_anchor_conflict(tmp_path: Path):
    cfg = _cfg(manuscripts=["m/a.md"], future_directions=["f/b.md"])
    gt, fd = cfg.papers(cfg.load_tuning())
    assert gt == [Path("m/a.md")] and fd == [Path("f/b.md")]
    clash = _cfg(manuscripts=["m/a.md"], future_directions=["f/a.md"])
    with pytest.raises(ValueError, match="share a name"):
        clash.papers(clash.load_tuning())
    (tmp_path / "importance_anchors.md").write_text("- an idea\n")
    with pytest.raises(ValueError, match="both in the tuning folder"):
        _cfg(tuning=str(tmp_path), c_reference_ideas=["another"]).load_tuning()


def test_init_writes_a_template_that_loads_as_the_defaults(tmp_path: Path):
    project = tmp_path / "proj"
    res = CliRunner().invoke(app, ["init", str(project)])
    assert res.exit_code == 0, res.output
    assert (project / "tuning" / "papers" / "ground_truth").is_dir()
    assert (project / "tuning" / "papers" / "future_directions").is_dir()
    assert load_tuning(project / "tuning").sha256() == default_tuning().sha256()
    cfg = RunConfig.from_yaml(project / "config.yaml")
    assert cfg.tuning == project / "tuning" and cfg.codebooks[0].roles == ["case"]
    again = CliRunner().invoke(app, ["init", str(project)])
    assert again.exit_code == 1 and "refusing to overwrite" in again.output
    with pytest.raises(FileExistsError):
        init_project(project)


def test_prompts_command_writes_the_filled_prompts(tmp_path: Path):
    res = CliRunner().invoke(app, ["prompts", str(ROOT / "examples/minimal/config.yaml"), "--out", str(tmp_path)])
    assert res.exit_code == 0, res.output
    ideas = (tmp_path / "c_ideas.md").read_text()
    assert ideas.startswith("## system (the scientific primer)")
    assert "Find questions about when, in development" in ideas  # the example's goals
    assert "What the future-directions papers ask for" in ideas and "$directions" in ideas
    assert not SLOT.search(ideas)


def test_examples_load():
    for name in ("suid", "minimal"):
        cfg = RunConfig.from_yaml(ROOT / "examples" / name / "config.yaml")
        gt, _ = cfg.papers(cfg.load_tuning())
        assert gt and all(p.exists() for p in gt)
        assert all(s.path.exists() for s in cfg.codebooks)


def _fd_dec() -> ManuscriptDecomposition:
    return ManuscriptDecomposition(
        manuscript_id="agenda",
        title="Agenda",
        document_sha256="0",
        research_questions=["Does maternal age shift the timing?"],
        claims=[
            Claim(id="agenda.C1", kind=ClaimKind.FUTURE_WORK, statement="Test timing by maternal age.", quote="q"),
            Claim(id="agenda.C2", kind=ClaimKind.FINDING, statement="A finding, not shown.", quote="q"),
        ],
    )


def test_future_directions_reach_c1_only_when_given():
    text = c_ideas.directions_text([_fd_dec()])
    assert "Question: Does maternal age shift the timing?" in text and "future_work: Test timing" in text
    assert "A finding" not in text

    def run(directions: bool) -> str:
        client = FakeClient([IdeaBatch(ideas=[_idea("q1", domains=["D1"])]).model_dump_json()])
        srcs = {s: DataSource(id=s, title=s, document_path="p", document_sha256="0") for s in ("ncfrp", "prams")}
        with activated(default_tuning(), directions):
            c_ideas.generate_ideas(
                [_dec()],
                _inv(),
                srcs,
                "X",
                "M",
                "R",
                ROLES,
                client,
                designs={"case_only": c_ideas.DESIGNS["case_only"]},
                seeds=[0],
                n_ideas=1,
                min_new=0,
                temperature=0.9,
                max_retries=0,
                log_dir=None,
                directions=text,
            )
        return client.calls[0]

    assert "Test timing by maternal age." in run(True)
    assert "Test timing by maternal age." not in run(False)


def test_designs_no_source_can_fill_are_skipped():
    one = {"cdc": ["case", "denominator"]}
    skipped = c_ideas.unfillable_designs(c_ideas.DESIGNS, one)
    assert set(skipped) == {"case_population", "exposure_rates", "measurement"}
    assert "population reference source(s); the config has 0" in skipped["case_population"]
    assert "2 different sources" in skipped["measurement"]
    assert c_ideas.unfillable_designs(c_ideas.DESIGNS, ROLES) == {}


def test_manifest_records_code_version_per_session(tmp_path: Path):
    from mmf.pipeline import Run, code_version

    commit, dirty = code_version()
    assert isinstance(dirty, bool) and (commit == "" or len(commit) == 40)
    cfg = _cfg(manuscripts=["m/a.md"], out_dir=str(tmp_path))
    run = Run(cfg, run_dir=tmp_path / "r", client=FakeClient([]))
    assert [s.git_commit for s in run.manifest.sessions] == [commit]
    run._save_manifest()
    again = Run(cfg, run_dir=tmp_path / "r", client=FakeClient([]))
    assert len(again.manifest.sessions) == 1  # same code and tuning: no new session


def test_validators_off_accepts_the_first_parse(tmp_path: Path):
    from pydantic import BaseModel

    from mmf.llm.prompts import Prompt
    from mmf.llm.structured import GenerationFailedError, generate, validators_off

    class Out(BaseModel):
        n: int

    prompt = Prompt(name="p", system="s", user_template="u", sha256="0")
    never = [lambda o: ["always rejected"]]
    with pytest.raises(GenerationFailedError):
        generate(
            FakeClient(['{"n": 1}']),
            prompt,
            "go",
            Out,
            stage="t",
            seed=0,
            temperature=0,
            validators=never,
            max_retries=0,
        )
    with validators_off():
        obj, rec = generate(
            FakeClient(['{"n": 1}']),
            prompt,
            "go",
            Out,
            stage="t",
            seed=0,
            temperature=0,
            validators=never,
            max_retries=0,
        )
    assert obj.n == 1 and rec.attempts == 1
    cfg = _cfg(manuscripts=["m/a.md"], validators=False)
    assert cfg.b_crosscheck is False  # the cross-check is a validator too
    from mmf.pipeline import Run

    run = Run(cfg, run_dir=tmp_path / "r", client=FakeClient([]))
    assert run.manifest.validators is False
    run._save_manifest()
    with pytest.raises(ValueError, match="use a new run directory"):
        Run(_cfg(manuscripts=["m/a.md"]), run_dir=tmp_path / "r", client=FakeClient([]))


def test_config_extends_and_papers_only(tmp_path: Path):
    (tmp_path / "base.yaml").write_text("manuscripts: [p/a.md, p/b.md]\nn_gaps: 7\ncodebooks:\n  - {id: s, path: x}\n")
    (tmp_path / "one.yaml").write_text("extends: base.yaml\npapers_only: [b.md]\nn_gaps: 2\n")
    cfg = RunConfig.from_yaml(tmp_path / "one.yaml")
    assert cfg.n_gaps == 2 and [c.id for c in cfg.codebooks] == ["s"]
    assert cfg.papers(cfg.load_tuning())[0] == [Path("p/b.md")]
    (tmp_path / "bad.yaml").write_text("extends: base.yaml\npapers_only: [zzz.md]\n")
    bad = RunConfig.from_yaml(tmp_path / "bad.yaml")
    with pytest.raises(ValueError, match="not among the papers"):
        bad.papers(bad.load_tuning())
    (tmp_path / "loop.yaml").write_text("extends: loop.yaml\n")
    with pytest.raises(ValueError, match="forms a loop"):
        RunConfig.from_yaml(tmp_path / "loop.yaml")
    for name in ("pca_only", "bedsharing_only"):
        one = RunConfig.from_yaml(ROOT / "examples" / "suid" / f"config.{name}.yaml")
        assert len(one.papers(one.load_tuning())[0]) == 1 and len(one.codebooks) == 7


def test_b0_baseline_one_plain_prompt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import importlib.util
    import json

    spec = importlib.util.spec_from_file_location("baseline_b0", ROOT / "evaluation" / "baseline_b0.py")
    assert spec and spec.loader
    b0 = importlib.util.module_from_spec(spec)
    sys_modules = __import__("sys").modules
    sys_modules["baseline_b0"] = b0
    spec.loader.exec_module(b0)
    monkeypatch.chdir(ROOT)
    cfg = RunConfig.from_yaml("examples/minimal/config.yaml").model_copy(update={"cache_dir": tmp_path / "cache"})
    from mmf.schemas.dataset import Variable

    src = DataSource(
        id="cdc",
        title="t",
        document_path="p",
        document_sha256="0",
        variables=[Variable(name=f"V{i}", label="a label " * 5) for i in range(3000)],
    )
    gap = dict(
        rank=1,
        statement="s",
        design="d",
        rationale="r",
        prior_art="p",
        case_sources=["cdc"],
        reference_sources=[],
        denominator_sources=[],
        period_start=2015,
        period_end=2016,
        variables=["cdc:NOT_REAL"],
        cannot_establish="c",
    )
    client = FakeClient([json.dumps({"gaps": [gap]})])
    answer = b0.run_b0(cfg, {"cdc": src}, client, tmp_path / "b0_seed0")
    assert len(client.calls) == 1 and answer.gaps[0].variables == ["cdc:NOT_REAL"]  # nothing is checked: a baseline
    summary = json.loads((tmp_path / "b0_seed0" / "summary.json").read_text())
    assert summary["status"] == "finished" and summary["inputs"]["cdc"]["cut"] is True
    assert summary["inputs"]["cdc"]["variables_shown"] < 3000
    assert len(client.calls[0]) < cfg.num_ctx * 4
    assert json.loads((tmp_path / "b0_seed0" / "answer.json").read_text())["gaps"][0]["rank"] == 1
