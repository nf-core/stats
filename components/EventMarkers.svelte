<script context="module">
  export const evidenceInclude = true;
</script>

<script>
  import { getConfigContext, getPropContext } from '@evidence-dev/component-utilities/chartContext';
  import { Query } from '@evidence-dev/sdk/usql';

  /** @type {any} */
  export let data = undefined;
  /** @type {string} */
  export let x = 'start_date';
  /** @type {string} */
  export let endDate = 'end_date';
  /** @type {string} */
  export let label = 'name';
  /** @type {string} */
  export let eventType = 'event_type';
  /** @type {string} */
  export let color = '#236aa4';
  /** @type {'solid' | 'dashed' | 'dotted'} */
  export let lineType = 'dashed';
  /** @type {number} */
  export let lineWidth = 1.5;

  const seriesId = `event-markers-${Math.random().toString(36).slice(2, 10)}`;
  const props = getPropContext();
  const config = getConfigContext();

  function escapeHtml(value) {
    return String(value ?? '')
      .replaceAll('&', '&amp;')
      .replaceAll('<', '&lt;')
      .replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;')
      .replaceAll("'", '&#39;');
  }

  function formatDate(value) {
    if (!value) return '';
    const d = value instanceof Date ? value : new Date(value);
    if (Number.isNaN(d.getTime())) return String(value);
    return d.toLocaleDateString('en-GB', {
      day: 'numeric',
      month: 'short',
      year: 'numeric',
      timeZone: 'UTC',
    });
  }

  function formatTypeLabel(type) {
    if (!type) return '';
    return String(type).charAt(0).toUpperCase() + String(type).slice(1);
  }

  async function updateMarkers(currentData, currentProps) {
    if (!currentProps || !currentData) return;

    if (Query.isQuery(currentData) && !currentData.dataLoaded) {
      await currentData.fetch();
    }

    const rows = Array.isArray(currentData) ? currentData : [...currentData];
    const markLineData = rows
      .filter((row) => row && row[x] != null)
      .map((row) => ({
        xAxis: row[x],
        name: row[label] ?? '',
        eventStart: row[x],
        eventEnd: row[endDate],
        eventType: row[eventType],
      }));

    const series = {
      evidenceSeriesType: 'reference_line',
      id: seriesId,
      type: 'line',
      animation: false,
      silent: false,
      markLine: {
        silent: false,
        symbol: ['none', 'none'],
        animation: false,
        data: markLineData,
        label: { show: false },
        lineStyle: {
          color,
          width: Number(lineWidth),
          type: lineType,
        },
        emphasis: {
          lineStyle: {
            width: Number(lineWidth) + 1.5,
          },
        },
        tooltip: {
          show: true,
          trigger: 'item',
          formatter: (params) => {
            const d = params?.data ?? {};
            const name = escapeHtml(d.name || params?.name || '');
            const startStr = formatDate(d.eventStart);
            const endStr = formatDate(d.eventEnd);
            const dateStr =
              endStr && endStr !== startStr
                ? `${escapeHtml(startStr)} – ${escapeHtml(endStr)}`
                : escapeHtml(startStr);
            const typeStr = escapeHtml(formatTypeLabel(d.eventType));
            const badge = typeStr
              ? `<span style="display:inline-block;margin-left:6px;padding:1px 6px;border-radius:4px;font-size:11px;font-weight:600;color:#fff;background:${escapeHtml(color)};">${typeStr}</span>`
              : '';
            return `<div style="font-weight:600;margin-bottom:2px;">${name}${badge}</div><div style="font-size:12px;opacity:0.85;">${dateStr}</div>`;
          },
        },
      },
    };

    config.update((cfg) => {
      if (!cfg.series) cfg.series = [];
      if (!Array.isArray(cfg.series)) cfg.series = [cfg.series];
      const idx = cfg.series.findIndex((s) => s.id === seriesId);
      if (idx === -1) {
        cfg.series.push(series);
      } else {
        cfg.series[idx] = series;
      }
      return cfg;
    });
  }

  $: updateMarkers(data, $props);
</script>
