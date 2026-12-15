/* Solar Control panel: full-page view in the sidebar, built from solar-control-card.
 * Finds every Solar Control site automatically.  MIT licensed, original design. */
const CARD_URL = new URL("./solar-control-card.js", import.meta.url).href;

class SolarControlPanel extends HTMLElement {
  set hass(hass) { this._hass = hass; this._update(); }
  set narrow(narrow) { this._narrow = narrow; this._update(); }
  set panel(p) { this._panel = p; }

  connectedCallback() {
    if (this._built) return;
    this._built = true;
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `
      <style>
        :host { display: block; min-height: 100vh; background: var(--lovelace-background, var(--primary-background-color)); }
        header { display: flex; align-items: center; gap: 8px; height: 56px; padding: 0 12px; box-sizing: border-box;
          background: var(--app-header-background-color, var(--primary-color)); color: var(--app-header-text-color, #fff);
          position: sticky; top: 0; z-index: 2; }
        header h1 { font-size: 20px; font-weight: 400; margin: 0; }
        main { max-width: 760px; margin: 0 auto; padding: 16px; display: grid; gap: 16px; }
        .empty { text-align: center; color: var(--secondary-text-color); padding: 48px 16px; }
      </style>
      <header><ha-menu-button></ha-menu-button><h1>Solar Control</h1></header>
      <main></main>`;
    this._main = this.shadowRoot.querySelector("main");
    this._menu = this.shadowRoot.querySelector("ha-menu-button");
    this._cards = new Map();
    if (!customElements.get("solar-control-card")) import(CARD_URL).then(() => this._update());
    this._update();
  }

  /** Sites are sensors that expose the Solar Control attributes. */
  _sites() {
    if (!this._hass) return [];
    return Object.keys(this._hass.states).filter((id) => {
      const a = this._hass.states[id].attributes;
      return id.startsWith("sensor.") && a && Array.isArray(a.devices) && "battery_priority_soc" in a;
    });
  }

  _update() {
    if (!this._built || !this._hass || !customElements.get("solar-control-card")) return;
    this._menu.hass = this._hass;
    this._menu.narrow = this._narrow;
    const sites = this._sites();
    sites.forEach((id) => {
      let card = this._cards.get(id);
      if (!card) {
        card = document.createElement("solar-control-card");
        card.setConfig({ entity: id });
        this._cards.set(id, card);
        this._main.appendChild(card);
      }
      card.hass = this._hass;
    });
    for (const [id, card] of this._cards) if (!sites.includes(id)) { card.remove(); this._cards.delete(id); }
    const empty = this._main.querySelector(".empty");
    if (!sites.length && !empty) {
      const d = document.createElement("div");
      d.className = "empty";
      d.textContent = "Solar Control: no site found.";
      this._main.appendChild(d);
    } else if (sites.length && empty) empty.remove();
  }
}
customElements.define("solar-control-panel", SolarControlPanel);
