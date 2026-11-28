# Contributing

- `main` changes through pull requests only: one topic per branch (`docs/…`, `research/…`, `patch/…`), squash-merged when
  CI is green and the maintainer has reviewed it.
- Every number in `docs/` comes from a summary JSON in `data/summaries/` made by a script in `tools/`. Update the JSON and the
  figure together with the text.
- Mark confidence: ● confirmed, ◐ likely, ○ candidate. Write negatives with their scope ("not observed in …").
- No raw logs, route or dongle IDs, VINs, coordinates or personal details. Run `python tools/check_privacy.py` before every
  commit; CI runs it too.
- Road test reports (`docs/06`) are the most valuable contribution: say which patches, which car variant (North American /
  Japanese-built, EPS firmware), and attach the summary JSON from `tools/lta_extra_stats.py`.
