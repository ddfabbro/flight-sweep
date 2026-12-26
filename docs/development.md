# Development

## Desktop build tools

Use Rust 1.94 or newer with Cargo and rustfmt. The first build compiles Tauri and can take several minutes. Release builds use link-time optimization with one codegen unit, which halves the shell but roughly doubles a cold release build. `package.py --dev` builds the debug profile and skips it.

- Windows requires [Visual Studio Build Tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/) with Desktop development with C++ and WebView2. Use the MSVC Rust toolchain.
- macOS requires Xcode command line tools. Run `xcode-select --install`.
- Linux needs WebKitGTK 4.1 and the packages below. On Ubuntu 24.04 install them before syncing with uv.

```sh
sudo apt-get update
sudo apt-get install -y build-essential pkg-config libwebkit2gtk-4.1-dev libayatana-appindicator3-dev librsvg2-dev squashfs-tools
```

For browser tests on a clean Linux runner use `npx playwright-core install --with-deps chromium`.

## Technology stack

| Layer | Tools |
| --- | --- |
| Interface | Svelte 5, JavaScript, CSS and Lucide icons, bundled with esbuild |
| Desktop | Tauri 2 and Rust with WebView2 on Windows, WKWebView on macOS and WebKitGTK on Linux |
| Local API | Python 3.12, FastAPI, Uvicorn and Pydantic |
| Flight data | flights (fli) for queries and fare matching, curl-cffi for HTTP, airportsdata for the airport catalog |
| Storage | SQLite for fares, webview local storage for the workspace, Tauri for window state |
| Distribution | Cargo builds the shell. PyInstaller bundles the Python service. |
| Tests | Python unittest, Node test runner, Playwright and Cargo tests |

## Regional behavior

Use `airportsdata` for cities, airport groups and country codes. Both calendars use the same locale helpers in `frontend/src/region.js`. Store dates as ISO calendar dates and weekdays as Sunday = 0 through Saturday = 6 regardless of display order. Device locale supplies the initial currency through Babel. Saved choices win.

Every release bundles the pinned IANA database from `tzdata`. Packaging opens every zone referenced by the IATA catalog from the bundled files. The test suite checks for named zone literals, airport shortcuts, fixed formatting locales and developer home paths in production code. Put region-specific examples under `tests/`.

## Fare lookups

The departure airport determines the Google Flights market for both legs and the offer link. Departures searched together share a country, so they share a market. The service rejects a search whose departures span countries. The chosen display currency is independent of that market.

For each uncached date pair, FlightSweep fetches outbound options and selects each eligible departure before requesting its returns. **Max price** (`max_price`) skips outbound flights priced over the limit. The service doesn't use fli's own price filter, because it would drop flights before the page is cached for other searches. Each price comes from the matching return option. Both legs must meet the duration limit.

With **Search airports together**, one request lists every selected departure and arrival airport, separated by commas in the job's `origin` and `destination`. The service sorts the codes so the cache key is stable, and each row records its actual airports. `plan.js` groups departures by the catalog's country and makes one request per group with every destination. Destinations don't affect the market. Routes where an airport appears on both sides are searched separately.

A quick scan sends `scan: true`, reads only the outbound page and keeps Google's round-trip "from" price with no return leg. The UI then runs full lookups for the cheapest scanned date pairs and replaces their estimates. Scans, price-capped and full lookups have separate cache keys and share the outbound page cache.

Each live grid has one in-memory fli transport for its date pairs and parallel workers. curl sessions are not thread-safe, so each worker thread in a grid keeps its own curl session. Tabs use separate transports. Sessions end on completion, stop or tab closure and expire after five idle minutes if cleanup is interrupted. All sessions share request spacing and cooldowns.

Keep an HTTP client whose DNS sockets use OS-assigned ports. A resolver that binds its own ports on all interfaces, such as the hickory resolver in primp, triggers the Windows Defender Firewall prompt for `flightsweep-api.exe` on every new build.

## Layout

| Path | Responsibility |
| --- | --- |
| frontend/src | Svelte UI, calendar planning, sorting and time estimates |
| frontend/build.js | Builds shared desktop and browser assets in build/ui |
| src-tauri | Native windows, single instance, IPC and sidecar lifecycle |
| src/flightsweep | FastAPI service, fare lookup and SQLite cache |
| scripts | Tests, packaging and version comparison |
| tests | Python tests and standalone Node and Playwright suites |
| assets | Application icon |

For day-to-day work run `npm run dev` and open http://127.0.0.1:8766/. It serves `build/ui` and the API from `scripts/browser.py`, rebuilds the UI with `frontend/build.js --watch` and restarts the API when Python files change. It keeps its fares in `dev-fares.sqlite3` beside the desktop cache. The dev build is not minified and has inline source maps, so run `npm run build` before packaging.

## Desktop lifecycle

