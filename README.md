# FlightSweep

[![CI](https://github.com/ddfabbro/flight-sweep/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/ddfabbro/flight-sweep/actions/workflows/ci.yml?query=branch%3Amaster)

Find the cheapest flight for a flexible date range and see how much time off each trip needs.

## Run the desktop app

1. Download one file from [Releases](https://github.com/ddfabbro/flight-sweep/releases/latest).
2. Follow the instructions for your system. You don’t need to install Python or Node.js.

| System | Download | How to start |
| --- | --- | --- |
| Windows x64 | `…-windows-x86_64-Portable.exe` | Double-click the EXE. No installer or separate service folder is needed. Requires Microsoft Edge WebView2. |
| macOS Apple silicon | `…-macos-arm64.dmg` | Open the disk image, drag FlightSweep to Applications and launch it. |
| Linux x64 | `…-linux-x86_64.AppImage` | Make it executable with `chmod +x FlightSweep-*.AppImage` and run `./FlightSweep-*.AppImage`. Requires GTK 3 and WebKitGTK 4.1. |

The first launch unpacks the bundled runtime into your user cache. Later launches verify and reuse it. To update, close FlightSweep and replace the app with the new version. Your settings and fare cache are separate.

Builds are unsigned and macOS builds are not notarized. Your OS may restrict launching them. Each release includes `SHA256SUMS.txt`.

## Try a short search

1. Pick airports and a one-week date window. FlightSweep starts empty on first use and remembers your tabs on this device.
2. Set your weekends and public holidays in **Holiday calendar**.
3. Hover over the time estimate to check how many searches are needed.
4. Choose **Search flights**. Sort by **Price**, **Trip length**, **PTO required** or **PTO efficiency**.

FlightSweep uses an unofficial Google Flights integration. Results can be incomplete or temporarily blocked. Verify prices and times before booking.

## Developer quick start

Install [Git](https://git-scm.com/), [Node.js 24.24.0](https://nodejs.org/) and [uv 0.13.12](https://docs.astral.sh/uv/getting-started/installation/). Start in the repository root.

1. Install dependencies. uv manages Python 3.12.

   ```sh
   npm ci
   uv sync --locked
   ```

2. Run FlightSweep in your browser.

   ```sh
   npm run dev
   ```

   Open <http://127.0.0.1:8766/>. Your edits rebuild automatically, so just reload the page.

3. Run the offline tests. The first command downloads Chromium.

   ```sh
   npx playwright-core install chromium
   npm test
   ```

4. To check window or packaging changes, run the desktop app. This needs [Rust](https://rustup.rs/) and the [desktop build tools](docs/development.md#desktop-build-tools).

   ```sh
   npm run build
   uv run --locked python scripts/package.py --dev
   ```

5. Build a single download for your current platform.

   ```sh
   uv run --locked python scripts/package.py
   ```

   Find the EXE, DMG or AppImage in `dist/`. The build tests first launch, cache reuse and automatic repair in a temporary profile.

[Using FlightSweep](docs/guide.md) · [Development and releases](docs/development.md) · [Contributing](CONTRIBUTING.md)

## License

FlightSweep is licensed under [GPL-3.0-only](LICENSE). Third-party dependencies retain their own licenses.
