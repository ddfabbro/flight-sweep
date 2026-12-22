<script>
  import Arrow from "@lucide/svelte/icons/arrow-down";
  import Sort from "@lucide/svelte/icons/arrow-up-down";
  import Up from "@lucide/svelte/icons/arrow-up";
  export let title,
    help,
    direction = undefined,
    sort = undefined;
  let button, tip;
  function show() {
    const b = button.getBoundingClientRect();
    tip.showPopover();
    const x = Math.min(
      innerWidth - tip.offsetWidth - 10,
      Math.max(10, b.left + b.width / 2 - tip.offsetWidth / 2),
    );
    tip.style.left = x + "px";
    tip.style.top =
      (b.top > tip.offsetHeight + 14 ? b.top - tip.offsetHeight - 8 : b.bottom + 8) + "px";
  }
  function hide() {
    tip?.hidePopover();
  }
</script>

<svelte:window
  onresize={hide}
  onscroll={hide}
  onkeydown={(e) => {
    if (e.key === "Escape") hide();
  }}
  onpointerdown={(e) => {
    if (!button.contains(e.target)) hide();
  }}
/>
<button
  class="headTip"
  type="button"
  bind:this={button}
  aria-description={help}
  onmouseenter={show}
  onmouseleave={hide}
  onfocus={show}
  onblur={hide}
  onclick={sort || show}
>
  <span>{title}</span>{#if direction === "ascending"}<Up />{:else if direction}<Arrow
    />{:else if sort}<Sort />{/if}
</button>
<div class="tipText" role="tooltip" popover="manual" bind:this={tip}>
  {help}
</div>
