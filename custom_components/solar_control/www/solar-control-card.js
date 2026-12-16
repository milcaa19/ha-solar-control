/* Solar Control card: surplus, grid, battery, 24 h chart, price chart and every controlled device
 * with its charging plan.  Config: type: custom:solar-control-card, entity: sensor.<site>_surplus
 * Devices are discovered from the sensor's attributes.  MIT licensed, original design. */
const TXT = {
  en: { surplus: "Solar surplus", grid_in: "Importing from grid", grid_out: "Exporting to grid", battery: "Battery",
    prio: "priority below", devices: "Devices", off: "Off", smart: "Smart", fast: "Fast",
    none: "No devices yet. Add one in the integration settings.", missing: "Entity not found",
    chart: "Surplus, last 24 h", prices: "Electricity price", limit: "cheap limit", planned: "planned charging",
    plan: "Plan", departure: "Departure", energy: "Energy (kWh)", active: "Active", repeat: "Repeat daily",
    left: "left", by: "by", nohist: "No history yet", up: "Higher priority", down: "Lower priority",
    batt_hint: "Below this level the battery is charged before the devices",
    hvac: { auto: "Auto", cool: "Cooling", dry: "Dry", fan_only: "Fan", heat: "Heating", heat_cool: "Heat/cool" }, hvac_lbl: "Mode",
    temp: "Temperature", measure: "Measure power draw", measure_stop: "Cancel measuring", draw: "Draw", measuring_left: "left",
    measure_hint: "Runs the device for the set time and measures how much it draws",
    mins: "min", test_err: { no_load: "Nothing measured, check the device", unstable: "House load varied too much, try again when nothing else switches", no_data: "No data, add a power sensor" },
    share: "From surplus", share_hint: "Share of the power that must come from surplus; the rest may come from the battery",
    pvflow: "What the panels do", pv: "Panels", house: "House", to_batt: "Battery", to_grid: "Grid", from_batt: "from battery",
    from_grid: "from grid", calc: "How the surplus is calculated", c_grid: "Grid (export + / import −)",
    c_res: "Reserve", c_dis: "Battery discharging", c_chg: "Battery charging (free above priority)",
    c_own: "Already used by devices", c_head: "Held-back panel power", c_cap: "Limit: panel output", c_sum: "Surplus",
    plan_state: { inactive: "No plan", scheduled: "Scheduled", charging: "Charging by plan", done: "Done",
      finished: "Finished", incomplete: "Set time and energy" },
    reasons: { measuring: "Measuring power draw", "solar surplus": "Running on surplus", "waiting for surplus": "Waiting for surplus", "no surplus": "No surplus",
      off: "Off", "not connected": "Not connected", fast: "Full power", "blocked by condition": "Blocked by condition",
      plan: "Charging by plan", "cheap grid": "Cheap grid power" } },
  cs: { surplus: "Přebytek z FVE", grid_in: "Odběr ze sítě", grid_out: "Dodávka do sítě", battery: "Baterie",
    prio: "přednost pod", devices: "Zařízení", off: "Vypnuto", smart: "Smart", fast: "Rychle",
    none: "Zatím žádné zařízení. Přidej ho v nastavení integrace.", missing: "Entita nenalezena",
    chart: "Přebytek, posledních 24 h", prices: "Cena elektřiny", limit: "limit levné ceny", planned: "plánované nabíjení",
    plan: "Plán", departure: "Odjezd", energy: "Energie (kWh)", active: "Aktivní", repeat: "Opakovat denně",
    left: "zbývá", by: "do", nohist: "Zatím bez historie", up: "Vyšší priorita", down: "Nižší priorita",
    batt_hint: "Pod touto úrovní se nejdřív nabíjí baterie, až potom zařízení",
    hvac: { auto: "Auto", cool: "Chlazení", dry: "Odvlhčování", fan_only: "Ventilátor", heat: "Topení", heat_cool: "Topení/chlazení" }, hvac_lbl: "Režim",
    temp: "Teplota", measure: "Změřit spotřebu", measure_stop: "Zrušit měření", draw: "Spotřeba", measuring_left: "zbývá",
    measure_hint: "Zapne zařízení na nastavenou dobu a změří, kolik bere",
    mins: "min", test_err: { no_load: "Nic se nezměřilo, zkontroluj zařízení", unstable: "Spotřeba domu moc kolísala, zkus znovu, až nic jiného nespíná", no_data: "Bez dat, přidej senzor výkonu" },
    share: "Z přebytku", share_hint: "Jaká část výkonu musí být z přebytku, zbytek může jít z baterie",
    pvflow: "Co dělá FVE", pv: "FVE", house: "Dům", to_batt: "Baterie", to_grid: "Síť", from_batt: "z baterie",
    from_grid: "ze sítě", calc: "Jak se počítá přebytek", c_grid: "Síť (dodávka + / odběr −)",
    c_res: "Rezerva", c_dis: "Vybíjení baterie", c_chg: "Nabíjení baterie (nad přednostní úrovní volné)",
    c_own: "Už berou zařízení", c_head: "Zadržený výkon panelů", c_cap: "Strop: výroba panelů", c_sum: "Přebytek",
    plan_state: { inactive: "Bez plánu", scheduled: "Naplánováno", charging: "Nabíjí podle plánu", done: "Hotovo",
      finished: "Skončilo", incomplete: "Nastav čas a energii" },
    reasons: { measuring: "Měřím spotřebu", "solar surplus": "Běží z přebytku", "waiting for surplus": "Čeká na přebytek", "no surplus": "Bez přebytku",
      off: "Vypnuto", "not connected": "Nepřipojeno", fast: "Plný výkon", "blocked by condition": "Blokováno podmínkou",
      plan: "Nabíjí podle plánu", "cheap grid": "Levná síť" } },
};

