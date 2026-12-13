<script>
  import {
    mdiArmFlex,
    mdiFire,
    mdiFoodApple,
    mdiMapMarkerDistance,
    mdiRuler,
    mdiStairs,
    mdiBone,
    mdiHeart,
    mdiHeartPulse,
    mdiLungs,
    mdiPercentOutline,
    mdiPowerSleep,
    mdiPulse,
    mdiRun,
    mdiScaleBathroom,
    mdiShoePrint,
    mdiThermometer,
    mdiWater,
  } from "@mdi/js";
  import { LOOKS } from "./readings.js";

  // A metric's icon in its tinted square.
  let { row, size = 28 } = $props();

  const PATHS = {
    arm: mdiArmFlex,
    fire: mdiFire,
    food: mdiFoodApple,
    map: mdiMapMarkerDistance,
    ruler: mdiRuler,
    stairs: mdiStairs,
    bone: mdiBone,
    heart: mdiHeart,
    heartPulse: mdiHeartPulse,
    lungs: mdiLungs,
    percent: mdiPercentOutline,
    sleep: mdiPowerSleep,
    pulse: mdiPulse,
    run: mdiRun,
    scale: mdiScaleBathroom,
    shoe: mdiShoePrint,
    thermometer: mdiThermometer,
    water: mdiWater,
  };
  const look = $derived(LOOKS[row.key] ?? ["pulse", "teal"]);
</script>

<span class="icon" style:--c="var(--lh-{look[1]})" style:--s="{size}px" aria-hidden="true">
  <svg viewBox="0 0 24 24"><path d={PATHS[look[0]]} /></svg>
</span>

<style>
  .icon {
    flex: none;
    display: grid;
    place-items: center;
    width: var(--s);
    height: var(--s);
    border-radius: calc(var(--s) * 0.32);
    background: color-mix(in srgb, var(--c) 14%, transparent);
  }
  svg {
    width: calc(var(--s) * 0.58);
    height: calc(var(--s) * 0.58);
    fill: var(--c);
  }
</style>
