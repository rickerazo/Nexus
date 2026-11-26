"""`mmf` command line."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Annotated

import typer

from mmf.config import RunConfig, Settings

app = typer.Typer(
    help="Manuscript-to-Model Framework (MMF): from papers and data dictionaries to study designs.",
    no_args_is_help=True,
)


@app.callback()
def _setup(verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False) -> None:
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO, format="%(levelname)s %(name)s: %(message)s")


@app.command()
def init(project: Path) -> None:
    """Start a project: a tuning folder (goals, assumptions, designs, examples, checks, papers) and a config."""
    from mmf.tuning import init_project

    try:
        init_project(project)
    except FileExistsError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(code=1) from None
    typer.echo(
        f"Created {project}/config.yaml and {project}/tuning/.\n"
        f"1. Put your papers in {project}/tuning/papers/ground_truth/ (established findings) and "
        f"{project}/tuning/papers/future_directions/ (open questions to pursue).\n"
        f"2. Edit {project}/tuning/ (start with README.md) and the codebooks and their roles in "
        f"{project}/config.yaml.\n"
        f"3. Check what the model will see: mmf prompts {project}/config.yaml --out {project}/prompts\n"
        f"4. Run: mmf run {project}/config.yaml"
    )


@app.command()
def prompts(
    config: Path,
    out: Annotated[Path, typer.Option(help="Directory for the filled-in prompts.")] = Path("prompts_preview"),
) -> None:
    """Write every prompt as the model will see it with this config's tuning (per-call inputs stay as $names)."""
    from mmf.llm.prompts import PRIMER, PROMPT_DIR, fill_slots
    from mmf.tuning import activated

    cfg = RunConfig.from_yaml(config)
    tuning = cfg.load_tuning()
    _, fd = cfg.papers(tuning)
    out.mkdir(parents=True, exist_ok=True)
    with activated(tuning, bool(fd)):
        primer = fill_slots((PROMPT_DIR / f"{PRIMER}.md").read_text(encoding="utf-8"))
        for f in sorted(PROMPT_DIR.iterdir(), key=lambda p: p.name):
            if not f.name.endswith(".md"):
                continue
            text = fill_slots(f.read_text(encoding="utf-8"))
            if "## system" not in text and f.name != f"{PRIMER}.md":
                text = f"## system (the scientific primer)\n{primer}\n{text}"
            (out / f.name).write_text(text, encoding="utf-8")
    typer.echo(
        f"wrote the prompts filled from {tuning.source} to {out}/ ($source_roles is the role table of the config)"
    )


@app.command()
def ingest(
    path: Path,
    source_id: Annotated[str, typer.Option("--id", help="Slug used as source_id.")],
    out: Annotated[Path, typer.Option(help="Output directory.")] = Path("sources"),
    no_llm: Annotated[bool, typer.Option(help="Deterministic pass only.")] = False,
    model: str = "qwen2.5:14b",
    backend: str = "ollama",
) -> None:
    """Parse one codebook into a DataSource JSON."""
    from mmf.ingest.codebook import build_datasource
    from mmf.ingest.pdf import load_document
    from mmf.llm.structured import make_client

    s = Settings()
    client = None if no_llm else make_client(backend, model, ollama_host=s.ollama_host, num_ctx=32768)
    doc = load_document(path)
    ds, rejected, _ = build_datasource(doc, source_id, client, log_dir=out / "llm_log")
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{source_id}.json").write_text(ds.model_dump_json(indent=2))
    typer.echo(
        f"{source_id}: {len(ds.variables)} variables accepted, {len(rejected)} LLM proposals rejected -> {out / (source_id + '.json')}"
    )


@app.command()
def run(
    config: Path,
    run_dir: Annotated[Path | None, typer.Option(help="Resume/continue an existing run directory.")] = None,
    keep_sources: Annotated[
        bool,
        typer.Option(
            help="Keep the data dictionaries as this run directory parsed them, even if the parser has changed "
            "since, so the reviewed B and everything after it stay valid."
        ),
    ] = False,
) -> None:
    """Execute the pipeline A→E. It stops at the review checkpoints: B (schema map), then the C shortlist (tick your
    gaps), or C (gaps) with `c_mode: legacy`."""
    from mmf.llm.structured import StageInputError
    from mmf.pipeline import ReviewPending, Run

    cfg = RunConfig.from_yaml(config)
    r = Run(cfg, run_dir=run_dir, keep_sources=keep_sources)
    try:
        report = r.run()
    except ReviewPending as e:
        typer.echo(str(e))
        typer.echo(f"Resume with: mmf run {config} --run-dir {r.run_dir}")
        raise typer.Exit(code=2) from None
    except StageInputError as e:
        typer.echo(f"Stopped: {e}", err=True)
        raise typer.Exit(code=1) from None
    typer.echo(f"Report: {report}")


@app.command()
def ideate(
    config: Path,
    run_dir: Annotated[Path, typer.Option(help="Existing run directory with B approved.")],
    keep_sources: Annotated[bool, typer.Option(help="As for `mmf run`.")] = False,
) -> None:
    """Run only C0-C5 on an existing run whose B is approved: inventory, ideas, dedupe, grounding, scoring, shortlist.

    Writes C_shortlist.json and review_C_shortlist.md. `mmf run` does the same and continues to D and E once the
    shortlist is approved (unless the config sets `c_mode: legacy`)."""
    from mmf.pipeline import ReviewPending, Run

    r = Run(RunConfig.from_yaml(config), run_dir=run_dir, keep_sources=keep_sources)
    try:
        out = r.ideate()
    except ReviewPending as e:
        typer.echo(str(e))
        raise typer.Exit(code=2) from None
    typer.echo(f"Shortlist for review: {out}")


@app.command()
def approve(
    run_dir: Path,
    stage: Annotated[str, typer.Argument(help="B, C, C_shortlist, or 'next' for the review that is waiting.")] = "next",
    pick_top: Annotated[
        int, typer.Option(help="C_shortlist only: tick the first N gaps if none is ticked (unattended runs).")
    ] = 0,
) -> None:
    """Mark a review checkpoint as approved (after you have checked/edited the stage JSON, or ticked your gaps in
    review_C_shortlist.md)."""
    from mmf.pipeline import approve as _approve

    try:
        stage = _approve(run_dir, stage, pick_top)
    except (ValueError, FileNotFoundError) as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(code=1) from None
    typer.echo(f"approved stage {stage} in {run_dir}")


@app.command()
def manifest(paths: list[Path], out: Path = Path("manifest.json")) -> None:
    """Record sha256 of input documents."""
    from mmf.pipeline import manifest_for_paths

    out.write_text(json.dumps(manifest_for_paths(paths), indent=2) + "\n")
    typer.echo(f"wrote {out}")


if __name__ == "__main__":
    app()