const fmtW = (w) => (w == null || isNaN(w)) ? "–"
  : Math.abs(w) >= 1000 ? (w / 1000).toFixed(2).replace(/\.?0+$/, "") + " kW" : Math.round(w) + " W";
const pad = (n) => String(n).padStart(2, "0");
const hhmm = (ts) => { const d = new Date(ts * 1000); return pad(d.getHours()) + ":" + pad(d.getMinutes()); };

class SolarControlCard extends HTMLElement {
  setConfig(config) {
    if (!config || !config.entity) throw new Error("entity is required (the Surplus sensor)");
    this._config = config;
    this._open = this._open || {};
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
  }
  static getStubConfig() { return { entity: "" }; }
  getCardSize() { return 9; }

  set hass(hass) {
    this._hass = hass;
    const st = hass.states[this._config.entity];
    const ents = [];
    ((st && st.attributes && st.attributes.devices) || []).forEach((d) =>
      ["mode_entity", "status_entity", "power_entity", "plan_status_entity", "plan_active_entity",
       "plan_repeat_entity", "plan_time_entity", "plan_energy_entity", "rated_power_entity", "target_temp_entity",
       "test_minutes_entity"].forEach((k) => d[k] && ents.push(d[k])));
    const sig = JSON.stringify([st && st.state, st && st.attributes, ents.map((e) => hass.states[e] && [hass.states[e].state, hass.states[e].attributes && hass.states[e].attributes.slots,
        hass.states[e].attributes && hass.states[e].attributes.test_remaining, hass.states[e].attributes && hass.states[e].attributes.last_test]), this._hist && this._hist.length]);
    this._maybeLoadHistory();
    if (sig === this._sig) return;
    const ae = this.shadowRoot && this.shadowRoot.activeElement;
    if (ae && (ae.tagName === "INPUT" || ae.tagName === "SELECT")) return;  // never re-render under the user's cursor
    this._sig = sig;
    this._render();
  }

  _t() { const l = ((this._hass.language || "en").split("-")[0]); return TXT[l] || TXT.en; }

  async _maybeLoadHistory() {
    const now = Date.now();
    if (this._histBusy || (this._histAt && now - this._histAt < 300000)) return;
    this._histBusy = true;
    try {
      const end = new Date(), start = new Date(now - 24 * 3600 * 1000);
      const res = await this._hass.callWS({ type: "history/history_during_period", start_time: start.toISOString(),
        end_time: end.toISOString(), entity_ids: [this._config.entity], minimal_response: true, no_attributes: true });
      const rows = (res && res[this._config.entity]) || [];
      this._hist = rows.map((r) => {
        const v = parseFloat(r.s !== undefined ? r.s : r.state);
        const t = r.lu !== undefined ? r.lu : (r.last_updated ? Date.parse(r.last_updated) / 1000 : (r.last_changed ? Date.parse(r.last_changed) / 1000 : null));
        return [t, v];
      }).filter((p) => p[0] != null && !isNaN(p[1]));
      this._histAt = now;
      this._sig = null;
    } catch (e) { this._hist = this._hist || []; this._histAt = now; }
    this._histBusy = false;
  }

