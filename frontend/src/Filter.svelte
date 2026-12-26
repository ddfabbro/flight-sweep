<script>
  import { brief, decimal, money } from "./region.js";
  import { speedTip } from "./speedTip.js";
  import { tick } from "svelte";
  export let name,
    label,
    value,
    min = 0,
    max = 0,
    initial,
    hint = undefined,
    step = 1,
    efficiency = false,
    hours = false,
    unlimited = false,
    // A currency code makes this a price slider, whose last position is any price, stored as 0.
    currency = "",
    // A shorter label for the button. The full name stays available to screen readers.
    short = name;
  let open = false,
    root,
    trigger,
    panel,
    slider;
  $: position = currency && !value ? max : value;
  const format = (v) =>
    currency
      ? v && v !== max
        ? money(v, currency)
        : "Any"
      : efficiency
        ? v === min
          ? "Any"
          : decimal(v, 1) + "×"
        : hours
          ? v + "h"
          : unlimited && v === max
            ? "Any"
            : v + (v === 1 ? " day" : " days");
  function close() {
    open = false;
  }
  function finish() {
    close();
    trigger.focus();
  }
  async function toggle() {
    if (open) return close();
    open = true;
    await tick();
    if (!panel) return;
    const box = trigger.getBoundingClientRect();
    panel.style.left = Math.max(8, Math.min(box.left, innerWidth - panel.offsetWidth - 8)) + "px";
    const above =
      box.bottom + panel.offsetHeight + 12 > innerHeight && box.top > panel.offsetHeight + 12;
    panel.style.top = (above ? box.top - panel.offsetHeight - 8 : box.bottom + 8) + "px";
    slider.focus({ preventScroll: true });
  }
</script>

<svelte:window
  onpointerdown={(e) => {
    if (open && !root.contains(e.target)) close();
  }}
  onkeydown={(e) => {
    if (open && e.key === "Escape") finish();
  }}
  onscroll={close}
  onresize={close}
/>
<div
  class="filterMenu"
  bind:this={root}
  onfocusout={(e) => {
    if (e.relatedTarget && !root.contains(e.relatedTarget)) close();
  }}
>
  <button
    type="button"
    class="filterButton"
    aria-label={name + " filter"}
    aria-haspopup="dialog"
    aria-description={hint}
    use:speedTip={hint}
    aria-expanded={open}
    bind:this={trigger}
    onclick={toggle}
  >
    {short} <span>{currency && value ? brief(value, currency) : format(value)}</span><i></i>
  </button>
  {#if open}
    <div class="popup sliderPop" role="dialog" aria-label={label} bind:this={panel}>
      <div class="between"><b>{label}</b><strong>{format(value)}</strong></div>
      {#if hint}<small class="touchHint">{hint}</small>{/if}
      {#if efficiency}
        <small class="efficiencyHint">
          Trip days per PTO day. Trips that need no PTO always qualify.
        </small>
      {/if}
      {#if currency}<small class="efficiencyHint">Round-trip total for all travelers.</small>{/if}
      <input
        type="range"
        aria-label={label}
        aria-valuetext={format(value)}
        bind:this={slider}
        {min}
        {max}
        {step}
        value={position}
        oninput={(e) => {
          const v = e.currentTarget.valueAsNumber;
          value = currency && v === max ? 0 : v;
        }}
        style:--fill={((position - min) / (max - min)) * 100 + "%"}
        onkeydown={(e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            finish();
          }
        }}
      />
      <div class="bounds">
        <small>{format(min)}</small><small>{format(max)}</small>
      </div>
      <div class="between">
        <button
          type="button"
          onclick={() => {
            value = initial;
            slider.focus();
          }}
        >
          Reset
        </button><button type="button" class="done" onclick={finish}> Done </button>
      </div>
    </div>
  {/if}
</div>
