<script>
  import { onMount } from "svelte";
  import Minus from "@lucide/svelte/icons/minus";
  import Square from "@lucide/svelte/icons/square";
  import Copy from "@lucide/svelte/icons/copy";
  import X from "@lucide/svelte/icons/x";
  import { command } from "./desktop.js";
  export let title;
  let zoomed = false;
  let maximize, drag;
  async function sync() {
    zoomed = await command("zoomed");
    if (!maximize) return;
    const { left, top, right, bottom } = maximize.getBoundingClientRect();
    const area = drag.getBoundingClientRect();
    command(
      "caption",
      [left, top, right, bottom, area.left, area.right].map((x) =>
        Math.round(x * devicePixelRatio),
      ),
    );
  }
  onMount(() => {
    const observer = new ResizeObserver(sync);
    observer.observe(maximize);
    observer.observe(drag);
    return () => observer.disconnect();
  });
</script>

<svelte:window onresize={sync} />
<div class="drag" bind:this={drag}><span>{title}</span></div>
<div class="caption">
  <button title="Minimize" aria-label="Minimize" onclick={() => command("minimize")}>
    <Minus />
  </button>
  <button
    bind:this={maximize}
    title={zoomed ? "Restore" : "Maximize"}
    aria-label={zoomed ? "Restore" : "Maximize"}
    onclick={() => command("toggle")}
  >
    {#if zoomed}<Copy />{:else}<Square />{/if}
  </button>
  <button title="Close window" aria-label="Close window" onclick={() => command("close")}>
    <X />
  </button>
</div>