  _icon(d) {
    return d.kind === "current" ? "mdi:ev-station"
      : (/boj|boil|water|tuv|tč|čerp|cerp|pump|kotel/i.test(d.name) ? "mdi:water-boiler" : "mdi:power-socket-eu");
  }

  _call(domain, service, data) { this._hass.callService(domain, service, data); }

  _areaChart(points, t) {
    const W = 360, H = 90, now = Date.now() / 1000, t0 = now - 86400;
    if (!points || points.length < 2) return `<div class="empty">${t.nohist}</div>`;
    const pts = points.map(([ts, v]) => [Math.max(ts, t0), Math.max(v, 0)]);
    pts.push([now, pts[pts.length - 1][1]]);
    const maxV = Math.max(1000, ...pts.map((p) => p[1]));
    const x = (ts) => ((ts - t0) / 86400) * W, y = (v) => H - (v / maxV) * (H - 6);
    let d = `M${x(pts[0][0]).toFixed(1)},${y(pts[0][1]).toFixed(1)}`;
    for (let i = 1; i < pts.length; i++)   // step line: state holds until the next change
      d += ` L${x(pts[i][0]).toFixed(1)},${y(pts[i - 1][1]).toFixed(1)} L${x(pts[i][0]).toFixed(1)},${y(pts[i][1]).toFixed(1)}`;
    return `<svg viewBox="0 0 ${W} ${H + 16}" preserveAspectRatio="none" class="chart">
      <path d="${d} L${W},${H} L0,${H} Z" fill="url(#g)"/><path d="${d}" fill="none" stroke="#ff9800" stroke-width="1.6" vector-effect="non-scaling-stroke"/>
      <defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffb300" stop-opacity=".55"/><stop offset="1" stop-color="#ffb300" stop-opacity=".03"/></linearGradient></defs>
      <text x="2" y="${H + 12}" class="ax">-24 h</text><text x="${W / 2}" y="${H + 12}" text-anchor="middle" class="ax">-12 h</text>
      <text x="${W - 2}" y="${H + 12}" text-anchor="end" class="ax">${fmtW(maxV)} max</text></svg>`;
  }

  _priceChart(a, slotsAll, t) {
    const prices = (a.prices || []), now = Date.now() / 1000;
    const from = now - 3600, to = now + 36 * 3600;
    const rows = prices.filter((p) => p[1] > from && p[0] < to);
    if (!rows.length) return "";
    const W = 360, H = 80, span = to - from;
    const vals = rows.map((r) => r[2]), lo = Math.min(0, ...vals), hi = Math.max(...vals, a.cheap_limit != null ? a.cheap_limit : -Infinity);
    const y = (v) => H - ((v - lo) / ((hi - lo) || 1)) * (H - 8), x = (ts) => ((Math.max(ts, from) - from) / span) * W;
    const chosen = (ts0, ts1) => slotsAll.some(([s, e]) => s < ts1 && e > ts0);
    const bars = rows.map(([s, e, p]) => {
      const bw = Math.max(1, x(Math.min(e, to)) - x(s) - 1);
      const cls = chosen(s, e) ? "pl" : (a.cheap_limit != null && p <= a.cheap_limit) ? "ch" : "pr";
      return `<rect x="${x(s).toFixed(1)}" y="${Math.min(y(p), y(0)).toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(1, Math.abs(y(p) - y(0))).toFixed(1)}" class="${cls}"/>`;
    }).join("");
    const lim = a.cheap_limit != null ? `<line x1="0" x2="${W}" y1="${y(a.cheap_limit).toFixed(1)}" y2="${y(a.cheap_limit).toFixed(1)}" class="lim"/>` : "";
    return `<h4>${t.prices}${a.price != null ? ` · ${a.price}` : ""}</h4>
      <svg viewBox="0 0 ${W} ${H + 16}" preserveAspectRatio="none" class="chart">${bars}${lim}
      <line x1="0" x2="0" y1="0" y2="${H}" class="now"/>
      <text x="2" y="${H + 12}" class="ax">${hhmm(from + 3600)}</text><text x="${W - 2}" y="${H + 12}" text-anchor="end" class="ax">+36 h</text></svg>
      <div class="legend"><i class="ch"></i>${t.limit}<i class="pl"></i>${t.planned}</div>`;
  }

