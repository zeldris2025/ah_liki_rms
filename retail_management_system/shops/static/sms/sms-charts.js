/* Chart.js house style for the SMS. Loaded right after Chart.js (shops/_chartjs.html), before any page makes a chart,
   so every chart in the system gets the same type, colours, tooltips and entrance animation. Pages that set their own
   colours keep them. */
(function () {
  'use strict';
  if (!window.Chart) return;
  var C = window.Chart, d = C.defaults;
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  d.font.family = "'Inter', 'Segoe UI', system-ui, sans-serif";
  d.font.size = 11.5;
  d.color = '#64748B';
  d.borderColor = '#EDF1F7';
  d.maintainAspectRatio = true;
  if (reduce) { d.animation = false; } else { d.animation.duration = 900; d.animation.easing = 'easeOutQuart'; }
  d.plugins.legend.labels.usePointStyle = true;
  d.plugins.legend.labels.boxWidth = 8;
  d.plugins.legend.labels.boxHeight = 8;
  d.plugins.legend.labels.padding = 14;
  var tip = d.plugins.tooltip;
  tip.backgroundColor = 'rgba(20,36,58,.96)';
  tip.titleColor = '#fff';
  tip.bodyColor = 'rgba(255,255,255,.86)';
  tip.borderColor = 'rgba(200,164,93,.45)';
  tip.borderWidth = 1;
  tip.padding = 11;
  tip.cornerRadius = 10;
  tip.titleFont = { weight: '600', size: 12 };
  tip.bodyFont = { size: 12 };
  tip.boxPadding = 5;
  tip.usePointStyle = true;
  d.elements.bar.borderRadius = 5;
  d.elements.line.cubicInterpolationMode = 'monotone';   // smooth, but never overshoots a real value
  d.elements.line.borderWidth = 2.25;
  d.elements.point.radius = 2.5;
  d.elements.point.hoverRadius = 5;
  d.elements.point.hitRadius = 8;
  d.elements.arc.borderWidth = 2;
  d.elements.arc.borderColor = '#fff';
  if (d.scale && d.scale.grid) { d.scale.grid.color = '#EEF2F7'; }
  if (d.scale && d.scale.border) { d.scale.border.display = false; }

  /* The brand palette, for charts that don't bring their own colours */
  window.SMS = window.SMS || {};
  window.SMS.palette = ['#2457A7', '#0F9D8A', '#C8A45D', '#6B4FBB', '#D9644A', '#3A9BD9', '#8A9A2B', '#B5487A', '#14243A', '#5C7C99'];
  window.SMS.colors = { navy: '#14243A', blue: '#2457A7', gold: '#C8A45D', teal: '#0F9D8A', red: '#C9372C', amber: '#B7791F',
                        grey: '#A9B4C4', light: '#DCE5F2' };
  /* A soft vertical gradient for area fills: SMS.fade(ctx, '#2457A7') */
  window.SMS.fade = function (chartCtx, hex, top, bottom) {
    var area = chartCtx.chart.chartArea;
    if (!area) return hex;
    var g = chartCtx.chart.ctx.createLinearGradient(0, area.top, 0, area.bottom);
    function rgba(a) { var n = parseInt(hex.slice(1), 16); return 'rgba(' + (n >> 16 & 255) + ',' + (n >> 8 & 255) + ',' + (n & 255) + ',' + a + ')'; }
    g.addColorStop(0, rgba(top === undefined ? .28 : top));
    g.addColorStop(1, rgba(bottom === undefined ? 0 : bottom));
    return g;
  };
})();
