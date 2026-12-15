/* =============================================================================
   VoxBooking AI — shared chart helpers (assets/js/charts.js)
   Thin Chart.js wrappers with theme colours; re-render on language switch.
============================================================================= */
(function () {
  "use strict";

  var XB = window.XB;
  if (!window.Chart) { window.XBCharts = { refreshAll: function () {} }; return; }

  Chart.defaults.color = "#a9b6cb";
  Chart.defaults.borderColor = "rgba(148,163,184,0.12)";
  Chart.defaults.font.family = "'Inter', 'Vazirmatn', sans-serif";
  Chart.defaults.font.size = 11.5;
  Chart.defaults.plugins.legend.labels.boxWidth = 10;
  Chart.defaults.plugins.legend.labels.boxHeight = 10;
  Chart.defaults.plugins.tooltip.backgroundColor = "rgba(12,18,32,0.95)";
  Chart.defaults.plugins.tooltip.borderColor = "rgba(148,163,184,0.3)";
  Chart.defaults.plugins.tooltip.borderWidth = 1;
  Chart.defaults.plugins.tooltip.padding = 10;

  var registry = [];

  var charts = {
    create: function (canvasId, config) {
      var canvas = document.getElementById(canvasId);
      if (!canvas) return null;
      var chart = new Chart(canvas, config);
      registry.push({ id: canvasId, config: config, chart: chart });
      return chart;
    },

    line: function (canvasId, labels, datasets) {
      return charts.create(canvasId, {
        type: "line",
        data: {
          labels: labels,
          datasets: datasets.map(function (set, index) {
            return Object.assign({
              borderColor: ["#22d3ee", "#f87171", "#8b5cf6"][index % 3],
              backgroundColor: ["rgba(34,211,238,0.16)", "rgba(248,113,113,0.14)", "rgba(139,92,246,0.14)"][index % 3],
              fill: true, tension: 0.38, borderWidth: 2, pointRadius: 0, pointHoverRadius: 4
            }, set);
          })
        },
        options: {
          responsive: true, maintainAspectRatio: false,
          plugins: { legend: { display: datasets.length > 1, position: "bottom" } },
          scales: {
            x: { grid: { display: false }, ticks: { maxTicksLimit: 8 } },
            y: { beginAtZero: true, ticks: { precision: 0 } }
          }
        }
      });
    },

    bars: function (canvasId, labels, datasets) {
      return charts.create(canvasId, {
        type: "bar",
        data: {
          labels: labels,
          datasets: datasets.map(function (set, index) {
            return Object.assign({
              backgroundColor: ["rgba(34,211,238,0.75)", "rgba(139,92,246,0.75)"][index % 2],
              borderRadius: 5, borderSkipped: false, maxBarThickness: 26
            }, set);
          })
        },
        options: {
          responsive: true, maintainAspectRatio: false,
          plugins: { legend: { display: datasets.length > 1, position: "bottom" } },
          scales: {
            x: { grid: { display: false } },
            y: { beginAtZero: true, ticks: { precision: 0 } }
          }
        }
      });
    },

    doughnut: function (canvasId, labels, values, colors) {
      return charts.create(canvasId, {
        type: "doughnut",
        data: {
          labels: labels,
          datasets: [{
            data: values,
            backgroundColor: colors,
            borderColor: "rgba(6,10,19,0.9)",
            borderWidth: 2, hoverOffset: 6
          }]
        },
        options: {
          responsive: true, maintainAspectRatio: false,
          cutout: "66%",
          plugins: { legend: { position: "bottom" } }
        }
      });
    },

    refreshAll: function () {
      registry.forEach(function (entry) {
        var canvas = document.getElementById(entry.id);
        if (!canvas) return;
        entry.chart.destroy();
        var fresh = new Chart(canvas, entry.config);
        entry.chart = fresh;
      });
    }
  };

  window.XBCharts = charts;

  document.addEventListener("xb:lang", function () {
    charts.refreshAll();
  });
})();
