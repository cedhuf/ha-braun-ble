<script>
  let { row, points, days, t, lang, height = 180 } = $props();

  let el;
  let chart = $state(null);

  const DAY = 86400000;
  const hours = (minutes) => minutes / 60;

  function css(name, fallback) {
    return getComputedStyle(el).getPropertyValue(name).trim() || fallback;
  }

  function option() {
    const text = css("--secondary-text-color", "#727272");
    const line = css("--divider-color", "rgba(0,0,0,.12)");
    const colors = [css("--primary-color", "#03a9f4"), css("--accent-color", "#ff9800")];
    const number = new Intl.NumberFormat(lang, { maximumFractionDigits: row.duration ? 1 : row.digits });
    const value = (v) => (row.duration ? `${Math.floor(v)} h ${String(Math.round((v % 1) * 60)).padStart(2, "0")}` : `${number.format(v)} ${row.unit}`.trim());
    const when = new Intl.DateTimeFormat(lang, row.daily ? { day: "numeric", month: "short" } : { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
    const series = row.metrics.map((metric, i) => {
      const data = (points[metric] ?? []).map(([at, v]) => [at, row.duration ? hours(v) : v]);
      return row.daily
        ? { type: "bar", name: t(row.key), data, barMaxWidth: 14, itemStyle: { color: colors[i], borderRadius: [3, 3, 0, 0] } }
        : {
            type: "line",
            name: row.metrics.length > 1 ? t(metric) : t(row.key),
            data,
            color: colors[i],
            lineStyle: { width: 2 },
            symbol: "circle",
            symbolSize: 6,
            showSymbol: data.length < 90,
          };
    });
    return {
      animation: false,
      grid: { left: 8, right: 12, top: 12, bottom: 4, containLabel: true },
      tooltip: {
        trigger: "axis",
        backgroundColor: css("--card-background-color", "#fff"),
        borderColor: line,
        textStyle: { color: css("--primary-text-color", "#212121"), fontSize: 13 },
        axisPointer: { type: "line", lineStyle: { color: line } },
        formatter: (items) =>
          `${when.format(items[0].value[0])}<br>` + items.map((item) => `${item.marker}${value(item.value[1])}`).join("<br>"),
      },
      xAxis: {
        type: "time",
        min: days ? Date.now() - days * DAY : undefined,
        max: Date.now(),
        axisLine: { lineStyle: { color: line } },
        axisTick: { show: false },
        axisLabel: { color: text, hideOverlap: true },
        splitLine: { show: false },
      },
      yAxis: {
        type: "value",
        scale: !row.daily,
        splitNumber: 3,
        axisLabel: { color: text, formatter: (v) => number.format(v) },
        splitLine: { lineStyle: { color: line, type: [3, 3] } },
      },
      series,
    };
  }

  $effect(() => {
    let disposed = false;
    let observer;
    import("./echarts.js").then(({ default: echarts }) => {
      if (disposed) return;
      chart = echarts.init(el, null, { renderer: "svg", locale: lang.startsWith("fr") ? "FR" : "EN" });
      observer = new ResizeObserver(() => chart.resize());
      observer.observe(el);
    });
    return () => {
      disposed = true;
      observer?.disconnect();
      chart?.dispose();
    };
  });

  $effect(() => {
    if (chart) chart.setOption(option(), true);
  });
</script>

<div class="chart" class:ready={chart} style:height="{height}px" bind:this={el} role="img" aria-label={t(row.key)}></div>

<style>
  .chart {
    width: 100%;
    opacity: 0;
    transition: opacity 160ms ease-out;
  }
  .chart.ready {
    opacity: 1;
  }
  @media (prefers-reduced-motion: reduce) {
    .chart {
      transition: none;
    }
  }
</style>
