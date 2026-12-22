<script>
  import { speedTip, windowHint } from "./speedTip.js";
  import CalendarLegend from "./CalendarLegend.svelte";
  import { WINDOW_DAYS } from "./comparison.js";
  import Cal from "@lucide/svelte/icons/calendar-days";
  import Left from "@lucide/svelte/icons/chevron-left";
  import Right from "@lucide/svelte/icons/chevron-right";
  import X from "@lucide/svelte/icons/x";
  export let start, end, weekend, holidays;
  import { num, date, iso, first, localDay } from "./plan.js";
  import { calendarStart, formatDay as fmt, weekdays } from "./region.js";
  let today = localDay();
  let dialog, m, a, b, hover;
  function open() {
    today = localDay();
    a = start ? num(start) : null;
    b = end ? num(end) : null;
    m = first(a ?? today);
    hover = null;
    dialog.showModal();
  }
  function pick(n) {
    if (a == null || b != null || n < a) {
      a = n;
      b = null;
      hover = null;
    } else b = n;
  }
  function apply() {
    start = iso(a);
    end = iso(b);
    dialog.close();
  }
</script>

<button
  class="window rangeBtn"
  type="button"
  aria-label="Search dates"
  aria-description={windowHint}
  use:speedTip={windowHint}
  onclick={open}
>
  <Cal /><span>{start ? fmt(num(start)) : "Start date"}</span>→<span>
    {end ? fmt(num(end)) : "End date"}
  </span>
</button>
<dialog class="dates" bind:this={dialog} aria-label="Search window">
  {#if m}
    <div class="between">
      <h3>Search window</h3>
      <button aria-label="Close calendar" type="button" onclick={() => dialog.close()}>
        <X />
      </button>
    </div>
    <small class="touchHint">{windowHint}</small>
    <div class="dateBar">
      <button type="button" aria-label="Earlier month" onclick={() => (m = first(m - 1))}>
        <Left />
      </button>
      <span>
        {a == null ? "Select start date" : fmt(a)}　→　{b != null ? fmt(b) : "Select end date"}
      </span>
      <button type="button" aria-label="Later month" onclick={() => (m = first(m + 32))}>
        <Right />
      </button>
    </div>
    <div class="months">
      {#each [m, first(m + 32)] as month}
        <div>
          <h4>{fmt(month, { month: "long", year: "numeric" })}</h4>
          <div class="week">
            {#each weekdays as day}<small>
                {day.label}
              </small>{/each}
            {#each Array(42) as _, i}
              {@const n = calendarStart(month) + i}
              {#if first(n) === month}
                <button
                  type="button"
                  aria-label={fmt(n)}
                  disabled={n < today || (a != null && b == null && n >= a + WINDOW_DAYS)}
                  class:inside={a != null && n >= a && n <= (b ?? hover ?? a)}
                  class:outside={b != null && (n < a || n > b)}
                  class:endDay={n === a || n === b}
                  class:off={weekend.includes(date(n).getUTCDay())}
                  class:holiday={holidays.includes(n)}
                  onpointerenter={() => (hover = n)}
                  onclick={() => pick(n)}
                >
                  {date(n).getUTCDate()}
                </button>
              {:else}<span></span>{/if}
            {/each}
          </div>
        </div>
      {/each}
    </div>
    <CalendarLegend />
    <div class="between calendarEnd">
      <small>
        {b == null ? "Select up to " + WINDOW_DAYS + " days" : b - a + 1 + " days in window"}
      </small><button type="button" class="primary" disabled={b == null} onclick={apply}>
        Apply
      </button>
    </div>
  {/if}
</dialog>
