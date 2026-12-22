# Working on FlightSweep

FlightSweep uses Tauri to host Svelte and manage a local Python service. Read [CONTRIBUTING.md](CONTRIBUTING.md) and the [development guide](docs/development.md) for setup, packaging and release details.

## Where to make changes

- Edit Svelte components and styles under `frontend/src/`. Tauri and browser tests use the same generated files in `build/ui/`.
- Keep date calculations and eligibility rules in `plan.js`. The preview and actual search should use the same plan. A round trip includes both travel dates.
- Keep provider requests and pacing in `src/flightsweep/server.py`, SQLite storage in `cache.py`, the Python service in `desktop.py` and native window behavior in `src-tauri/src/`.
- Use `tests/ui/` for Node and Playwright coverage and `tests/test_*.py` for Python tests. Use synthetic fares and an isolated cache. The test suite runs without contacting Google.

## Local checks

Follow the [README](README.md#developer-quick-start) to install dependencies and Chromium. From the repository root, run the following before submitting changes.

```sh
uv run --locked ruff check src scripts tests
uv run --locked ruff format --check src scripts tests
npm run lint
npm run build
npm test
```

Rebuild the UI after editing Svelte. For desktop changes, run `uv run --no-sync python scripts/package.py` on the target OS after syncing the locked dependencies. The script checks startup, runtime reuse and repair. Run `cargo test --locked --manifest-path src-tauri/Cargo.toml --bin flightsweep-desktop` after generating the icons.

## Portability

- Keep demo airports, dates, time zones and developer paths in fixtures or examples. Derive runtime behavior from user choices, device settings and airport metadata.
- Keep OS checks at native integration boundaries. Explain the platform requirement and test the common behavior across targets.
- When changing dates, prices, location data or packaging, run the regional tests in `npm test` and check the artifact on each available target. Report untested platforms.

## Project conventions

- Keep first launch empty. Restore local forms and eligible cached fares without starting a new provider search.
- Respect provider cooldowns and cancellation. Keep raw responses, user workspaces, caches and build artifacts out of commits.
- Use exact dependency pins, review lockfile changes and follow the eight-day release-age policy in the development guide. Pin external GitHub Actions to full commit SHAs.
- Target `master` through a squash PR. Change the version in `pyproject.toml` only when preparing a release.
