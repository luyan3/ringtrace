// The Python exporter supplies the fitted curves, local samples and residuals.
"use strict";
const {report, overview, windows} = window.RINGTRACE;
const lines = report.resonances;
const el = id => document.getElementById(id);
const text = (id, value) => { el(id).textContent = value; };
const number = (value, decimals = 0) => value.toLocaleString("en-US", {
  minimumFractionDigits: decimals, maximumFractionDigits: decimals
});
const order = i => String(i + 1).padStart(2, "0");
const median = values => {
  values.sort((a, b) => a - b);
  const n = values.length;
  return (values[Math.floor((n - 1) / 2)] + values[Math.floor(n / 2)]) / 2;
};
const chinese = /^zh/i.test(navigator.language);
let zh = chinese;
let selected = 3;
let normalized = false;
const tr = (en, cn) => zh ? cn : en;
const words = Array.from(document.querySelectorAll("[data-zh]"));
words.forEach(node => { node.dataset.en = node.textContent; });

const palette = {
  grid: "#dbe6eb", label: "#546c7f", darkGrid: "#315263", darkLabel: "#bed6e1",
  teal: "#00796f", mint: "#75ead4", gold: "#ffb66d", orange: "#c7441d"
};

function buttonState(id, state) {
  el(id).setAttribute("aria-pressed", String(state));
}

function setLanguage(useChinese) {
  zh = useChinese;
  document.documentElement.lang = zh ? "zh-CN" : "en";
  document.title = "RingTrace · " + tr("Silicon microring spectrum", "硅光微环透射谱");
  words.forEach(node => { node.textContent = zh ? node.dataset.zh : node.dataset.en; });
  buttonState("en", !zh);
  buttonState("zh", zh);
  el("guide").href = "https://github.com/luyan3/ringtrace" +
    tr("#try-the-synthetic-chip", "/blob/main/docs/zh-CN.md");
  el("prev").setAttribute("aria-label", tr("Previous resonance", "上一个谐振谷"));
  el("next").setAttribute("aria-label", tr("Next resonance", "下一个谐振谷"));
  el("choices").setAttribute("aria-label", tr("Choose a resonance", "选择谐振谷"));
  el("units").setAttribute("aria-label", tr("Power scale", "功率刻度"));
  el("overview").setAttribute("aria-label", tr(
    "Synthetic sweep from 1528 to 1572 nm with seven transmission dips.",
    "模拟扫描波长范围为 1528 至 1572 nm，含七个谐振谷。"
  ));
  refresh();
}

function select(i) {
  selected = (i + lines.length) % lines.length;
  refresh();
}

lines.forEach((line, i) => {
  const b = document.createElement("button");
  b.textContent = order(i);
  b.addEventListener("click", () => select(i));
  b.addEventListener("keydown", event => {
    const step = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -1, ArrowDown: 1 }[event.key];
    if (step === undefined) return;
    event.preventDefault();
    select(i + step);
    el("choices").children[selected].focus();
  });
  el("choices").appendChild(b);
});

const scale = (low, high, a, b) => n => a + (b - a) * (n - low) / (high - low);
const path = (values, x, y) => values.map((v, i) =>
  `${i ? "L" : "M"}${x(v).toFixed(2)} ${y(v).toFixed(2)}`
).join("");
const segment = (x1, y1, x2, y2, stroke, extra = "") =>
  `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${stroke}" ${extra}/>`;
const label = (x, y, value, color, anchor = "middle") =>
  `<text x="${x}" y="${y}" fill="${color}" text-anchor="${anchor}" font-size="11.5">${value}</text>`;
const point = (x, y, color, r = 2.3, extra = "") =>
  `<circle cx="${x.toFixed(2)}" cy="${y.toFixed(2)}" r="${r}" fill="${color}" ${extra}/>`;

