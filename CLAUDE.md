# Solar Control (pracovní název) – kontext pro Clauda

Integrace pro Home Assistant, která řídí EV nabíječky, bojlery, tepelná čerpadla a zásuvky podle přebytku z FVE.
Obecná (žádné pevné seznamy zařízení), UI konfigurace, zdarma (MIT), distribuce přes HACS.
Vlastní clean-room implementace chování, které popisují veřejné docs projektu evcc. Nekopírovat jeho kód ani grafiku.

## Struktura
- `custom_components/solar_control/controller.py` a `planner.py`: čistá logika bez HA (testovatelná samostatně).
- `coordinator.py`: smyčka 10 s, dělí přebytek podle priority, tarify, plány, aplikuje služby HA.
- `config_flow.py`: lokalita (config entry) + zařízení jako podpoložky (subentries).
- `select.py`, `sensor.py`, `switch.py`, `time.py`, `number.py`, `plan_entities.py`: entity.
- `www/solar-control-card.js`: dashboard karta (vanilla JS, registruje ji `__init__.py`).
- `docs/`: recon (`recon-evcc.md`), architektura, matice funkcí (`features.csv`).

## Testy
```bash
python3 -I -m unittest discover -s tests -p "test_controller.py"
python3 -I -m unittest discover -s tests -p "test_planner.py"
pip install pytest-homeassistant-custom-component && pytest   # vše včetně integrace v HA
```
V testech mockuj služby až po setupu integrace (komponenty switch/number/select je jinak přepíšou), viz `tests/conftest.py`.

## Stav (0.2.0)
Hotovo: režimy Off/Smart/Fast, dělení přebytku podle priority, přednost baterie, min. doba zap/vyp, podmínka povolení,
bezpečný stav při výpadku senzoru, tarify (limit levné ceny), plány (čas + kWh, denní opakování), karta s grafy.
Neověřeno: běh na skutečném HA a hardware, načtení karty ve frontendu, reálné senzory cen.
Chybí: plán podle SoC auta, okruhy (load management), 1P/3P přepínání, notifikace, historie sessions, onboarding wizard, repozitářový release v0.2.0.

## Další kroky (pořadí)
1. Dozkoušet řízení na jednom zařízení (spínač, ~800 W) s krátkými časy a dohledem; opravit, co se ukáže.
2. **Přebytek bez povolených přetoků (nulový export): implementováno, neověřeno naživo.**
   Přebytek = -síť - rezerva - vybíjení baterie + nabíjení baterie (jen nad úrovní přednosti baterie) + vlastní příkon řízených zařízení, nejvýše výroba FVE.
   Škrcená výroba (střídač drží FVE na úrovni spotřeby, baterie plná, síť ~0): volitelný senzor "výkon, který by FVE mohla dát teď"
   (dostupný výkon ze střídače, nebo předpověď); rozdíl proti skutečné výrobě se přičte, jen když je baterie >= 95 %, nabíjení < 50 W a není odběr.
   Doporučený zdroj: `sensor.power_production_now` z integrace forecast_solar (zná orientaci polí, např. východ/západ); konstantní "velikost FVE" nepoužívat (v noci a při zastínění by lhala).
   Bez toho senzoru se škrcená výroba nepozná. Ověřit přes den na reálném střídači (GoodWe, Chisage Modbus, Solax).
3. **Střídač a baterie jako celek (Chisage ESS přes Modbus, Solax, GoodWe).** Zůstává obecné nad entitami z HA, bez ovladačů pro konkrétní značky.
   Jedno místo v nastavení lokality: čtení (FVE, baterie výkon a SoC, síť, spotřeba) a řízení (režim baterie, limit nabíjení/vybíjení, limit exportu).
   Předvolby pro značky jen předvyplní doporučené entity. Potřebuje reálná jména entit, nehádat.
4. Pak ostatní: plán podle SoC auta, okruhy (jističe), 1P/3P, notifikace, wizard, historie sessions.

## Zásady
- Řízení výkonových zařízení: bezpečný stav při chybě má přednost před funkcí. Nové zařízení je vždy Off.
- Žádné osobní údaje ani entity konkrétního uživatele v repozitáři (je veřejný).
- Commity: stručné, česky nebo anglicky. Bez zmínek o modelu v kódu a komentářích.


## Podíl z přebytku (per zařízení)
`number.<zařízení>_podil_z_prebytku` (10–100 %, krok 10, výchozí 100). Zařízení startuje, když přebytek ≥ podíl × výkon; zbytek smí jít z baterie (jen nad prahem přednosti baterie). Posuvník je v kartě u každého zařízení.


## Klimatizace
Zařízení typu Zásuvka/spotřebič přijme i `climate.*` jako ovládací entitu. Pod Smart/Rychle se zapne přes `climate.set_hvac_mode` v režimu z `select.<zařízení>_rezim_klimatizace` (výchozí topení; volby z `hvac_modes` klimy), vypne přes `off`. Cílovou teplotu si klima drží samo.


## Teplota klimy a měření spotřeby
- `number.<klima>_cilova_teplota`: při startu se po `set_hvac_mode` volá `climate.set_temperature` (jen mimo fan_only).
- `button.<zařízení>_zmerit_spotrebu` (typ spotřebič): zapne zařízení na `number.…_delka_mereni` minut (2–15, výchozí 5), prvních ~25 % (max 60 s) se nevzorkuje; měří se senzor výkonu zařízení, bez něj nárůst odhadované zátěže domu proti průměru z posledních 90 s před startem. Výsledek (zaokrouhlený na 10 W) se uloží do `number.…_spotreba` (přepisuje jmenovitý výkon, přežije restart). Druhé stisknutí měření zruší. Pro klimu platí aktuálně zvolený režim a teplota.
