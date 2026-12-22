import { build } from "esbuild";
import { compile } from "svelte/compiler";
import fs from "node:fs";
await build({
  stdin: {
    contents:
      "import {mount} from 'svelte'; import App from './App.svelte';mount(App,{target:document.body})",
    resolveDir: import.meta.dirname + "/src",
  },
  bundle: true,
  conditions: ["browser", "svelte"],
  minify: true,
  outfile: "build/ui/app.js",
  plugins: [
    {
      name: "svelte",
      setup(b) {
        b.onLoad({ filter: /\.svelte$/ }, ({ path }) => ({
          contents: compile(fs.readFileSync(path, "utf8"), { filename: path }).js.code,
        }));
      },
    },
  ],
});
fs.copyFileSync("assets/FlightSweep.svg", "build/ui/mark.svg");
fs.copyFileSync("frontend/splash.html", "build/ui/splash.html");
fs.copyFileSync("frontend/src/style.css", "build/ui/app.css");
fs.writeFileSync(
  "build/ui/index.html",
  `<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>FlightSweep</title><link rel="icon" type="image/svg+xml" href="mark.svg"><link rel="stylesheet" href="app.css">
<body><script src="app.js"></script></body></html>`,
);