function drawOverview() {
  const svg = el("overview");
  const w = svg.clientWidth, h = svg.clientHeight;
  const left = w < 500 ? 29 : 39, right = w - 9;
  const x = scale(report.start_nm, report.stop_nm, left, right);
  const y = scale(-22, 0, h - 23, 40);
  let content = "";
  for (const tick of [-20, -15, -10, -5, 0]) {
    content += segment(left, y(tick), right, y(tick), palette.darkGrid);
    content += label(left - 7, y(tick) + 4, tick, palette.darkLabel, "end");
  }
  const step = w > 650 ? 5 : 10;
  for (let tick = 1530; tick <= 1570; tick += step) {
    content += label(x(tick), h - 4, tick, palette.darkLabel);
  }
  const active = x(lines[selected].center_nm);
  content += `<rect x="${active - 11}" y="33" width="22" height="${h - 56}" fill="#ffb66d" opacity=".09" rx="5"/>`;
  content += `<path d="${path(overview, d => x(d[0]), d => y(d[1]))}" fill="none" stroke="${palette.mint}" stroke-width="1.8" stroke-linejoin="round"/>`;
  lines.forEach((line, i) => {
    const xx = x(line.center_nm);
    const samples = windows[i].samples;
    const depth = y(Math.min(...samples.map(d => d[1])));
    const active = selected === i;
    const b = el("choices").children[i];
    b.style.left = xx + "px";
    b.setAttribute("aria-pressed", String(active));
    b.setAttribute("aria-label", tr("Line ", "谐振谷 ") + order(i) + ", " + line.center_nm.toFixed(4) + " nm");
    content += segment(xx, 32, xx, depth, active ? palette.gold : palette.mint,
      active ? 'stroke-width="2.3"' : 'stroke-dasharray="2 4" opacity=".65"');
    if (active) content += point(xx, depth, palette.gold, 5.3, 'stroke="#102f42" stroke-width="1.8"');
  });
  svg.innerHTML = content;
}

el("overview").addEventListener("click", event => {
  const mouse = event.clientX - el("overview").getBoundingClientRect().left;
  const distances = Array.from(el("choices").children, b => Math.abs(parseFloat(b.style.left) - mouse));
  select(distances.indexOf(Math.min(...distances)));
});

let samplePositions = [];
function drawDetail() {
  hideCursor();
  const {samples, curve, half_depth_nm} = windows[selected];
  const line = lines[selected];
  const svg = el("fit"), residual = el("residuals");
  const w = svg.clientWidth, h = svg.clientHeight, rh = residual.clientHeight;
  const left = 40, right = w - 9;
  const halfRange = Math.max(...samples.map(v => Math.abs(v[0] - line.center_nm))) * 1000;
  const x = scale(-halfRange, halfRange, left, right);
  const sampleX = v => x((v[0] - line.center_nm) * 1000);
  samplePositions = samples.map(sampleX);
  const measured = normalized ? 4 : 1;
  const modeled = normalized ? 2 : 1;
  const minDb = Math.min(...curve.map(v => v[1]), ...samples.map(v => v[1]));
  const maxDb = Math.max(...samples.map(v => v[1]));
  const low = normalized ? 0 : minDb - 0.7;
  const high = normalized ? 1.05 : maxDb + 0.65;
  const y = scale(low, high, h - 7, 11);
  const ticks = normalized ? [0, 0.25, 0.5, 0.75, 1] : [];
  if (!normalized) {
    const step = high - low > 14 ? 4 : 2;
    for (let t = Math.ceil(low / step) * step; t < high; t += step) ticks.push(t);
  }
  let chart = "";
  for (const tick of ticks) {
    chart += segment(left, y(tick), right, y(tick), palette.grid);
    chart += label(left - 7, y(tick) + 4, tick, palette.label, "end");
  }
  chart += `<path d="${path(curve, sampleX, d => y(d[modeled]))}" fill="none" stroke="${palette.orange}" stroke-width="2.2"/>`;
  for (const s of samples) {
    chart += point(sampleX(s), y(s[measured]), palette.teal, w < 430 ? 1.65 : 2.4,
      'stroke="white" stroke-width=".45" opacity=".86"');
  }
  // Linear half-deficit points convert to different dB values on a tilted baseline.
  const level = (1 + 10 ** (-line.extinction_db / 10)) / 2;
  const edges = half_depth_nm.map((nm, i) => {
    const tilt = line.baseline_db_per_ghz * line.linewidth_ghz * (i === 0 ? .5 : -.5);
    const value = normalized ? level : line.baseline_db + tilt + 10 * Math.log10(level);
    return [sampleX([nm]), y(value)];
  });
  chart += segment(...edges[0], ...edges[1], "#576d93", 'stroke-width="1.9" stroke-dasharray="4 3"');
  for (const [xx, yy] of edges) {
    chart += segment(xx, yy - 5, xx, yy + 5, "#576d93", 'stroke-width="1.9"');
  }
  svg.innerHTML = chart;
  svg.setAttribute("aria-label", tr("Local fit at ", "局部拟合 ") + line.center_nm.toFixed(5) +
    " nm, " + tr("loaded Q ", "加载 Q 值 ") + number(line.loaded_q));
  const maxResidual = Math.max(0.13, ...samples.map(v => Math.abs(v[3]) + 0.005));
  const ry = scale(-maxResidual, maxResidual, rh - 24, 7);
  let marks = "";
  for (const tick of [-0.1, 0, 0.1]) {
    marks += segment(left, ry(tick), right, ry(tick), tick === 0 ? "#94acb7" : palette.grid);
    marks += label(left - 7, ry(tick) + 4, tick, palette.label, "end");
  }
  for (const s of samples) marks += point(sampleX(s), ry(s[3]), palette.teal, w < 430 ? 1.6 : 2.1);
  const step = w < 390 ? 50 : 40;
  const last = Math.floor((halfRange - 8) / step) * step;
  for (let t = -last; t <= last; t += step) marks += label(x(t), rh - 4, t, palette.label);
  residual.innerHTML = marks;
  residual.setAttribute("aria-label", tr("Residual RMS ", "残差均方根 ") +
    line.inlier_rms_db.toFixed(4) + " dB");
}

