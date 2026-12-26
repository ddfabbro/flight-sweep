<script>
  import Down from "@lucide/svelte/icons/chevron-down";
  import Alert from "@lucide/svelte/icons/circle-alert";
  import Clock from "@lucide/svelte/icons/clock";
  import { onDestroy } from "svelte";
  let remaining = 0;
  let timer;
  function countdown(deadline) {
    clearInterval(timer);
    const update = () => {
      remaining = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
      if (!remaining) clearInterval(timer);
    };
    update();
    if (remaining) timer = setInterval(update, 1000);
  }
  $: countdown(retryAt);
  onDestroy(() => clearInterval(timer));
  export let retryAt,
    eta,
    paneId,
    total,
    finished,
    pairs,
    returned,
    unchecked,
    failed,
    partial,
    stopped,
    busy,
    cached,
    oldest,
    skipped,
    blocked,
    issues,
    details;
  $: pending = total - finished;
  $: fresh = finished - cached - failed - partial;
  // A quick scan covers every date pair before it checks any returns.
  $: scanned = Math.min(finished, pairs);
  $: percent = Math.floor((100 * finished) / total);
  $: state = blocked || stopped ? "Search paused" : busy ? "Searching flights" : "Search complete";
</script>

<div class="progressPanel" class:compact={!details}>
  <div class="progressTitle" role="status">
    <strong>{state}</strong>
    {#if busy && eta}<span
        class="eta"
        aria-live="off"
        title="Estimated from uncached work, parallel searches and shared request spacing. The first estimate assumes six requests per round trip, then adjusts to observed speeds."
      >
        <Clock />{eta}
      </span>{/if}
    {#if blocked && retryAt}
      <span class="eta">
        <Clock />{remaining ? "Retry in " + remaining + "s" : "Ready to retry"}
      </span>
    {/if}
    <div class="inlineStatus">
      <span class="checked">
        {#if pairs}
          {scanned < pairs ? scanned + " of " + pairs : pairs} date pairs scanned{returned
            ? " · returns checked for " + returned
            : ""}
        {:else}{finished} of {total} checked{/if} <b>{percent}%</b>
      </span><button
        type="button"
        class="more"
        aria-label="Search details"
        aria-controls={"lookupDetails-" + paneId}
        aria-expanded={details}
        onclick={() => (details = !details)}
      >
        {#if failed || partial || stopped}<Alert />{/if}Details<Down />
      </button>
    </div>
  </div>
  <div
    class="track"
    class:active={busy}
    role="progressbar"
    aria-label="Search progress"
    aria-valuemin="0"
    aria-valuemax={total}
    aria-valuenow={finished}
    aria-valuetext={percent +
      "% · " +
      fresh +
      " successful, " +
      cached +
      " cached, " +
      partial +
      " partial, " +
      failed +
      " failed, " +
      pending +
      " remaining"}
  >
    <div class="fill" style:width={(100 * finished) / total + "%"}>
      <i class="reused" style:flex={cached}></i>
      <i class="fresh" style:flex={fresh}></i>
      <i class="incomplete" style:flex={partial}></i>
      <i class="failure" style:flex={failed}></i>
    </div>
  </div>
  <div id={"lookupDetails-" + paneId} hidden={!details}>
    <div class="key">
      <span>
        <i class="fresh"></i>{fresh} successful
      </span>
      <span><i class="reused"></i>{cached} cached</span>
      {#if partial}<span><i class="incomplete"></i>{partial} partial</span>{/if}
      {#if failed}<span><i class="failure"></i>{failed} failed</span>{/if}
      <span><i></i>{pending} remaining</span>
    </div>
    {#if skipped || oldest}<p>
        {#if skipped}PTO filters excluded {skipped} date {skipped === 1
            ? "combination"
            : "combinations"}.{/if}
        {#if oldest}
          Oldest cached result saved {new Date(oldest * 1000).toLocaleString()}.{/if}
      </p>{/if}
    {#if !busy && unchecked}<p>
        Quick scan left the returns of {unchecked} date {unchecked === 1 ? "pair" : "pairs"} unchecked.
        Their “from” prices are Google's estimates.
      </p>{/if}
    {#if issues.length}
      <div class="problems">
        <b>{blocked ? "Why the search paused" : "Search issues"}</b>
        <div class="issueList">
          {#each issues as item}
            <div class="issue">
              <strong>{item.route}<small>{item.dates}</small></strong>
              <div>
                {#each item.reasons as issue}<div>
                    {issue.reason}{issue.count > 1 ? " (" + issue.count + " occurrences)" : ""}
                    {#if issue.link}<a href={issue.link} target="_blank" rel="noopener noreferrer">
                        Open in Google Flights
                      </a>{/if}
                  </div>{/each}
              </div>
            </div>
          {/each}
        </div>
      </div>
    {/if}
    {#if !busy && !remaining && (failed || partial || stopped)}<p>
        Select Search flights to retry missing fares or failed lookups and reuse unexpired results.
      </p>{/if}
  </div>
</div>
