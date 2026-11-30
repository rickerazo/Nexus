# Rating the benchmark questions (for the two raters)

You are rating 27 research questions about sudden unexpected infant death. Some were written by MMF and some by
another system; the sheet hides which. Plan about 15 minutes per question (roughly 7 hours in all; split it over
several sittings).

The sheet also comes in two halves (14 and 13 questions, each with a similar mix of the two systems) in
`runs/biomni_20261118/rating_split/part1/` and `part2/`: two tasks of about 3.5 hours. Use those copies if you prefer;
the rules below are the same, and the blinding holds until both raters have finished both parts.

## Before you start: what not to open

Rate from two files only:
- `runs/biomni_20261118/rater_sheet.md`: the questions, to read;
- `runs/biomni_20261118/rater_sheet.csv`: the sheet, to fill in.

Do not open anything else in `runs/`, `blinding_key.csv`, `scores.csv`, `review_C_shortlist.md`,
`docs/reports/` or `docs/plans/2026-11-18-biomni-benchmark.md` until both raters have finished: they show which system wrote each question. If you are the second
rater, the investigator sends you the two files; please do not browse the repository first.

## For each question

1. Read the question, its sources, variables, rationale, prior art and what it cannot establish.
2. **Novelty search:** search PubMed for at most 10 minutes. Write every query you ran in `pubmed_queries`,
   separated by `;`.
3. Score five dimensions, whole numbers 1–5:

   | Dimension | 1 | 3 | 5 |
   |---|---|---|---|
   | Feasibility: can it be done with the variables as listed? | outcome or key exposure not identifiable | needs a defensible proxy | implementable as written |
   | Coherence: consistent with established findings and plausible? | contradicts findings or implausible | consistent, loosely argued | consistent and well argued |
   | Novelty: is the question open? | already answered | incremental | untested and informative |
   | Importance: would an answer change prevention or understanding? | trivial | useful | would change prevention or understanding |
   | Interpretability: is it clear what result would support or refute it? | unclear | clear with effort | fully explicit |

4. Add a short `comment` whenever you give a 1 or a 5.

Put your initials in `rater` on every row. Rate each question on its own; do not rank them against each other, and
do not discuss scores with the other rater until both sheets are done.

## When you finish

Save your sheet as `runs/biomni_20261118/ratings_<initials>.csv` (or send it to the investigator). The analysis
(means by system and dimension, agreement between the two raters, and the share of questions that pass every code
check and score at least 4 on novelty and importance from both raters) is run only after both sheets exist, and is
reported whatever it shows.

The full rubric is in [evaluation/rubric.md](../evaluation/rubric.md). Do not read the benchmark plan in
`docs/plans/` before rating either: its run log describes what each system's questions look like.
