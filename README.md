# Solar Control (pracovní název) 0.2.0

Integrace pro Home Assistant, která řídí nabíječky EV, bojlery, tepelná čerpadla a zásuvky podle přebytku z FVE.
Funguje nad libovolnými entitami z HA a nastavuje se v UI.

## Co umí
- **Lokalita** (síť, volitelně baterie a cena elektřiny) se nastaví jednou, **zařízení** se přidávají jako podpoložky.
- **Režimy** Off / Smart / Fast na každém zařízení. Smart řídí podle přebytku se zpožděním startu a zastavení.
- **Priority**: přebytek se dělí mezi zařízení podle priority, baterie může mít přednost pod zvoleným SoC.
- **Ochrana**: minimální doba zapnutí a vypnutí (kompresory), podmínka „povolit jen když…", bezpečný stav při výpadku senzoru.
- **Tarify**: senzor ceny (Nordpool, OTE, Tibber a podobné) + limit levné ceny. Zařízení s volbou „Spouštět v levných hodinách" běží naplno, když je cena pod limitem.
- **Plány**: čas odjezdu + energie v kWh. Vybere nejlevnější hodiny před odjezdem (bez cen těsně před odjezdem), počítá dodanou energii, volitelně se opakuje denně.
- **Karta** `solar-control-card`: přebytek, síť, baterie, graf za 24 h, graf cen s plánovanými hodinami, plán u každého zařízení.

## Instalace (ručně)
1. Rozbal ZIP do složky `/config` tak, aby vzniklo `/config/custom_components/solar_control/`
   (např. přes Studio Code Server nebo File editor).
2. Restartuj Home Assistant.
3. Nastavení → Zařízení a služby → Přidat integraci → **Solar Control**. Vyplň lokalitu.
4. Na kartě integrace „Přidat zařízení" a vyber entity.
5. Do dashboardu přidej kartu (YAML): `type: custom:solar-control-card` a `entity: sensor.<název lokality>_prebytek`.
   Soubor karty integrace načte sama. Při prvním použití vyčisti cache prohlížeče.

## Důležité
- Senzor sítě: kladné = odběr ze sítě. Pokud je to obráceně, zaškrtni „kladný = dodávka".
- Nové zařízení je ve výchozím stavu **Vypnuto**. Smart zapneš až ty.
- Bez entity proudu umí nabíječka jen start/stop.
- Plán je zatím podle energie v kWh (ne podle SoC auta).
- Software řídí výkonová zařízení. Používáš ho na vlastní riziko, nenahrazuje jistič ani ochrany.

## Testy
```bash
pip install pytest-homeassistant-custom-component && pytest
```
Licence: MIT. Clean-room: nevychází z kódu ani grafiky jiných projektů.
