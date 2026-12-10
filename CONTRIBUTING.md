# Contributing

- `main` changes through pull requests only: one topic per branch (`docs/…`, `research/…`, `patch/…`), squash-merged when
  CI is green and the maintainer has reviewed it.
- Keep docs and patches grouped by topic under `docs/<topic>/` and `patches/<topic>/`, and update the topic index,
  [`docs/README.md`](docs/README.md), [`patches/README.md`](patches/README.md), [`tools/README.md`](tools/README.md) and
  [`data/README.md`](data/README.md) when adding files.
- Every number in `docs/` comes from a summary JSON in `data/summaries/` made by a script in `tools/`. Update the JSON and
  the figure together with the text.
- Mark confidence: ● confirmed, ◐ likely, ○ candidate. Write negatives with their scope ("not observed in …").
- No raw logs, route or dongle IDs, VINs, coordinates or personal details. Run `python tools/check_privacy.py` and
  `python tools/check_links.py` before every commit; CI runs both.
- Road test reports ([road test plan](docs/lta/road_test_plan.md)) are the most valuable contribution: say which patches,
  which car variant (North American / Japanese-built, EPS firmware), and attach the summary JSON from
  `tools/lta_extra_stats.py`.
