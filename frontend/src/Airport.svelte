<script>
  import { clean } from "./airports.js";
  import { tick } from "svelte";
  import MapPin from "@lucide/svelte/icons/map-pin";
  export let selected, label, icon, items;
  let value = "";
  let input,
    open = false,
    index = 0,
    panel,
    edited = false;
  function near(t, w) {
    if (t.length < 3 || w.length < t.length - 1) return false;
    let i = 0;
    while (i < t.length && t[i] === w[i]) i++;
    return (
      w.startsWith(t.slice(i + 1), i) ||
      w.startsWith(t.slice(i), i + 1) ||
      w.startsWith(t.slice(i + 1), i + 1) ||
      (t[i] === w[i + 1] && t[i + 1] === w[i] && w.startsWith(t.slice(i + 2), i + 2))
    );
  }
  function matches(value, items) {
    const term = clean(value.replace(/.*\(([A-Z]{3})\)$/, "$1"));
    if (!term) return [];
    const parts = term.split(" ");
    const ranked = [];
    for (const item of items) {
      const { key, city, words } = item;
      const score =
        key === term
          ? 0
          : city === term || item.metro === term || item.metroCode === term
            ? 1
            : key.startsWith(term)
              ? 2
              : city.startsWith(term)
                ? 3
                : parts.every((t) => words.some((w) => w.startsWith(t)))
                  ? 4
                  : parts.every((t) => words.some((w) => w.startsWith(t) || near(t, w)))
                    ? 5
                    : 99;
      if (score < 99)
        ranked.push({
          item,
          score,
        });
    }
    return (
      ranked
        // Metro airports lead ties, so an outlying airfield cannot hide the group option.
        .sort((a, b) => a.score - b.score || !a.item.metroCode - !b.item.metroCode)
        .slice(0, 8)
        .map((r) => r.item)
    );
  }
  $: options = open ? matches(value, items) : [];
  $: query = clean(value);
  $: best = options[0];
  $: group =
    best &&
    query.length >= 2 &&
    best.key !== query &&
    (best.metroCode === query ||
      best.city.startsWith(query) ||
      best.metro.startsWith(query) ||
      options.filter((x) => x.groupKey === best.groupKey).length > 1)
      ? items.filter((x) => x.groupKey === best.groupKey)
      : [];
  $: list =
    group.length > 1
      ? [
          {
            title: group[0].groupName + " · All airports",
            code: "All",
            detail: group.map((x) => x.code).join(" · "),
            group,
          },
          ...options,
        ]
      : options;
  function remove(code) {
    selected = selected.filter((c) => c !== code);
  }

  function choose(item) {
    if (item) selected = [...new Set([...selected, ...(item.group || [item]).map((v) => v.code)])];
    value = "";
    open = false;
    edited = false;
  }
  function leave() {
    if (open && edited && value.trim() && list.length) choose(list[index]);
    open = false;
  }
  async function keys(e) {
    if (e.key === "Backspace" && !value) selected = selected.slice(0, -1);
    if (e.key === "Escape") {
      value = "";
      edited = false;
      open = false;
      return;
    }
    if (e.key === "Enter" && open && list.length) {
      e.preventDefault();
      choose(list[index]);
      return;
    }
    if (!["ArrowUp", "ArrowDown"].includes(e.key)) return;
    e.preventDefault();
    open = true;
    index = (index + (e.key === "ArrowDown" ? 1 : -1) + list.length) % Math.max(1, list.length);
    await tick();
    panel?.querySelector("[aria-selected=true]")?.scrollIntoView({ block: "nearest" });
  }
</script>

<div class="station">
  <svelte:component this={icon} />
  {#each selected as c}
    <button
      type="button"
      class="chip"
      title={items.find((v) => v.code === c)?.title || c}
      aria-label={"Remove " + c}
      onclick={() => remove(c)}
    >
      {c} ×
    </button>
  {/each}
  <input
    bind:this={input}
    role="combobox"
    aria-expanded={open}
    aria-controls={label + "-list"}
    aria-autocomplete="list"
    aria-activedescendant={open && list[index] ? label + index : undefined}
    autocomplete="off"
    placeholder={selected.length ? "+ Add" : "City or IATA"}
    aria-label={label}
    bind:value
    onfocus={() => {
      input.select();
      open = true;
      index = 0;
    }}
    onclick={() => {
      if (!open) {
        input.select();
        open = true;
        index = 0;
      }
    }}
    oninput={() => {
      open = true;
      edited = true;
      index = 0;
    }}
    onblur={leave}
    onkeydown={keys}
  />
  {#if open}
    <div
      class="stations"
      role="listbox"
      id={label + "-list"}
      bind:this={panel}
      onmousedown={(e) => e.preventDefault()}
    >
      {#each list as item, i}
        <button
          type="button"
          role="option"
          tabindex="-1"
          id={label + i}
          aria-selected={index === i}
          onclick={() => choose(item)}
        >
          <MapPin /><span>
            {item.title}<small>{item.detail}</small>
          </span><b>{item.code}</b>
        </button>
      {:else}<small>
          {!value.trim() ? "Type a city or airport code." : "Try another city, airport or code."}
        </small>{/each}
    </div>
  {/if}
</div>
