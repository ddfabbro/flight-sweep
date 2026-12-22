<script>
  import Mark from "./Mark.svelte";
  import X from "@lucide/svelte/icons/x";
  import Copy from "@lucide/svelte/icons/copy";
  import External from "@lucide/svelte/icons/external-link";
  import Left from "@lucide/svelte/icons/arrow-left";
  import Right from "@lucide/svelte/icons/chevron-right";
  import { tick } from "svelte";

  export let version = "";
  let dialog, info, pending, libraries, search, libraryButton;
  let error = "",
    libraryError = false,
    query = "",
    browsing = false,
    copyStatus = "";
  const repo = "https://github.com/ddfabbro/flight-sweep";
  const groups = {
    Interface: "Interface",
    Runtime: "Runtime and storage",
    Python: "Python packages",
    Rust: "Desktop and Rust",
  };
  const purpose = {
    svelte: "User interface",
    "@lucide/svelte": "Icons",
    tauri: "Desktop window",
    flights: "Flight searches",
    fastapi: "Local API",
    uvicorn: "Local server",
    curl_cffi: "HTTP requests",
    airportsdata: "Airport catalog",
    SQLite: "Fare cache",
    tzdata: "Time zones",
    babel: "Regional formatting",
    Python: "Local service",
  };

  async function read(name) {
    const response = await fetch(name);
    if (!response.ok) throw Error();
    return response.json();
  }

  export function load() {
    if (pending || info) return;
    error = "";
    pending = read("about.json")
      .then((data) => {
        info = data;
        version = data.version;
      })
      .catch(() => {
        error = "Build information is unavailable.";
      })
      .finally(() => (pending = null));
  }
  export function show() {
    load();
    browsing = false;
    copyStatus = "";
    dialog.showModal();
    dialog.scrollTop = 0;
  }
  async function browse() {
    query = "";
    browsing = true;
    libraryError = false;
    await tick();
    dialog.scrollTop = 0;
    search?.focus();
    if (!libraries) {
      try {
        libraries = await read("libraries.json");
      } catch {
        libraryError = true;
      }
    }
  }
  async function overview() {
    browsing = false;
    libraryError = false;
    await tick();
    libraryButton?.focus();
  }
  $: built = info ? new Date(info.built).toLocaleString() : "";
  $: system = info
    ? [
        "FlightSweep " + version,
        info.platform,
        "Built " + info.built,
        "Commit " + (info.commit || "unavailable"),
        navigator.userAgent,
      ].join("\n")
    : "";
  async function copy() {
    try {
      await navigator.clipboard.writeText(system);
      copyStatus = "Copied";
    } catch {
      copyStatus = "Select and copy the information below.";
    }
  }
  $: term = query.trim().toLowerCase();
  $: matches = libraries?.filter((item) =>
    [item.name, item.version, item.license, purpose[item.name], groups[item.group]]
      .join(" ")
      .toLowerCase()
      .includes(term),
  );
</script>

<dialog
  class="about"
  bind:this={dialog}
  aria-labelledby="aboutTitle"
  onclose={() => {
    browsing = false;
    error = "";
  }}
>
  <div class="aboutHeading">
    {#if browsing}<button aria-label="Back to About" onclick={overview}><Left /></button>{/if}
    <h3 id="aboutTitle">{browsing ? "Open-source libraries" : "About FlightSweep"}</h3>
    <button aria-label="Close About" onclick={() => dialog.close()}><X /></button>
  </div>
  {#if browsing}
    <p class="libraryNote">Includes components used to build and run FlightSweep.</p>
    <input
      type="search"
      aria-label="Search libraries"
      placeholder="Search by library, version or license"
      bind:this={search}
      bind:value={query}
    />
    <div class="libraryList">
      {#if libraryError}<p role="alert">Could not load the bundled library notices.</p>
      {:else if !libraries}<p>Loading notices…</p>
      {:else if !matches.length}<p>No matching libraries.</p>
      {:else}
        {#each Object.entries(groups) as [key, label]}
          {@const rows = matches.filter((item) => item.group === key)}
          {#if rows.length}
            <h4>{label} · {rows.length}</h4>
            {#each rows as item (item)}
              <details>
                <summary>
                  {item.name} <small>{item.version}</small>
                  {#if item.license}<span>{item.license}</span>{/if}
                </summary>
                {#if purpose[item.name]}<p>{purpose[item.name]}</p>{/if}
                <pre>{item.text || item.license || "No notice supplied by this package."}</pre>
              </details>
            {/each}
          {/if}
        {/each}
      {/if}
    </div>
  {:else if error}<p role="alert">{error}</p>
  {:else if info}
    <div class="aboutBrand">
      <Mark />
      <div>
        <b>FlightSweep</b>
        <p>Version {version} · {info.platform}</p>
      </div>
    </div>
    <dl>
      <dt>Built</dt>
      <dd>{built}</dd>
      <dt>Git commit</dt>
      <dd>{info.commit || "Unavailable"}</dd>
      <dt>License</dt>
      <dd>{info.license}</dd>
    </dl>
    <details class="changes">
      <summary>What’s new</summary>
      {#each info.changes.split("\n") as line}
        {#if line.startsWith("## ")}<h4>{line.slice(3)}</h4>
        {:else if line && !line.startsWith("# ")}<p>{line.replace(/^- /, "• ")}</p>{/if}
      {/each}
    </details>
    <button class="aboutRow" bind:this={libraryButton} onclick={browse}>
      Open-source libraries <Right />
    </button>
    <a class="aboutRow" href={repo} target="_blank" rel="noopener noreferrer">
      GitHub repository <External />
    </a>
    <a class="aboutRow" href={repo + "/issues/new"} target="_blank" rel="noopener noreferrer">
      Report an issue <External />
    </a>
    <button class="copyInfo" onclick={copy}><Copy />Copy system information</button>
    {#if copyStatus}<p role="status">{copyStatus}</p>
      {#if copyStatus !== "Copied"}<pre>{system}</pre>{/if}
    {/if}
  {:else}<p>Loading build information…</p>{/if}
</dialog>
