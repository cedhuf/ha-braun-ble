<script>
  // Small charts drawn as plain SVG: lines, daily bars, blood pressure sticks, hourly ranges, sleep stages.
  let { kind, data, height = 44, color } = $props();

  let width = $state(0);
  const W = $derived(width || 300);
  const LANES = { awake: 0, rem: 1, core: 2, asleep: 2, deep: 3 };

  const shapes = $derived.by(() => {
    const h = height;
    if (kind === "line") {
      if (data.length < 2) return null;
      const t0 = data[0][0];
      const span = data.at(-1)[0] - t0 || 1;
      const values = data.map(([, v]) => v);
      const lo = Math.min(...values);
      const range = Math.max(...values) - lo || 1;
      const pts = data.map(([at, v]) => [((at - t0) / span) * W, h - 4 - ((v - lo) / range) * (h - 8)]);
      const d = pts.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`).join("");
      return { line: d, area: `${d}L${W} ${h}L0 ${h}Z`, dots: data.length <= 40 && h > 60 ? pts : [] };
    }
    if (kind === "bars") {
      const { values, mean } = data;
      const top = Math.max(...values, mean) * 1.08 || 1;
      const gap = values.length > 10 ? 4 : 8;
      const bw = (W - gap * (values.length - 1)) / values.length;
      return {
        bars: values.map((v, i) => ({ x: i * (bw + gap), y: h - (v / top) * h, w: bw, h: (v / top) * h, last: i === values.length - 1 })),
        mean: h - (mean / top) * h,
      };
    }
    if (kind === "range") {
      // data: [[low, high] or null, ...], one slot each, values in the unit, the last one highlighted
      const all = data.filter(Boolean).flat();
      const lastAt = data.findLastIndex(Boolean);
      const lo = Math.min(...all) - 5;
      const hi = Math.max(...all) + 5;
      const y = (v) => h - ((v - lo) / (hi - lo)) * h;
      const gap = data.length > 20 ? 4 : 8;
      const bw = (W - gap * (data.length - 1)) / data.length;
      return {
        ranges: data
          .map((r, i) => r && { x: i * (bw + gap), w: bw, top: y(r[1]), bottom: y(r[0]), last: i === lastAt })
          .filter(Boolean),
      };
    }
    if (kind === "pressure") {
      // data: [[systolic, diastolic], ...]; the band is the 80 to 120 reference
      const all = data.flat();
      const lo = Math.min(70, ...all) - 5;
      const hi = Math.max(130, ...all) + 5;
      const y = (v) => h - ((v - lo) / (hi - lo)) * h;
      const step = data.length > 1 ? W / (data.length - 1) : 0;
      const pad = 4;
      return {
        band: { top: y(120), bottom: y(80) },
        sticks: data.map(([s, d], i) => ({ x: data.length > 1 ? pad + i * ((W - 2 * pad) / (data.length - 1)) : W / 2, top: y(s), bottom: y(d), last: i === data.length - 1 })),
        step,
      };
    }
    if (kind === "stages") {
      // data: [[start, end, stage], ...] of one night
      if (!data.length) return null;
      const t0 = data[0][0];
      const span = Math.max(...data.map((s) => s[1])) - t0 || 1;
      const lane = h / 4;
      return {
        blocks: data.map(([a, b, stage]) => ({
          x: ((a - t0) / span) * W,
          w: Math.max(((b - a) / span) * W - 1, 0.8),
          y: LANES[stage] * lane + 2,
          h: lane - 4,
          stage,
        })),
      };
    }
    if (kind === "split") {
      // data: [[stage, minutes], ...] as one horizontal strip
      const total = data.reduce((sum, [, m]) => sum + m, 0) || 1;
      let x = 0;
      return {
        split: data.map(([stage, m]) => {
          const w = (m / total) * W;
          const part = { x, w: Math.max(w - 2, 0), stage };
          x += w;
          return part;
        }),
      };
    }
    return null;
  });
</script>

<div class="spark" bind:clientWidth={width} style:height="{height}px">
{#if shapes}
  <svg viewBox="0 0 {W} {height}" style:height="{height}px" style:--c={color} aria-hidden="true">
    {#if kind === "line"}
      <path d={shapes.area} class="area" />
      <path d={shapes.line} class="stroke" />
      {#each shapes.dots as [x, y], i (i)}<circle cx={x} cy={y} r="2.4" class="fill" />{/each}
    {:else if kind === "bars"}
      {#each shapes.bars as b, i (i)}<rect x={b.x} y={b.y} width={b.w} height={b.h} rx="4" class="fill" class:dim={!b.last} />{/each}
      <line x1="0" x2={W} y1={shapes.mean} y2={shapes.mean} class="mean" />
    {:else if kind === "range"}
      {#each shapes.ranges as r, i (i)}
        <rect x={r.x} y={r.top} width={r.w} height={Math.max(r.bottom - r.top, 3)} rx={Math.min(r.w / 2, 4)} class="fill" class:dim={!r.last} />
      {/each}
    {:else if kind === "pressure"}
      <rect x="0" y={shapes.band.top} width={W} height={shapes.band.bottom - shapes.band.top} class="band" />
      {#each shapes.sticks as s, i (i)}
        <g class:dim={!s.last}>
          <line x1={s.x} x2={s.x} y1={s.top} y2={s.bottom} class="stick" />
          <circle cx={s.x} cy={s.top} r="2.8" class="fill" />
          <circle cx={s.x} cy={s.bottom} r="2.6" class="hollow" />
        </g>
      {/each}
    {:else if kind === "stages"}
      {#each shapes.blocks as b, i (i)}<rect x={b.x} y={b.y} width={b.w} height={b.h} rx="2.5" fill="var(--lh-{b.stage})" />{/each}
    {:else if kind === "split"}
      {#each shapes.split as p, i (i)}<rect x={p.x} y="0" width={p.w} height={height} rx="3" fill="var(--lh-{p.stage})" />{/each}
    {/if}
  </svg>
{/if}
</div>

<style>
  .spark {
    width: 100%;
  }
  svg {
    display: block;
    width: 100%;
    animation: appear 160ms ease-out;
    overflow: visible;
  }
  .area {
    fill: var(--c);
    opacity: 0.1;
  }
  .stroke {
    fill: none;
    stroke: var(--c);
    stroke-width: 2;
    stroke-linejoin: round;
    vector-effect: non-scaling-stroke;
  }
  .fill {
    fill: var(--c);
  }
  .dim {
    opacity: 0.3;
  }
  .mean {
    stroke: var(--c);
    stroke-dasharray: 4 4;
    opacity: 0.7;
    vector-effect: non-scaling-stroke;
  }
  .band {
    fill: var(--c);
    opacity: 0.07;
  }
  .stick {
    stroke: var(--c);
    stroke-width: 2;
    vector-effect: non-scaling-stroke;
  }
  .hollow {
    fill: var(--card-background-color);
    stroke: var(--c);
    stroke-width: 1.5;
    vector-effect: non-scaling-stroke;
  }
  /* Data that arrives after the page fades in rather than pops. */
  @keyframes appear {
    from {
      opacity: 0;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    svg {
      animation: none;
    }
  }
</style>
