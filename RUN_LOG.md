# Run log

Test history for the process book. Model: `claude-haiku-5-5` at high effort, priced at $0.10 per million input tokens and $0.50 per million output tokens (Anthropic list price, rising to $0.50 / $2.50 above 100k input tokens).

## 2026-12-06: build and mock tests

- `python3 harness.py --mock` (reference scorer in place of the model): every measure passes, with and without `--prefilter`. This checks the plumbing and the answer key, not the model.
- Web interface checked in mock mode: review panel, match, cards, sliders, select, reject and re-rank, business case calculator, the `T-204` no-match banner and the `T-205` needs-info question.
- Fixed while building the data: S-029 tied S-001 at the top of T-201 and won on the tie-break, which made the expected order unstable. S-029's start-up data was made slower.

## Live tests

Not run yet: waiting for the new API key.
