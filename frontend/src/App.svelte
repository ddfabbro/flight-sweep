<script>
  import { airportItems } from "./airports.js";
  import { region } from "./region.js";
  import SettingNumber from "./SettingNumber.svelte";
  import Gauge from "@lucide/svelte/icons/gauge";
  import Database from "@lucide/svelte/icons/database";
  import Bell from "@lucide/svelte/icons/bell";
  import Reset from "@lucide/svelte/icons/rotate-ccw";
  import Info from "@lucide/svelte/icons/info";
  import Down from "@lucide/svelte/icons/chevron-down";
  import About from "./About.svelte";
  import SearchPane from "./SearchPane.svelte";
  import { onMount, tick } from "svelte";
  import PanelLeft from "@lucide/svelte/icons/panel-left";
  import Plus from "@lucide/svelte/icons/plus";
  import Choice from "./Choice.svelte";
  import Mark from "./Mark.svelte";
  import Moon from "@lucide/svelte/icons/moon";
  import Sun from "@lucide/svelte/icons/sun";

  import WindowControls from "./WindowControls.svelte";

  import { api, command, desktop, customFrame, taskbar } from "./desktop.js";
  let width = window.innerWidth,
    collapsed = false,
    drawer = false;
  const defaultWidth = 226,
    minWidth = 180,
    maxWidth = 420;
  let preferredWidth = defaultWidth,
    resizeOffset = null;
  try {
    const saved = Number(localStorage.getItem("sweep.sidebarWidth"));
    if (saved >= minWidth && saved <= maxWidth) preferredWidth = saved;
  } catch {}
  $: narrow = width < 960;
  // Leave space for the search form, or a dismissal area beside the overlay.
  $: limit = Math.max(minWidth, Math.min(maxWidth, width - (narrow ? 48 : 734)));
  $: sidebarWidth = Math.min(preferredWidth, limit);

  function rememberWidth() {
    try {
      localStorage.setItem("sweep.sidebarWidth", String(preferredWidth));
    } catch {}
  }
  function startResize(event) {
    if (event.button !== 0 || !event.isPrimary) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    resizeOffset = event.clientX - sidebarWidth;
  }
  function resize(event) {
    if (resizeOffset === null || !event.currentTarget.hasPointerCapture(event.pointerId)) return;
    preferredWidth = Math.max(minWidth, Math.min(limit, Math.round(event.clientX - resizeOffset)));
  }
  // Save on pointerup, which runs before a quick reload. lostpointercapture can arrive later
  // and also covers a cancelled drag.
  function finishResize() {
    if (resizeOffset === null) return;
    resizeOffset = null;
    rememberWidth();
  }
  function resetWidth() {
    preferredWidth = defaultWidth;
    rememberWidth();
  }
  function resizeKeys(event) {
    const step = event.shiftKey ? 40 : 10;
    switch (event.key) {
      case "ArrowLeft":
        preferredWidth = Math.max(minWidth, sidebarWidth - step);
        break;
      case "ArrowRight":
        preferredWidth = Math.min(limit, sidebarWidth + step);
        break;
      case "Home":
        preferredWidth = minWidth;
        break;
      case "End":
        preferredWidth = limit;
        break;
      default:
        return;
    }
    event.preventDefault();
    rememberWidth();
  }
  $: sidebar = narrow ? drawer : !collapsed;
  $: if (!narrow) drawer = false;
  function toggleSidebar() {
    const opening = !sidebar;
    if (narrow) drawer = !drawer;
    else collapsed = !collapsed;
    if (opening) activate(index);
  }
  let titlebar,
    fullscreen = false,
    inactive = false,
    dragging,
    zoom = 1;
  let notify = false,
    draftNotify = false;
  let quitDialog,
    pendingTab = null;
  $: progress = taskbar(tabs);
  $: if (desktop) command("progress", progress);
  function completed(title) {
    if (notify && desktop) command("notify", title);
  }
  function askClose(i = null) {
    if (quitDialog.open) return;
    if (i === null ? tabs.some((t) => t.running) : tabs[i]?.running) {
      pendingTab = i;
      quitDialog.showModal();
    } else if (i === null) command("quit");
    else closeTab(i);
  }
  function confirmClose() {
    quitDialog.close();
    if (pendingTab === null) command("quit");
    else closeTab(pendingTab);
  }
  function openSettings() {
    cacheNote = "";
    draft = { ...settings };
    draftRefresh = tabs[index].refresh;
    draftNotify = notify;
    about.load();
    prefs.showModal();
    settingsBody.scrollTop = 0;
  }
  async function toggleScreen() {
    fullscreen = await command("fullscreen");
  }
  function keyboard(e) {
    if (e.defaultPrevented || e.isComposing) return;
    if (e.key === "F11" && desktop) {
      e.preventDefault();
      if (!e.repeat) toggleScreen();
      return;
    }
    if (document.querySelector("dialog[open]")) return;
    if (
      e.key === "Escape" &&
      fullscreen &&
      !document.querySelector(".popup,[aria-expanded=true][aria-haspopup]")
    ) {
      e.preventDefault();
      e.stopImmediatePropagation();
      toggleScreen();
      return;
    }
    if (!ready || !desktop || !(e.ctrlKey || e.metaKey) || e.altKey) return;
    const key = e.key.toLowerCase();
    if (!["t", "w", "tab", ",", "=", "+", "-", "0"].includes(key) && !/^[1-9]$/.test(key)) return;
    e.preventDefault();
    if (e.repeat && !["=", "+", "-", "tab"].includes(key)) return;
    if (key === "t") addTab();
    else if (key === "w") askClose(tabs.length > 1 ? index : null);
    else if (key === "tab") activate((index + (e.shiftKey ? -1 : 1) + tabs.length) % tabs.length);
    else if (key === ",") openSettings();
    else if (["=", "+", "-", "0"].includes(key)) {
      zoom = key === "0" ? 1 : Math.max(0.7, Math.min(1.8, zoom + (key === "-" ? -0.1 : 0.1)));
      command("zoom", zoom);
    } else if (key === "9") activate(tabs.length - 1);
    else if (+key <= tabs.length) activate(+key - 1);
  }
  function reorder(i) {
    const from = tabs.findIndex((t) => t.id === dragging);
    if (from < 0 || from === i) return;
    const selected = tabs[index];
    const moved = [...tabs];
    moved.splice(i, 0, ...moved.splice(from, 1));
    tabs = moved;
    activate(tabs.indexOf(selected));
  }
  onMount(() => {
    const dismiss = (event) => {
      if (
        drawer &&
        event.key === "Escape" &&
        !event.defaultPrevented &&
        !document.querySelector("dialog[open],.popup")
      )
        drawer = false;
    };
    window.addEventListener("keydown", dismiss);
    if (!desktop) return () => window.removeEventListener("keydown", dismiss);
    command("is_fullscreen").then((value) => (fullscreen = value));
    const requestClose = () => askClose();
    const caption = (event) => {
      if (!customFrame || !event.target.closest(".drag,header h1")) return;
      if (event.type === "contextmenu") {
        event.preventDefault();
        command("menu");
      } else if (event.button === 0) command(event.detail === 2 ? "toggle" : "drag");
    };
    window.addEventListener("keydown", keyboard, true);
    window.addEventListener("desktop-close", requestClose);
    titlebar.addEventListener("mousedown", caption);
    titlebar.addEventListener("contextmenu", caption);
    titlebar.focus({ preventScroll: true });
    return () => {
      window.removeEventListener("keydown", dismiss);
      window.removeEventListener("keydown", keyboard, true);
      window.removeEventListener("desktop-close", requestClose);
      titlebar.removeEventListener("mousedown", caption);
      titlebar.removeEventListener("contextmenu", caption);
    };
  });
  let cacheVersion = 0;
  const cacheUpdated = () => cacheVersion++;
  let dark = false,
    cacheNote = "";
  $: document.documentElement.classList.toggle("dark", dark);
  async function clearCache() {
    try {
      const response = await api("/cached", { method: "DELETE" });
      if (!response.ok) throw Error();
      cacheUpdated();
      cacheNote = "Cached fares cleared.";
    } catch {
      cacheNote = "Could not clear cached fares.";
    }
  }
  import Gear from "@lucide/svelte/icons/settings";

  import X from "@lucide/svelte/icons/x";
  const defaults = {
    delay: 2,
    workers: 1,
    timeout: 60,
    retention: 6,
    return_limit: 0,
    combine: true,
    scan_top: 0,
  };
  // Round trips can pair returns with only the cheapest outbound flights. 0 pairs every flight.
  const returnLimits = [0, 10, 5, 3];
  // A quick scan prices every date pair from its outbound page, then checks returns for the
  // cheapest date pairs only. 0 checks every date pair in full.
  const scanTops = [0, 50, 20, 10];
  let ready = false,
    settings = { ...defaults },
    draft = { ...defaults },
    prefs,
    settingsBody,
    about,
    version = "",
    currency,
    currencies = [],
    items = [],
    cities = new Map();
  const names = new Intl.DisplayNames(undefined, { type: "currency" });

  const curr = (v) => v + " · " + names.of(v);
  function storePrefs() {
    try {
      localStorage.setItem(
        "sweep.settings",
        JSON.stringify({ ...settings, currency, dark, notify }),
      );
    } catch {}
  }
  $: if (
    ready &&
    typeof dark === "boolean" &&
    currency &&
    settings &&
    typeof notify === "boolean" &&
    currencies.length > 1
  )
    storePrefs();
  function save() {
    settings = { ...draft };
    notify = draftNotify;
    tabs[index].refresh = draftRefresh;
    prefs.close();
  }

  let tabs = [],
    index = 0,
    serial = 0,
    draftRefresh = false,
    error = "",
    strip;
  function makeTab(initial, unit) {
    const id = ++serial;
    return {
      id,
      report: (state) => {
        const i = tabs.findIndex((t) => t.id === id);
        if (i >= 0 && Object.keys(state).some((k) => tabs[i][k] !== state[k]))
          tabs[i] = { ...tabs[i], ...state };
      },
      consume: () => {
        const i = tabs.findIndex((t) => t.id === id);
        if (i >= 0 && tabs[i].refresh) tabs[i].refresh = false;
      },
      initial,
      currency: unit,
      refresh: false,
      snapshot: "",
      busy: false,
      title: "New search",
      progress: "",
    };
  }
  $: busy = tabs.some((t) => t.busy);
  function persist(data, active) {
    if (!data.length || data.some((t) => !t.snapshot)) return;
    try {
      localStorage.setItem(
        "sweep.workspace.v2",
        JSON.stringify({
          active,
          forms: data.map((t) => ({
            ...JSON.parse(t.snapshot),
            currency: t.currency,
          })),
        }),
      );
    } catch {}
  }
  $: if (ready) persist(tabs, index);
  async function activate(i) {
    index = i;
    await tick();
    strip
      ?.querySelector('[aria-selected="true"]')
      ?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }
  function addTab() {
    const tab = tabs[index];
    if (!tab?.snapshot) return;
    const seed = { ...JSON.parse(tab.snapshot), to: [], view: null };
    tabs = [...tabs, makeTab(seed, tab.currency)];
    drawer = false;
    activate(tabs.length - 1);
  }
  function closeTab(i) {
    if (tabs.length < 2) return;
    const next = i < index ? index - 1 : Math.min(index, tabs.length - 2);
    tabs = tabs.filter((_, j) => i !== j);
    activate(next);
  }
  function switchTab(e, i) {
    if (!["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
    e.preventDefault();
    const pos =
      e.key === "Home"
        ? 0
        : e.key === "End"
          ? tabs.length - 1
          : (i + (e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : -1) + tabs.length) %
            tabs.length;
    activate(pos).then(() => strip.querySelector("[aria-selected=true]").focus());
  }
  onMount(async () => {
    try {
      const [airports, menu] = await Promise.all(
        ["/airports", "/currencies?region=" + region].map(async (u) => {
          const r = await api(u);
          if (!r.ok) throw Error();
          return r.json();
        }),
      );
      ({ default: currency, codes: currencies } = menu);
      items = airportItems(airports);
      cities = new Map(items.map((item) => [item.code, item.groupName || item.title]));
      try {
        const v = JSON.parse(localStorage.getItem("sweep.settings"));
        dark = !!v?.dark;
        notify = !!v?.notify;
        if (currencies.includes(v?.currency)) currency = v.currency;
        if (
          v?.delay >= 1 &&
          v.delay <= 30 &&
          [1, 2, 3].includes(v.workers) &&
          v.timeout >= 10 &&
          v.timeout <= 120
        )
          settings = {
            delay: v.delay,
            workers: v.workers,
            timeout: v.timeout,
            retention: v.retention >= 0.25 && v.retention <= 168 ? v.retention : 6,
            return_limit: returnLimits.includes(v.return_limit) ? v.return_limit : 0,
            combine: v.combine ?? true,
            scan_top: scanTops.includes(v.scan_top) ? v.scan_top : 0,
          };
      } catch {}
      try {
        const state = JSON.parse(localStorage.getItem("sweep.workspace.v2"));
        const forms = state?.forms || [];
        tabs = forms
          .filter(
            (x) =>
              x &&
              Array.isArray(x.from) &&
              Array.isArray(x.to) &&
              Array.isArray(x.weekend) &&
              Array.isArray(x.holidays),
          )
          .map((f) => makeTab(f, currencies.includes(f.currency) ? f.currency : currency));
        index = Math.max(0, Math.min(state?.active || 0, tabs.length - 1));
      } catch {}
      if (!tabs.length) tabs = [makeTab(null, currency)];
      ready = true;
      await activate(index);
      if (desktop) await command("ready", !!document.querySelector(".filters .primary"));
    } catch {
      if (desktop) command("ready", false);
      error = "Could not load airports. Restart FlightSweep to reconnect.";
    }
  });
</script>

<svelte:window
  bind:innerWidth={width}
  onblur={() => (inactive = true)}
  onfocus={() => (inactive = false)}
/>
<header
  style:--rail={sidebarWidth + "px"}
  bind:this={titlebar}
  tabindex="-1"
  class:desktop={customFrame}
  class:inactive={desktop && inactive}
  hidden={fullscreen}
>
  <div class="bar">
    <div class="brand" class:collapsed={!sidebar}>
      <h1><Mark />Flight<span>Sweep</span></h1>
      {#if ready}
        <button
          class="sidebarToggle"
          aria-label="Toggle sidebar"
          title="Toggle sidebar"
          aria-expanded={sidebar}
          aria-controls="searches"
          onclick={toggleSidebar}
        >
          <PanelLeft />
        </button>
      {/if}
    </div>
    {#if customFrame && !fullscreen}
      <WindowControls title={tabs[index]?.heading || "New search"} />
    {:else}
      <div class="drag"><span>{tabs[index]?.heading || "New search"}</span></div>
    {/if}
  </div>
</header>

<dialog class="quit" bind:this={quitDialog} aria-labelledby="quitTitle">
  <h2 id="quitTitle">{pendingTab === null ? "Quit FlightSweep?" : "Close search tab?"}</h2>
  <p>
    Closing will stop the active {pendingTab === null ? "searches" : "search"}. Completed results
    stay in the cache.
  </p>
  <div class="between">
    <button onclick={() => quitDialog.close()}>Keep searching</button><button
      class="primary"
      onclick={confirmClose}
    >
      {pendingTab === null ? "Stop and quit" : "Stop and close"}
    </button>
  </div>
</dialog>
<dialog class="settings" bind:this={prefs} aria-label="Search settings">
  <form
    onsubmit={(e) => {
      e.preventDefault();
      save();
    }}
  >
    <div class="settingsHeading">
      <h3>Search settings</h3>
      <button type="button" aria-label="Close settings" onclick={() => prefs.close()}><X /></button>
    </div>
    <div class="settingsBody" bind:this={settingsBody}>
      <div class="settingsGroup">
        <h4><Gauge />Search speed and coverage</h4>
        <SettingNumber
          id="requestDelay"
          label="Request delay"
          help="Time between request starts, including return lookups."
          min={1}
          max={30}
          step={0.5}
          unit="sec"
          bind:value={draft.delay}
        />
        <div class="settingRow">
          <div id="workersLabel">
            Parallel searches<small>Date combinations checked at the same time.</small>
          </div>
          <div class="workerChoices" role="radiogroup" aria-labelledby="workersLabel">
            {#each [1, 2, 3] as count}
              <label>
                <input type="radio" name="workers" value={count} bind:group={draft.workers} /><span>
                  {count}
                </span>
              </label>
            {/each}
          </div>
        </div>
        <div class="settingRow">
          <label for="returnLimit">
            Return lookups<small>
              Check returns for all outbound flights or just the cheapest. Fewer checks can miss
              itineraries.
            </small>
          </label>
          <div class="returnChoice">
            <select id="returnLimit" bind:value={draft.return_limit}>
              {#each returnLimits as n}<option value={n}>
                  {n ? "Cheapest " + n : "All flights"}
                </option>{/each}
            </select>
            <Down />
          </div>
        </div>
        <label class="settingRow force">
          <span>
            Search airports together<small>
              One request covers every selected airport. Google may list fewer pricier options.
            </small>
          </span>
          <input type="checkbox" bind:checked={draft.combine} />
        </label>
        <div class="settingRow">
          <label for="scanTop">
            Quick scan<small>
              Price every date pair from its outbound flights first, then check returns for the
              cheapest date pairs. Unchecked prices are estimates.
            </small>
          </label>
          <div class="returnChoice">
            <select id="scanTop" bind:value={draft.scan_top}>
              {#each scanTops as n}<option value={n}>
                  {n ? "Check the cheapest " + n : "Off"}
                </option>{/each}
            </select>
            <Down />
          </div>
        </div>
        <SettingNumber
          id="requestTimeout"
          label="Timeout"
          help="Maximum wait for each request."
          min={10}
          max={120}
          unit="sec"
          bind:value={draft.timeout}
        />
        <div class="speedNote">
          <Info /><span>
            Changes apply to your next search. Longer delays can help avoid rate limits.
          </span>
        </div>
      </div>
      <div class="settingsGroup">
        <div class="cacheHeading">
          <h4><Database />Fare cache</h4>
          <button class="clear" type="button" disabled={busy} onclick={clearCache}>
            Clear cached fares
          </button>
        </div>
        {#if cacheNote}<small role="status">{cacheNote}</small>{/if}
        <SettingNumber
          id="retention"
          label="Keep cached fares"
          help="Reuse saved fares for 15 minutes to 7 days."
          min={0.25}
          max={168}
          step={0.25}
          unit="hr"
          bind:value={draft.retention}
        />
        <label class="settingRow force">
          <span>
            Force refresh<small> Get fresh fares for this tab’s next search only. </small>
          </span>
          <input type="checkbox" aria-label="Force refresh" bind:checked={draftRefresh} />
        </label>
      </div>
      {#if desktop}
        <div class="settingsGroup">
          <h4><Bell />Notifications</h4>
          <label class="settingRow force">
            <span>
              Completion notifications<small>
                Notify me when a search finishes in the background.
              </small>
            </span>
            <input type="checkbox" bind:checked={draftNotify} />
          </label>
        </div>
      {/if}
      <div class="aboutLink">
        <button type="button" onclick={() => about.show()}>About FlightSweep</button>
        {#if version}<span>Version {version}</span>{/if}
      </div>
    </div>
    <div class="settingsActions">
      <button
        type="button"
        onclick={() => {
          draft = { ...defaults };
          draftRefresh = false;
          draftNotify = false;
        }}
      >
        <Reset />Reset defaults
      </button><button class="primary">Save settings</button>
    </div>
  </form>
</dialog>
<About bind:this={about} bind:version />

{#if ready}
  {#if drawer}<button class="shade" aria-label="Dismiss sidebar" onclick={() => (drawer = false)}
    ></button>{/if}
  <aside id="searches" style:--rail={sidebarWidth + "px"} class:drawer hidden={!sidebar}>
    <div
      class="resizeSidebar"
      class:resizing={resizeOffset !== null}
      role="separator"
      tabindex="0"
      aria-label="Sidebar width"
      aria-orientation="vertical"
      aria-valuemin={minWidth}
      aria-valuemax={limit}
      aria-valuenow={sidebarWidth}
      aria-valuetext={sidebarWidth + " pixels"}
      title="Drag to resize or double-click to reset"
      onpointerdown={startResize}
      onpointermove={resize}
      onpointerup={finishResize}
      onlostpointercapture={finishResize}
      ondblclick={resetWidth}
      onkeydown={resizeKeys}
    ></div>
    <button
      type="button"
      class="addTab"
      onclick={addTab}
      aria-label="New search tab"
      title="New search tab"
    >
      <Plus />New search
    </button>
    <div class="searchCount">Searches <span>{tabs.length}</span></div>
    <div
      class="strip"
      role="tablist"
      aria-orientation="vertical"
      aria-label="Flight searches"
      bind:this={strip}
    >
      {#each tabs as tab, i (tab.id)}
        {@const route = tab.title.split(" → ")}
        <div class="tab" class:current={index === i}>
          <button
            draggable="true"
            ondragstart={(e) => {
              dragging = tab.id;
              e.dataTransfer.setData("text/plain", tab.title);
            }}
            ondragend={() => (dragging = null)}
            ondragover={(e) => {
              if (dragging) e.preventDefault();
            }}
            ondrop={(e) => {
              e.preventDefault();
              reorder(i);
              dragging = null;
            }}
            onauxclick={(e) => {
              if (e.button === 1 && tabs.length > 1) askClose(i);
            }}
            id={"tab" + tab.id}
            role="tab"
            aria-selected={index === i}
            aria-controls={"pane" + tab.id}
            tabindex={index === i ? 0 : -1}
            onclick={() => {
              drawer = false;
              activate(i);
            }}
            onkeydown={(e) => switchTab(e, i)}
            title={tab.fare
              ? tab.title +
                " · " +
                (tab.complete ? "Lowest matching fare" : "Lowest fare so far") +
                "\n" +
                tab.fare.details
              : tab.title}
            aria-description={tab.fare?.details}
          >
            {#if tab.busy}<i class="spin"></i>{:else}<i class="state" class:done={tab.complete}
              ></i>{/if}
            <span class="tabText">
              <span class="tabLine">
                <span class="tabRoute">
                  <span>{route[0]}</span>{#if route[1]}<span> → {route[1]}</span>{/if}
                </span>
                {#if tab.fare}<strong class="tabPrice">{tab.fare.price}</strong>{/if}
              </span>
              {#if tab.dates || tab.progress}
                <span class="tabLine tabMeta">
                  <span class="tabDates">{tab.dates}</span>
                  {#if tab.progress}<span class="tabStatus" class:incomplete={tab.incomplete}>
                      {#if tab.incomplete}Partial
                      {/if}<small>{tab.progress}</small>
                    </span>{/if}
                </span>
              {/if}
              {#if tab.fare}
                <span class="tabLine tabMeta tabTrip">
                  <span>{tab.fare.dates}</span><span>{tab.fare.length}</span>
                </span>
              {/if}
              {#if tab.busy && tab.total}
                <span class="tabTrack" aria-hidden="true">
                  <span style:width={(100 * tab.finished) / tab.total + "%"}></span>
                </span>
              {/if}
            </span>
          </button>
          {#if tabs.length > 1}<button
              class="closeTab"
              title={tab.busy ? "Stop search and close tab" : "Close tab"}
              aria-label={"Close " + tab.title}
              onclick={() => askClose(i)}
            >
              <X />
            </button>{/if}
        </div>
      {/each}
    </div>
    <div class="tools">
      <Choice
        label="Currency"
        bind:value={tabs[index].currency}
        options={currencies}
        text={tabs[index].currency}
        searchable
        format={curr}
      />
      <button
        aria-label="Toggle dark theme"
        aria-pressed={dark}
        title={dark ? "Light theme" : "Dark theme"}
        onclick={() => (dark = !dark)}
      >
        {#if dark}<Sun />{:else}<Moon />{/if}
      </button>
      <button
        type="button"
        aria-label="Search settings"
        title="Search settings"
        onclick={openSettings}
      >
        <Gear />
      </button>
    </div>
  </aside>
  {#each tabs as tab, i (tab.id)}
    <div
      inert={drawer}
      role="tabpanel"
      id={"pane" + tab.id}
      aria-labelledby={"tab" + tab.id}
      hidden={i !== index}
    >
      <SearchPane
        paneId={tab.id}
        active={index === i}
        {cacheVersion}
        {cacheUpdated}
        {cities}
        {items}
        {settings}
        initial={tab.initial}
        currency={tab.currency}
        refresh={tab.refresh}
        {completed}
        report={tab.report}
        consume={tab.consume}
      />
    </div>
  {/each}
{:else}<p class="hint">{error}</p>{/if}
