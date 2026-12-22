<script>
  import Plus from "@lucide/svelte/icons/plus";
  import Minus from "@lucide/svelte/icons/minus";

  export let id,
    label,
    help,
    value,
    unit,
    min,
    max,
    step = 1;
  let input;
  function adjust(direction) {
    if (direction > 0) input.stepUp();
    else input.stepDown();
    value = input.valueAsNumber;
  }
</script>

<div class="settingRow">
  <label for={id}>{label}<small>{help}</small></label>
  <div class="stepper">
    <button
      type="button"
      aria-label={"Decrease " + label}
      disabled={value <= min}
      onclick={() => adjust(-1)}
    >
      <Minus />
    </button>
    <input
      {id}
      aria-describedby={id + "-unit"}
      type="number"
      bind:this={input}
      bind:value
      {min}
      {max}
      {step}
      required
    />
    <span id={id + "-unit"}>{unit}</span>
    <button
      type="button"
      aria-label={"Increase " + label}
      disabled={value >= max}
      onclick={() => adjust(1)}
    >
      <Plus />
    </button>
  </div>
</div>
