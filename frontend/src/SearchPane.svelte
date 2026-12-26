<script>
  export let completed;
  import { api } from "./desktop.js";
  import { num, date, first, dow, range, pto, exclusion, buildPlan, localDay } from "./plan.js";
  import { priceRange, fitPrice } from "./price.js";
  import { lengthHint, limitHint, priceHint } from "./speedTip.js";
  import CalendarLegend from "./CalendarLegend.svelte";
  import {
    WINDOW_DAYS,
    ANY_PTO,
    ptoColors,
    compareFlights,
    byFare,
    byPrice,
  } from "./comparison.js";
  let order = "price";
  import Expand from "@lucide/svelte/icons/maximize-2";
  import Collapse from "@lucide/svelte/icons/minimize-2";
  import External from "@lucide/svelte/icons/external-link";
  import Filter from "./Filter.svelte";
  import Progress from "./Progress.svelte";
  import HeaderTip from "./HeaderTip.svelte";
  let issues = [],
    guide = false;
  function record(job, reasons) {
    const { origin, destination, outbound, inbound } = job.body;
    // The full check of a date pair replaces the notes from its scan.
    issues = [
      ...issues.filter((item) => item.job !== job.id),
      {
        job: job.id,
        route: origin.replaceAll(",", "/") + " → " + destination.replaceAll(",", "/"),
        dates: outbound + (inbound ? " – " + inbound : ""),
        reasons,
      },
    ];
  }
  $: columns = [
    [
      "Airline",
      "The airlines shown for this itinerary. Multiple names indicate more than one carrier.",
    ],
    [
      "Departure",
      "Outbound departure and arrival are in local airport time. +1 means arrival the next day. Duration includes connections.",
    ],
    [
      "Return",
      "The flight home. Times are local to each airport. +1 means arrival the next day. Duration includes connections.",
    ],
    [
      "Trip length",
      "Counts both selected dates. A next-day arrival does not extend the trip. Select to sort by number of days.",
      "days",
    ],
    [
      "PTO required",
      "Counts the days from departure through return, excluding weekends and holidays. Select to sort by PTO days.",
      "leave",
    ],
    [
      "PTO efficiency",
      "Trip length divided by PTO required. Higher is better. No PTO ranks highest. Select to sort by efficiency.",
      "efficiency",
    ],
    [
      "Price (" + q.currency + ")",
      "Total for all selected travelers. Select the header to sort by price. Green marks the lowest visible fare, including ties. Select a price to check availability on Google Flights. See price marks a flight whose price only loads there.",
      "price",
    ],
  ];

  import SearchPreview from "./SearchPreview.svelte";
  import Dates from "./Dates.svelte";

  import Choice from "./Choice.svelte";
  import Airport from "./Airport.svelte";
  import { onDestroy, onMount, tick } from "svelte";
  export let paneId,
    active,
    cacheVersion,
    cacheUpdated,
    cities,
    items,
    settings,
    initial,
    currency,
    refresh = false,
    report,
    consume;
  let busy = false,
    snapshot = "",
    title = "",
    progress = "";
  let details = false,
    cached = 0,
    oldest = 0,
    blocked = false,
    cap = ANY_PTO,
    minEfficiency = 1,
    maxPrice = 0,
    skipped = [];
  import Swap from "@lucide/svelte/icons/arrow-right-left";
  import Pin from "@lucide/svelte/icons/map-pin";
  import Circle from "@lucide/svelte/icons/circle";
  import Search from "@lucide/svelte/icons/search";

  import Person from "@lucide/svelte/icons/user";
  import Palm from "@lucide/svelte/icons/tree-palm";

  import Left from "@lucide/svelte/icons/chevron-left";
  import Right from "@lucide/svelte/icons/chevron-right";
  import {
    calendarStart,
    defaultWeekend,
    formatDay as fmt,
    weekdays,
    decimal,
    money,
  } from "./region.js";
  const full = (d) => fmt(d, { weekday: "short", month: "short", day: "numeric" });
  let start = "",
    end = "",
    from = [],
    to = [],
    trip = "Round trip",
    people = 1,
    cabin = "Economy",
    min = 3,
    max = 24;
  // The holiday calendar opens on the trip's end month, or this month.
  const focusMonth = () => first(end ? num(end) : localDay());
  let q = { from, to, start, end, trip, people, cabin },
    holidays = [],
    weekend = [...defaultWeekend],
    month = focusMonth(),
    modal;
  const toggle = (xs, v) => (xs.includes(v) ? xs.filter((x) => x !== v) : [...xs, v]);

  if (initial)
    ({
      from,
      to,
      start,
      end,
      people,
      cabin,
      min,
      max,
      cap,
      minEfficiency = 1,
      maxPrice = 0,
      holidays,
      weekend,
    } = initial);
  // Save the submitted query separately so later edits never relabel an old fare.
  let submitted = initial?.view?.query?.trip === "Round trip" ? initial.view.query : null;
  let scrollTop = initial?.view?.scrollTop ?? 0;
  let table,
    expanded = initial?.view?.expanded ?? false;
  $: focused = expanded && total > 0;
  function leaveResults(event) {
    if (
      active &&
      focused &&
      event.key === "Escape" &&
      !event.defaultPrevented &&
      !document.querySelector("dialog[open], .popup")
    )
      expanded = false;
  }
  // Hidden tabs have no layout until selected.
  async function positionResults(element) {
    await tick();
    if (element && active) element.scrollTop = scrollTop;
  }
  $: if (active && table && !busy) positionResults(table);
  order = initial?.view?.order ?? "price";
  details = initial?.view?.details ?? false;
  let retryAt = 0;

  onMount(() => {
    if (submitted) run(submitted);
  });
  cap = Math.min(cap, ANY_PTO);
  // Snap thresholds saved by the previous 0.1× slider to the nearest half step.
  minEfficiency = Math.max(1, Math.min(10, Math.round(minEfficiency * 2) / 2));
  $: limit = cap === ANY_PTO ? Infinity : cap;
  // A price limit means nothing in another currency, so a currency change clears it.
  let priced = currency;
  $: if (currency !== priced) {
    priced = currency;
    maxPrice = 0;
  }
  // Economy has a lower range, so a price past its end becomes any price.
  $: prices = priceRange(currency, cabin);
  $: maxPrice = fitPrice(maxPrice, prices);
  // Fares from an earlier search keep the currency they were quoted in.
  $: ceiling = maxPrice && q.currency === currency ? maxPrice : Infinity;
  q = { from, to, start, end, trip, people, cabin, currency };
  $: snapshot = JSON.stringify({
    from,
    to,
    start,
    end,
    trip,
    people,
    cabin,
    min,
    max,
    cap,
    minEfficiency,
    maxPrice,
    holidays,
    weekend,
    view: { query: submitted, order, details, scrollTop, expanded, shown },
  });
  $: title = from.length && to.length ? from.join("/") + " → " + to.join("/") : "New search";
  const cityNames = (codes, names) =>
    [...new Set(codes.map((code) => names.get(code) || code))].join(" / ");
  $: heading =
    from.length && to.length
      ? cityNames(from, cities) + " → " + cityNames(to, cities)
      : "New search";
  const shortDate = (day) => fmt(day, { month: "short", day: "numeric" });
  $: dates =
    Number.isFinite(num(start)) && Number.isFinite(num(end))
      ? shortDate(num(start)) + " – " + shortDate(num(end))
      : "";
  // An edited form may still have results from a different submitted search.
  $: matches =
    total > 0 &&
    q.from.join() === from.join() &&
    q.to.join() === to.join() &&
    q.start === start &&
    q.end === end &&
    q.currency === currency &&
    q.people === people &&
    q.cabin === cabin &&
    q.trip === trip;
  $: progress = busy
    ? Math.floor((finished * 100) / total) + "%"
    : stopped
      ? "Paused"
      : failed || partial
        ? "100%"
        : total
          ? flights || !results.length
            ? flights + " flights"
            : results.length + " on Google"
          : "";
  $: report({
    snapshot,
    title,
    heading,
    dates,
    fare,
    complete: matches && !busy && !stopped && !failed && !partial && !changed,
    progress: matches || busy ? progress : "",
    incomplete: matches && !busy && !!(failed || partial || changed) && !stopped,
    busy,
    finished,
    total,
    running: busy && !restoring,
  });
  import { SearchClock, etaLabel } from "./eta.js";
  let eta = "",
    timer;
  const seconds = () => performance.now() / 1000;
  onDestroy(() => {
    clearInterval(timer);
    controller?.abort();
  });
  let restoring = false;
  let finished = 0,
    total = 0,
    failed = 0,
    partial = 0,
    // Date pairs a quick scan covers, and how many had their returns checked.
    pairs = 0,
    returned = 0,
    raw = [],
    controller,
    stopped = false;
  // flights 0.11.1 labels passenger codes LH and VL with obsolete names.
  // Normalize when rendering so existing cached fare rows also benefit.
  const carrierLabels = new Map([
    ["Lufthansa Cargo", "Lufthansa"],
    ["Air VIA", "Lufthansa City Airlines"],
  ]);
  const carrierName = (name) =>
    name
      .split(" / ")
      .map((part) => carrierLabels.get(part) ?? part)
      .join(" / ");
  const duration = (m) => Math.floor(m / 60) + "h " + String(m % 60).padStart(2, "0") + "m";

  // Build each fare row once. Leave days change only with the holiday calendar.
  const rate = (x, leave) => ({ ...x, leave, efficiency: leave ? x.days / leave : Infinity });
  function recount() {
    if (!raw.length) return;
    const counted = new Map();
    raw = raw.map((x) => {
      const key = x.d + ":" + x.r;
      if (!counted.has(key)) counted.set(key, pto(x.d, x.r, weekend, holidays));
      return rate(x, counted.get(key));
    });
  }
  $: recount(weekend, holidays);
  $: results = raw
    .filter(
      (x) =>
        x.leave <= limit &&
        x.efficiency >= minEfficiency &&
        x.days >= min &&
        // A price limit can't rule out a flight whose price is unknown.
        (!x.cost || x.cost <= ceiling) &&
        // Google may show the flights for some dates only in a browser.
        (!x.out || x.out.minutes <= max * 60) &&
        (!x.back || x.back.minutes <= max * 60),
    )
    .sort(compareFlights(order));
  $: flights = results.filter((x) => x.out).length;
  $: googleOnly = results.length - flights;
  $: found = [
    (flights || !googleOnly) && flights + " flights",
    googleOnly &&
      googleOnly + (googleOnly === 1 ? " date pair" : " date pairs") + " on Google only",
  ]
    .filter(Boolean)
    .join(" · ");
  // Render long lists in pages, so sorting and live updates stay fast.
  const PAGE = 200;
  let shown = Math.max(PAGE, Number(initial?.view?.shown) || 0);
  $: visible = results.length > shown ? results.slice(0, shown) : results;
  function scrolled(e) {
    const { scrollTop: top, clientHeight, scrollHeight } = e.currentTarget;
    scrollTop = top;
    if (results.length > shown && top + 2 * clientHeight > scrollHeight) shown += PAGE;
  }

  // Keep the same trip on a price tie even when the user changes the table sort.
  $: cheapest = results.reduce(
    (best, row) => (row.cost && (!best || byPrice(row, best) < 0) ? row : best),
    null,
  );
  $: lowest = cheapest?.cost;
  function summarize(row, unit) {
    const price = (row.estimate ? "from " : "") + money(row.cost, unit);
    const dates = shortDate(row.d) + " – " + shortDate(row.r);
    const length = row.days + (row.days === 1 ? " day" : " days") + " · " + row.leave + " PTO";
    const leg = (day, flight) =>
      full(day) + " · " + flight.depart + " · " + duration(flight.minutes);
    const details = [
      row.origin + " → " + row.destination + " · " + carrierName(row.airline),
      price + " " + unit + " · " + length,
      leg(row.d, row.out),
      row.back && leg(row.r, row.back),
      row.stamp && "Checked " + new Date(row.stamp * 1000).toLocaleString(),
    ]
      .filter(Boolean)
      .join("\n");
    return { price, dates, length, details };
  }
  $: fare = matches && cheapest ? summarize(cheapest, q.currency) : null;
  $: efficiencyScale = ptoColors(results);
  $: unchecked = pairs
    ? new Set(raw.filter((x) => x.scanned && x.estimate).map((x) => x.job)).size
    : 0;
  function toggleOrder(key) {
    order = order === key ? key + (key === "efficiency" ? "Asc" : "Desc") : key;
  }
  $: next = first(month + 32);
  $: changed =
    total > 0 &&
    (min < q.min ||
      max > q.max ||
      (q.max_price && (!maxPrice || maxPrice > q.max_price)) ||
      skipped.some(([d, r]) => !exclusion(d, r, weekend, holidays, limit, minEfficiency)));
  $: options = {
    from,
    to,
    start,
    end,
    trip,
    people,
    cabin,
    min,
    max,
    max_price: maxPrice,
    currency,
    ...settings,
    force_refresh: refresh,
  };
  $: complete = from.length && to.length && start && end;
  $: countries = new Map(items.map((item) => [item.code, item.country]));
  $: country = (code) => countries.get(code);
  $: plan = buildPlan(options, weekend, holidays, limit, minEfficiency, country);
  async function run(saved = null) {
    if (busy) {
      controller.abort();
      return;
    }
    const request = saved ? { ...saved, ...settings, force_refresh: false } : options;
    const grid = saved
      ? buildPlan(
          request,
          saved.weekend,
          saved.holidays,
          saved.cap === ANY_PTO ? Infinity : saved.cap,
          saved.minEfficiency,
          country,
        )
      : plan;
    if (grid.reason) return;
    const { jobAt, count, excluded } = grid;
    skipped = excluded;
    q = request;
    month = focusMonth();
    if (!saved) {
      consume();
      submitted = { ...options, force_refresh: false, weekend, holidays, cap, minEfficiency };
      scrollTop = 0;
      shown = PAGE;
      details = true;
      retryAt = 0;
    }
    // A quick scan prices every date pair from its outbound page, then checks the cheapest.
    const top = q.trip === "Round trip" ? Math.min(q.scan_top || 0, count) : 0;
    raw = [];
    cached = finished = failed = partial = returned = oldest = 0;
    pairs = top ? count : 0;
    total = count + (saved ? 0 : top);
    eta = q.force_refresh ? "Estimating…" : "Checking cache…";
    restoring = !!saved;
    busy = true;
    blocked = stopped = false;
    issues = [];
    guide = false;
    controller = new AbortController();
    const { signal } = controller;
    function show({ id, d, r, body }, data) {
      // New fares replace the scan estimates or cached fares shown for this date pair.
      if (raw.some((x) => x.job === id)) raw = raw.filter((x) => x.job !== id);
      const days = r - d + 1;
      const leave = pto(d, r, weekend, holidays);
      for (const x of data.rows)
        raw.push(
          rate(
            {
              ...x,
              stamp: data.stamp,
              job: id,
              estimate: !!body.inbound && !x.back,
              scanned: !!body.scan,
              d,
              r,
              days,
              // Searches that cover several airports report each flight's own airports.
              origin: x.out?.from ?? body.origin.replaceAll(",", " / "),
              destination: x.out?.to ?? body.destination.replaceAll(",", " / "),
            },
            leave,
          ),
        );
      raw = raw;
    }
    function append(job, data) {
      if (data.cached) {
        cached++;
        oldest = Math.min(oldest || Infinity, data.stamp);
      }
      show(job, data);
      if (!job.scan) returned++;
      if (data.partial) partial++;
      if (data.issues?.length) record(job, data.issues);
      else if (data.partial) record(job, [{ reason: "Some fare details were unavailable." }]);
      finished++;
    }
    function post(url, body) {
      return api(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal,
        body: JSON.stringify(body),
      });
    }
    const scanJob = (job) => ({ ...job, scan: true, body: { ...job.body, scan: true } });
    async function cachedResults(jobs, query = "") {
      if (q.force_refresh || !jobs.length) return {};
      try {
        const res = await post(
          "/cached" + query,
          jobs.map((x) => x.body),
        );
        if (res.ok) return await res.json();
      } catch {}
      return {};
    }
    let todo = [];
    const exact = new Set();
    for (let i = 0; i < count && !signal.aborted; i += 100) {
      const batch = range(Math.min(100, count - i)).map((j) => ({ ...jobAt(i + j), id: i + j }));
      const hits = await cachedResults(batch);
      const missing = batch.filter((job, j) => {
        if (!hits[j]) return true;
        exact.add(job.id);
        append(job, { ...hits[j], cached: true });
      });
      const scans = top ? missing.map(scanJob) : missing;
      const scanned = top ? await cachedResults(scans) : {};
      scans.forEach((job, j) => {
        if (scanned[j]) append(job, { ...scanned[j], cached: true });
        else if (!saved) todo.push(job);
      });
    }
    // A search with other settings may have cached some of the pages these date pairs need.
    // Show those fares now and look up the date pairs that need no requests first. A scan
    // skips this because its cached pages answer right away.
    if (!top) {
      const ready = new Set();
      for (let i = 0; i < todo.length && !signal.aborted; i += 100) {
        const batch = todo.slice(i, i + 100);
        const early = await cachedResults(batch, "?pages=true");
        batch.forEach((job, j) => {
          if (!early[j]) return;
          show(job, early[j]);
          if (early[j].complete) ready.add(job);
        });
      }
      todo.sort((a, b) => ready.has(b) - ready.has(a));
    }
    // Restoring a workspace must never contact the provider or consume a refresh.
    if (saved) {
      stopped = finished > 0 && finished < total;
      busy = false;
      eta = "";
      if (!finished) {
        total = 0;
        expanded = false;
      }
      return;
    }
    let clock = new SearchClock({ ...q, scan: !!top }, todo.length);
    // During a scan, add the full lookups that follow it.
    let later = top ? new SearchClock(q, top).estimate(0) : 0;
    function updateETA() {
      if (!signal.aborted && clock.remaining) {
        const left = clock.estimate(seconds());
        eta = left ? etaLabel(left + later) : "Updating estimate…";
      } else eta = "";
    }
    if (!signal.aborted && (todo.length || top)) timer = setInterval(updateETA, 1000);
    let gridId;
    let cursor = 0;
    async function worker() {
      while (!signal.aborted && cursor < todo.length) {
        const job = todo[cursor++];
        const reading = clock.start(seconds());
        let data;
        updateETA();
        try {
          const res = await post("/search", { ...job.body, grid_id: gridId });
          if (!res.ok) {
            const problem = await res.json().catch(() => ({}));
            const reason =
              typeof problem.detail === "string"
                ? problem.detail
                : res.status === 422
                  ? "The server could not validate the search settings."
                  : "Search request failed (HTTP " + res.status + ").";
            if ([410, 424, 429].includes(res.status)) {
              if (signal.aborted) return;
              blocked = true;
              const wait = Number(res.headers.get("Retry-After"));
              retryAt = wait > 0 ? Date.now() + wait * 1000 : 0;
              record(job, [{ reason }]);
              details = true;
              controller.abort();
              return;
            }
            record(job, [{ reason }]);
            failed++;
            finished++;
            continue;
          }
          data = await res.json();
          append(job, data);
        } catch (e) {
          if (signal.aborted) return;
          record(job, [
            {
              reason:
                e instanceof TypeError
                  ? "Could not reach the local FlightSweep server. Check that it is running."
                  : "The server response was unreadable.",
            },
          ]);
          failed++;
          finished++;
        } finally {
          clock.finish(reading, seconds(), data);
          updateETA();
        }
      }
    }
    async function openGrid() {
      try {
        const response = await post("/grids");
        if (response.ok) return await response.json();
      } catch {}
    }
    async function lookup() {
      if (!todo.length || signal.aborted) return;
      gridId ??= await openGrid();
      if (gridId) await Promise.all(range(q.workers).map(worker));
      else if (!signal.aborted) {
        record(todo[0], [{ reason: "Could not start a search session. Try again." }]);
        details = true;
        controller.abort();
      }
    }
    try {
      await lookup();
      if (top && !signal.aborted) {
        await tick();
        // Check the cheapest date pairs that the filters still show, by their lowest price.
        // Many pairs can share a price, so ties must not depend on the table sort.
        const chosen = [
          ...new Set(
            results
              .filter((x) => x.cost)
              .sort(byFare)
              .map((x) => x.job),
          ),
        ].slice(0, top);
        const scanOnly = chosen.filter((id) => !exact.has(id));
        // Date pairs with full fares already, or too few to fill the list, need no lookup.
        total = count + scanOnly.length;
        const jobs = scanOnly.map((id) => ({ ...jobAt(id), id }));
        const hits = await cachedResults(jobs);
        todo = jobs.filter((job, j) => {
          if (!hits[j]) return true;
          append(job, { ...hits[j], cached: true });
        });
        cursor = 0;
        later = 0;
        clock = new SearchClock(q, todo.length);
        await lookup();
      }
    } finally {
      // Cleanup must still run after Stop, a provider pause, or closing the tab.
      if (gridId) api("/grids/" + gridId, { method: "DELETE", keepalive: true }).catch(() => {});
      clearInterval(timer);
      eta = "";
    }
    cacheUpdated();
    stopped = signal.aborted && finished < total;
    busy = false;
    if (!stopped && !blocked) completed(title);
  }