  _planBlock(d, t) {
    const h = this._hass, g = (e) => (e && h.states[e]) || null;
    const ps = g(d.plan_status_entity), pst = ps ? ps.state : "inactive";
    const act = g(d.plan_active_entity), rep = g(d.plan_repeat_entity), tm = g(d.plan_time_entity), en = g(d.plan_energy_entity);
    if (!act) return "";
    const rem = ps && ps.attributes && ps.attributes.remaining_kwh;
    const dep = ps && ps.attributes && ps.attributes.departure;
    const summary = `${t.plan_state[pst] || pst}${pst === "scheduled" || pst === "charging" ? ` · ${rem} kWh ${t.left}${dep ? " " + t.by + " " + hhmm(Date.parse(dep) / 1000) : ""}` : ""}`;
    const tv = tm && /^\d\d:\d\d/.test(tm.state) ? tm.state.slice(0, 5) : "";
    const open = this._open[d.name] ? "open" : "";
    return `<details class="plan" data-n="${d.name}" ${open}><summary>${t.plan}: ${summary}</summary>
      <div class="pf"><label>${t.departure}<input type="time" data-k="time" data-e="${d.plan_time_entity}" value="${tv}"></label>
      <label>${t.energy}<input type="number" min="0" step="0.5" data-k="energy" data-e="${d.plan_energy_entity}" value="${en ? en.state : ""}"></label>
      <label class="tg"><input type="checkbox" data-k="sw" data-e="${d.plan_active_entity}" ${act.state === "on" ? "checked" : ""}>${t.active}</label>
      ${rep ? `<label class="tg"><input type="checkbox" data-k="sw" data-e="${d.plan_repeat_entity}" ${rep.state === "on" ? "checked" : ""}>${t.repeat}</label>` : ""}</div></details>`;
  }

  _flow(a, t) {
    const pv = a.pv_w, load = a.load_w;
    if (pv == null || load == null) return "";
    const chg = a.battery_charge_w || 0, dis = a.battery_discharge_w || 0, grid = a.grid_import_w || 0;
    const exp = Math.max(-grid, 0);
    const house = Math.max(load - dis - Math.max(grid, 0), 0);
    const tot = Math.max(house + chg + exp, 1);
    const seg = (v, c, n) => v > 0 ? `<i style="width:${(v / tot * 100).toFixed(1)}%;background:${c}" title="${n} ${fmtW(v)}"></i>` : "";
    const row = (c, n, v) => v > 0 ? `<span><b style="background:${c}"></b>${n} ${fmtW(v)}</span>` : "";
    const extra = [dis > 0 ? `${t.house}: ${fmtW(dis)} ${t.from_batt}` : "", grid > 0 ? `${t.house}: ${fmtW(grid)} ${t.from_grid}` : ""]
      .filter(Boolean).join(" · ");
    return `<h4>${t.pvflow}</h4><div class="flow"><div class="fh"><span class="fv">${fmtW(pv)}</span><span class="lbl">${t.pv}</span></div>
      <div class="fbar">${seg(house, "var(--primary-color,#03a9f4)", t.house)}${seg(chg, "var(--success-color,#43a047)", t.to_batt)}${seg(exp, "var(--warning-color,#fb8c00)", t.to_grid)}</div>
      <div class="fleg">${row("var(--primary-color,#03a9f4)", t.house, house)}${row("var(--success-color,#43a047)", t.to_batt, chg)}${row("var(--warning-color,#fb8c00)", t.to_grid, exp)}</div>
      ${extra ? `<div class="lbl">${extra}</div>` : ""}</div>`;
  }

  _hvacBlock(d, t) {
    const st = d.hvac_mode_entity && this._hass.states[d.hvac_mode_entity];
    if (!st) return "";
    const opts = (st.attributes.options || []).map((o) =>
      `<option value="${o}" ${o === st.state ? "selected" : ""}>${t.hvac[o] || o}</option>`).join("");
    const te = d.target_temp_entity && this._hass.states[d.target_temp_entity];
    const temp = te ? `<span>${t.temp}:</span><input type="number" class="tnum" data-e="${d.target_temp_entity}" value="${te.state}"
      min="${te.attributes.min}" max="${te.attributes.max}" step="${te.attributes.step || 1}"> °C` : "";
    return `<div class="share"><span>${t.hvac_lbl}:</span><select class="hsel" data-e="${d.hvac_mode_entity}">${opts}</select>${temp}</div>`;
  }

