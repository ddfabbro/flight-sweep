<script>
  import Clock from "@lucide/svelte/icons/clock";
  let {
    plan,
    label,
    showTime,
    round,
    hits = null,
    remaining = 0,
    unavailable = false,
    bypass = false,
  } = $props();
  const id = $props.id();
  let trigger, tip;
  let counts = $derived(plan.breakdown);
  function hide() {
    tip?.hidePopover();
  }
  function show() {
    const b = trigger.getBoundingClientRect();
    tip.showPopover();
    tip.style.left =
      Math.max(8, Math.min(innerWidth - tip.offsetWidth - 8, b.right - tip.offsetWidth)) + "px";
    const above = b.top - tip.offsetHeight - 10;
    tip.style.top =
      (above >= 8 && b.bottom + tip.offsetHeight + 18 > innerHeight
        ? above
        : Math.max(8, Math.min(b.bottom + 10, innerHeight - tip.offsetHeight - 8))) + "px";
  }
</script>

<svelte:window
  onkeydown={(e) => {
    if (e.key === "Escape") hide();
  }}
  onresize={hide}
  onscroll={hide}
  onpointerdown={(e) => {
    if (!trigger.contains(e.target)) hide();
  }}
/>
<button
  class="countTrigger"
  type="button"
  bind:this={trigger}
  aria-label={showTime ? "Estimated time " + label : label}
  aria-describedby={id}
  onmouseenter={show}
  onmouseleave={hide}
  onfocus={show}
  onblur={hide}
  onclick={show}
>
  <Clock />
  <span>
    {#if showTime}<small>Estimated time</small>{/if}<b>{label}</b>
  </span>
</button>
<div class="tipText countTip" {id} role="tooltip" popover="manual" bind:this={tip}>
  <div>Possible date combinations <b>{counts.possible.toLocaleString()}</b></div>
  {#if round}<div>Min trip length <span>{counts.length.toLocaleString()} excluded</span></div>{/if}
  <div>PTO limit <span>{counts.limit.toLocaleString()} excluded</span></div>
  <div>PTO efficiency <span>{counts.efficiency.toLocaleString()} excluded</span></div>
  <div class="subtotal">Matching combinations <b>{plan.pairs.length.toLocaleString()}</b></div>
  {#if plan.count}
    {#if plan.routes.some((r) => r.origin.includes(",") || r.destination.includes(","))}
      <div>
        Airport routes <span>
          {plan.routes.length > 1
            ? "× " + plan.routes.length.toLocaleString() + ", one per departure country"
            : "Searched together"}
        </span>
      </div>
    {:else}
      <div>Airport routes <span>× {plan.routes.length.toLocaleString()}</span></div>
    {/if}
    <div>Total searches <b>{plan.count.toLocaleString()}</b></div>
    {#if bypass}
      <div>Force refresh <span>Cache bypassed</span></div>
    {:else if unavailable}
      <div>Cache <span>Unavailable</span></div>
    {:else if hits === null}
      <div>Checking cache…</div>
    {:else}
      <div>Cached <span>{hits.toLocaleString()}</span></div>
    {/if}
    {#if hits !== null || unavailable}
      <div class="subtotal">
        {unavailable ? "Up to" : "To check"} <b>{remaining.toLocaleString()}</b>
      </div>
    {/if}
  {/if}
  <p>Each exclusion counts once. Duration filters flights after lookup.</p>
  {#if remaining}<p>Time depends on uncached searches, parallel workers and request delay.</p>{/if}
</div>
