"""Record the cassette that `test_pipeline_ideate_replay` replays: a live run of examples/minimal through
A, B, C0-C5, the picks, D and E on the local model.

    uv run python tests/integration/record_cassette.py        # needs `ollama serve` and the config's model

It uses the same keyword embedder as the test, so deduplication, variable search and the shortlist come out the
same on replay. Re-record whenever a change alters which calls the pipeline makes or their order (new stages,
different designs, a different example); prompt wording alone does not need it. Commit the new cassette.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tests.unit.test_crosscheck import KeywordEmbedder  # noqa: E402

from mmf.config import RunConfig  # noqa: E402
from mmf.pipeline import ReviewPending, Run, approve  # noqa: E402

CONFIG = ROOT / "examples" / "minimal" / "config.yaml"
CASSETTE = ROOT / "tests" / "fixtures" / "cassettes" / "ideate"


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        cfg = RunConfig.from_yaml(CONFIG).model_copy(update={"out_dir": Path(tmp), "cache_dir": Path(tmp) / "cache"})
        run_dir = Path(tmp) / "run"
        for _ in range(4):
            try:
                report = Run(cfg, run_dir=run_dir, embedder=KeywordEmbedder()).run()
                break
            except ReviewPending as e:
                print(f"approving {approve(run_dir, e.stage, pick_top=1)}")
        else:
            raise SystemExit("the run kept stopping for review")
        if CASSETTE.exists():
            shutil.rmtree(CASSETTE)
        shutil.copytree(run_dir / "llm_log", CASSETTE)
        print(f"{report.name} written; {len(list(CASSETTE.glob('*.json')))} calls recorded in {CASSETTE}")


if __name__ == "__main__":
    main()
