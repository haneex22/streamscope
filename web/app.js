"use strict";
const $ = (id) => document.getElementById(id);
const fmt = (x) => x.toLocaleString("ru-RU", { maximumFractionDigits: 2 });
const time = (t) => new Date(t * 1000).toLocaleTimeString("ru-RU");
let seconds = 60,
  stream,
  paused = false,
  last;
function statusLabel(s, ok = false) {
  $("status").textContent = s;
  $("status").classList.toggle("on", ok);
}
function connect() {
  stream?.close();
  paused = false;
  $("pause").textContent = "Ⅱ　Пауза";
  statusLabel("Подключение");
  const query = new URLSearchParams({
    seconds,
    source: $("source").value,
    service: $("service").value,
  });
  stream = new EventSource("/api/live?" + query);
  stream.onerror = () => statusLabel("Повтор связи");
  stream.onmessage = (e) => {
    last = JSON.parse(e.data);
    statusLabel("В эфире", true);
    $("csv").href = "/api/export?" + query + "&end=" + last.ts;
    render(last);
  };
}
function draw(id, key, color, d) {
  const el = $(id),
    ctx = el.getContext("2d"),
    w = el.clientWidth,
    h = el.clientHeight;
  const ratio = devicePixelRatio;
  el.width = w * ratio;
  el.height = h * ratio;
  ctx.scale(ratio, ratio);
  const bottom = h - 25,
    start = d.ts - d.seconds + 1;
  const max = Math.max(1, ...d.series.map((p) => p[key])) * 1.1;
  const x = (t) => 49 + ((w - 76) * (t - start)) / (d.seconds - 1);
  const y = (v) => bottom - ((bottom - 9) * v) / max;
  ctx.font = "11px Segoe UI";
  ctx.fillStyle = "#667391";
  for (let i = 0; i < 5; i++) {
    let v = (max * i) / 4;
    ctx.fillText(fmt(Math.round(v)), 0, y(v) + 4);
    ctx.fillStyle = "#edf0f7";
    ctx.fillRect(48, y(v), w - 72, 1);
    ctx.fillStyle = "#667391";
  }
  ctx.textAlign = "center";
  const ticks = w < 450 ? 3 : 5;
  for (let i = 0; i < ticks; i++) {
    const t = start + Math.round((i * (d.seconds - 1)) / (ticks - 1));
    ctx.fillText(time(t), x(t), h - 4);
  }
  const gradient = ctx.createLinearGradient(0, 0, 0, bottom);
  gradient.addColorStop(0, color + "44");
  gradient.addColorStop(1, color + "04");
  ctx.fillStyle = gradient;
  ctx.strokeStyle = color;
  ctx.lineWidth = 2;
  // Keep gaps between disconnected samples visible.
  let run = [];
  function paint() {
    if (!run.length) return;
    ctx.beginPath();
    for (const p of run) ctx.lineTo(x(p.ts), y(p[key]));
    ctx.stroke();
    const end = run.at(-1);
    ctx.lineTo(x(end.ts), bottom);
    ctx.lineTo(x(run[0].ts), bottom);
    ctx.fill();
    ctx.beginPath();
    ctx.arc(x(end.ts), y(end[key]), 3, 0, 2 * Math.PI);
    ctx.fillStyle = color;
    ctx.fill();
    ctx.fillStyle = gradient;
    run = [];
  }
  for (const p of d.series) {
    if (run.length && p.ts !== run.at(-1).ts + 1) paint();
    run.push(p);
  }
  paint();
  el.onpointermove = (e) => {
    const t =
      start + Math.round(((e.offsetX - 49) * (d.seconds - 1)) / (w - 76));
    const p = d.series.find((p) => p.ts === t);
    const tip = $("tip");
    tip.hidden = !p;
    if (p) {
      tip.textContent =
        time(t) + " · " + fmt(p[key]) + (key === "n" ? " соб./с" : " мс");
      tip.style.left =
        Math.max(
          0,
          Math.min(innerWidth - tip.offsetWidth - 5, e.clientX + 10),
        ) + "px";
      tip.style.top = e.clientY - 45 + "px";
    }
  };
  el.onpointerleave = () => ($("tip").hidden = true);
}
function render(d) {
  $("clock").textContent = time(d.ts);
  $("empty").hidden = !!d.summary.n;
  $("sample").hidden = d.source !== "api" || !!$("service").value;
  if (!$("service").value) {
    const names = d.services.map((s) => s.service);
    if (
      names.join() !==
      Array.from($("service").options)
        .slice(1)
        .map((o) => o.value)
        .join()
    ) {
      $("service").replaceChildren(
        new Option("Все сервисы", ""),
        ...names.map((n) => new Option(n, n)),
      );
    }
  }
  const s = d.summary;
  const cards = [
    ["Обработано", s.n, "событий", "Σ"],
    ["Средний поток", Math.round(s.n / d.seconds), "соб./с", "↗"],
    ["Время ответа", s.ms, "мс", "◷"],
    ["Доля ошибок", s.rate, "%", "!"],
  ];
  document.querySelector(".cards").innerHTML = cards
    .map(
      ([k, v, u, i]) =>
        "<article><small>" +
        k +
        "</small><i>" +
        i +
        "</i><b>" +
        (s.n ? fmt(v) : "—") +
        " <em>" +
        u +
        "</em></b></article>",
    )
    .join("");
  draw("traffic", "n", "#5547dc", d);
  draw("latency", "ms", "#008f83", d);
  $("list").innerHTML = d.services
    .map(
      (r) =>
        "<tr><td><button>" +
        r.service +
        "</button></td><td>" +
        fmt(r.n) +
        "</td><td>" +
        fmt(r.ms) +
        " мс</td><td>" +
        fmt(r.peak) +
        " мс</td><td>" +
        fmt(r.rate) +
        "%</td></tr>",
    )
    .join("");
  $("count").textContent = d.count;
  $("alerts").innerHTML =
    d.alerts
      .map(
        (r) =>
          "<div><time>" +
          time(r.ts) +
          "</time><b>" +
          r.service +
          "</b><span>" +
          fmt(r.ms) +
          " мс</span><span>" +
          fmt(r.rate) +
          "%</span></div>",
      )
      .join("") || "Нет отмеченных интервалов";
}
$("source").onchange = () => {
  $("service").replaceChildren(new Option("Все сервисы", ""));
  connect();
};
$("service").onchange = connect;
$("list").onclick = (e) => {
  if (e.target.tagName === "BUTTON") {
    $("service").value = e.target.textContent;
    connect();
  }
};
$("range").onclick = (e) => {
  if (!e.target.dataset.s) return;
  document.querySelector(".active").classList.remove("active");
  e.target.classList.add("active");
  seconds = Number(e.target.dataset.s);
  connect();
};
$("pause").onclick = () => {
  if (paused) return connect();
  paused = true;
  stream.close();
  statusLabel("Пауза");
  $("pause").textContent = "▶　Продолжить";
};
$("sample").onclick = async () => {
  try {
    const res = await fetch("/api/events", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify([
        { service: "example", ms: 420, error: true },
        { service: "example", ms: 90, error: false },
      ]),
    });
    if (!res.ok) throw Error();
    connect();
  } catch {
    statusLabel("Ошибка отправки");
  }
};
window.onresize = () => last && render(last);
connect();
