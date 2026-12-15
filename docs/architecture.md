# Architektura: HA energy manager (pracovní název „Sluneční řízení", finální jméno viz replica-brand)

Cíl: balíček pro Home Assistant, který dělá to, co evcc (solární nabíjení, priorita baterie, plány, tarify) včetně vlastního dashboardu, ale funguje nad **libovolnými entitami v HA** (jakýkoli střídač, wallbox, tepelné čerpadlo, zásuvka), ne nad pevným seznamem zařízení. Zdarma, MIT, instalace přes HACS.

## 1. Stack

| vrstva | volba | proč |
| --- | --- | --- |
| řídicí logika | **HA custom integration** (Python) s config flow, `DataUpdateCoordinator`, smyčka ~10 s | běží uvnitř HA, bez další služby; UI konfigurace místo YAML; testovatelné |
| entity | `sensor`, `number`, `select`, `switch`, `time`, `datetime` vytvořené integrací | klient je upravuje v UI, funguje s automatizacemi a Google/Alexa |
| grafika | **vlastní Lovelace card** (TypeScript + Lit), balená ve stejném repu | energy flow, karta nabíjecího místa, plán; ladí s HA tématy, light/dark |
| distribuce | **HACS custom repository** + GitHub releases | klient přidá repo a klikne Install; aktualizace automaticky |
| tarify | volitelně existující HA integrace (Nordpool, Tibber, OTE) jako zdroj ceny | nepíšeme vlastní klienty |
| testy | `pytest-homeassistant-custom-component`, simulátor přebytku | regulace se testuje bez hardware |

Proč ne HA blueprinty/automatizace: pro 3 a víc klientů s různým hardwarem je nezvladatelné udržovat; regulační smyčka s hysterezí a stavem patří do kódu. Proč ne samostatný docker jako evcc: zbytečně dvě služby, klient už HA má.

## 2. Mapování zařízení (to, co chceš: „přidávat věci z HA")

Config flow + podkonfigurace (subentries), vše přes výběr entit z HA:

- **Site:** FVE výkon, odběr domu (nebo grid meter), síť import/export, volitelně baterie (SoC, výkon, kapacita).
- **Loadpoint (n×):** entita stavu konektoru, entita proudu/výkonu, způsob řízení = jedna z akcí: `number.set_value` (proud), `select.select_option` (režim wallboxu), `switch.turn_on/off`, nebo vlastní HA skript. Počet fází 1/3 (+ volitelně přepínač).
- **Spotřebič (n×):** libovolný `switch`/`climate`/`number` (bojler, TČ, topná tyč) s příkonem, min. dobou běhu a prioritou. Stejný režim Off/Smart/Fast jako auto.
- **Vozidlo (volitelné):** entita SoC, kapacita, min. SoC, limit.

Adaptéry pro konkrétní wallboxy se píšou jen jako **šablony předvyplnění** (go-e, Shelly, SolaX...), logika zůstává obecná.

## 3. Datový model (entity v HA)

```
site          pv_power, house_power, grid_power, battery_soc, battery_power, surplus (vypočtený)
loadpoint     mode (off|smart|fast), always_charge (bool), min_current, max_current,
              start_delay, stop_delay, solar_share, min_soc, limit_soc, state, power, session_energy
plan          departure (datetime), target_soc/energy, active, repeat (dny)
battery_cfg   priority_soc, buffer_soc, residual_power (100 W)
consumer      mode, priority, power, min_on, min_off
tariff_cfg    price_entity, cheap_limit
```
Stav regulace (časovače start/stop) žije v koordinátoru a při restartu se obnoví z `RestoreEntity`.

## 4. Regulační algoritmus (clean-room, podle popsaného chování z docs)

Každých ~10 s pro každý loadpoint podle priority:
1. `surplus = pv − dům(bez nabíjení) − reziduál`; pokud je baterie pod `priority_soc`, přebytek jde nejdřív baterii.
2. **Smart:** `target_A = surplus / (V · fáze)`, zaokrouhlit dolů, omezit na [min, max].
   - start: `surplus ≥ min_výkon` po dobu `start_delay`; stop: `< min` po dobu `stop_delay` (hystereze proti mrakům).
   - `solar_share` snižuje práh startu; `always_charge` drží min. proud místo zastavení.
3. **Fast:** max proud, omezený okruhem. **Off:** 0.
4. Přepsání: `min_soc` → naplno do min.; `limit_soc` → stop; aktivní plán / levná hodina → nabíjet i bez přebytku.
5. Okruhy (load management): součet proudů ≤ limit jističe.
6. Bezpečnost: při `unavailable` entit nebo výpadku senzorů přejít do definovaného bezpečného stavu (min. proud nebo stop), nikdy nenechat poslední velký proud.

## 5. UI (screens z recon S01–S08)

Lovelace karty: `energy-flow-card`, `loadpoint-card` (mód, výkon, SoC, plán), `plan-dialog`, `battery-card`, `sessions-card`. Vlastní design, vlastní ikony (Material Design Icons, které HA už má), žádné assety z evcc (jejich fonty a ikony mají samostatné licence).

## 6. Build order

1. **Vertikální řez:** integrace s 1 loadpointem, režimy Off/Fast, ruční mapování entit, test na simulátoru. (Ověřit proti jednomu skutečnému wallboxu, až bude k dispozici reálný wallbox.)
2. **Must:** Smart + přebytek, prodlevy, min/max proud, priorita baterie, bezpečný stav.
3. **UI:** energy flow + karta nabíjecího místa.
4. **Should:** min./limit SoC, plány, solar share, více loadpointů, spotřebiče.
5. **Could:** tarify, okruhy, 1P/3P, notifikace, historie.
6. **Release:** HACS manifest, README, onboarding wizard, ukázkové presety (běžné wallboxy).

## 7. Právní a licenční poznámky

- evcc je MIT, ale „sponsor-required" komponenty jsou z licence vyňaty a mají vlastní licence i fonty/ikony. Proto **clean-room**: čte se jen veřejná dokumentace chování, kód a grafika se nekopírují.
- Vlastní **název, logo a barvy** (ne „evcc"). Do textů nepsat, že jde o evcc nebo jeho verzi; „alternativa k evcc" jen jako popis, ne ve jménu produktu.
- Zdarma neznamená bez odpovědnosti: do README a licence disclaimer, že řízení nabíjení je na vlastní riziko a nenahrazuje jistič ani ochranu wallboxu.
- Software řídí výkonová zařízení u klientů: implementovat bezpečné stavy a logování, otestovat před nasazením.

## 8. Nejrizikovější části

1. Spolehlivé řízení wallboxu přes různé HA integrace (latence, tvar služeb, `unavailable`).
2. Stabilita regulace bez kmitání při mracích a u aut, která nesnášejí časté přerušení.
3. Podpora různého hardware bez toho, aby to byl nekonečný seznam výjimek.

Velikost: **L** (několik měsíců po večerech). Vertikální řez a Smart mód ~ **M**.
