// Mention Gap dashboard runtime: Alpine.js for state, Apache ECharts for the gap map, Lucide for icons.
import Alpine from "alpinejs";
import * as echarts from "echarts/core";
import { ScatterChart } from "echarts/charts";
import { GridComponent, TooltipComponent, MarkLineComponent, MarkAreaComponent } from "echarts/components";
import { SVGRenderer } from "echarts/renderers";
import { gauge, pillBars, heatmap, heatLegend, delta } from "./charts.js";
import {
  createIcons, Crosshair, Moon, Sun, Mail, Linkedin, Video, Presentation, Copy, Check, ArrowUpRight,
} from "lucide";

echarts.use([ScatterChart, GridComponent, TooltipComponent, MarkLineComponent, MarkAreaComponent, SVGRenderer]);
const ICONS = { Crosshair, Moon, Sun, Mail, Linkedin, Video, Presentation, Copy, Check, ArrowUpRight };
const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const TIER = { one_to_one: ["1:1", "--series-1"], one_to_few: ["1:few", "--series-2"], one_to_many: ["1:many", "--series-3"] };

function storedTheme() {
  try { return localStorage.getItem("mg-theme"); } catch (_) { return null; }
}

window.dashboard = function () {
  const d = JSON.parse(document.getElementById("dashboard-data").textContent);
  return {
    d,
    theme: storedTheme() || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"),
    charts: [],
    view: "top",
    get top() { return this.d.map.slice(0, 20); },
    get topMax() { return Math.ceil((Math.max(...this.top.map((a) => a.rival), 0.1) * 100 + 5) / 10) * 10; },
    get topTicks() { const step = this.topMax > 40 ? 20 : 10; const t = []; for (let v = 0; v <= this.topMax; v += step) t.push(v); return t; },
    setView(v) { this.view = v; this.$nextTick(() => this.draw()); },
    x(v) { return (v * 100 / this.topMax) * 100; },
    copied: null,
    tiers: TIER,
    sections: [{ id: "test", label: "Test" }, { id: "plays", label: "Plays" }, { id: "content", label: "Content" },
      { id: "qualify", label: "Qualify" }],

    init() {
      document.documentElement.dataset.theme = this.theme;
      this.$nextTick(() => this.draw());
      let t;
      window.addEventListener("resize", () => { clearTimeout(t); t = setTimeout(() => this.draw(), 150); });
    },
    toggleTheme() {
      this.theme = this.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = this.theme;
      try { localStorage.setItem("mg-theme", this.theme); } catch (_) {}
      this.$nextTick(() => this.draw());
    },
    draw() {
      this.charts.forEach((c) => c.dispose());
      this.charts = [];
      this.drawMap();
      createIcons({ icons: ICONS, attrs: { "stroke-width": 1.4 } });
    },

    // Hero: every qualified account, own AI mention coverage (x) vs its strongest competitor's (y).
    drawMap() {
      const el = this.$refs.map;
      if (!el || this.view !== "all") return;
      const narrow = el.clientWidth < 560;
      const ch = echarts.init(el, null, { renderer: "svg" });
      // Fit both axes to the data (one shared range so the diagonal stays at 45 degrees).
      const vals = this.d.map.flatMap((a) => [a.coverage * 100, a.rival * 100]);
      const lo = Math.max(0, Math.floor((Math.min(...this.d.map.map((a) => a.rival * 100)) - 8) / 10) * 10);
      const hi = Math.ceil((Math.max(...vals) + 4) / 10) * 10;
      this._range = [lo, hi];
      // Competitor coverage repeats within a category, so spread identical values a little to stop dots stacking.
      const jitter = (name) => { let h = 0; for (const c of name) h = (h * 31 + c.charCodeAt(0)) >>> 0; return ((h % 1000) / 1000 - 0.5) * 2.4; };
      const series = Object.entries(TIER).map(([tier, [label, v]]) => ({
        name: label, type: "scatter",
        data: this.d.map.filter((a) => a.tier === tier).map((a) => ({
          value: [a.coverage * 100, a.rival * 100 + jitter(a.name), a.name, a.rival_name, a.category, a.acv, label, a.rival * 100],
          symbolSize: Math.max(6, Math.sqrt(a.acv / 1000) * (narrow ? 0.75 : 0.95)),
        })),
        itemStyle: { color: css(v), opacity: tier === "one_to_many" ? 0.62 : 0.92, borderColor: css("--panel"), borderWidth: 1.5 },
        emphasis: { scale: 1.2, itemStyle: { opacity: 1 } },
        z: tier === "one_to_one" ? 5 : tier === "one_to_few" ? 4 : 3,
      }));
      series[2].markLine = {
        silent: true, symbol: "none", lineStyle: { color: css("--ink-3"), type: "dashed", width: 1 },
        label: { formatter: "level with the leader", color: css("--ink-3"), fontSize: 11, position: "insideEndTop" },
        data: [[{ coord: [this._range[0], this._range[0]] }, { coord: [this._range[1], this._range[1]] }]],
      };
      ch.setOption({
        animationDuration: 650,
        grid: { left: 48, right: 12, top: 18, bottom: 44 },
        tooltip: {
          trigger: "item", backgroundColor: css("--panel"), borderColor: "transparent", borderRadius: 12, padding: [10, 12],
          extraCssText: "box-shadow: 0 0 0 1px var(--hair), 0 12px 32px -12px rgba(0,0,0,.25);",
          textStyle: { color: css("--ink"), fontFamily: "Geist Variable", fontSize: 12 },
          formatter: (p) => {
            const [you, , name, rival, cat, acv, tier, them] = p.value;
            return `<b>${name}</b> <span style="color:${css("--ink-3")}">${cat}, ${tier}</span><br>` +
              `Named in ${you.toFixed(0)}% of answers<br>${rival}: ${them.toFixed(0)}%<br>` +
              `<span style="color:${css("--ink-3")}">Deal size if won: $${(acv / 1000).toFixed(0)}K a year</span>`;
          },
        },
        xAxis: {
          type: "value", min: 0, max: this._range[1], name: "How often the account is named in AI answers",
          nameLocation: "middle", nameGap: 30, nameTextStyle: { color: css("--ink-3"), fontSize: 12, fontFamily: "Geist Variable" },
          axisLabel: { color: css("--ink-3"), formatter: "{value}%", fontSize: 11, fontFamily: "Geist Variable" },
          axisLine: { show: false }, axisTick: { show: false },
          splitLine: { lineStyle: { color: css("--hair"), type: [2, 4] } },
        },
        yAxis: {
          type: "value", min: this._range[0], max: this._range[1], name: narrow ? "Top competitor" : "How often its top competitor is named",
          nameLocation: "middle", nameGap: 38, nameTextStyle: { color: css("--ink-3"), fontSize: 12, fontFamily: "Geist Variable" },
          axisLabel: { color: css("--ink-3"), formatter: "{value}%", fontSize: 11, fontFamily: "Geist Variable" },
          axisLine: { show: false }, axisTick: { show: false },
          splitLine: { lineStyle: { color: css("--hair"), type: [2, 4] } },
        },
        series,
      });
      this.charts.push(ch);
    },

    gauge, pillBars, heatmap, heatLegend, delta,
    async copy(text, key) {
      try { await navigator.clipboard.writeText(text); this.copied = key; setTimeout(() => (this.copied = null), 1600); } catch (_) {}
    },
    usd(v, compact = true) {
      v = Number(v || 0);
      if (compact && v >= 1e6) return "$" + (v / 1e6).toFixed(2) + "M";
      if (compact && v >= 1e4) return "$" + Math.round(v / 1e3) + "K";
      return "$" + v.toLocaleString("en-US", { maximumFractionDigits: 0 });
    },
    pct(v, dgt = 0) { return v == null ? "–" : (v * 100).toFixed(dgt) + "%"; },
    w(v, max) { return max ? Math.max(1, (100 * v) / max) : 0; },
  };
};

window.Alpine = Alpine;
Alpine.start();
