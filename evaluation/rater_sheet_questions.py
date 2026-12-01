"""Turn a blinded rater sheet (rater_sheet.md) into the question list `mmf litcheck` reads.

    uv run python evaluation/rater_sheet_questions.py runs/biomni_20261118/rater_sheet.md > questions.json

Each `## <code>` section becomes {id, statement, rationale}. Only the sheet is read (never the blinding key), so
the check treats every arm the same.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path


def parse(text: str) -> list[dict[str, str]]:
    out = []
    for block in re.split(r"(?m)^## ", text)[1:]:
        code, _, body = block.partition("\n")
        fields = dict(re.findall(r"(?m)^- \*\*(.+?):\*\* ?(.*)$", body))
        out.append(
            {
                "id": code.strip(),
                "statement": fields.get("Question", "").strip(),
                "rationale": fields.get("Rationale", "").strip(),
            }
        )
    return out


if __name__ == "__main__":
    print(json.dumps(parse(Path(sys.argv[1]).read_text()), indent=1))