function hideCursor() {
  el("cursor").hidden = el("tooltip").hidden = true;
}

const graph = document.querySelector(".graph");
graph.addEventListener("pointermove", event => {
  const box = graph.getBoundingClientRect();
  const mouse = event.clientX - box.left;
  const distances = samplePositions.map(px => Math.abs(px - mouse));
  const i = distances.indexOf(Math.min(...distances));
  const px = samplePositions[i];
  const s = windows[selected].samples[i];
  const tooltip = el("tooltip");
  const suffix = normalized ? "" : " dB";
  tooltip.textContent = [
    s[0].toFixed(4) + " nm",
    tr("Sample ", "采样 ") + s[normalized ? 4 : 1].toFixed(4) + suffix,
    tr("Fit ", "拟合 ") + s[normalized ? 5 : 2].toFixed(4) + suffix,
    tr("Residual ", "残差 ") + s[3].toFixed(4) + " dB"
  ].join("\n");
  el("cursor").hidden = tooltip.hidden = false;
  el("cursor").style.left = px + "px";
  tooltip.style.left = Math.max(0, px + 12 + tooltip.offsetWidth > box.width
    ? px - tooltip.offsetWidth - 12 : px + 12) + "px";
});
graph.addEventListener("pointerleave", hideCursor);

function refresh() {
  const line = lines[selected];
  text("index", tr("Resonance ", "谐振谷 ") + order(selected) + " / " + order(lines.length - 1));
  text("center", line.center_nm.toFixed(5) + " nm");
  text("quality", number(line.loaded_q));
  text("uncertainty", "± " + number(line.loaded_q_se));
  text("status", line.flags.length ? line.flags.join(", ") : tr("No flags", "无标记"));
  text("width", line.linewidth_ghz.toFixed(3) + " GHz · " + line.linewidth_pm.toFixed(2) + " pm");
  text("depth", line.extinction_db.toFixed(2) + " dB");
  text("rms", line.inlier_rms_db.toFixed(4) + " dB");
  text("center-error", line.center_se_pm.toFixed(4) + " pm");
  text("retained", (line.samples - line.excluded) + " / " + line.samples);
  drawOverview();
  drawDetail();
}

function powerScale(useNormalized) {
  normalized = useNormalized;
  buttonState("db", !normalized);
  buttonState("normalized", normalized);
  drawDetail();
}

function download(filename, type, content) {
  const url = URL.createObjectURL(new Blob([content], {type}));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 3000);
}

el("csv").onclick = () => {
  const header = "wavelength_nm,power_db,fit_db,residual_db,normalized_power,normalized_fit";
  const rows = windows[selected].samples.map(s => s.join(","));
  download("ringtrace-synthetic-" + order(selected) + ".csv", "text/csv", [header, ...rows, ""].join("\r\n"));
};
el("json").onclick = () => download("ringtrace-synthetic-analysis.json", "application/json",
  JSON.stringify(report, null, 2) + "\n");
el("en").onclick = () => setLanguage(false);
el("zh").onclick = () => setLanguage(true);
el("prev").onclick = () => select(selected - 1);
el("next").onclick = () => select(selected + 1);
el("normalized").onclick = () => powerScale(true);
el("db").onclick = () => powerScale(false);

const gaps = report.spacings.filter(s => !s.flags.length);
text("spacing", number(median(gaps.map(s => s.spacing_ghz)), 2) + " GHz");
text("group", number(median(gaps.map(s => s.group_index)), 4));
setLanguage(chinese);
const observer = new ResizeObserver(() => { drawOverview(); drawDetail(); });
observer.observe(el("overview"));
observer.observe(el("fit"));
