import { context } from "esbuild";
import { compile } from "svelte/compiler";
import fs from "node:fs";

// `--watch` keeps rebuilding build/ui for `npm run dev`. Reload the browser to see changes.
const watch = process.argv.includes("--watch");
const copies = {
  "assets/FlightSweep.svg": "build/ui/mark.svg",
  "frontend/splash.html": "build/ui/splash.html",
  "frontend/src/style.css": "build/ui/app.css",
};
fs.mkdirSync("build/ui", { recursive: true });

const ctx = await context({
  stdin: {
    contents:
      "import {mount} from 'svelte'; import App from './App.svelte';mount(App,{target:document.body})",
    resolveDir: import.meta.dirname + "/src",
  },
  bundle: true,
  conditions: ["browser", "svelte"],
  minify: !watch,
  sourcemap: watch && "inline",
  logLevel: watch ? "info" : "warning",
  outfile: "build/ui/app.js",
  plugins: [
    {
      name: "svelte",
      setup(b) {
        b.onLoad({ filter: /\.svelte$/ }, ({ path }) => {
          try {
            const code = compile(fs.readFileSync(path, "utf8"), { filename: path }).js.code;
            return { contents: code, watchFiles: [path] };
          } catch (e) {
            const { line, column } = e.start ?? {};
            const location = line ? { file: path, line, column } : { file: path };
            return { errors: [{ text: e.message, location }], watchFiles: [path] };
          }
        });
      },
    },
  ],
});

const copy = (from) => fs.copyFileSync(from, copies[from]);
if (watch) {
  // scripts/dev.py holds stdin open. EOF means the launcher exited, even after a crash.
  process.stdin.on("end", () => process.exit()).resume();
  await ctx.watch();
  for (const from of Object.keys(copies)) {
    copy(from);
    fs.watchFile(from, { interval: 300 }, () => {
      copy(from);
      console.log(`Copied ${from}`);
    });
  }
} else {
  await ctx.rebuild();
  await ctx.dispose();
  for (const from of Object.keys(copies)) copy(from);
}
fs.writeFileSync(
  "build/ui/index.html",
  `<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>FlightSweep</title><link rel="icon" type="image/svg+xml" href="mark.svg"><link rel="stylesheet" href="app.css">
<body><script src="app.js"></script></body></html>`,
);
