<script>
  import Down from "@lucide/svelte/icons/chevron-down";
  import Check from "@lucide/svelte/icons/check";
  import { tick } from "svelte";
  export let label,
    value,
    options,
    text,
    icon = null,
    searchable = false,
    upcoming = null,
    format = (v) => String(v);
  let open = false,
    root,
    trigger,
    panel,
    query = "",
    index = 0,
    search;
  $: list = options.filter((v) => !query || format(v).toLowerCase().includes(query.toLowerCase()));
  function reveal() {
    panel?.querySelector("[data-current]")?.scrollIntoView({ block: "nearest" });
  }
  function close() {
    open = false;
    query = "";
  }
  async function show() {
    if (open) {
      close();
      return;
    }
    open = true;
    index = Math.max(0, options.indexOf(value));
    await tick();
    if (!panel) return;
    const rect = trigger.getBoundingClientRect();
    const left = Math.max(8, Math.min(rect.left, innerWidth - panel.offsetWidth - 8));
    panel.style.left = left + "px";
    const below = innerHeight - rect.bottom - 16;
    if (below < 220 && rect.top > below) {
      panel.style.bottom = innerHeight - rect.top + 6 + "px";
      panel.style.maxHeight = rect.top - 16 + "px";
    } else {
      panel.style.top = rect.bottom + 6 + "px";
      panel.style.maxHeight = Math.max(90, below) + "px";
    }
    search?.focus();
    reveal();
  }
  function pick(v) {
    value = v;
    close();
    trigger.focus();
  }
  async function keys(e) {
    if (e.key === "Escape" || e.key === "Tab") {
      if (open && e.key === "Escape") trigger.focus();
      close();
      return;
    }
    if (e.key === "Enter" && open) {
      e.preventDefault();
      if (list[index] != null) pick(list[index]);
      return;
    }
    if (!["ArrowDown", "ArrowUp"].includes(e.key)) return;
    e.preventDefault();
    if (!open) return show();
    index = (index + (e.key === "ArrowUp" ? -1 : 1) + list.length) % Math.max(1, list.length);
    await tick();
    reveal();
  }
</script>

<svelte:window
  onpointerdown={(e) => {
    if (open && !root.contains(e.target)) close();
  }}
  onresize={close}
  onscroll={close}
/>
<div class="choice" bind:this={root}>
  <button
    type="button"
    class="trigger"
    bind:this={trigger}
    aria-label={label}
    aria-expanded={open}
    aria-haspopup="listbox"
    onclick={show}
    onkeydown={keys}
  >
    {#if icon}<svelte:component this={icon} />{/if}{text}<Down />
  </button>
  {#if open}
    <div class="popup" bind:this={panel}>
      {#if searchable}<input
          placeholder="Find currency"
          aria-label="Find currency"
          bind:this={search}
          bind:value={query}
          oninput={() => (index = 0)}
          onkeydown={keys}
        />{/if}
      <div role="listbox" aria-label={label} class="choices">
        {#each list as v, i}
          <button
            role="option"
            tabindex="-1"
            type="button"
            aria-selected={v === value}
            data-current={i === index ? true : undefined}
            onclick={() => pick(v)}
          >
            {format(v)}{#if v === value}<Check />{/if}
          </button>
        {:else}<small>No matches</small>{/each}
        {#if upcoming}
          <button type="button" role="option" aria-selected="false" disabled>
            {upcoming}<small>Coming soon</small>
          </button>
        {/if}
      </div>
    </div>
  {/if}
</div>
