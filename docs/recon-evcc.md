# Recon map: evcc (self-hosted EV charge controller, HA-native replika)

Scope: jádro evcc – solární přebytkové nabíjení v režimech Off/Smart(PV)/Fast, priorita domácí baterie vs. auto, min. nabití a limit, plány odjezdu, levné hodiny z dynamického tarifu, battery boost. Mimo scope: OCPP/EEBus, optimizer, sessions DB, vzdálený přístup.
For: produkt zdarma pro instalatéry FVE a jejich zákazníky, běží v jejich vlastním HA.
Date: 2026-12-15
Platform: Home Assistant (automatizace, helpery, dashboard), ne web/mobil.

## Sources

| # | source | URL | notes |
| --- | --- | --- | --- |
| 1 | evcc.io/cs (marketing) | https://evcc.io/cs/ | z této session blokované sítí, nečteno |
| 2 | evcc README (veřejné) | https://github.com/evcc-io/evcc | seznam funkcí, MIT |
| 3 | Docs: Modes | https://docs.evcc.io/en/docs/features/modes | Off/Smart/Fast, Always charge |
| 4 | Docs: Solar charging | https://docs.evcc.io/en/docs/features/solar-charging | start při přebytku ≥ min. výkon, Solar share, prodlevy |
| 5 | Docs: Limits | https://docs.evcc.io/en/docs/features/limits | min. nabití a limit |
| 6 | Docs: Plans | https://docs.evcc.io/en/docs/features/plans | čas odjezdu, cheap/clean/standard, late charging, opakování |
| 7 | Docs: Battery | https://docs.evcc.io/en/docs/features/battery | priorita baterie, buffer, boost |
| 8 | Docs: Dynamic prices | https://docs.evcc.io/en/docs/features/dynamic-prices | tarify, cena-limit |
| 9 | Docs: Load management | https://docs.evcc.io/en/docs/features/loadmanagement | okruhy s max proudem |

Zdroj kódu evcc se nečetl (jen veřejné docs), clean-room.

## Core loop

Auto je zapojené → v režimu Smart se nabíjí jen z přebytku FVE (výkon sleduje přebytek, min. 6 A, start/stop s prodlevou), s ohledem na prioritu domácí baterie; Fast nabíjí hned naplno; Off nenabíjí.

## Screens (HA ekvivalenty)

| ID | screen | route / how | purpose | key components | states |
| --- | --- | --- | --- | --- | --- |
| S01 | Nabíjecí místo (karta) | hlavní dashboard | stav auta, výkon, mód, SoC | mód Off/Smart/Fast, výkon, SoC, tlačítko Plán | nepřipojeno, připojeno, nabíjí, pauza, chyba |
| S02 | Energy flow | dashboard | FVE → dům/baterie/auto/síť | tok výkonů | noc, přebytek, import ze sítě |
| S03 | Nastavení nabíjecího místa | dialog | min/max proud, fáze, prodlevy, solar share | number helpery | |
| S04 | Nastavení vozidla | dialog | min. nabití, limit SoC, kapacita | | auto bez online SoC |
| S05 | Plán odjezdu | dialog | čas, cílové % , opakování, late charging | datetime/schedule helpery | aktivní/neaktivní |
| S06 | Baterie | stránka | práh priority, buffer, boost | slidery SoC | |
| S07 | Tarify | konfigurace | dynamická cena a limit „levně" | cenový senzor | |
| S08 | Historie | dashboard | sessions, náklady | utility_meter, grafy | |

## Flows

```
F01 Solární nabíjení (Smart)
    S01 zapojit auto -> přebytek ≥ min. výkon po dobu X s -> start -> regulace proudu podle přebytku -> pokles pod min. po dobu Y s -> pauza
    clicks: 1 (zapojit), 0 dál
    edge: mraky (časté start/stop), 1P/3P, auto odmítá restart (Always charge), baterie bere přebytek jako první

F02 Rychlé nabíjení
    S01 přepnout Fast -> max proud ihned
    edge: limit okruhu/jistič

F03 Plán odjezdu
    S05 čas + cíl -> výpočet nejlevnějších/posledních hodin -> start v čase, doplnění ze sítě
    edge: SoC neznámé (předpoklad prázdné), změna času

F04 Priorita baterie
    S06 práh SoC -> pod prahem baterie první, nad prahem auto
    edge: buffer – baterie smí do auta nad X %

F05 Min. nabití
    S04 zapojit auto pod min. % -> okamžitě naplno do min. -> pak solar
```

## Components

| component | variants | states | used on |
| --- | --- | --- | --- |
| Přepínač módu | Off/Smart/Fast (+ Always charge, 1x) | aktivní/neaktivní | S01 |
| Slider SoC / % | baterie, limit, solar share | | S03 S04 S06 |
| Plán | jednorázový, opakující se | aktivní | S05 |
| Karta stavu | | nepřipojeno, nabíjí, pauza | S01 |

## Inferred data model (HA entity)

```
Loadpoint (n×)  mód (input_select), cílový proud (number na wallboxu), stav konektoru, výkon, session energie
   evidence: docs Modes  confidence: high
Meters       FVE výkon, odběr domu, síť (import/export), baterie SoC a výkon   confidence: high (wallbox)
Settings     min/max A, prodlevy start/stop, reziduální výkon (100 W), solar share, práh baterie  confidence: high
Plan         čas odjezdu, cíl %, aktivní, opakování   confidence: medium
Vehicle      SoC (Audi), kapacita, min. SoC, limit SoC   confidence: medium (Audi integrace existuje)
Tariff       aktuální cena, limit „levně"   confidence: low (dodavatel neznámý)
```


## Co nejde / mimo

| feature | důvod |
| --- | --- |
| Podpora stovek wallboxů/měřičů | v HA řeší integrace, replika cílí na wallbox |
| OCPP/EEBus | není potřeba pro wallbox přes HA |
| Optimizer (sponsor), sessions DB v UI | evcc sám je označuje jako experimentální/sponzorské |
| Přesná regulace v reálném čase | HA automatizace mají latenci vteřin, evcc loop ~10 s je OK |

## Size

Screens 8, flows 5, entit ~6 skupin. Těžké části: (1) spolehlivý ovládací kanál k wallboxu (nyní nedostupný), (2) stabilní regulace přebytku bez flappingu (prodlevy, hystereze), (3) plány odjezdu s cenami. Velikost: **M** (pár týdnů večerů), jádro Smart/PV režim ~ **S**.
