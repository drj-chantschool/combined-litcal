(async function () {
  const $ = (id) => document.getElementById(id);
  const base = new URL(".", location.href);
  // Behind the passcode gate, calendar apps need the keyed address. Elsewhere there is no session.json.
  const session = await fetch("session.json").then((r) => (r.ok ? r.json() : null)).catch(() => null);
  const feedBase = session ? new URL(session.feedBase, base) : base;
  const abs = (p) => new URL(p, feedBase).href;
  const manifest = await (await fetch("feeds.json")).json();
  const params = new URLSearchParams(location.search);
  const state = {
    precedence: params.get("p") || localStorage.getItem("litcal-p") || "new",
    variant: params.get("v") || localStorage.getItem("litcal-v") || "us",
  };
  if (!manifest.precedences[state.precedence]) state.precedence = "new";
  if (!manifest.variants[state.variant]) state.variant = "us";

  function radios(el, name, opts) {
    el.innerHTML = "";
    for (const [k, label] of Object.entries(opts)) {
      const l = document.createElement("label");
      l.innerHTML = `<input type="radio" name="${name}" value="${k}">${label}`;
      const input = l.querySelector("input");
      input.checked = state[name] === k;
      input.addEventListener("change", () => { state[name] = k; localStorage.setItem("litcal-" + name[0], k); render(); });
      el.appendChild(l);
    }
  }
  radios($("precedence"), "precedence", manifest.precedences);
  radios($("variant"), "variant", manifest.variants);

  const fy = manifest.feed_years;
  $("years").textContent = `${fy[0]}–${fy[fy.length - 1]}`;
  $("built").textContent = new Date(manifest.generated).toLocaleDateString(undefined, { dateStyle: "long" });

  const fmt = (d) => d.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" });
  const dataCache = {};
  async function loadYear(y, v) {
    const k = `${y}-${v}`;
    if (!(k in dataCache)) dataCache[k] = fetch(`data/${k}.json`).then((r) => (r.ok ? r.json() : []));
    return dataCache[k];
  }

  async function render() {
    const fid = `${state.precedence}-${state.variant}`;
    const feed = manifest.feeds[fid];
    const https = abs(feed.feed);
    const webcal = https.replace(/^https?:/, "webcal:");
    $("feed-url").value = https;
    $("sub-google").href = "https://calendar.google.com/calendar/r?cid=" + encodeURIComponent(webcal);
    $("sub-apple").href = webcal;
    const q = `url=${encodeURIComponent(https)}&name=${encodeURIComponent(feed.name)}`;
    $("sub-outlook").href = "https://outlook.live.com/calendar/0/addfromweb?" + q;
    $("sub-o365").href = "https://outlook.office.com/calendar/0/addfromweb?" + q;

    const tbody = $("downloads").querySelector("tbody");
    tbody.innerHTML = "";
    for (const [y, f] of Object.entries(feed.years)) {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td>${y}</td><td><a href="${f.ics}" download>.ics</a><a href="${f.csv}" download>.csv</a><a href="${f.json}">.json</a></td>`;
      tbody.appendChild(tr);
    }

    // preview: today + 6 days
    const today = new Date();
    const days = [...Array(7)].map((_, i) => new Date(today.getFullYear(), today.getMonth(), today.getDate() + i));
    const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    const years = [...new Set(days.map((d) => d.getFullYear()))];
    const rows = (await Promise.all(years.map((y) => loadYear(y, state.variant)))).flat();
    const byDate = Object.fromEntries(rows.map((r) => [r.date, r]));
    const ol = $("preview");
    ol.innerHTML = "";
    for (const [i, d] of days.entries()) {
      const r = byDate[iso(d)];
      const li = document.createElement("li");
      if (i === 0) li.className = "today";
      li.innerHTML = `<span class="d">${i === 0 ? "Today" : fmt(d)}</span><span class="t"></span>`;
      li.querySelector(".t").textContent = r ? r.titles[state.precedence] : "—";
      ol.appendChild(li);
    }
  }

  $("copy").addEventListener("click", async () => {
    await navigator.clipboard.writeText($("feed-url").value);
    $("copy").textContent = "Copied";
    setTimeout(() => ($("copy").textContent = "Copy"), 1500);
  });
  render();
})();