  _measureBlock(d, t) {
    if (!d.measure_entity) return "";
    const h = this._hass, stat = d.status_entity && h.states[d.status_entity];
    const rem = stat && stat.attributes ? stat.attributes.test_remaining : null;
    const last = stat && stat.attributes ? stat.attributes.last_test : null;
    const rp = d.rated_power_entity && h.states[d.rated_power_entity];
    const mn = d.test_minutes_entity && h.states[d.test_minutes_entity];
    const busy = rem != null;
    const msg = busy ? `${Math.floor(rem / 60)}:${pad(rem % 60)} ${t.measuring_left}`
      : last && last.error ? `<span class="err">${t.test_err[last.error] || last.error}</span>` : "";
    return `<div class="share" title="${t.measure_hint}"><span>${t.draw}: <b>${rp ? fmtW(parseFloat(rp.state)) : "–"}</b></span>
      ${mn && !busy ? `<input type="number" class="mnum" data-e="${d.test_minutes_entity}" value="${mn.state}" min="2" max="15" step="1" style="width:52px"> ${t.mins}` : ""}
      <button class="mbtn" data-e="${d.measure_entity}">${busy ? t.measure_stop : t.measure}</button><span>${msg}</span></div>`;
  }

  _shareBlock(d, t) {
    if (!d.solar_share_entity) return "";
    const st = this._hass.states[d.solar_share_entity];
    const v = st && !isNaN(parseFloat(st.state)) ? parseFloat(st.state) : (d.solar_share || 100);
    return `<div class="share" title="${t.share_hint}"><span>${t.share}: <b class="sv">${Math.round(v)}</b> %</span>
      <input type="range" class="ssl" min="10" max="100" step="10" value="${v}" data-e="${d.solar_share_entity}"></div>`;
  }

  _calc(a, t, surplus) {
    const c = a.calc;
    if (!c || c.grid == null) return "";
    const sg = (v) => (v > 0 ? "+" : v < 0 ? "−" : "") + fmtW(Math.abs(v));
    const r = (n, v) => v ? `<div class="cr"><span>${n}</span><b>${sg(v)}</b></div>` : "";
    return `<details class="calc" ${this._open.__calc ? "open" : ""}><summary>${t.calc}</summary>
      ${r(t.c_grid, c.grid)}${r(t.c_res, c.residual)}${r(t.c_dis, c.discharge)}${r(t.c_chg, c.charge)}${r(t.c_own, c.own)}${r(t.c_head, c.headroom)}
      ${c.cap != null ? `<div class="cr"><span>${t.c_cap}</span><b>${fmtW(c.cap)}</b></div>` : ""}
      <div class="cr sum"><span>${t.c_sum}</span><b>${fmtW(surplus)}</b></div></details>`;
  }