</script>

<svelte:window onkeydown={leaveResults} />
<main class="wrap" class:focused>
  <form
    hidden={focused}
    onsubmit={(e) => {
      e.preventDefault();
      run();
    }}
  >
    <div class="opts">
      <Choice
        label="Trip type"
        options={["Round trip"]}
        upcoming="Multi-city"
        bind:value={trip}
        text={trip}
        icon={Swap}
      />
      <Choice
        label="Travelers"
        options={range(9).map((n) => n + 1)}
        bind:value={people}
        text={people}
        icon={Person}
        format={(v) => v + (v === 1 ? " traveler" : " travelers")}
      />
      <Choice
        label="Cabin"
        options={["Economy", "Premium economy", "Business", "First"]}
        bind:value={cabin}
        text={cabin}
      />
    </div>
    <div class="fields">
      <div class="route">
        <Airport label="From" bind:selected={from} icon={Circle} {items} />
        <button type="button" title="Swap cities" onclick={() => ([from, to] = [to, from])}>
          <Swap />
        </button>
        <Airport label="To" bind:selected={to} icon={Pin} {items} />
      </div>
      <Dates bind:start bind:end {holidays} {weekend} />
    </div>
    <div class="filters">
      <Filter
        name="Min trip length"
        short="Min trip"
        hint={lengthHint}
        label="Minimum trip length in days"
        bind:value={min}
        min={1}
        max={WINDOW_DAYS}
        initial={3}
      />
      <Filter
        name="Duration"
        label="Maximum duration per leg"
        bind:value={max}
        min={1}
        max={48}
        initial={24}
        hours
      />
      <Filter
        name="Max price"
        hint={priceHint}
        label="Maximum price"
        bind:value={maxPrice}
        {...prices}
        initial={0}
        {currency}
      />
      <Filter
        name="PTO limit"
        hint={limitHint}
        label="PTO limit in days"
        bind:value={cap}
        min={0}
        max={ANY_PTO}
        unlimited
        initial={ANY_PTO}
      />
      <Filter
        name="PTO efficiency"
        short="Efficiency"
        label="Minimum PTO efficiency"
        bind:value={minEfficiency}
        min={1}
        max={10}
        step={0.5}
        initial={1}
        efficiency
      />
      <button
        type="button"
        aria-label="Holiday calendar"
        onclick={() => {
          month = focusMonth();
          modal.showModal();
        }}
      >
        <Palm />Holidays
      </button>
      <button class="primary" disabled={!busy && !complete}>
        {#if busy}Stop search{:else}<Search />Search flights{/if}
      </button>
      {#if active && !busy && plan.breakdown}
        <SearchPreview {plan} {options} {cacheVersion} />
      {/if}
    </div>
    {#if active && !busy && complete && plan.reason}
      <p class="refreshNote" role="status">{plan.reason}</p>
    {/if}
    {#if refresh}<p class="refreshNote">
        Force refresh is on for the next search in this tab. <button
          type="button"
          onclick={consume}
        >
          Turn off
        </button>
      </p>{/if}
  </form>
  {#snippet calendar()}
    <div class="calendar">
      <h3>Holiday calendar</h3>
      <p>Choose your weekend days.</p>
      <div class="week">
        {#each weekdays as { label, day }}<button
            aria-pressed={weekend.includes(day)}
            class:active={weekend.includes(day)}
            onclick={() => (weekend = toggle(weekend, day))}
          >
            {label}
          </button>{/each}
      </div>
      <p>Click dates to mark public holidays.</p>
      <div class="between">
        <button aria-label="Previous month" onclick={() => (month = first(month - 1))}>
          <Left />
        </button><b>{fmt(month, { month: "long", year: "numeric" })}</b><button
          aria-label="Next month"
          onclick={() => (month = next)}
        >
          <Right />
        </button>
      </div>
      <div class="week">
        {#each weekdays as day}<small>{day.label}</small>{/each}
        {#each range(42) as i}
          {@const d = calendarStart(month) + i}
          <button
            class:outside={d < num(start) || d > num(end)}
            class:off={weekend.includes(dow(d))}
            class:holiday={holidays.includes(d)}
            class:inside={d >= num(start) && d <= num(end)}
            aria-label={full(d)}
            aria-pressed={holidays.includes(d)}
            onclick={() => (holidays = toggle(holidays, d))}
          >
            {date(d).getUTCDate()}
          </button>
        {/each}
      </div>
      <CalendarLegend />
      <p>Trip length and PTO include both travel dates. Weekends and holidays are excluded.</p>
    </div>
  {/snippet}
  <dialog bind:this={modal}>
    {@render calendar()}<button class="primary" onclick={() => modal.close()}> Done </button>
  </dialog>

  {#snippet timing(f)}
    <small>
      {f.depart} → {f.arrive}{#if f.shift}<sup>
          {f.shift > 0 ? "+" : ""}{f.shift}
        </sup>{/if} · {duration(f.minutes)}
    </small>
  {/snippet}
  {#if total}
    <section>
      <div class="between heading">
        <h2>{q.from.join(" / ")} → {q.to.join(" / ")}</h2>
        <small>{found}</small>
        {#if focused && busy}<button class="stopFocus" onclick={() => controller.abort()}>
            Stop search
          </button>{/if}
        <button
          class="expandResults"
          aria-label={focused ? "Restore search form" : "Expand results"}
          title={focused ? "Restore search form (Esc)" : "Expand results"}
          aria-pressed={focused}
          onclick={() => (expanded = !expanded)}
        >
          {#if focused}<Collapse />{:else}<Expand />{/if}
        </button>
        <button class="guideToggle" aria-expanded={guide} onclick={() => (guide = !guide)}>
          Column guide
        </button>
        <Progress
          {eta}
          {paneId}
          {total}
          {finished}
          {pairs}
          {returned}
          {unchecked}
          {failed}
          {partial}
          {stopped}
          {busy}
          {cached}
          {oldest}
          skipped={skipped.length}
          {blocked}
          {retryAt}
          {issues}
          bind:details
        />
      </div>
      {#if guide}<div class="mobileGuide">
          {#each columns as [name, help]}<b>{name}</b>
            <p>{help}</p>{/each}
        </div>{/if}
      {#if changed || q.currency !== currency}<p>
          Search again to apply expanded filters or currency changes.
        </p>{/if}
      {#if results.length}
        <label class="mobileSort">
          Sort by
          <select bind:value={order}>
            <option value="price">Price · lowest first</option>
            <option value="priceDesc">Price · highest first</option>
            <option value="days">Trip length · shortest first</option>
            <option value="daysDesc">Trip length · longest first</option>
            <option value="leave">PTO required · lowest first</option>
            <option value="leaveDesc">PTO required · highest first</option>
            <option value="efficiency">PTO efficiency · highest first</option>
            <option value="efficiencyAsc">PTO efficiency · lowest first</option>
          </select>
        </label>
      {/if}
      <div class="scroll fares round" bind:this={table} onscroll={scrolled}>
        <table>
          <thead>
            <tr>
              {#each columns as [name, help, key]}
                {@const direction =
                  key && order.startsWith(key)
                    ? order !== "efficiency" && !order.endsWith("Desc")
                      ? "ascending"
                      : "descending"
                    : undefined}
                <th scope="col" aria-sort={direction}>
                  <HeaderTip
                    title={name}
                    {help}
                    {direction}
                    sort={key ? () => toggleOrder(key) : undefined}
                  />
                </th>
              {/each}
            </tr>
          </thead>
          <tbody>
            {#each visible as x (x)}{@const leave = x.leave}
              {@const shade = efficiencyScale.get(x.efficiency)}
              <tr>
                <td>
                  {#if x.out}{carrierName(x.airline)}{:else}<span class="unlisted">
                      Not listed
                    </span>{/if}
                </td><td>
                  {full(x.d)} ·
                  <span class="airportPair">{x.origin} → {x.destination}</span>
                  {#if x.out}{@render timing(x.out)}{:else}<small>
                      Flights shown only on Google
                    </small>{/if}
                </td><td>
                  {full(x.r)} ·
                  <span class="airportPair">
                    {x.back?.from ?? x.destination} → {x.back?.to ?? x.origin}
                  </span>{#if x.back}{@render timing(x.back)}{:else}<small>
                      {x.out ? "Return not checked" : "Flights shown only on Google"}
                    </small>{/if}
                </td>

                <td class="total">
                  <span class="tripDays">
                    {x.days}
                    {x.days === 1 ? "day" : "days"}
                  </span>
                </td>
                <td class="required">{leave} {leave === 1 ? "day" : "days"}</td>
                <td class="efficiency">
                  <span
                    class="metric pto"
                    style:--pto-light={shade.light}
                    style:--pto-light-bg={shade.lightBg}
                    style:--pto-dark={shade.dark}
                    style:--pto-dark-bg={shade.darkBg}
                  >
                    {leave ? decimal(x.efficiency, 2) + "×" : "No PTO"}
                  </span>
                </td><td>
                  <a
                    class="metric amount"
                    class:cheapest={x.cost && x.cost === lowest}
                    class:unpriced={!x.cost}
                    title={!x.out
                      ? "Google shows the flights for these dates only in a browser. Your price and flight duration filters don't apply to them."
                      : !x.cost
                        ? "Google lists this flight without a price. Open Google Flights to see it."
                        : x.estimate
                          ? "Google's lowest round-trip price with this outbound flight. The return was not checked."
                          : undefined}
                    href={x.url}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    {#if !x.cost}{x.out ? "See price" : "See flights"}<External
                      />{:else}{#if x.estimate}<small> from </small>{/if}{money(
                        x.cost,
                        q.currency,
                      )}{/if}
                  </a>
                </td>
              </tr>
            {:else}<tr>
                <td class="empty" colspan={columns.length}>
                  {busy
                    ? "Searching Google Flights…"
                    : stopped
                      ? "Search stopped."
                      : failed
                        ? "No verified fares available."
                        : "No matching flights. Try a longer window or relax the filters."}
                </td>
              </tr>{/each}
            {#if results.length > shown}<tr>
                <td class="showMore" colspan={columns.length}>
                  <button onclick={() => (shown += PAGE)}>
                    Show {Math.min(PAGE, results.length - shown)} more
                  </button>{shown} of {results.length}
                  {googleOnly ? "results" : "flights"} shown
                </td>
              </tr>{/if}
          </tbody>
        </table>
      </div>
      <p>
        {q.currency} · {q.people}
        {q.people === 1 ? "traveler" : "travelers"} · {q.cabin} · Availability and prices can change.
      </p>
    </section>
  {/if}
</main>