Tauri embeds the Svelte UI. The Python service binds a random loopback port and passes a one-use launch handshake over stdout. Its API requires a fresh bearer token on every launch. Closing the parent pipe ends the service. The desktop opens Google Flights offers and the two project links in About in the default browser. The UI build generates offline build details and library notices. Packaging adds the target-specific Rust dependencies and writes the matching third-party notices to the runtime.

Use the browser server above for UI and API work. Only native changes need the desktop shell. For a native run use `uv run --locked python scripts/package.py --dev`. Run `cargo test --locked --manifest-path src-tauri/Cargo.toml --bin flightsweep-desktop` after generating build resources. The Python packaging script injects the application version from pyproject.toml. The unpublished shell crate uses a placeholder version.

Before release, check the final download on each target OS. On Windows move the app between two displays with different scaling, check taskbar placement, Snap Layouts, maximize, restore and F11 on each, and relaunch from a minimized state. Check that closing during a search prompts and that exiting leaves no service process.

## Portable builds

Run `uv run --locked python scripts/package.py` on the target operating system. The developer launcher uses an unpacked service. Release builds compress the runtime and embed a SHA-256 manifest. Windows includes the shell and loader in the portable launcher. On macOS and Linux the Tauri shell embeds the service directly.

| OS | Runtime location |
| --- | --- |
| Windows | `%LOCALAPPDATA%\FlightSweep\runtime` |
| macOS | `~/Library/Caches/FlightSweep/runtime` |
| Linux | `$XDG_CACHE_HOME/FlightSweep/runtime` or `~/.cache/FlightSweep/runtime` |

Each build uses a directory named for its version and manifest digest. Startup verifies files, permissions on Unix, and directory contents. A damaged runtime is rebuilt in a temporary directory before replacement. Launchers serialize extraction and skip obsolete versions that are still in use. To reset the runtime manually, close FlightSweep first and remove only the `runtime` directory. Keep the separate SQLite database and webview profile.

The service bundle excludes Rich. Only curl_cffi's command line and pydantic's debug printer use it, and it would pull in Pygments and Pillow. It also excludes setuptools, which cffi needs only to compile extensions. `scripts/hooks/hook-babel.py` keeps only the Babel data the service can read. Check that a dependency update does not bring them back.

Packaging writes the airport catalog to `build/airports.json` and bundles it in place of `airportsdata`, so the service skips the airport tables at launch. Development runs build the catalog from `airportsdata` in `src/flightsweep/catalog.py`.

The packaging checks launch each artifact three times with a temporary cache. They verify first launch, reuse without rewriting the service, and recovery from a same-size modification. macOS checks the mounted disk image. Linux runs the AppImage with `--appimage-extract-and-run` for CI without FUSE. The Linux builder downloads the dated AppImage type 2 runtime pinned by SHA-256 in `scripts/package.py`.

## Dependency updates

- Use Node 24.24.0 with npm 11.21.3 and uv 0.13.12, matching CI. Keep direct versions exact and commit manifests with their lockfiles.
- Use `npm ci` and `uv sync --locked` for clean installs. npm lifecycle scripts are disabled. Python source builds can still run build hooks.
- For upgrades, edit the pins, regenerate the affected lock with `npm install --package-lock-only` or `uv lock`, and review transitive changes.
- Dependabot checks Cargo, npm, uv and Actions weekly. Routine updates wait eight days. Security PRs can appear sooner. CI checks all locked artifacts and action releases against the same eight-day threshold. Re-run the check after the interval. An urgent exception needs an explicit policy review.
- Pin external actions to a full commit SHA followed by the release tag in a comment. Local reusable workflows use repository paths.
- Run `python scripts/check_dependencies.py` with Python 3.12 and an authenticated GitHub CLI. The check reads crates.io, PyPI, npm and GitHub metadata. Registry outages fail the check. The application test suite remains offline.
- This check covers locked dependencies and external actions. OS packages, transitive build tools and the browser downloaded for testing have separate distribution channels.

## Release process

1. Set the GitHub default branch to `master`. Enable GitHub Actions and allow the release job to write repository contents.
2. Update `[project].version` in `pyproject.toml`, for example from `0.1.0` to `0.1.1`. Run `uv lock` and commit the manifest and lockfile together.
3. Merge to `master`. CI runs the offline checks. A version increase also builds and smoke-tests Windows, macOS and Linux packages.
4. The publish job creates a release such as `v0.1.1` at the tested commit, with the portable EXE, DMG, AppImage and SHA-256 checksums. Source is available from that tag.

Merging the first manifest into the README-only branch publishes its version. Creating a branch or merging an unchanged version does not publish. Version decreases and malformed versions fail the comparison. Keep the release tag unused until publishing. The package names include version, operating system and architecture.

Windows signing and Apple Developer ID signing and notarization are not configured. The macOS build uses an ad hoc signature. Validate the downloaded archives on each target platform before recommending them to users.