  _render() {
    const t = this._t(), h = this._hass, st = h.states[this._config.entity];
    if (!st) { this.shadowRoot.innerHTML = `<ha-card><div class="pad">${t.missing}: ${this._config.entity}</div></ha-card>`; return; }
    const a = st.attributes, surplus = parseFloat(st.state);
    const grid = a.grid_import_w, soc = a.battery_soc, prio = a.battery_priority_soc || 0;
    const importing = grid != null && grid > 0;
    const pct = soc != null ? Math.max(0, Math.min(100, soc)) : null;
    const allSlots = [];

    const devices = (a.devices || []).map((d) => {
      const mode = d.mode_entity && h.states[d.mode_entity] ? h.states[d.mode_entity].state : "off";
      const status = d.status_entity && h.states[d.status_entity] ? h.states[d.status_entity].state : "";
      const pe = d.plan_status_entity && h.states[d.plan_status_entity];
      if (pe && pe.attributes && pe.attributes.slots) allSlots.push(...pe.attributes.slots);
      let power = null;
      if (d.power_entity && h.states[d.power_entity] && !isNaN(parseFloat(h.states[d.power_entity].state)))
        power = parseFloat(h.states[d.power_entity].state);
      const idx = (a.devices || []).indexOf(d), many = (a.devices || []).length > 1 && d.priority_entity;
      const mv = many ? `<div class="mv"><button data-i="${idx}" data-d="-1" title="${t.up}" ${idx === 0 ? "disabled" : ""}>▲</button>
        <button data-i="${idx}" data-d="1" title="${t.down}" ${idx === (a.devices || []).length - 1 ? "disabled" : ""}>▼</button></div>` : "";
      const running = ["solar surplus", "fast", "plan", "cheap grid"].includes(status);
      const seg = ["off", "smart", "fast"].map((m) =>
        `<button data-e="${d.mode_entity}" data-m="${m}" class="${mode === m ? "on " + m : ""}">${t[m]}</button>`).join("");
      return `<div class="dwrap"><div class="dev ${running ? "run" : ""}">
        <ha-icon icon="${this._icon(d)}"></ha-icon>
        <div class="info"><div class="name">${many ? `<span class="rk">${idx + 1}.</span> ` : ""}${d.name}</div><div class="sub">${t.reasons[status] || status}</div></div>
        <div class="pw">${power != null ? fmtW(power) : ""}</div><div class="seg">${seg}</div>${mv}</div>${this._hvacBlock(d, t)}${this._shareBlock(d, t)}${this._measureBlock(d, t)}${this._planBlock(d, t)}</div>`;
    }).join("") || `<div class="empty">${t.none}</div>`;

    this.shadowRoot.innerHTML = `
    <style>
      ha-card{padding:16px;overflow:hidden}
      .top{display:flex;align-items:center;gap:14px}
      .sun{width:56px;height:56px;border-radius:50%;display:grid;place-items:center;flex:none;background:radial-gradient(circle at 35% 30%,#ffd54f,#ff9800);color:#fff;box-shadow:0 0 ${surplus > 0 ? 18 : 0}px #ffb30088}
      .sun ha-icon{--mdc-icon-size:30px}
      .big{font-size:2rem;font-weight:600;line-height:1.1;color:var(--primary-text-color)}
      .lbl{font-size:.8rem;color:var(--secondary-text-color)}
      .tiles{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:16px 0}
      .tile{background:var(--secondary-background-color);border-radius:12px;padding:10px 12px}
      .tile .v{font-size:1.15rem;font-weight:600}
      .arrow{color:${importing ? "var(--error-color,#db4437)" : "var(--success-color,#43a047)"}}
      .bar{position:relative;height:8px;border-radius:4px;background:var(--divider-color);margin-top:8px}
      .bar i{position:absolute;left:0;top:0;bottom:0;border-radius:4px;background:var(--success-color,#43a047)}
      .bar b{position:absolute;top:-3px;width:2px;height:14px;background:var(--primary-text-color)}
      .bsl{position:absolute;left:-8px;top:-10px;width:calc(100% + 16px);height:28px;margin:0;background:transparent;opacity:1;appearance:none;-webkit-appearance:none;cursor:pointer;touch-action:pan-y}
      .bsl::-webkit-slider-runnable-track{background:transparent;height:28px}.bsl::-moz-range-track{background:transparent}
      .bsl::-webkit-slider-thumb{-webkit-appearance:none;width:18px;height:18px;margin-top:5px;border-radius:50%;background:var(--primary-color,#03a9f4);border:2px solid #fff;box-shadow:0 1px 4px #0006}
      .bsl::-moz-range-thumb{width:14px;height:14px;border-radius:50%;background:var(--primary-color,#03a9f4);border:2px solid #fff}
      .mv{display:flex;flex-direction:column;gap:2px}.mv button{border:1px solid var(--divider-color);background:none;color:var(--secondary-text-color);border-radius:6px;width:28px;height:20px;line-height:1;font-size:.65rem;cursor:pointer;padding:0}.mv button:disabled{opacity:.3;cursor:default}
      .rk{color:var(--secondary-text-color);font-weight:400}
      h4{margin:14px 0 6px;font-size:.8rem;text-transform:uppercase;letter-spacing:.06em;color:var(--secondary-text-color)}
      .chart{width:100%;height:auto;display:block}.ax{font-size:9px;fill:var(--secondary-text-color)}
      .pr{fill:var(--secondary-text-color);opacity:.45}.ch{fill:var(--success-color,#43a047)}.pl{fill:var(--warning-color,#fb8c00)}
      .lim{stroke:var(--success-color,#43a047);stroke-width:1;stroke-dasharray:4 3}.now{stroke:var(--primary-text-color);stroke-width:1.5}
      .legend{font-size:.75rem;color:var(--secondary-text-color);display:flex;gap:6px;align-items:center;margin-top:2px}
      .legend i{width:9px;height:9px;border-radius:2px;display:inline-block}.legend i:nth-of-type(2){margin-left:10px}
      .legend i.ch{background:var(--success-color,#43a047)}.legend i.pl{background:var(--warning-color,#fb8c00)}
      .dwrap{border-top:1px solid var(--divider-color)}
      .dev{display:grid;grid-template-columns:28px 1fr auto auto auto;gap:10px;align-items:center;padding:10px 0}
      .dev ha-icon{color:var(--secondary-text-color)}.dev.run ha-icon{color:var(--success-color,#43a047)}
      .name{font-weight:500}.sub{font-size:.8rem;color:var(--secondary-text-color)}
      .pw{font-variant-numeric:tabular-nums;font-size:.9rem;color:var(--secondary-text-color);min-width:52px;text-align:right}
      .seg{display:flex;border:1px solid var(--divider-color);border-radius:8px;overflow:hidden}
      .seg button{border:0;background:none;color:var(--primary-text-color);padding:6px 10px;font:inherit;font-size:.8rem;cursor:pointer}
      .seg button.on{color:#fff}.seg .on.off{background:var(--disabled-color,#9e9e9e)}
      .seg .on.smart{background:var(--success-color,#43a047)}.seg .on.fast{background:var(--warning-color,#fb8c00)}
      .plan{margin:0 0 10px 38px;font-size:.85rem}.plan summary{cursor:pointer;color:var(--secondary-text-color)}
      .pf{display:flex;flex-wrap:wrap;gap:10px 16px;margin-top:8px;align-items:end}
      .pf label{display:flex;flex-direction:column;gap:3px;font-size:.75rem;color:var(--secondary-text-color)}
      .pf label.tg{flex-direction:row;align-items:center;gap:6px;font-size:.85rem;color:var(--primary-text-color)}
      .pf input[type=time],.pf input[type=number]{font:inherit;padding:5px 8px;border-radius:8px;border:1px solid var(--divider-color);background:var(--card-background-color);color:var(--primary-text-color);width:110px}
      .flow{margin-bottom:4px}.fh{display:flex;align-items:baseline;gap:8px}.fv{font-size:1.3rem;font-weight:600}
      .fbar{display:flex;height:10px;border-radius:5px;overflow:hidden;background:var(--divider-color);margin:6px 0}.fbar i{display:block;height:100%}
      .fleg{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:.8rem}.fleg b{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:5px}
      .calc{margin-top:8px;font-size:.85rem}.calc summary{cursor:pointer;color:var(--secondary-text-color)}
      .cr{display:flex;justify-content:space-between;padding:3px 0;border-bottom:1px dashed var(--divider-color)}.cr.sum{border:0;font-weight:600}
      .share{display:flex;align-items:center;gap:12px;margin:0 0 6px 38px;font-size:.8rem;color:var(--secondary-text-color)}
      .hsel{font:inherit;padding:4px 8px;border-radius:8px;border:1px solid var(--divider-color);background:var(--card-background-color);color:var(--primary-text-color)}
      .tnum,.mnum{font:inherit;padding:3px 6px;width:60px;border-radius:8px;border:1px solid var(--divider-color);background:var(--card-background-color);color:var(--primary-text-color)}
      .mbtn{font:inherit;font-size:.8rem;padding:4px 10px;border-radius:8px;border:1px solid var(--divider-color);background:none;color:var(--primary-text-color);cursor:pointer}
      .err{color:var(--error-color,#db4437)}.share{flex-wrap:wrap}
      .share span{white-space:nowrap}.share input{flex:1;min-width:80px;touch-action:pan-y}
      .empty,.pad{padding:12px;color:var(--secondary-text-color)}
      @media (max-width:420px){.dev{grid-template-columns:28px 1fr auto}.pw{display:none}.seg{grid-column:1/-1}.plan{margin-left:0}}
    </style>
    <ha-card>
      <div class="top"><div class="sun"><ha-icon icon="mdi:white-balance-sunny"></ha-icon></div>
        <div><div class="big">${isNaN(surplus) ? "–" : fmtW(surplus)}</div><div class="lbl">${t.surplus}</div></div></div>
      <div class="tiles">
        <div class="tile"><div class="lbl">${importing ? t.grid_in : t.grid_out}</div>
          <div class="v"><span class="arrow">${importing ? "↓" : "↑"}</span> ${fmtW(grid == null ? null : Math.abs(grid))}</div></div>
        <div class="tile"><div class="lbl" title="${t.batt_hint}">${t.battery}${prio || a.battery_priority_entity ? ` · ${t.prio} <span id="pv">${prio}</span> %` : ""}</div>
          <div class="v">${pct == null ? "–" : Math.round(pct) + " %"}</div>
          ${pct == null ? "" : `<div class="bar"><i style="width:${pct}%"></i>${prio ? `<b style="left:${prio}%"></b>` : ""}${a.battery_priority_entity ? `<input type="range" class="bsl" min="0" max="100" step="1" value="${prio}" data-e="${a.battery_priority_entity}" title="${t.batt_hint}">` : ""}</div>`}</div>
      </div>
      ${this._flow(a, t)}${this._calc(a, t, surplus)}
      <h4>${t.chart}</h4>${this._areaChart(this._hist, t)}
      ${this._priceChart(a, allSlots, t)}
      <h4>${t.devices}</h4>${devices}
    </ha-card>`;

    const root = this.shadowRoot;
    root.querySelectorAll(".seg button").forEach((b) =>
      b.addEventListener("click", () => this._call("select", "select_option", { entity_id: b.dataset.e, option: b.dataset.m })));
    const bs = root.querySelector(".bsl");
    if (bs) {
      bs.addEventListener("input", () => { const pv = root.getElementById ? root.getElementById("pv") : root.querySelector("#pv"); if (pv) pv.textContent = bs.value; const m = root.querySelector(".bar b"); if (m) m.style.left = bs.value + "%"; });
      bs.addEventListener("change", () => this._call("number", "set_value", { entity_id: bs.dataset.e, value: parseFloat(bs.value) }));
    }
    root.querySelectorAll(".tnum").forEach((i) => i.addEventListener("change", () =>
      this._call("number", "set_value", { entity_id: i.dataset.e, value: parseFloat(i.value) })));
    root.querySelectorAll(".mnum").forEach((i) => i.addEventListener("change", () =>
      this._call("number", "set_value", { entity_id: i.dataset.e, value: parseFloat(i.value) })));
    root.querySelectorAll(".mbtn").forEach((b) => b.addEventListener("click", () =>
      this._call("button", "press", { entity_id: b.dataset.e })));
    root.querySelectorAll(".hsel").forEach((sl) =>
      sl.addEventListener("change", () => this._call("select", "select_option", { entity_id: sl.dataset.e, option: sl.value })));
    root.querySelectorAll(".ssl").forEach((sl) => {
      sl.addEventListener("input", () => { const l = sl.parentElement.querySelector(".sv"); if (l) l.textContent = sl.value; });
      sl.addEventListener("change", () => this._call("number", "set_value", { entity_id: sl.dataset.e, value: parseFloat(sl.value) }));
    });
    root.querySelectorAll(".mv button").forEach((b) => b.addEventListener("click", () => {
      const devs = ((this._hass.states[this._config.entity] || {}).attributes || {}).devices || [];
      const i = parseInt(b.dataset.i, 10), j = i + parseInt(b.dataset.d, 10);
      if (j < 0 || j >= devs.length) return;
      const order = devs.map((d) => d.priority_entity);
      [order[i], order[j]] = [order[j], order[i]];
      order.forEach((e, k) => {   // top of the list = 10, then 9, 8 ...; unchanged ones are not touched
        const want = Math.max(1, 10 - k), cur = parseInt((this._hass.states[e] || {}).state, 10);
        if (cur !== want) this._call("number", "set_value", { entity_id: e, value: want });
      });
    }));
    const cd = root.querySelector("details.calc");
    if (cd) cd.addEventListener("toggle", () => { this._open.__calc = cd.open; });
    root.querySelectorAll("details.plan").forEach((el) =>
      el.addEventListener("toggle", () => { this._open[el.dataset.n] = el.open; }));
    root.querySelectorAll(".pf input").forEach((i) => i.addEventListener("change", () => {
      const e = i.dataset.e, k = i.dataset.k;
      if (k === "time") this._call("time", "set_value", { entity_id: e, time: i.value + ":00" });
      else if (k === "energy") this._call("number", "set_value", { entity_id: e, value: parseFloat(i.value) || 0 });
      else this._call("switch", i.checked ? "turn_on" : "turn_off", { entity_id: e });
    }));
  }
}
customElements.define("solar-control-card", SolarControlCard);
window.customCards = window.customCards || [];
window.customCards.push({ type: "solar-control-card", name: "Solar Control",
  description: "Surplus, charts, prices, plans and controlled devices" });
