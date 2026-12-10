# Contributing

Thanks for taking the time to improve `qr_revive`.

## Development setup

```bash
git clone <repository-url>
cd qr-revive
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
python -m pip install -e ".[dev]"
pre-commit install
```

## Checks

```bash
ruff check .
ruff format --check .
pytest -q
```

The slow end-to-end tests run by default; skip them with `-m "not slow"`.

## Benchmarks

```bash
python -m benchmarks.run --per-payload 1 --max-seconds 8 \
  --levels "2.4:0.4,2.0:0.5,1.7:0.45"
python -m benchmarks.ecc_sweep --levels "2.0:0.5,1.7:0.5"
python -m benchmarks.ablation --levels "2.4:0.4,2.0:0.5,1.7:0.5"
python scripts/plot_benchmarks.py
python scripts/summarize_benchmarks.py
python scripts/figure_pipeline.py
```

Results and degraded images are written to `benchmarks/out/` (git-ignored).
Reference CSVs used by the figures live in `docs/benchmarks/`. For algorithm
changes, include the command and before/after numbers in the pull request.

## Repository hygiene

- Never commit `.env`, `private/`, personal photos, recovered payloads, plans,
  meeting notes, certificates, or machine-specific paths.
- Put local-only material in `private/` (git-ignored) or outside the repository.
- Run `python scripts/check_repo_hygiene.py`. The same check runs in pre-commit
  and CI and rejects tracked `.env`/key/log/DB files, local user paths,
  phone/resident-number patterns and common cloud tokens.
- `.env.example` is the only tracked environment template. Copy it to `.env`
  for local values; `.env` itself is ignored.

## Pull requests

- Keep changes focused and include a regression test where practical.
- Update `CHANGELOG.md` for user-visible changes.
- Do not commit recovered photos, payloads, debug artifacts or local
  `allowlist.txt` files.
- For algorithm changes, include the benchmark command and before/after
  numbers in the pull request description.

## Code style

- Python 3.10+, type hints on public functions.
- `ruff` formatting and linting; no unused imports.
- Prefer small, composable modules over large utility files.
- Document the *why* of a non-obvious algorithm step, not the obvious *what*.
