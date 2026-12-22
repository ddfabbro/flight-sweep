<script>
  import { api } from "./desktop.js";
  import { onDestroy } from "svelte";
  import DateBreakdown from "./DateBreakdown.svelte";
  import { searchSeconds, etaLabel } from "./eta.js";
  export let plan, options, cacheVersion;
  let timer,
    request,
    hits = null,
    unavailable = false;

  function cancel() {
    clearTimeout(timer);
    request?.abort();
  }
  onDestroy(cancel);
  $: schedule(plan, options, cacheVersion);
  function schedule(grid, config) {
    cancel();
    unavailable = false;
    hits = config.force_refresh ? 0 : null;
    if (!grid.count || config.force_refresh) return;
    request = new AbortController();
    const { signal } = request;
    timer = setTimeout(() => check(grid, config, signal), 250);
  }
  async function check(grid, config, signal) {
    let found = 0,
      expiry = Infinity;
    try {
      for (let i = 0; i < grid.count; i += 200) {
        const batch = Array.from(
          { length: Math.min(200, grid.count - i) },
          (_, j) => grid.jobAt(i + j).body,
        );
        const res = await api("/cached?preview=true", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          signal,
          body: JSON.stringify(batch),
        });
        if (!res.ok) throw Error();
        const data = await res.json();
        if (signal.aborted) return;
        found += data.hits ?? 0;
        if (data.expires) expiry = Math.min(expiry, data.expires);
      }
      hits = found;
      if (Number.isFinite(expiry))
        timer = setTimeout(
          () => schedule(grid, config),
          Math.max(1000, expiry * 1000 - Date.now() + 100),
        );
    } catch {
      if (!signal.aborted) unavailable = true;
    }
  }
  $: remaining = plan.count - (hits ?? 0);
  $: duration = remaining
    ? etaLabel(searchSeconds(options, remaining)).replace(/ left$/, "")
    : "From cache";
  $: label = plan.reason
    ? "No matching dates"
    : hits === null && !unavailable
      ? "Estimating…"
      : remaining
        ? duration
        : "All cached";
  $: showTime = remaining > 0 && (hits !== null || unavailable);
</script>

<div class="searchPreview" role="status" aria-live="polite" aria-atomic="true">
  <DateBreakdown
    {plan}
    {label}
    {showTime}
    round={options.trip === "Round trip"}
    {hits}
    {remaining}
    {unavailable}
    bypass={options.force_refresh}
  />
</div>
