// The Python exporter supplies the fitted curves, local samples and residuals.
"use strict";
if (!window.RINGTRACE) {
  document.querySelector("#waiting p").textContent =
    "Scan unavailable. Reload or open the static report.　光谱数据加载失败，请刷新页面或查看静态报告。";
} else {
  renderReport(window.RINGTRACE);
}

function renderReport({report, overview, windows}) {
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
  const chinese = /^zh/i.test(new URLSearchParams(location.search).get("lang") || navigator.language);
  let zh = chinese;
  let selected = 3;
  let normalized = false;
  const tr = (en, cn) => zh ? cn : en;
  const words = Array.from(document.querySelectorAll("[data-zh]"));
  words.forEach(node => { node.dataset.en = node.textContent; });

  function buttonState(id, state) {
    el(id).setAttribute("aria-pressed", String(state));
  }

  function setLanguage(useChinese) {
    zh = useChinese;
    document.documentElement.lang = zh ? "zh-CN" : "en";
    document.title = "RingTrace | " + tr("Silicon microring spectrum", "硅光微环透射谱");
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
    const first = lines[0], last = lines.at(-1);
    const widths = [first, last].map(d => d.linewidth_pm.toFixed(2) + " pm");
    const qs = [first, last].map(d => number(d.loaded_q));
    text("trend", tr(
      "From the first dip to the last, the linewidth grows from " + widths[0] + " to " + widths[1] +
        ". Loaded Q falls from " + qs[0] + " to " + qs[1] + ".",
      "从第一个谐振谷到最后一个，线宽从 " + widths[0] + " 增至 " + widths[1] +
        "，加载 Q 值从 " + qs[0] + " 降至 " + qs[1] + "。"
    ));
    refresh();
  }

  function select(i) {
    selected = (i + lines.length) % lines.length;
    refresh();
  }

  lines.forEach((line, i) => {
    const b = document.createElement("button");
    b.textContent = i + 1;
    b.addEventListener("click", () => select(i));
    b.addEventListener("keydown", event => {
      const step = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -1, ArrowDown: 1 }[event.key];
      if (step === undefined) return;
      event.preventDefault();
      select(i + step);
      el("choices").children[selected].focus();
    });
    el("choices").appendChild(b);
    const row = el("lines").insertRow();
    const link = document.createElement("button");
    link.textContent = line.center_nm.toFixed(5);
    link.onclick = () => {
      select(i);
      el("choices").children[i].focus({preventScroll:true});
      el("scan").scrollIntoView({block:"start"});
    };
    row.insertCell().appendChild(link);
    for (const value of [line.linewidth_pm.toFixed(2), line.extinction_db.toFixed(2), number(line.loaded_q)])
      row.insertCell().textContent = value;
  });

  const scale = (low, high, a, b) => n => a + (b - a) * (n - low) / (high - low);
  const path = (values, x, y) => values.map((v, i) =>
    (i ? "L" : "M") + x(v).toFixed(2) + " " + y(v).toFixed(2)
  ).join("");
  const seg = (x1, y1, x2, y2, stroke, extra = "") =>
    '<path d="M' + x1 + ' ' + y1 + 'L' + x2 + ' ' + y2 + '" stroke="' + stroke + '" ' + extra + '/>';
  const label = (x, y, value, color = "var(--soft)", anchor = "middle", size = 13, extra = "") =>
    '<text x="' + x + '" y="' + y + '" fill="' + color + '" text-anchor="' + anchor +
    '" font-size="' + size + '" ' + extra + '>' + value + '</text>';
  const point = (x, y, color, radius, extra = "") =>
    '<circle cx="' + x.toFixed(2) + '" cy="' + y.toFixed(2) + '" fill="' + color +
    '" r="' + radius + '" ' + extra + '/>';
  const linePath = (d, stroke, width) =>
    '<path d="' + d + '" fill="none" stroke="' + stroke + '" stroke-width="' +
    width + '" stroke-linejoin="round" stroke-linecap="round"/>';
  const rose = 'var(--rose)', ink = 'var(--ink)', rule = 'var(--rule)';
  const tickText = n => String(n).replace('-', '−');
  function size(svg) {
    const w = svg.clientWidth, h = svg.clientHeight;
    svg.setAttribute("viewBox", "0 0 " + w + " " + h);
    return [w, h];
  }

  function drawOverview() {
    const svg = el("overview");
    const [w, h] = size(svg);
    const left = w < 480 ? 29 : 41, right = w - (w < 480 ? 15 : 11);
    const x = scale(report.start_nm, report.stop_nm, left, right);
    const y = scale(-22, 0, h - 26, 40);
    let chart = "";
    for (const tick of [-20, -15, -10, -5, 0]) {
      chart += seg(left, y(tick), right, y(tick), rule);
      chart += label(left - 7, y(tick) + 4, tickText(tick), undefined, "end", w < 500 ? 11 : 13);
    }
    const step = w > 640 ? 5 : 10;
    for (let tick = 1530; tick <= 1570; tick += step) {
      chart += label(x(tick), h - 4, tick, undefined, "middle", w < 480 ? 11.5 : 13);
    }
    const activeX = x(lines[selected].center_nm);
    el("scan").style.setProperty("--focus-x", (activeX - .5) + "px");
    const trace = path(overview, d => x(d[0]), d => y(d[1]));
    chart += linePath(trace, ink, 1.65);
    const line = lines[selected];
    const x1 = x(line.fit_start_nm), x2 = x(line.fit_stop_nm);
    // The magnifier spans the exact local window, usually only a few CSS pixels.
    chart += '<clipPath id="cut"><rect x="' + (x1 - 1.4) + '" width="' + (x2 - x1 + 2.8) +
             '" height="' + h + '"/></clipPath><g clip-path="url(#cut)">' +
             linePath(trace, rose, 2.9) + '</g>';
    lines.forEach((resonance, i) => {
      const xx = x(resonance.center_nm);
      const depth = y(Math.min(...windows[i].samples.map(d => d[1])));
      const active = i === selected;
      const b = el("choices").children[i];
      b.style.left = xx + "px";
      b.setAttribute("aria-pressed", String(active));
      b.setAttribute("aria-label", tr("Resonance ", "谐振谷 ") + (i + 1) + ", " +
        resonance.center_nm.toFixed(4) + " nm");
      const row = el("lines").children[i];
      row.setAttribute("aria-current", String(active));
      chart += seg(xx, 35, xx, y(resonance.baseline_db) - 5, active ? rose : "var(--soft)",
        'stroke-dasharray="2 3"');
      if (active) {
        chart += seg(xx, depth, xx, h - 24, rose, 'stroke-dasharray="2 3"');
        chart += point(xx, depth, rose, 5.5, 'stroke="var(--mint)" stroke-width="2"');
        if (window.innerWidth > 880) {
          const towardRight = i < lines.length - 1;
          const side = towardRight ? 1 : -1;
          chart += label(xx + 10 * side, depth + 4, resonance.center_nm.toFixed(3) + " nm",
            rose, towardRight ? "start" : "end", 13, 'font-weight="600"');
        }
      }
    });
    svg.innerHTML = chart;
    const beam = el("beam");
    const [, bh] = size(beam);
    const detailRight = el("fit").clientWidth - 12;
    const detailLeft = inset(el("fit").clientWidth);
    const points = [[x1,0],[x2,0],[detailRight,bh],[detailLeft,bh]];
    beam.innerHTML = '<polygon points="' + points.map(p => p.join(",")).join(" ") +
      '" fill="var(--lit)"/>' + seg(x1,0,detailLeft,bh,rose,'opacity=".54"') +
      seg(x2,0,detailRight,bh,rose,'opacity=".54"') + seg(detailLeft,bh-.5,detailRight,bh-.5,rose);
  }

  el("overview").addEventListener("click", event => {
    const mouse = event.clientX - el("overview").getBoundingClientRect().left;
    const distances = Array.from(el("choices").children, b => Math.abs(parseFloat(b.style.left) - mouse));
    select(distances.indexOf(Math.min(...distances)));
  });

  const inset = w => w < 430 ? 34 : 41;
  let samplePositions = [];

  function drawDetail() {
    const {samples, curve, half_depth_nm} = windows[selected];
    const line = lines[selected];
    const svg = el("fit"), residual = el("residuals");
    const [w,h] = size(svg), [,rh] = size(residual);
    const left = inset(w), right = w - 12;
    // Use the real extent of the fitted wavelengths, including the slight
    // asymmetry of the sample window relative to its fitted center.
    const offset = nm => (nm - line.center_nm) * 1000;
    const x = scale(offset(samples[0][0]), offset(samples.at(-1)[0]), left, right);
    const sampleX = v => x(offset(v[0]));
    samplePositions = samples.map(sampleX);
    const measured = normalized ? 4 : 1;
    const modeled = normalized ? 2 : 1;
    const minDb = Math.min(...curve.map(v => v[1]), ...samples.map(v => v[1]));
    const maxDb = Math.max(...samples.map(v => v[1]));
    const low = normalized ? 0 : minDb - .8;
    const high = normalized ? 1.06 : maxDb + .65;
    const y = scale(low, high, h - 8, 11);
    const ticks = normalized ? [0, .25, .5, .75, 1] : [];
    if (!normalized) {
      const step = high - low > 14 ? 4 : 2;
      for (let t = Math.ceil(low / step) * step; t < high; t += step) ticks.push(t);
    }
    const font = w < 450 ? 11.5 : 13;
    let chart = "";
    for (const tick of ticks) {
      chart += seg(left, y(tick), right, y(tick), rule, 'opacity=".75"');
      chart += label(left - 7, y(tick) + 4, tickText(tick), undefined, "end", font);
    }
    chart += seg(x(0), 11, x(0), h - 2, rule, 'stroke-dasharray="3 4"');
    chart += linePath(path(curve, sampleX, d => y(d[modeled])), rose, 2.8);
    for (const s of samples) {
      chart += point(sampleX(s), y(s[measured]), ink, w < 430 ? 1.5 : 2.25,
        'stroke="var(--paper)" stroke-width=".55"');
    }
    // Linear half-deficit points map to different dB values on a tilted baseline.
    const level = (1 + 10 ** (-line.extinction_db / 10)) / 2;
    const edges = half_depth_nm.map((nm, i) => {
      const tilt = line.baseline_db_per_ghz * line.linewidth_ghz * (i === 0 ? .5 : -.5);
      const value = normalized ? level : line.baseline_db + tilt + 10 * Math.log10(level);
      return [x(offset(nm)), y(value)];
    });
    chart += seg(...edges[0], ...edges[1], ink, 'stroke-width="1.6"');
    for (const [xx, yy] of edges) chart += seg(xx, yy - 6, xx, yy + 6, ink, 'stroke-width="1.8"');
    const stamp = line.linewidth_pm.toFixed(2) + " pm";
    const [edgeX, edgeY] = edges[1];
    // Keep the width outside the narrowest part of the dip.
    const noteX = edgeX + (right - edgeX) * .32;
    const noteY = edgeY + (normalized ? 26 : 34);
    chart += '<path d="M' + (edgeX + 3) + ' ' + edgeY + 'L' + noteX + ' ' + (noteY - 12) +
      'H' + (noteX + 22) + '" fill="none" stroke="var(--soft)"/>';
    const widthLabel = w > 495 ? tr("FWHM ", "线宽 ") + stamp : stamp;
    chart += label(noteX - 2, noteY + 4, widthLabel, ink, "start", w < 430 ? 12 : 15, 'font-weight="600"');
    // Direct labels point to the samples and to the continuous model.
    const anchor = samples[Math.floor(samples.length * .15)];
    const sx = sampleX(anchor), sy = y(anchor[measured]);
    chart += seg(sx, sy + 6, sx, sy + 21, ink);
    chart += label(sx, sy + 36, tr("Samples", "采样点"), ink, "middle", font);
    const targetY = h * .85;
    const nearest = curve.filter(d => d[0] < line.center_nm).reduce((a,b) =>
      Math.abs(y(a[modeled]) - targetY) < Math.abs(y(b[modeled]) - targetY) ? a : b);
    const name = w < 415 ? tr("Fit", "拟合") : tr("Lorentzian fit", "洛伦兹拟合");
    const lx = x(0) - (w < 415 ? 42 : Math.min(w * .17, 140));
    const ly = y(nearest[modeled]);
    chart += seg(lx + 5, ly, sampleX(nearest) - 6, ly, rose);
    chart += label(lx, ly + 4, name, rose, "end", font, 'font-weight="600"');
    svg.innerHTML = chart;
    svg.setAttribute("aria-label", tr("Lorentzian fit at ", "洛伦兹拟合中心 ") + line.center_nm.toFixed(5) +
      " nm, " + tr("linewidth ", "线宽 ") + stamp + tr(", loaded Q ", "，加载 Q 值 ") +
      number(line.loaded_q));
    const maxResidual = Math.max(.135, ...samples.map(v => Math.abs(v[3]) + .01));
    const ry = scale(-maxResidual, maxResidual, rh - 24, 5);
    let marks = "";
    for (const tick of [-.1, 0, .1]) {
      marks += seg(left, ry(tick), right, ry(tick), tick === 0 ? "var(--soft)" : rule);
      marks += label(left - 7, ry(tick) + 4, tickText(tick), undefined, "end", font);
    }
    for (const s of samples) marks += point(sampleX(s), ry(s[3]), ink, w < 430 ? 1.55 : 2);
    const step = w < 450 ? 50 : 40;
    for (let t = -200; t <= 200; t += step) {
      if (x(t) >= left + 7 && x(t) < right - 5)
        marks += label(x(t), rh - 4, tickText(t), undefined, "middle", font);
    }
    residual.innerHTML = marks;
    residual.setAttribute("aria-label", tr("Residual RMS ", "残差均方根 ") + line.inlier_rms_db.toFixed(4) + " dB");
    const slider = el("probe");
    slider.max = samples.length - 1;
    slider.value = closestPosition(x(0));
    slider.setAttribute("aria-label", tr("Read a sample, fit and residual", "逐点查看采样值、拟合值和残差"));
    hideCursor();
    if (slider === document.activeElement) showSample(+slider.value);
  }

  const closestPosition = px => {
    const distances = samplePositions.map(p => Math.abs(p - px));
    return distances.indexOf(Math.min(...distances));
  };
  const graph = document.querySelector(".graph");
  function hideCursor() {
    el("cursor").hidden = el("tooltip").hidden = true;
  }
  function showSample(i) {
    const box = graph.getBoundingClientRect();
    const px = samplePositions[i];
    const s = windows[selected].samples[i];
    const tooltip = el("tooltip");
    const suffix = normalized ? "" : " dB";
    const result = [
      s[0].toFixed(4) + " nm",
      tr("Sample ", "采样 ") + s[normalized ? 4 : 1].toFixed(4) + suffix,
      tr("Fit ", "拟合 ") + s[normalized ? 5 : 2].toFixed(4) + suffix,
      tr("Residual ", "残差 ") + s[3].toFixed(4) + " dB"
    ].join("\n");
    tooltip.textContent = result;
    el("probe").value = i;
    el("probe").setAttribute("aria-valuetext", result.replaceAll("\n", ", "));
    el("cursor").hidden = tooltip.hidden = false;
    el("cursor").style.left = px + "px";
    tooltip.style.left = Math.max(0, px + 12 + tooltip.offsetWidth > box.width
      ? px - tooltip.offsetWidth - 12 : px + 12) + "px";
  }
  function pointAt(event) {
    showSample(closestPosition(event.clientX - graph.getBoundingClientRect().left));
  }
  graph.addEventListener("pointermove", event => {
    if (event.pointerType !== "touch") pointAt(event);
  });
  graph.addEventListener("pointerleave", event => {
    if (event.pointerType !== "touch" && document.activeElement !== el("probe")) hideCursor();
  });
  graph.addEventListener("click", event => {
    el("probe").focus({preventScroll: true});
    pointAt(event);
  });
  el("probe").oninput = el("probe").onfocus = () => showSample(+el("probe").value);
  el("probe").onblur = hideCursor;
  el("probe").onkeydown = event => { if (event.key === "Escape") el("probe").blur(); };

  function refresh() {
    const line = lines[selected];
    text("index", tr("Resonance " + (selected+1) + " of " + lines.length, "第 " + (selected+1) + " 个谐振谷，共 " + lines.length + " 个"));
    text("center", line.center_nm.toFixed(5) + " nm");
    text("selection", line.center_nm.toFixed(5) + " nm");
    text("quality", number(line.loaded_q));
    text("uncertainty", "± " + number(line.loaded_q_se));
    text("status", line.flags.length ? line.flags.join(", ") : tr("No flags", "未见异常标记"));
    text("width", line.linewidth_ghz.toFixed(3) + " GHz / " + line.linewidth_pm.toFixed(2) + " pm");
    text("depth", line.extinction_db.toFixed(2) + " dB");
    text("rms", line.inlier_rms_db.toFixed(4) + " dB");
    text("rms-note", tr("RMS ", "均方根 ") + line.inlier_rms_db.toFixed(4) + " dB");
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
  el("waiting").hidden = true;
  setLanguage(chinese);
  const observer = new ResizeObserver(() => { drawOverview(); drawDetail(); });
  observer.observe(el("overview"));
  observer.observe(el("fit"));
}
