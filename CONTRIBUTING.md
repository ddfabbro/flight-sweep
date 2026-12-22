# Contributing

1. Follow the [developer quick start](README.md#developer-quick-start).
2. Use a topic branch and keep changes focused. Add a regression test for a bug fix.
3. Run the checks below before opening a pull request against `master`.

```sh
cargo fmt --manifest-path src-tauri/Cargo.toml
npm run format
npm run build
npm test
uv run ruff format src scripts tests
uv run ruff check src scripts tests
```

Use simulated fares in tests. Keep personal search data, caches and generated builds out of Git. Include screenshots for visible changes. Leave the version unchanged unless preparing a release.
