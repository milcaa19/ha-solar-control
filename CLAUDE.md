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

## Zásady
- Řízení výkonových zařízení: bezpečný stav při chybě má přednost před funkcí. Nové zařízení je vždy Off.
- Žádné osobní údaje ani entity konkrétního uživatele v repozitáři (je veřejný).
- Commity: stručné, česky nebo anglicky. Bez zmínek o modelu v kódu a komentářích.
