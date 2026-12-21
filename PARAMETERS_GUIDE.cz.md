# Tepelné čerpadlo Nordline N8A — Kompletní průvodce parametry a senzory

*Srozumitelný průvodce pro běžného uživatele i technika vysvětlující každý ovládací prvek, senzor, konfigurační registr, bezpečnostní spínač a chybový kód v Home Assistantu — co znamená, jaké hodnoty jsou zdravé a jak jej bezpečně nastavit.*

> **Anglická verze:** [PARAMETERS_GUIDE.md](PARAMETERS_GUIDE.md) | **Hlavní README:** [README.cz.md](README.cz.md) | **Technická specifikace Modbus registrů:** [heatpump_configuration_registers.cz.txt](heatpump_configuration_registers.cz.txt)
>
> *Poznámka: Všechny názvy entit v Home Assistantu, názvy parametrů a hodnoty voleb jsou záměrně ponechány v přesné anglické podobě tak, jak je vidíte v rozhraní Home Assistantu.*

---

## Použitá referenční dokumentace

Tento průvodce vychází ze všech oficiálních a OEM manuálů ve složce [`doc/`](doc/) a z empiricky ověřeného chování firmwaru Nordline N8A (deska `PC8002`):
- [`doc/Nordline_N8A_Manual.pdf`](doc/Nordline_N8A_Manual.pdf) — Oficiální český manuál Nordline N8A (`PC8002` / `35005-310738`)
- [`doc/IAW2-0620_1.pdf`](doc/IAW2-0620_1.pdf) — OEM manuál SpacePak SIM / PHNIX `PC8002` (podrobná logika řízení, odmrazování, oběhového čerpadla, tichého režimu, ODR a klasifikace alarmů)
- [`doc/econset.pdf`](doc/econset.pdf) — Manuál PHNIX/Nordline `PC8002` (režimy oběhového čerpadla, Anti-Legionella, Master/Slave bezpotenciálové kontakty, diagnostická napětí invertoru)
- [`doc/AutomaticHeating.pdf`](doc/AutomaticHeating.pdf) — Manuál AHGR410AW `PC8002` (tabulky chyb řídicí desky a invertoru)
- [`doc/EvoHwat_h8a.pdf`](doc/EvoHwat_h8a.pdf) — Manuál Hero H8A `PC8002` (stavové dotazy, schéma svorkovnice a chybové kódy)

---

## Rychlý start: Bezpečnostní semafor a 4 věci, které by měl znát každý majitel

Každý parametr v tomto průvodci je označen semaforem podle toho, jak bezpečné je jej měnit:

| Značka | Úroveň | Kdo by měl parametr měnit? |
| :---: | :--- | :--- |
| 🟢 **Běžný uživatel** | Bezpečné denní ovládání | Každý majitel — komfortní teploty, časovače, tichý režim, pokojová regulace. |
| 🟡 **Instalatér / Pokročilý** | Ladění komfortu, ekonomiky a hydrauliky | Zkušenější uživatel nebo topenář — měňte opatrně a původní hodnotu si vždy zapište. |
| 🔴 **Tovární / Servisní** | Chladivový okruh, invertor a hardware | **Neměňte**, pokud neprovádíte servis nebo nemáte pokyn chladírenského technika. Špatné hodnoty mohou poškodit kompresor nebo řídicí desku! |

### 4 zásadní pravidla před změnou nastavení

1. **Topení i chlazení se řídí podle *zpátečky* (vstupní vody), ne podle výstupní vody:**
   Když nastavíte `Heating Setpoint` (`R02`) na `30.0 °C`, čerpadlo hlídá **`[Temp] Water - Inlet` (`T01`)** (chladnější vodu vracející se *z domu*), **nikoli** `[Temp] Water - Outlet` (`T02`). Při výchozí hysterezi (`R04 = 3.0 °C`, `R05 = 3.0 °C`) kompresor sepne při poklesu zpátečky pod `27.0 °C` a vypne při dosažení `33.0 °C` (výstupní voda do domu má tou dobou přibližně `36–39 °C`).
2. **Každý zápis do tepelného čerpadla opotřebovává paměť EEPROM:**
   Změna jakéhokoli registru čerpadla (`Reg 1001..1270`) se ukládá do EEPROM paměti desky `PC8002` (životnost ~100 000 zápisů). Běžné ruční úpravy (několikrát denně) vydrží desítky let, **nikdy ale netvořte automatizace, které mění registry čerpadla každou minutu**. Sledujte `[System] Daily EEPROM Writes` — ideálně do `≤ 10–20 zápisů/den`. *(Všechna lokální nastavení `[Room]` se ukládají jen v Home Assistantu = **0 zápisů do EEPROM**!)*
3. **3minutová ochrana kompresoru proti cyklování:**
   I když okamžitě změníte cílovou teplotu, kompresor **nesmí znovu nastartovat dříve než 3 minuty po vypnutí**, a jakmile nastartuje pro běžnou regulaci teploty, poběží **minimálně 3 minuty**, než může vypnout po dosažení cíle. Krátké čekání po změně nastavení je tedy zcela normální.
4. **Hesla na fyzickém nástěnném LCD displeji:**
   `022` (nebo `22`) = uživatelské parametry, živý stav a historie posledních 35 chyb; `066` (nebo `66`) = kompletní servisní/tovární parametry; `855` = nahrání/stažení parametrů mezi displejem a hlavní deskou.

---

## Obsah

1. [Běžné ovládání (karta `Controls`)](#1-běžné-ovládání-karta-controls)
2. [Adaptivní pokojová regulace (`[Room]` — lokální, 0 zápisů do EEPROM)](#2-adaptivní-pokojová-regulace-room--lokální-0-zápisů-do-eeprom)
3. [Jak číst živé senzory (karty `Sensors` a `Diagnostic`)](#3-jak-číst-živé-senzory-karty-sensors-a-diagnostic)
   - [3.1 Teploty vody a venkovního vzduchu (`[Temp]`)](#31-teploty-vody-a-venkovního-vzduchu-temp)
   - [3.2 Teploty chladivového okruhu a elektroniky (`[Temp]`)](#32-teploty-chladivového-okruhu-a-elektroniky-temp)
   - [3.3 Tlaky chladiva (`[Pressure]`)](#33-tlaky-chladiva-pressure)
   - [3.4 Elektrické veličiny a napájení (`[Electrical]`)](#34-elektrické-veličiny-a-napájení-electrical)
   - [3.5 Stav kompresoru, ventilátoru, EEV a integrace (`[System]`, `[Fan]`, `[EEV]`)](#35-stav-kompresoru-ventilátoru-eev-a-integrace-system-fan-eev)
   - [3.6 Aktivní výstupní relé (`[Output]`)](#36-aktivní-výstupní-relé-output)
   - [3.7 Bezpečnostní spínače a kód chyby (`[Alarm]`)](#37-bezpečnostní-spínače-a-kód-chyby-alarm)
4. [Pokročilé konfigurační registry (karta `Configuration`)](#4-pokročilé-konfigurační-registry-karta-configuration)
   - [4.1 `[Temp]` — Hystereze, limity, záložní elektrokotel a venkovní kompenzace (`R04..R22`)](#41-temp--hystereze-limity-záložní-elektrokotel-a-venkovní-kompenzace-r04r22)
   - [4.2 `[Pump]` — Předběh oběhového čerpadla a ruční odvzdušnění (`P04..P05`)](#42-pump--předběh-oběhového-čerpadla-a-ruční-odvzdušnění-p04p05)
   - [4.3 `[Disinf]` — Dezinfekce bojleru proti bakterii Legionella (`G01..G04`)](#43-disinf--dezinfekce-bojleru-proti-bakterii-legionella-g01g04)
   - [4.4 `[Fan]` — Křivka venkovního ventilátoru, tiché otáčky a typ motoru (`F01..F09`, `F13..F15`)](#44-fan--křivka-venkovního-ventilátoru-tiché-otáčky-a-typ-motoru-f01f09-f13f15)
   - [4.5 `[Defrost]` — Zimní odmrazování a ekonomická klouzavá křivka (`D01..D11`)](#45-defrost--zimní-odmrazování-a-ekonomická-klouzavá-křivka-d01d11)
   - [4.6 `[Protect]` — Protimrazová ochrana, limit mrazu a bezpečnostní meze (`A01..A06`)](#46-protect--protimrazová-ochrana-limit-mrazu-a-bezpečnostní-meze-a01a06)
   - [4.7 `[System]` — Paměť po výpadku, externí kontakty, ventily a invertor (`H01..H15`)](#47-system--paměť-po-výpadku-externí-kontakty-ventily-a-invertor-h01h15)
   - [4.8 `[EEV]` — Elektronický expanzní ventil, přehřátí a PID (`E01..E20`)](#48-eev--elektronický-expanzní-ventil-přehřátí-a-pid-e01e20)
5. [Řešení problémů: Jak číst chybové a alarmové kódy (`[Alarm] Detail - Code`)](#5-řešení-problémů-jak-číst-chybové-a-alarmové-kódy-alarm-detail---code)

---

## 1. Běžné ovládání (karta `Controls`)

Hlavní ovládací prvky na kartě zařízení v Home Assistantu pro každodenní provoz.

| Úroveň | Název entity v Home Assistantu | Manuál ID / Reg | Rozsah / Volby (Výchozí) | Co znamená a jak jej nastavit |
| :---: | :--- | :--- | :--- | :--- |
| 🟢 | **`Power State`** | — / `Reg 1011` | `Off` / `On` | Hlavní vypínač tepelného čerpadla. Přepnutí na `Off` zastaví topení/chlazení (pokud právě běží odmrazování, jednotka jej nejprve dokončí; zimní protimrazová ochrana zůstává aktivní, pokud zůstane zapnutý jistič). |
| 🟢 | **`Operating Mode`** | — / `Reg 1012` | `Hot Water`, `Heating`, `Cooling`, `Hot Water + Heating`, `Hot Water + Cooling` | Volba provozního režimu:<br>• **`Hot Water`**: Ohřívá pouze bojler teplé užitkové vody (TUV).<br>• **`Heating`**: Vytápí pouze dům (podlahové topení / radiátory).<br>• **`Cooling`**: Chladí vodní okruh domu.<br>• **`Hot Water + Heating`** *(běžný zimní režim)*: Ohřívá dům i TUV; bojler má přednost přes trojcestný ventil.<br>• **`Hot Water + Cooling`** *(běžný letní režim)*: Ohřívá TUV a chladí dům. |
| 🟢 | **`Heating Setpoint`** | `R02` / `Reg 1192` | `R08..R09` (`20.0..50.0 °C`, krok `0.5 °C`, tovární `40.0 °C`) | Cílová teplota **zpátečky** (`[Temp] Water - Inlet` `T01`) při vytápění. Typické nastavení: **`24–32 °C`** pro podlahové topení, **`35–48 °C`** pro radiátory. Nižší teplota = výrazně nižší spotřeba elektřiny (vyšší COP). Pokud je zapnuto `Room Temp Control Enable`, Home Assistant ji automaticky dolaďuje 2× denně. |
| 🟢 | **`Hot Water Setpoint`** | `R01` / `Reg 1191` | `R06..R07` (`40.0..65.0 °C`, krok `0.5 °C`, tovární `55.0 °C`) | Cílová teplota vody v bojleru TUV (`[Temp] Water - Boiler` `T04`). Komfortní a úsporné nastavení: **`46–52 °C`**. Nastavení nad `55 °C` znatelně snižuje účinnost a v mrazech může vyžadovat dopomoc elektropatronou. |
| 🟢 | **`Cooling Setpoint`** | `R03` / `Reg 1193` | `R10..R11` (`12.0..20.0 °C`, krok `0.5 °C`, tovární `12.0 °C`) | Cílová teplota **zpátečky** (`T01`) v režimu chlazení. **Pozor na kondenzaci:** Pro fan-coily s odvodem kondenzátu je běžné `12–14 °C`; u podlahového nebo stropního chlazení *bez* hlídání rosného bodu se držte kolem **`18–20 °C`**, aby se podlaha nerosila! |
| 🟢 | **`Timer 1 (ON) Enable`** | `T01` / `Reg 1255` | `Off` / `On` (výchozí `Off`) | Zapíná vestavěný denní časovač **zapnutí** čerpadla v čase `Timer 1 (ON) Time`. *(Pozn.: Při externím řízení `H02 = Slave` není časovač aktivní.)* |
| 🟢 | **`Timer 1 (ON) Time`** | `T02 + T05` / `Reg 1256 + 1259` | `00:00..23:59` (slučuje `Timer 1 (ON) Hour` + `Timer 1 (ON) Minute`) | Čas během dne, kdy se čerpadlo automaticky **zapne**, pokud je aktivní `Timer 1 (ON) Enable`. Hodí se např. pro levný noční tarif. |
| 🟢 | **`Timer 2 (OFF) Enable`** | `T03` / `Reg 1257` | `Off` / `On` (výchozí `Off`) | Zapíná vestavěný denní časovač **vypnutí** čerpadla v čase `Timer 2 (OFF) Time`. |
| 🟢 | **`Timer 2 (OFF) Time`** | `T04 + T06` / `Reg 1258 + 1260` | `00:00..23:59` (slučuje `Timer 2 (OFF) Hour` + `Timer 2 (OFF) Minute`) | Čas během dne, kdy se čerpadlo automaticky **vypne**, pokud je aktivní `Timer 2 (OFF) Enable`. |
| 🟢 | **`Fast Mute (8h)`** | — / `Reg 1074` | `Off` / `On` (výchozí `Off`) | **Jednorázový tichý režim na 8 hodin.** Okamžitě omezí maximální otáčky venkovního ventilátoru na hodnotu `[Fan] Mute - F13 Mute Mode Fan Speed` (např. `450–600 rpm`) a po 8 hodinách se sám vypne. Jeho zapnutí ruší aktivní plán `Mute Timer Enable`. |
| 🟢 | **`Mute Timer Enable`** | `F10` / `Reg 1068` | `Off` / `On` (výchozí `Off`) | Zapíná pravidelný **denní noční tichý režim** mezi `Mute Timer Start Time` a `Mute Timer End Time` (např. `22:00` až `06:00`). Čas začátku a konce musí být rozdílný. *(Upozornění z manuálu: pokud během tichého režimu nastane porucha tlaku `E11`/`E12`, jednotka `Mute Timer` vypne až do restartu napájení.)* |
| 🟢 | **`Mute Timer Start Time`** | `F11` + `Reg 1261` / `Reg 1069 + 1261` | `00:00..23:59` (slučuje `Mute Timer Start Hour` + `Mute Timer Start Min`) | Čas začátku pravidelného tichého režimu (včetně). |
| 🟢 | **`Mute Timer End Time`** | `F12` + `Reg 1262` / `Reg 1070 + 1262` | `00:00..23:59` (slučuje `Mute Timer End Hour` + `Mute Timer End Min`) | Čas ukončení pravidelného tichého režimu, kdy se ventilátor vrátí k normální regulaci. |
| 🟢 | **`Electric Heater`** | `H14` / `Reg 1031` | `Off` / `On` (výchozí `Off`) | Ruční **rychlý dohřev** pomocí přídavného elektrického topného tělesa (`O09`). Funguje pouze tehdy, když je `[Temp] Heater - R12 Electric Heating Mode` nastaveno na `Waterline` nebo `Water tank` (při `R12 = Not used` nebo v režimu `Cooling` se ignoruje). Spotřebovává přímou elektřinu (COP = 1), proto používejte jen pro rychlý zátop nebo nouzově. |
| 🟡 | **`Pump Running Mode`** | `P01` / `Reg 1167` | `Always On` (`0`), `With Compressor` (`1`, výchozí), `Interval` (`2`) | Určuje, kdy běží hlavní oběhové čerpadlo vody (`O02`) při zapnutém `Power State = On`:<br>• **`Always On` (`Ordinary`)**: Čerpadlo běží nepřetržitě 24/7. Vhodné pro systémy s externím směšovačem nebo okamžitým čtením teploty vody, ale má vyšší spotřebu v pohotovosti.<br>• **`With Compressor` (`Special`)**: Čerpadlo běží jen s kompresorem (+ předběh `P04` a doběh 2 min). Šetří elektřinu, ale stojatá voda u venkovní jednotky může mezi cykly zkreslovat měření.<br>• **`Interval`** *(často ideální volba)*: Běží s kompresorem **a navíc** v pauzách pravidelně protáčí vodu (poběží po dobu `Pump Running Duration` každých `Pump Running Interval`), aby čidlo `T01` znalo skutečnou teplotu vody z domu a venkovní potrubí nezamrzlo. |
| 🟡 | **`Pump Running Interval`** | `P02` / `Reg 1168` | `0..120 min` (výchozí `30 min`) | Používá se jen při `Pump Running Mode = Interval`. Jak dlouho je oběhové čerpadlo **vypnuté** mezi protáčecími impulsy (např. `30 min`). |
| 🟡 | **`Pump Running Duration`** | `P03` / `Reg 1169` | `0..30 min` (výchozí `3 min`) | Používá se jen při `Pump Running Mode = Interval`. Jak dlouho oběhové čerpadlo **běží** během každého protáčecího impulsu, aby přivedlo čerstvou vodu k čidlu `T01` (obvykle `3–5 min`). |
| 🟢 | **`Room Temp Control Enable`** | *Lokální (HA)* | `Off` / `On` (výchozí `Off`) | Zapíná automatickou **adaptivní pokojovou regulaci** 2× denně (viz kapitola 2). Uloženo jen v Home Assistantu (**0 zápisů do EEPROM**). Upravuje `Heating Setpoint` pouze tehdy, když je `Power State = On` a `Operating Mode` je `Heating` nebo `Hot Water + Heating` (při chlazení nebo jen ohřevu TUV nedělá nic). |
| 🟢 | **`Room Target Setpoint`** | *Lokální (HA)* | `15.0..28.0 °C` (krok `0.1 °C`, výchozí `21.5 °C`) | Vaše požadovaná **vnitřní teplota v místnosti**, pokud je zapnuto `Room Temp Control Enable`. Jednoduše nastavte teplotu, která je vám příjemná (např. `21.5 °C`) — integrace bude jemně posouvat `Heating Setpoint` nahoru či dolů, dokud dům tuto teplotu neudrží. |
| 🟢 | **`Aux Heater Hot Water Only`** | *Lokální (HA)* | `Off` / `On` (výchozí `Off`) | **Obejití nefunkční vestavěné dezinfekce (`G01..G04`):** Tovární firmware PC8002 umí při dezinfekci sepnout relé `[Output] (9) Aux Electric Heater` (`O09`) i při `R12 = Not used`, aniž by spolehlivě přepl/udržel čistý režim `Hot Water` (např. při chodu v `Heating`). Tento přepínač při sepnutí `O09` automaticky přepne `Operating Mode` (`Reg 1012`) na **`Hot Water`** (trojcestný ventil směruje teplo do bojleru) a po vypnutí `O09` vrátí předchozí režim zpět. **Vyžaduje `[Temp] Heater - R12 Electric Heating Mode` (`Reg 1202`) = `0` (`Not used`)** — při `Waterline` nebo `Water tank` zůstává hlídání neaktivní (a případné aktivní přepnutí ihned vrátí zpět). Předchozí režim se atomicky uloží do HA `.storage` ještě **před** přepnutím a maže se až po potvrzení obnovení čerpadlem, takže náhlý restart ani výpadek proudu nenechá čerpadlo zaseknuté v režimu `Hot Water`. Obsahuje i ochranu EEPROM proti rychlému cyklování. |

---

## 2. Adaptivní pokojová regulace (`[Room]` — lokální, 0 zápisů do EEPROM)

Protože Nordline N8A nemá vlastní pokojový termostat (hlídá jen teplotu vody), obsahuje tato integrace šetrný **diskrétní integrační (`I`)** regulátor. Ve dvou nastavených časech denně porovná `Room Target Setpoint` se **6hodinovým klouzavým průměrem** vybraného vnitřního čidla a jemně posune `Heating Setpoint` (`Reg 1192`) maximálně o `±3.0 °C` za krok (zaokrouhleno na `0.5 °C`; při odchylce `< 0.25 °C` zápis přeskočí, aby šetřil EEPROM).

| Úroveň | Název entity v Home Assistantu | Typ / Výchozí | Co znamená a jak jej nastavit |
| :---: | :--- | :--- | :--- |
| 🟢 | **`[Room] Sensor - Indoor Temp Entity`** | Select (výchozí `None`) | Vyberte jakýkoli existující vnitřní teplotní senzor v Home Assistantu (např. Zigbee/BLE teploměr v obýváku). Vyhněte se čidlům na přímém slunci, u krbu nebo u často otevíraných oken. |
| 🟢 | **`[Room] Control - Integral Gain (I / Step)`** | Number `0.1..10.0` (výchozí `1.0`) | Určuje, o kolik °C se při jedné kontrole posune `Heating Setpoint` na každý `1 °C` pokojové odchylky (`ΔVoda = (Cíl − 6h průměr) × Gain`):<br>• **`1.0` (doporučený start)** pro podlahové topení (pomalá setrvačnost — brání překmitům).<br>• **`1.5 – 2.5`** pro rychleji reagující radiátory.<br>• Pokud teplota v domě kolísá moc nahoru a dolů, hodnotu **snižte**. Pokud dohání cíl příliš pomalu, mírně ji **zvyšte**. |
| 🟢 | **`[Room] Schedule - Adjust Time 1`** | Time (výchozí `01:00`) | První denní čas vyhodnocení (výchozí `01:00`). Vychází z předchozích 6 hodin měření. |
| 🟢 | **`[Room] Schedule - Adjust Time 2`** | Time (výchozí `13:00`) | Druhý denní čas vyhodnocení (výchozí `13:00`). Rozestup cca 12 hodin dává domu dostatek času na změnu zareagovat. |
| 🟢 | **`[Room] Temp - Indoor 6h Average`** | Sensor (`°C`) | Pouze pro čtení: 6hodinový časově vážený průměr vybraného pokojového čidla. V atributech entity uvidíte `preview_heating_setpoint` (co by další krok zapsal) a `window_coverage_minutes`. |
| 🟢 | **`[Room] Status - Room Control Status`** | Diagnostic Sensor | Čitelný výsledek poslední kontroly (např. `Adjusted: 29.0 -> 29.5°C`, `Skipped (deadband)`, `Skipped (mode is Hot Water)` nebo `Idle (disabled)`). |

---

## 3. Jak číst živé senzory (karty `Sensors` a `Diagnostic`)

Všechny níže uvedené senzory jsou **pouze pro čtení** — čerpadlo je vysílá přibližně každou 1 sekundu. Znalost **zdravých hodnot** vám pomůže poznat, zda čerpadlo pracuje úsporně, nebo zda se např. ucpal filtr či ubylo chladiva.

### 3.1 Teploty vody a venkovního vzduchu (`[Temp]`)

| Název entity v Home Assistantu | Manuál ID / Reg | Co měří | Jak vypadají normální / zdravé hodnoty |
| :--- | :--- | :--- | :--- |
| **`[Temp] Water - Inlet`** | `T01` / `Reg 2045` | Teplota vody **vracející se z domu** (zpátečka, NTC 5 kΩ). **Toto čidlo spíná a vypíná topení (`R02`) i chlazení (`R03`)!** | Při topení se pohybuje kolem `Heating Setpoint` (v pásmu `R02 − R04` až `R02 + R05`). |
| **`[Temp] Water - Outlet`** | `T02` / `Reg 2046` | Teplota vody **odcházející z čerpadla do domu** (výstup, NTC 5 kΩ). Hlídá také zamrznutí (`A01`). | Při ustáleném topení má být rozdíl **`Outlet − Inlet` (`ΔT`) zhruba `3–6 °C`** (při chlazení je `Outlet` o `3–5 °C` *chladnější* než `Inlet`).<br>• **`ΔT > 8–10 °C`:** Slabý průtok vody — vyčistěte Y-filtr, odvzdušněte okruh nebo zkontrolujte čerpadlo!<br>• **`ΔT < 2 °C`** (při plném běhu kompresoru): Příliš otevřený bypass nebo zbytečně velký průtok. |
| **`[Temp] Water - Boiler`** | `T04` / `Reg 2048` | Teplota vody v zásobníku TUV / bojleru (NTC 10 kΩ). Řídí `Hot Water Setpoint` (`R01`). | Pohybuje se mezi `R01 − R04` a `R01 + R05`. *(Pokud nemáte zapojený bojler, může zobrazovat neplatnou hodnotu.)* |
| **`[Temp] System - Ambient`** | `T07` / `Reg 2051` | Venkovní teplota vzduchu měřená na zadní straně venkovní jednotky (NTC 5 kΩ). Řídí protimrazovou ochranu, křivku odmrazování (`D07/D08`), stop v mrazu (`A04`) a elektrokotel (`R14/R16`). | Měla by zhruba odpovídat venkovní teplotě (`±1–2 °C`). Pokud za běhu ukazuje o několik stupňů méně, ověřte, zda se studený vyfukovaný vzduch nevrací zpět za jednotku. |

### 3.2 Teploty chladivového okruhu a elektroniky (`[Temp]`)

| Název entity v Home Assistantu | Manuál ID / Reg | Co měří | Jak vypadají normální / zdravé hodnoty |
| :--- | :--- | :--- | :--- |
| **`[Temp] Refrig - Discharge`** | `T03` / `Reg 2047` | Teplota horkých par chladiva hned na výtlaku z kompresoru (NTC 50 kΩ). | Běžně **`55–85 °C`** při topení/TUV (vyšší při ohřevu bojleru v mrazech). Nad `90 °C` ventil EEV automaticky přiotvírá chlazení; nad `A05` (`110 °C`) vypne ochrana `P182`. |
| **`[Temp] Refrig - Suction`** | `T05` / `Reg 2049` | Teplota chladných par chladiva na sání před kompresorem (NTC 5 kΩ). Slouží pro výpočet přehřátí sání (`T14`). | Obvykle o **`3–8 °C` méně než venkovní teplota** při topení (cca `-5 °C` až `+8 °C` podle počasí). |
| **`[Temp] Refrig - Evaporator`** | `T06` / `Reg 2050` | Teplota venkovního lamelového výměníku / výparníku (NTC 5 kΩ). Určuje ukončení odmrazování (`D01`). | Během topení obvykle o **`4–10 °C` chladnější než venkovní vzduch**. Pod `0 °C` se začíná tvořit jinovatka; při odmrazování rychle vystoupá na `D01` (`13–15 °C`). |
| **`[Temp] Refrig - Superheat Suction`** | `T14` / `Reg 2058` | Vypočtené přehřátí sání (`Suction Temp` minus bod varu chladiva při `Suction Pressure`). Ukazuje, zda se všechno kapalné chladivo bezpečně odpařilo, než vstoupí do kompresoru. | **Ustálený provoz: ~`3.0–7.0 °C`** (sleduje cíl `E02` / `E11`).<br>• Dlouhodobě blízko `0 °C` či záporné = riziko zaplavení kompresoru kapalinou.<br>• Trvale `> 12–15 °C` při naplno otevřeném EEV = možný únik chladiva nebo ucpaný výměník. |
| **`[Temp] Refrig - Superheat Discharge`** | `T15` / `Reg 2059` | Bezpečnostní rezerva teploty výtlaku nad kondenzační teplotou (`T03` minus kondenzační teplota při `T09`). | Zdravé hodnoty: **`≥ 15–35 °C`**. Při poklesu `< 10 °C` firmware automaticky přivírá EEV (`-8 kroků/30 s`) proti nasátí kapaliny. |
| **`[Temp] System - Inverter`** | `T21` / `Reg 2065` | Vnitřní teplota výkonového modulu invertoru (IPM/IGBT). | Běžně **`30–65 °C`** v zátěži. Hodnoty blížící se `75–85 °C` značí zhoršené chlazení elektroniky nebo přetížení (`F13`/`F20`/`F26`). |
| **`[Temp] System - Module Protection`** | `T16` / `Reg 2060` | Ochranný teplotní práh / limit modulu invertoru hlášený deskou pohonu. | Referenční hranice (obvykle kolem `80–90 °C`); porovnáním s `[Temp] System - Inverter` (`T21`) vidíte teplotní rezervu. |

### 3.3 Tlaky chladiva (`[Pressure]`)

| Název entity v Home Assistantu | Manuál ID / Reg | Co měří | Jak vypadají normální / zdravé hodnoty |
| :--- | :--- | :--- | :--- |
| **`[Pressure] Refrig - Suction Pressure`** | `T08` / `Reg 2052` | Nízký (sací) tlak chladiva R410A před kompresorem (`0–20 bar`). Řídí otáčky ventilátoru v topení (`F03/F04`), odmrazování (`D05/D06`) a protimraz (`A02`). | **V klidu (vypnuto):** Vyrovná se s výtlakovým tlakem (obvykle `7–14 bar` podle venkovní teploty).<br>**Za běhu v topení (R410A):** Přibližně **`3.5–9.0 bar`** (nižší v mrazu, vyšší v teplu). Pod `~2.5 bar` může spustit odmrazování nebo chybu nízkého tlaku (`E12`). |
| **`[Pressure] Refrig - Discharge Pressure`** | `T09` / `Reg 2053` | Vysoký (výtlakový) tlak chladiva R410A za kompresorem (`0–50 bar`). Řídí ventilátor v chlazení (`F07/F08`) a konec odmrazování (`D02`). | **Za běhu v topení (R410A):** Běžně **`16–34 bar`** (odpovídá teplotě vody: `~20 bar` při `33 °C` vodě, `~30 bar` při `50 °C` bojleru). Kolem `~40–42 bar` vypíná vysokotlaká ochrana (`S01` / `E11`). |

### 3.4 Elektrické veličiny a napájení (`[Electrical]`)

| Název entity v Home Assistantu | Manuál ID / Reg | Co měří | Jak vypadají normální / zdravé hodnoty |
| :--- | :--- | :--- | :--- |
| **`[Electrical] AC - Input Voltage`** | `T17` / `Reg 2061` | Síťové napájecí napětí přicházející na desku invertoru (`V`). | Normální síť v ČR/EU: **`220–240 V`** (tolerance cca `207–253 V`). Velké poklesy či přepětí hlásí `F07`/`F08`. |
| **`[Electrical] AC - Input Current`** | `T18` / `Reg 2062` | Celkový odebíraný střídavý proud invertoru (`A`). | Kolem **`0 A`** v klidu; **`3–14 A`** při provozu dle velikosti čerpadla a frekvence kompresoru. Orientační příkon ve wattech je `Voltage × Current` (při zapnutém `H13` PFC je účiník blízko `~0.95–0.99`). |
| **`[Electrical] Comp - Compressor Current`** | `T19` / `Reg 2063` | Fázový proud dodávaný invertorem do motoru kompresoru (`A`). | Kopíruje zatížení a frekvenci kompresoru (typicky **`3–15 A`**). Přetížení spouští `E051`/`F21`. |
| **`[Electrical] DC - Bus Voltage`** | `T20` / `Reg 2064` | Vnitřní stejnosměrné meziobvodové napětí invertoru (`V`). | Dle manuálu (`econset.pdf` str. 29): zdravé **`300–500 V DC`** (obvykle `~310–330 V` v klidu, `~360–400 V` s aktivním PFC v zátěži). Mimo rozsah hlásí `F05`/`F06`. |

### 3.5 Stav kompresoru, ventilátoru, EEV a integrace (`[System]`, `[Fan]`, `[EEV]`)

| Název entity v Home Assistantu | Manuál ID / Reg | Co měří | Jak hodnotu číst |
| :--- | :--- | :--- | :--- |
| **`[System] Status - Power ON/OFF`** | — / `Reg 2011` | Skutečný provozní stav zapnutí hlášený hlavní deskou (`0` = Vypnuto, `1` = Zapnuto). | Po potvrzení změny odpovídá přepínači `Power State`. |
| **`[System] Status - Status`** | — / `Reg 2034` *(surový registr)* | Surové stavové slovo z telemetrie Broadcast Part A. | Interní číselný stav desky; pro přehledný stav výstupů a alarmů sledujte entity `[Output]` a `[Alarm]` níže. |
| **`[System] Status - Freq Set`** | `T10` / `Reg 2054` | Frekvence kompresoru invertoru (`Hz`). *(Pozn.: Mezi deskou a manuálem `T10/T11` nesou registry `2054` a `2055` cílovou a aktuální frekvenci — sledujte oba společně.)* | `0 Hz` = kompresor stojí. Provozní rozsah je `H09..H10` (obvykle **`30–80 Hz`**; při odmrazování `D11 = 70 Hz`). Plynulý dlouhý běh na nižších Hz (`30–50 Hz`) dává nejlepší účinnost! |
| **`[System] Status - Freq Actual`** | `T11` / `Reg 2055` | Skutečná okamžitá frekvence kompresoru (`Hz`). | Při ustáleném provozu se shoduje s `Freq Set` (při startu a vypínání najíždí plynule). |
| **`[Fan] Motor - Speed`** | `T12` / `Reg 2056` | Skutečné změřené otáčky venkovního DC ventilátoru (`rpm`). | `0 rpm` v klidu a při odmrazování. Při běžném topení/chlazení **`300–850 rpm`** (v tichém režimu omezeno na `F13`). |
| **`[Fan] Motor - Speed Set`** | `T22` / `Reg 2067` | Požadované otáčky ventilátoru ze strany řídicí desky (`rpm`). | Měly by odpovídat `[Fan] Motor - Speed`. Pokud je `Speed Set > 300 rpm`, ale `Speed = 0 rpm`, může být vrtule zamrzlá nebo vadný motor (`F031`). |
| **`[EEV] Valve - Steps`** | `O14` / `Reg 2020` | Aktuální otevření elektronického expanzního ventilu (`0..500 steps`). | `0` = plně zavřeno (2 min po vypnutí); `480` = naplno otevřeno (při odmrazování `E10` nebo po vypnutí). Za provozu obvykle **`120–380 steps`**, plynule se upravuje každých 15 s nad minimem `E09`. |
| **`[System] Daily EEPROM Writes`** | *Diagnostika (HA)* | Počet dnešních zápisů konfigurace do paměti EEPROM čerpadla (o půlnoci se nuluje). | Držte kolem **`≤ 10–20/den`** pro dlouhou životnost EEPROM. Pokud číslo rychle roste, zkontrolujte své automatizace v HA! |
| **`[System] LCD Bus Control Status`** | *Diagnostika (HA)* | Ukazuje, kdo aktuálně vystupuje na RS-485 sběrnici jako Slave 1. | • **`Physical LCD Wall Unit Active`**: Pasivní odposlech (připojený fyzický nástěnný displej odpovídá).<br>• **`Emulated (HA Responder)`**: Nástěnný displej neodpověděl 10 s, Home Assistant převzal plné čtení i zápis. |
| **`[System] Status - Aux Heater Mode Guard`** | *Diagnostika (HA)* | Živý stav funkce `Aux Heater Hot Water Only` (hlídání `O09` a obnova po restartu; vyžaduje `R12 = Not used`). | Zobrazuje, zda hlídání čeká, je neaktivní/aktivní, vrací původní režim nebo dokončuje obnovu po restartu. Atributy ukazují `r12_mode`, `r12_not_used`, `saved_previous_mode`, `override_active`, `restore_pending`, `aux_heater_on` a `cooldown_active`. |
| **`[System] Efficiency - Estimated COP`** | *Výpočet (HA)* | Odhadovaný aktuální topný faktor COP (`Thermal Output / Electrical Input`). | V klidu a při odmrazování ukazuje `0.0`. Nastavitelné v **`[COP] Config - Water Flow Rate`** (topení/chlazení, výchozí **`11.7 L/min`**), **`[COP] Config - Hot Water Flow Rate`** (ohřev TUV při aktivním 3cestném ventilu `O13`, výchozí **`18.33 L/min`**; `1.0..50.0 L/min`, krok `0.01`) a **`[COP] Config - Water Delta-T Calibration`** (`-5.0..+5.0 °C`, krok `0.05`, výchozí **`0.0 °C`** — přičítá se k `T02 − T01` v topení/TUV a odečítá od `T01 − T02` v chlazení pro vynulování statické odchylky NTC čidel; `0` zápisů do EEPROM). Elektrické zátěže používají zkalibrované hodnoty (`19 W` čerpadlo, `75 W` topný kabel vany, `45 W` ohřev klikové skříně, `3000 W` elektrokotel, `11 W` deska). |
| **`[System] Power - Estimated Thermal Output`** | *Výpočet (HA)* | Odhadovaný tepelný výkon předávaný do vody (`Flow (L/min) × 69.77 × ΔT`, `W`). | `0 W` v klidu nebo při odmrazování. Odečtěte `m³/h` z displeje oběhového čerpadla (`m³/h × 16.67 = L/min`) při topení i ohřevu TUV a zadejte do `[COP] Config - Water Flow Rate` a `[COP] Config - Hot Water Flow Rate`. Pokud v klidu s běžícím čerpadlem ukazuje `T02` o něco více než `T01` (např. `+0.2 °C`), zadejte `-0.2 °C` do `[COP] Config - Water Delta-T Calibration`. |
| **`[System] Power - Estimated Electrical Input`** | *Výpočet (HA)* | Odhadovaný celkový elektrický příkon (`W`): invertor (`[Electrical] AC - Input Voltage × AC - Input Current × 0.98 + 150 W` za běhu) + DC ventilátor + deska (`11 W`) + oběhové čerpadlo (`O02`, `19 W`) + topný kabel vany (`O06`, `75 W`) + ohřev klikové skříně (`O07`, `45 W`) + elektrokotel (`O09`, `3000 W`). | Přímo využívá živé napětí `[Electrical] AC - Input Voltage` (`T17`). V atributech entity najdete živý rozpad příkonu po jednotlivých komponentách (`inverter_w`, `fan_w`, `water_pump_w`, `basepan_heat_strip_w`, `crankcase_heat_strip_w`, `aux_heater_w`, `pcb_standby_w`). |

### 3.6 Aktivní výstupní relé (`[Output]`)

Binární senzory (`On` / `Off`) ukazující, která fyzická 230 V relé (`RO01..RO13`, `Reg 2019`) deska právě sepnula:

| Název entity v Home Assistantu | Manuál ID / Svorka | Co znamená, když je `On` |
| :--- | :--- | :--- |
| **`[Output] (1) Compressor`** | `O01` / `RO01` | Povel ke spuštění invertoru kompresoru. |
| **`[Output] (2) Water Pump`** | `O02` / `RO02` | Běží hlavní oběhové čerpadlo topné/chladicí vody. |
| **`[Output] (3) 4-way Valve`** | `O03` / `RO03` | Čtyřcestný reverzní ventil chladiva je pod napětím (přepíná topení a chlazení/odmrazování dle polarity `H04`). |
| **`[Output] (4) Fan Motor`** | `O04` / `RO04` | Relé venkovního ventilátoru je sepnuto. |
| **`[Output] (6) Antifreeze Heat Strip`** | `O06` / `RO06` | Běží topný kabel odtokové vany (zabraňuje zamrznutí kondenzátu z odmrazování ve dně jednotky). |
| **`[Output] (7) Crankcase Heat Strip`** | `O07` / `RO07` | Běží ohřev klikové skříně kompresoru v chladném počasí (předehřívá olej před startem). |
| **`[Output] (8) Spray Valve`** | `O08` / `RO08` | Otevřený vstřikovací / zkrápěcí ventil kondenzátoru (jen v chlazení při venkovní teplotě `>= A06`). |
| **`[Output] (9) Aux Electric Heater`** | `O09` / `RO09` | **Běží přídavná elektrická topná patrona / elektrokotel** (bere přímou elektřinu ze sítě!). |
| **`[Output] (11) Alarm Output`** | `O11` / `RO11` | **Aktivní porucha (`Problem`)!** Sepnutý poruchový výstup — zkontrolujte `[Alarm] Detail - Code` a kapitolu 5. |
| **`[Output] (12) Hot Water Pump`** | `O12` / `RO12` | Běží sekundární oběhové čerpadlo TUV (pokud je instalováno). |
| **`[Output] (13) 3-way Valve`** | `O13` / `RO13` | Trojcestný přepínací ventil je pod napětím (přepíná průtok mezi topením a bojlerem TUV dle polarity `H05`). |

### 3.7 Bezpečnostní spínače a kód chyby (`[Alarm]`)

Diagnostické binární senzory sledující fyzické ochranné spínače (`S01..S07`, `Reg 2034`) a aktivní chybový kód (`Reg 2085`):

| Název entity v Home Assistantu | Manuál ID / Svorka | Normální stav | Co znamená, když je aktivní (`Problem` / `On`) |
| :--- | :--- | :--- | :--- |
| **`[Alarm] S01 High Pressure`** | `S01` / `AI/DI 23` | `OK` (`Off`) | Rozepnutý vysokotlaký presostat (`E11`). Zkontrolujte oběh vody, zanesený filtr, vzduch v trubkách nebo zavřené zónové ventily! |
| **`[Alarm] S02 Low Pressure`** | `S02` / `AI/DI 24` | `OK` (`Off`) | Rozepnutý nízkotlaký presostat (`E12`). Možný namrzlý výparník, zablokovaný ventilátor nebo únik chladiva. *(Během odmrazování se ignoruje.)* |
| **`[Alarm] S03 Water Flow`** | `S03` / `AI/DI 25` | `OK` (`Off`) | Průtokový spínač hlásí malý nebo žádný průtok vody (`E032`). Zkontrolujte tlak vody (`~1.5 bar`), odvzdušněte systém, vyčistěte Y-filtr a ověřte čerpadlo! |
| **`[Alarm] S04 Emergency Switch`** | `S04` / `AI/DI 26` | `OK` (`Off`) | Externí nouzový kontakt / Remote ON-OFF je rozepnut (jednotka zastavena). Používá se pro externí termostat nebo HDO. |
| **`[Alarm] S05 Mode Switch`** | `S05` / `AI/DI 27` | `Off` (Topení) | Stav externího kontaktu přepínání Topení/Chlazení (aktivní jen při `H02 = Slave`): `Off` = Topení, `On` = Chlazení. |
| **`[Alarm] S07 Heater Overload`** | `S07` / `AI/DI 29` | `OK` (`Off`) | Vybavila tepelná pojistka přehřátí elektrokotle (`E04`). Často způsobeno vzduchovou bublinou v tělese nebo nízkým průtokem. |
| **`[Alarm] Detail - Code`** | — / `Reg 2085` | `0` (Bez chyby) | Číselný kód aktivní chyby/ochrany. Viz tabulka v [kapitole 5](#5-řešení-problémů-jak-číst-chybové-a-alarmové-kódy-alarm-detail---code)! |

---

## 4. Pokročilé konfigurační registry (karta `Configuration`)

Všech 88 pokročilých parametrů najdete v Home Assistantu v sekci **Configuration**, seřazených abecedně podle skupiny `[Group]`.

### 4.1 `[Temp]` — Hystereze, limity, záložní elektrokotel a venkovní kompenzace (`R04..R22`)

*(Pozn.: Hlavní cílové teploty `R01`, `R02`, `R03` jsou na hlavní kartě Controls — viz [kapitola 1](#1-běžné-ovládání-karta-controls).)*

| Úroveň | Název entity v Home Assistantu | ID / Reg | Rozsah (Tovární / N8A) | Co znamená a jak jej nastavit |
| :---: | :--- | :--- | :--- | :--- |
| 🟡 | **`[Temp] Diff - R04 Power-on Return Diff`** | `R04` / `1194` | `0.5..10.0 °C` (tov. `2.0–5.0`, N8A `3.0 °C`) | **Spínací hystereze (pokles pod cíl).** V topení/TUV kompresor nastartuje, když `T01` (nebo `T04`) klesne pod `Setpoint − R04`. V chlazení startuje při `T01 > Setpoint + R04`.<br>• **Příliš malá (`< 1.5 °C`):** Časté krátké cykly (ničí kompresor).<br>• **Doporučeno:** **`2.0–3.0 °C`** pro klidný, úsporný chod. |
| 🟡 | **`[Temp] Diff - R05 Standby Temp Diff`** | `R05` / `1195` | `0.0..10.0 °C` (tov. `2.0–5.0`, N8A `3.0 °C`) | **Vypínací hystereze (přesah nad cíl).** V topení/TUV kompresor vypne, když `T01` (nebo `T04`) vystoupá na `Setpoint + R05`. V chlazení vypíná při `T01 <= Setpoint − R05`.<br>• **Doporučeno:** **`2.0–3.0 °C`**. *(Celkové pásmo je `R04 + R05`, např. `3 + 3 = 6 °C`.)* |
| 🟡 | **`[Temp] Limit - R06 Min Hot Water Setpoint`** | `R06` / `1196` | `40.0..R07` (výchozí `40.0 °C`) | Dolní limit pro `Hot Water Setpoint` (`R01`). Zabraňuje omylem nastavit TUV příliš nízko. |
| 🟡 | **`[Temp] Limit - R07 Max Hot Water Setpoint`** | `R07` / `1197` | `R06..65.0 °C` (výchozí `65.0 °C`) | Horní limit pro `Hot Water Setpoint` (`R01`). Lze snížit (např. na `55 °C`) jako ochranu proti opaření a zbytečnému přehřívání. |
| 🟡 | **`[Temp] Limit - R08 Min Heating Setpoint`** | `R08` / `1198` | `20.0..30.0 °C` (tov. `30.0`, N8A `20.0 °C`) | Dolní limit pro `Heating Setpoint` (`R02`). Pro nízkoenergetické domy s podlahovým topením ponechte **`20.0 °C`**, aby fungovalo jemné přitápění na jaře a na podzim. |
| 🟡 | **`[Temp] Limit - R09 Max Heating Setpoint`** | `R09` / `1199` | `30.0..60.0 °C` (výchozí `50.0 °C`) | Horní limit pro `Heating Setpoint` (`R02`). **Tip pro podlahové topení:** Snižte na **`38–42 °C`**, abyste ochránili dřevěné/vinylové podlahy před náhodným nastavením moc horké vody! |
| 🟡 | **`[Temp] Limit - R10 Min Cooling Setpoint`** | `R10` / `1200` | `8.0..20.0 °C` (výchozí `12.0 °C`) | Dolní limit pro `Cooling Setpoint` (`R03`). Pro chlazení do podlahy zvyšte na **`18.0 °C`** jako pojistku proti rosení. |
| 🟡 | **`[Temp] Limit - R11 Max Cooling Setpoint`** | `R11` / `1201` | `20.0..30.0 °C` (výchozí `20.0 °C`) | Horní limit pro `Cooling Setpoint` (`R03`). |
| 🟡 | **`[Temp] Heater - R12 Electric Heating Mode`** | `R12` / `1202` | `Not used` (`0`, výchozí), `Waterline` (`1`), `Water tank` (`2`) | Říká čerpadlu, kde je fyzicky zapojena volitelná elektrická topná patrona (`O09`):<br>• **`Not used`**: Vypíná automatické spínání i ruční tlačítko `Electric Heater` (`H14`).<br>• **`Waterline`**: Průtokový elektrokotel v topném okruhu.<br>• **`Water tank`**: Elektrická patrona v bojleru TUV. |
| 🟡 | **`[Temp] Heater - R13 Electric-heater Start Diff`** | `R13` / `1203` | `0.5..10.0 °C` (výchozí `5.0 °C`) | Elektrokotel se automaticky připojí jen tehdy, pokud je voda/bojler alespoň o **`R13` chladnější než cíl** (`T < Setpoint − R13`). Vyšší číslo = méně časté spínání drahého elektrodohřevu. |
| 🟡 | **`[Temp] Heater - R14 Electric-heater Start AT`** | `R14` / `1204` | `-10.0..30.0 °C` (tov. `2.0 °C`, CZ `5.0 °C`) | **Venkovní teplota, nad kterou se elektrokotel automaticky nezapíná.** Nad `R14` topí jen kompresor. Pod `R14` může elektrokotel vypomoct po prodlevě `R15`. Pokud váš dům zvládá chladnější dny bez patrony, snižte (např. na `-2.0 °C` či `-5.0 °C`) a ušetříte! |
| 🟡 | **`[Temp] Heater - R15 Delay of Electric-heater`** | `R15` / `1205` | `0..60 min` (tov. `30`, N8A `45 min`) | Když je venkovní teplota mezi `R16` a `R14`, kolik minut nechá deska kompresor topit samotný, než sepne elektrický dohřev. Vyšší hodnota (`45–60 min`) šetří elektřinu. |
| 🟡 | **`[Temp] Heater - R16 Electric-heater Instant Start AT`** | `R16` / `1206` | `-30.0..20.0 °C` (tov. `-5.0 °C`, CZ `2.0 °C`) | **Práh okamžitého startu elektrokotle v silném mrazu.** Pokud venkovní teplota klesne pod `R16` (např. `-5 °C` či `-10 °C`), patrona může sepnout ihned (`0 min` zpoždění), jakmile `T < Setpoint − R13`. |
| 🟡 | **`[Temp] Curve - R17 Compensation-ON Low AT`** | `R17` / `1207` | `R18..0.0 °C` (výchozí `0.0 °C`) | **Venkovní kompenzace / ochranné stažení cíle (studený konec — počátek).** Viz důležitou poznámku hned pod tabulkou! |
| 🟡 | **`[Temp] Curve - R18 Compensation-OFF Low AT`** | `R18` / `1208` | `-30.0..R17` (výchozí `-15.0 °C`) | Venkovní teplota, při níž rampa nízkoteplotní kompenzace končí. |
| 🟡 | **`[Temp] Curve - R19 Low-AT Max-Compensation Target`** | `R19` / `1209` | `20.0..60.0 °C` (výchozí `45.0 °C`) | Maximální cílový strop teploty vody při venkovní teplotě `R18`. |
| 🟡 | **`[Temp] Curve - R20 Compensation-ON High AT`** | `R20` / `1210` | `10.0..R21` (výchozí `55.0 °C`) | **Venkovní kompenzace (horký konec — počátek).** Při tovární hodnotě `55.0 °C` se v běžném středoevropském klimatu neuplatní. |
| 🟡 | **`[Temp] Curve - R21 Compensation-OFF High AT`** | `R21` / `1211` | `R20..60.0 °C` (výchozí `55.0 °C`) | Venkovní teplota ukončení vysokoteplotní kompenzace. |
| 🟡 | **`[Temp] Curve - R22 High-AT Max-Compensation Target`** | `R22` / `1212` | `20.0..60.0 °C` (výchozí `45.0 °C`) | Cílový strop teploty vody při venkovní teplotě `R21`. |

> **Důležitá poznámka k `R17..R22` (Nordline N8A vs. obecné OEM manuály):**
> Některé OEM manuály (`IAW2-0620_1.pdf`) označují `R17..R22` jako ekvitermní křivku ("Outdoor Reset / ODR"). Na **firmwaru Nordline N8A (`PC8002`, `H11 = 17`)** však bylo ověřeno, že `R17..R22` funguje jako **ochranné snížení maximálního cíle kompresoru (Rollback)**, *nikoli* jako klasická ekvitermní křivka pro podlahové topení:
> - **Nezvyšuje** nízkou požadovanou teplotu podlahového topení (např. `R02 = 26.5 °C < 45.0 °C`) v mrazech směrem nahoru.
> - Naopak: když venkovní teplota klesne z `R17` (`0 °C`) směrem k `R18` (`-15 °C`), jakýkoli cíl *nad* `R19` (`45 °C`, např. bojler `55 °C` nebo radiátory `50 °C`) se plynule **stahuje dolů k `45 °C`**, aby kompresor v krutém mrazu nespustil chybu přehřátí výtlaku (`P182`) nebo vysokého tlaku (`E11`).
> - Pro automatické přizpůsobení topné vody počasí na Nordline N8A použijte **Adaptivní pokojovou regulaci** (kapitola 2) a `R17..R22` ponechte v továrním nastavení!

---

### 4.2 `[Pump]` — Předběh oběhového čerpadla a ruční odvzdušnění (`P04..P05`)

*(Pozn.: `P01` Pump Running Mode, `P02` Interval a `P03` Duration jsou na hlavní kartě Controls — viz [kapitola 1](#1-běžné-ovládání-karta-controls).)*

| Úroveň | Název entity v Home Assistantu | ID / Reg | Rozsah (Tovární / N8A) | Co znamená a jak jej nastavit |
| :---: | :--- | :--- | :--- | :--- |
| 🟡 | **`[Pump] Timing - P04 Pump Advanced Start Time`** | `P04` / `1170` | `0..30 min` (tov. `1`, N8A `3 min`) | O kolik minut dříve se rozběhne oběhové čerpadlo (`O02`) **před** spuštěním kompresoru (`O01`). V čase `P04 − 10 s` začne deska po dobu 10 s kontrolovat průtokový spínač (`S03`). Nechte **`1–3 min`**, aby se ustálil průtok a nevznikaly falešné chyby `E032`. *(Po zastavení kompresoru čerpadlo vždy automaticky dobíhá 2 minuty.)* |
| 🟢 | **`[Pump] Manual - P05 Pump Manual-control`** | `P05` / `1171` | `Off` / `On` (výchozí `Off`) | **Ruční zapnutí oběhového čerpadla.** Spustí čerpadlo vody i tehdy, když je `Power State = Off`. Skvělé při **odvzdušňování topení** nebo testu průtokového spínače! Po dokončení jej nezapomeňte vrátit na `Off`. |

---

### 4.3 `[Disinf]` — Dezinfekce bojleru proti bakterii Legionella (`G01..G04`)

Pravidelně přehřeje zásobník teplé vody (`T04`) pro likvidaci bakterií *Legionella*. *(Pozn.: Pro dosažení `65–70 °C` bývá potřeba elektrický dohřev, protože samotný kompresor s R410A obvykle dosahuje max. `~55–60 °C`.)*

> **Chyba dezinfekce v PC8002 a obejití:** V továrním firmwaru PC8002 nefunguje vestavěná dezinfekce sama o sobě spolehlivě — dokáže sepnout `[Output] (9) Aux Electric Heater` (`O09`) i při `R12 = Not used`, aniž by správně přepla/udržela režim `Hot Water` (např. z `Heating` nebo `Hot Water + Heating`). Nastavte **`R12 Electric Heating Mode` = `Not used`** a zapněte **`Aux Heater Hot Water Only`** (kapitola 1), aby Home Assistant po dobu sepnutí `O09` automaticky přepnul `Operating Mode` na `Hot Water` a poté bezpečně obnovil původní režim.

| Úroveň | Název entity v Home Assistantu | ID / Reg | Rozsah (Tovární / N8A) | Co znamená a jak jej nastavit |
| :---: | :--- | :--- | :--- | :--- |
| 🟡 | **`[Disinf] Target - G01 Disinfection Setpoint`** | `G01` / `1160` | `60.0..70.0 °C` (tov. `70.0`, N8A `65.0 °C`) | Cílová teplota bojleru během dezinfekčního cyklu. **`60–65 °C`** obvykle plně stačí a šetří energii oproti `70 °C`. |
| 🟡 | **`[Disinf] Schedule - G02 Time of Duration`** | `G02` / `1161` | `0..60 min` (tov. `0`, N8A `5 min`) | Jak dlouho se teplota `G01` v bojleru udržuje. **Nastavení `0 min` dezinfekci zcela vypíná.** Běžná aktivní doba: **`5–15 min`**. |
| 🟡 | **`[Disinf] Schedule - G03 Start Time`** | `G03` / `1162` | `0..23 h` (tov. `0`, N8A `1 h`) | Hodina dne (`0–23`), kdy cyklus začne (např. `1` = `01:00` v noci v levném tarifu a kdy se nikdo neopaří). |
| 🟡 | **`[Disinf] Schedule - G04 Work Cycle`** | `G04` / `1163` | `1..30 Days` (tov. `7`, N8A `30 Days`) | Po kolika dnech se dezinfekce opakuje (např. `7` dní týdně, nebo `14–30` dní při běžném pravidelném odběru teplé vody). |

---

### 4.4 `[Fan]` — Křivka venkovního ventilátoru, tiché otáčky a typ motoru (`F01..F09`, `F13..F15`)

*(Pozn.: `F10` Mute Timer Enable, `F11/F12` časy tichého režimu a `Fast Mute (8h)` jsou na hlavní kartě Controls — viz [kapitola 1](#1-běžné-ovládání-karta-controls). V normálním provozu ventilátor startuje 10 s před kompresorem a vypíná 30 s po něm.)*

| Úroveň | Název entity v Home Assistantu | ID / Reg | Rozsah (Tovární / N8A) | Co znamená a jak jej nastavit |
| :---: | :--- | :--- | :--- | :--- |
| 🟡 | **`[Fan] Heating - F01 Max Speed in Heating`** | `F01` / `1059` | `0..2000 rpm` (tov. `1050`, N8A `800 rpm`) | Maximální otáčky venkovního ventilátoru při topení/TUV (při poklesu sacího tlaku na `F03`). Mírné snížení ztiší aerodynamický hluk, příliš nízká hodnota ale zrychlí namrzání a zhorší COP! |
| 🟡 | **`[Fan] Heating - F02 Min Speed in Heating`** | `F02` / `1060` | `0..2000 rpm` (výchozí `300 rpm`) | Minimální otáčky ventilátoru při topení/TUV (v teplém počasí při tlaku `>= F04`). Ponechte `300 rpm`. |
| 🔴 | **`[Fan] Heating - F03 Suction LP for Heating`** | `F03` / `1061` | `0.0..20.0 bar` (výchozí `3.0–4.0 bar`) | Sací tlak (`T08`), při kterém ventilátor v topení najede na **maximum (`F01`)**. Ponechte tovární hodnotu. |
| 🔴 | **`[Fan] Heating - F04 Suction HP for Heating`** | `F04` / `1062` | `0.0..20.0 bar` (výchozí `11.0 bar`) | Sací tlak (`T08`), od kterého ventilátor v topení zpomalí na **minimum (`F02`)**. Mezi `F03` a `F04` se otáčky mění plynule. |
| 🟡 | **`[Fan] Cooling - F05 Max Speed in Cooling`** | `F05` / `1063` | `0..2000 rpm` (tov. `1050`, N8A `550 rpm`) | Maximální otáčky ventilátoru v režimu chlazení (při výtlakovém tlaku `F07`). |
| 🟡 | **`[Fan] Cooling - F06 Min Speed in Cooling`** | `F06` / `1064` | `0..2000 rpm` (výchozí `300 rpm`) | Minimální otáčky ventilátoru v režimu chlazení (při tlaku `<= F08`). |
| 🔴 | **`[Fan] Cooling - F07 Discharge HP for Cooling`** | `F07` / `1065` | `0.0..50.0 bar` (tov. `33.0`, N8A `28.0 bar`) | Výtlakový tlak (`T09`), při kterém ventilátor v chlazení dosáhne **maxima (`F05`)**. Ponechte tovární hodnotu. |
| 🔴 | **`[Fan] Cooling - F08 Discharge LP for Cooling`** | `F08` / `1066` | `0.0..50.0 bar` (tov. `15.0`, N8A `20.0 bar`) | Výtlakový tlak (`T09`), od kterého ventilátor v chlazení zpomalí na **minimum (`F06`)**. |
| 🔴 | **`[Fan] Manual - F09 Manual Fan Speed`** | `F09` / `1067` | `0..2000 rpm` (výchozí `0 rpm`) | **Servisní test.** **`0` = Automatika (normální provoz).** Jakákoli hodnota `> 0` zafixuje pevné otáčky a vypne regulaci podle tlaku. Po testu vždy vraťte na `0`! |
| 🟢 | **`[Fan] Mute - F13 Mute Mode Fan Speed`** | `F13` / `1071` | `300..1300 rpm` (tov. `600`, N8A `450 rpm`) | **Strop otáček v tichém režimu.** Maximální otáčky ventilátoru, kdykoli běží `Fast Mute (8h)` nebo `Mute Timer Enable`. Nižší hodnota (`400–500 rpm`) = tišší noční provoz za cenu mírně nižšího výkonu v mrazech. |
| 🔴 | **`[Fan] Motor - F14 DC/EC Fan Rated Speed`** | `F14` / `1072` | `0..1300 rpm` (výchozí `600 rpm`) | Tovární jmenovité otáčky osazeného DC/EC motoru. **Neměňte.** |
| 🔴 | **`[Fan] Motor - F15 Fan Motor Type`** | `F15` / `1073` | `AC` (`0`), `DC` (`1`, výchozí N8A), `2xDC` (`2`) | Typ fyzického ventilátoru ve venkovní jednotce (`DC` = jeden DC motor u Nordline N8A; `2xDC` = velké dvouventilátorové modely). **Neměňte**, jinak dojde k poruše ventilátoru (`F031`/`F032`). |

---

### 4.5 `[Defrost]` — Zimní odmrazování a ekonomická klouzavá křivka (`D01..D11`)

V chladném vlhkém vzduchu (`-5 °C` až `+5 °C`) se na venkovním výměníku přirozeně tvoří námraza. Čerpadlo na pár minut obrátí chod a led bezpečně rozpustí.

| Úroveň | Název entity v Home Assistantu | ID / Reg | Rozsah (Tovární / N8A) | Co znamená a jak jej nastavit |
| :---: | :--- | :--- | :--- | :--- |
| 🟡 | **`[Defrost] Exit - D01 Exit Defrost Temp`** | `D01` / `1101` | `1.0..40.0 °C` (tov. `13.0`, N8A `15.0 °C`) | Odmrazování skončí dříve (před limitem `D04`), jakmile **zároveň** teplota výparníku (`T06`) dosáhne `>= D01` **a** výtlakový tlak (`T09`) dosáhne `>= D02`. Pokud dole na výměníku po odtátí zůstává led, mírné zvýšení (`15–18 °C`) pomůže led dokonale rozpustit. |
| 🟡 | **`[Defrost] Exit - D02 Exit Defrost Pressure`** | `D02` / `1102` | `1.0..25.0 bar` (výchozí `25.0 bar`) | Druhá podmínka ukončení odmrazování: vysoký tlak (`T09 >= D02`; `25.0 bar ≈ 41 °C` kondenzační teploty R410A). Ponechte `25.0 bar`. |
| 🟡 | **`[Defrost] Cycle - D03 Defrost Cycle`** | `D03` / `1103` | `1..90 min` (tov. `45`, N8A `30 min`) | **Minimální doba topení mezi dvěma odmrazováními** po zjištění námrazy podle tlaku (`D05/D06`), a zároveň záložní pevný interval při poruše čidla tlaku `PP2`. Běžně **`30–45 min`**. Příliš krátký interval zbytečně odmrazuje čistý výměník, příliš dlouhý nechá výměník ucpat ledem. |
| 🟡 | **`[Defrost] Cycle - D04 Max Defrost Time`** | `D04` / `1104` | `1..20 min` (tov. `8`, N8A `10 min`) | **Maximální doba trvání jednoho odmrazování.** I když není dosaženo `D01/D02`, po uplynutí `D04` minut se jednotka vždy vrátí do topení. Běžně **`8–10 min`**. |
| 🟡 | **`[Defrost] Sliding - D05 Sliding High Point LP`** | `D05` / `1105` | `1.0..20.0 bar` (tov. `5.3`, N8A `5.9 bar`) | Horní bod sacího tlaku chytré křivky odmrazování (při teplejším bodě `D07`). Vyšší hodnota = dřívější start odpočtu námrazy kolem `+2 °C`. *(5.3 bar ≈ `-12 °C` vypařování.)* |
| 🟡 | **`[Defrost] Sliding - D06 Sliding Low Point LP`** | `D06` / `1106` | `1.0..20.0 bar` (výchozí `2.8 bar`) | Dolní bod sacího tlaku chytré křivky odmrazování (v silném mrazu `D08`). Brání zbytečnému odmrazování v suchém mrazu kolem `-15 °C`! *(2.8 bar ≈ `-28 °C` vypařování.)* |
| 🟡 | **`[Defrost] Sliding - D07 Sliding High Point of AT`** | `D07` / `1107` | `-10.0..10.0 °C` (tov. `2.0`, N8A `4.0 °C`) | Horní venkovní referenční teplota spárovaná s `D05`. |
| 🟡 | **`[Defrost] Sliding - D08 Sliding Low Point of AT`** | `D08` / `1108` | `-30.0..10.0 °C` (výchozí `-15.0 °C`) | Dolní venkovní referenční teplota spárovaná s `D06`. Mezi `D08` a `D07` regulátor plynule dopočítává přesný práh námrazy. |
| 🟡 | **`[Defrost] Sliding - D09 Sliding Defrost`** | `D09` / `1109` | `Off` / `On` (výchozí `On`) | Zapíná chytré (ekonomické) odmrazování podle venkovní teploty (`D05..D08`). **Nechte zapnuté (`On`)!** Při `Off` se kontroluje jen pevný tlak `D05`. |
| 🟡 | **`[Defrost] Heater - D10 Electric Heater Defrost`** | `D10` / `1110` | `Off` / `On` (výchozí `Off`) | Při `On` (a povoleném `R12`) vynutí zapnutí záložního elektrokotle (`O09`) po dobu odmrazování, aby se méně ochladila topná voda. Při `Off` zůstane elektrokotel v původním stavu. |
| 🔴 | **`[Defrost] Comp - D11 Defrost Frequency`** | `D11` / `1111` | `0..90 Hz` (výchozí `70 Hz`) | Frekvence kompresoru při odmrazování. Ponechte továrních **`70 Hz`**. |

---

### 4.6 `[Protect]` — Protimrazová ochrana, limit mrazu a bezpečnostní meze (`A01..A06`)

Chrání deskový výměník před roztržením mrazem a kompresor před přehřátím.

| Úroveň | Název entity v Home Assistantu | ID / Reg | Rozsah (Tovární / N8A) | Co znamená a jak jej nastavit |
| :---: | :--- | :--- | :--- | :--- |
| 🟡 | **`[Protect] Antifreeze - A01 Antifreeze Temp`** | `A01` / `1040` | `-10.0..10.0 °C` (výchozí `5.0 °C`) | **Práh protimrazové ochrany vody** na výstupním čidle `T02`.<br>• V chlazení: aktivuje `E19`, pokud `T02 <= A01` (nebo `T08 <= A02`) po dobu 10 s.<br>• V topení/TUV: aktivuje `E19`, pokud současně `T02 <= T01 − 2 °C` a `T02 <= A01`.<br>Kompresor zastaví a oběhové čerpadlo běží dál. **U čisté vody nechte `4.0–5.0 °C`!** Pod `0 °C` snižujte jen u soustav naplněných nemrznoucí směsí (glykolem). |
| 🔴 | **`[Protect] Antifreeze - A02 Antifreeze Low Pressure`** | `A02` / `1041` | `0.0..10.0 bar` (tov. `2.0 bar` / SIM `0.0`) | Nízkotlaký (`T08`) práh protimrazové ochrany v chlazení (hlídán od 5. minuty běhu kompresoru). Ponechte tovární hodnotu. |
| 🟡 | **`[Protect] Antifreeze - A03 Antifreeze Temp Difference`** | `A03` / `1042` | `0.0..10.0 °C` (výchozí `2.0 °C`) | Návratová hystereze pro `A01`. Po zásahu `E19` se provoz sám obnoví při `T02 >= A01 + A03` (např. `5.0 + 2.0 = 7.0 °C`). *(3 zásahy během 30 min zablokují jednotku chybou `E171`.)* |
| 🟡 | **`[Protect] Limits - A04 Shutdown Ambient Temp`** | `A04` / `1043` | `-30.0..10.0 °C` (výchozí `-20.0 °C`) | **Odstavení kompresoru v extrémním mrazu.** Pokud venkovní teplota (`T07`) klesne pod `A04`, kompresor se bezpečně vypne (`TP`) a sám znovu nastartuje při `T07 > A04 + 2.0 °C`. Záložní elektrokotel a zimní oběhové čerpadlo mohou běžet dál! |
| 🔴 | **`[Protect] Limits - A05 Safe Discharge Temp`** | `A05` / `1044` | `80.0..130.0 °C` (výchozí `110.0 °C`) | Maximální povolená teplota výtlaku kompresoru (`T03`, hlídána od 5. minuty běhu). Při překročení vypne kompresor (`P182`), dokud neklesne pod `A05 − 25 °C` (`85 °C`). **Nezvyšujte nad továrních `110 °C`!** |
| 🔴 | **`[Protect] Valve - A06 Spray Valve Open Temp`** | `A06` / `1045` | `10.0..50.0 °C` (výchozí `35.0 °C`) | Jen v režimu chlazení otevírá volitelný zkrápěcí ventil kondenzátoru (`O08`) při venkovní teplotě `T07 >= A06` a zavírá při `A06 − 2 °C`. V topení se nepoužívá. |

---

### 4.7 `[System]` — Paměť po výpadku, externí kontakty, ventily a invertor (`H01..H15`)

*(Pozn.: `H14` Electric Heater je ruční přepínač na hlavní kartě Controls — viz [kapitola 1](#1-běžné-ovládání-karta-controls).)*

| Úroveň | Název entity v Home Assistantu | ID / Reg | Rozsah / Volby (Tovární / N8A) | Co znamená a jak jej nastavit |
| :---: | :--- | :--- | :--- | :--- |
| 🟢 | **`[System] General - H01 Auto Start`** | `H01` / `1018` | `Off` (`No`) / `On` (`Yes`, výchozí) | **Paměť stavu po výpadku elektřiny.**<br>• **`On` (doporučeno):** Po výpadku proudu se čerpadlo samo vrátí do stavu zapnuto/vypnuto, ve kterém bylo před výpadkem.<br>• **`Off`:** Po každém výpadku proudu zůstane vypnuté až do ručního zapnutí. |
| 🔴 | **`[System] Network - H02 Master/Slave Unit`** | `H02` / `1019` | `Master` (`0`, výchozí), `Slave` (`1`) | Určuje, kdo řídí ON/OFF a provozní režim:<br>• **`Master` (běžné pro Home Assistant / nástěnný LCD):** Řízeno přes Home Assistant a dotykový displej.<br>• **`Slave` (externí drátový termostat):** Teploty vody se berou z displeje/HA, ale zapínání a přepínání Topení/Chlazení ovládají drátové kontakty `S04`/`S05`.<br>⚠️ **KRITICKÉ VAROVÁNÍ (`IAW2-0620_1.pdf` str. 31):** Externí svorky `S04`/`S05` jsou výhradně pro **bezpotenciálové suché kontakty** — přivedení 24 V nebo 230 V okamžitě zničí řídicí desku `PC8002`! |
| 🟡 | **`[System] Unit - H03 Temperature Unit`** | `H03` / `1020` | `°C` (`0`, výchozí), `°F` (`1`) | Jednotka teploty na fyzickém LCD displeji (`°C` vs `°F`). Pro tuto integraci v Home Assistantu **ponechte `°C`**! |
| 🔴 | **`[System] Valve - H04 4-way Valve Polarity`** | `H04` / `1021` | `On-heating` (`0`, výchozí), `Off-heating` (`1`) | Logika sepnutí čtyřcestného reverzního ventilu chladiva (`O03`). **Musí odpovídat zapojení z výroby (`On-heating` na N8A).** Přehození způsobí chlazení místo topení! |
| 🔴 | **`[System] Valve - H05 3-way Valve Polarity`** | `H05` / `1022` | `On-heat water` (`0`), `Off-heat water` (`1`, výchozí N8A) | Logika externího trojcestného ventilu (`O13`) mezi topením a bojlerem TUV. Měňte pouze při zprovoznění, pokud ventil přepíná opačně (topí do domu při požadavku TUV a naopak). |
| 🔴 | **`[System] Inverter - H06 Frequency Control P Value`** | `H06` / `1023` | `1..100` (výchozí `5`) | Proporcionální (`P`) složka PID regulátoru frekvence kompresoru (bezrozměrná). **Ponechte tovární `5`.** |
| 🔴 | **`[System] Inverter - H07 Frequency Control I Value`** | `H07` / `1024` | `1..100` (výchozí `1`) | Integrační (`I`) složka PID regulátoru frekvence kompresoru (bezrozměrná). **Ponechte tovární `1`.** |
| 🔴 | **`[System] Inverter - H08 Frequency Control D Value`** | `H08` / `1025` | `0..100` (výchozí `5`) | Derivační (`D`) složka PID regulátoru frekvence kompresoru (bezrozměrná). **Ponechte tovární `5`.** |
| 🔴 | **`[System] Inverter - H09 Min Compressor Frequency`** | `H09` / `1026` | `20..60 Hz` (výchozí `30 Hz`) | Nejnižší povolená frekvence kompresoru. **Nesnižujte pod továrních `30 Hz`** — při příliš pomalém chodu hrozí nedostatečné mazání kompresoru olejem! |
| 🟡 | **`[System] Inverter - H10 Max Compressor Frequency`** | `H10` / `1027` | `30..120 Hz` (tov. `90`, N8A `80 Hz`) | Nejvyšší povolená frekvence kompresoru. **Nikdy nepřekračujte tovární limit (`80–90 Hz`)!** Zkušení uživatelé ji někdy mírně sníží (např. `65–75 Hz`) pro snížení špičkového hluku a proudu (s vědomím nižšího maximálního výkonu v mrazech). |
| 🔴 | **`[System] Model - H11 Model Selection`** | `H11` / `1028` | `0..50` (výchozí N8A `17`) | Tovární kód modelu / typu kompresoru pro desku `PC8002` (`17` pro Nordline N8A). **NIKDY neměňte** — špatné ID způsobí chyby invertoru nebo zničení kompresoru! |
| 🔴 | **`[System] Inverter - H12 Manual Drive Frequency`** | `H12` / `1029` | `0..90 Hz` (výchozí `0 Hz`) | **Servisní test.** **`0` = Automatický PID invertoru (normální provoz).** Hodnota `> 0` uzamkne kompresor na pevné frekvenci. Pro běžný provoz vždy ponechte `0`! |
| 🔴 | **`[System] Inverter - H13 PFC Function Enable`** | `H13` / `1030` | `Off` / `On` (výchozí `On`) | Aktivní korekce účiníku (PFC) na vstupu invertoru. **Nechte zapnuto (`On`)** pro stabilní DC napětí a čistý odběr ze sítě. |
| 🔴 | **`[System] Network - H15 Unit Address`** | `H15` / `1032` | `1..247` (výchozí `1`) | RS-485 Modbus adresa jednotky (tovární `1`). **Ponechte `1`** — změna přeruší komunikaci s Home Assistantem i nástěnným displejem! |

---

### 4.8 `[EEV]` — Elektronický expanzní ventil, přehřátí a PID (`E01..E20`)

> 🔴 **Tovární / Chladírenská servisní zóna:** Elektronický expanzní ventil (EEV) dávkuje 4× za minutu kapalné chladivo do výparníku tak, aby udržel přesné přehřátí sání (`~4–6 °C`). Nesprávné hodnoty mohou kompresor zaplavit kapalinou (okamžité mechanické poškození) nebo přehřát (`P182`). **Běžný uživatel by měl všechny parametry `E01..E20` ponechat v továrním nastavení!**

| Úroveň | Název entity v Home Assistantu | ID / Reg | Rozsah (Tovární / N8A) | Technický význam (referenční přehled) |
| :---: | :--- | :--- | :--- | :--- |
| 🔴 | **`[EEV] Mode - E01 Adjustment Mode`** | `E01` / `1127` | `Manual` (`0`), `Auto` (`1`, výchozí) | **Musí zůstat `Auto`!** Režim `Manual` zafixuje ventil na `E18` (pouze pro vakuování/servis). |
| 🔴 | **`[EEV] Heat - E02 Superheat in Heating`** | `E02` / `1128` | `-10.0..10.0 °C` (tov. `5.0`, N8A `4.0 °C`) | Základní cílové přehřátí sání (`T14`) v režimu topení/TUV. |
| 🔴 | **`[EEV] Heat - E03 Superheat Comp 1 Heat`** | `E03` / `1129` | `-10.0..10.0 °C` (tov. `1.0`, N8A `0.5 °C`) | Stupeň 1 kompenzace cílového přehřátí přičítaný v chladnějším počasí (`< 0 °C`). |
| 🔴 | **`[EEV] Heat - E04 Superheat Comp 2 Heat`** | `E04` / `1130` | `-10.0..10.0 °C` (výchozí `0.5 °C`) | Stupeň 2 kompenzace cílového přehřátí ve velkých mrazech. |
| 🔴 | **`[EEV] Heat - E05 Initial Steps in Heat`** | `E05` / `1131` | `0..480 steps` (výchozí `350 steps`) | Počáteční otevření EEV držené první 3 minuty po startu kompresoru v topení (při venkovní teplotě `T07 < 0 °C` se automaticky přičte `+50 steps`). |
| 🔴 | **`[EEV] Initial - E06 Initial Steps Comp 1`** | `E06` / `1132` | `0..200 steps` (výchozí `0 steps`) | Kompenzace počátečního otevření — stupeň 1. |
| 🔴 | **`[EEV] Initial - E07 Initial Steps Comp 2`** | `E07` / `1133` | `0..200 steps` (výchozí `0 steps`) | Kompenzace počátečního otevření — stupeň 2. |
| 🔴 | **`[EEV] Initial - E08 Initial Steps Comp 3`** | `E08` / `1134` | `0..200 steps` (výchozí `0 steps`) | Kompenzace počátečního otevření — stupeň 3. |
| 🔴 | **`[EEV] Initial - E09 Min Initial Steps`** | `E09` / `1135` | `0..200 steps` (výchozí `100 steps`) | Tvrdý **minimální limit otevření EEV**, pod který ventil za provozu neklesne (brání podchlazení/přiškrcení výparníku). |
| 🔴 | **`[EEV] Defrost - E10 Defrost Steps`** | `E10` / `1136` | `0..480 steps` (výchozí `480 steps`) | Otevření EEV během odmrazování (naplno `480` pro rychlé prohřátí výparníku). |
| 🔴 | **`[EEV] Cool - E11 Superheat in Cooling`** | `E11` / `1137` | `-10.0..10.0 °C` (tov. `6.0`, N8A `4.0 °C`) | Základní cílové přehřátí sání (`T14`) v režimu chlazení. |
| 🔴 | **`[EEV] Cool - E12 Initial Steps in Cool`** | `E12` / `1138` | `0..480 steps` (tov. `350`, N8A `480 steps`) | Počáteční otevření EEV držené první 3 minuty po startu v chlazení. |
| 🔴 | **`[EEV] Timing - E13 Exhaust Assist Open Time`** | `E13` / `1139` | `0..100 min` (výchozí `60 min`) | Časovací okno pomocného řízení EEV podle vysoké teploty výtlaku (`T03`). |
| 🔴 | **`[EEV] Timing - E14 Suction Superheat Open Time`** | `E14` / `1140` | `0..100 min` (výchozí `24 min`) | Časovací parametr řízení EEV podle přehřátí sání. |
| 🔴 | **`[EEV] PID - E15 Control P Value`** | `E15` / `1141` | `0..100` (výchozí `5`) | Proporcionální (`P`) parametr PID smyčky EEV. |
| 🔴 | **`[EEV] PID - E16 Control I Value`** | `E16` / `1142` | `0..100` (tov. `32`, N8A `3`) | Integrační (`I`) parametr PID smyčky EEV (ve firmwaru působí jako dělitel — menší číslo integruje rychleji). |
| 🔴 | **`[EEV] PID - E17 Control D Value`** | `E17` / `1143` | `0..100` (výchozí `0`) | Derivační (`D`) parametr PID smyčky EEV. |
| 🔴 | **`[EEV] Manual - E18 Manual Steps`** | `E18` / `1144` | `0..550 steps` (výchozí `0 steps`) | Pevná poloha ventilu použitá **pouze** při `E01 = Manual`. Při `E01 = Auto` se ignoruje. |
| 🔴 | **`[EEV] Cool - E19 Superheat Comp 1 (Cool)`** | `E19` / `1145` | `-10.0..10.0 °C` (výchozí `2.0 °C`) | Kompenzace přehřátí v chlazení — stupeň 1. |
| 🔴 | **`[EEV] Cool - E20 Superheat Comp 2 (Cool)`** | `E20` / `1146` | `-10.0..10.0 °C` (výchozí `4.0 °C`) | Kompenzace přehřátí v chlazení — stupeň 2. |

---

## 5. Řešení problémů: Jak číst chybové a alarmové kódy (`[Alarm] Detail - Code`)

Pokud dojde k chybě, deska `PC8002` zapíše až **35 posledních poruch s časovou značkou** do historie (zobrazíte na LCD pod heslem `022`), u tvrdých poruch sepne `[Output] (11) Alarm Output` a nahlásí kód chyby.

> **Jak funguje automatický reset vs. zablokování po 3 chybách (`IAW2-0620_1.pdf` str. 42–43):**
> - **Automatický návrat (`No Alarm`):** Dočasné ochrany (např. 1. a 2. výskyt `E032`, `E11`, `E04`, `P182` nebo `E19`) pozastaví kompresor a po pominutí příčiny se čerpadlo samo znovu rozjede.
> - **Zablokování po 3 pokusech (`3+ Alarm`):** Pokud tatáž ochrana vybaví **3× a více během 30 minut**, jednotka přejde do **tvrdého alarmu** (sepne `O11` a přestane se sama restartovat), dokud neodstraníte příčinu a nerestartujete napájení!

### 5.1 Nejčastější provozní a ochranné kódy (`E-kódy` a `TP`)

| Kód | Srozumitelný význam | Chování | Co má uživatel zkontrolovat jako první |
| :--- | :--- | :--- | :--- |
| **`E032`** | **Malý nebo žádný průtok vody** (rozepnutý průtokový spínač `S03`) | 1.–2. výskyt auto-reset; **3+ = Tvrdý alarm** | **Nejčastější chyba ze všech!** Zkontrolujte tlak vody v topení (`~1.2–1.8 bar`), zda jsou otevřené ventily/okruhy, odvzdušněte potrubí, vyčistěte Y-filtr a ověřte, že běží `[Output] (2) Water Pump`. |
| **`E11`** | **Vysoký tlak chladiva** (rozepnutý spínač `S01`) | 1.–2. výskyt auto-reset; **3+ = Tvrdý alarm** | Obvykle znamená **špatný odvod tepla do vody** (zavřené zónové ventily, ucpaný filtr, pomalé/zaseklé oběhové čerpadlo nebo moc vysoko nastavený `Hot Water Setpoint`). Zkontrolujte rozdíl `Outlet − Inlet` (`ΔT`)! |
| **`E12`** | **Nízký tlak chladiva** (rozepnutý spínač `S02`) | **Tvrdý alarm** (3+ blokace) | Ověřte, zda se volně točí venkovní ventilátor a výparník není zanesen ledem, sněhem či listím. Pokud je čistý a ventilátor běží, volejte servis (podezření na únik chladiva). |
| **`E19` / `E29`** | **Primární / sekundární zimní protimrazová ochrana** | `E19` = Auto-reset; `E29` = Tvrdý alarm | Teplota vody klesla na `<= A01` (`5 °C`). Oběhové čerpadlo automaticky protáčí teplou vodu z domu, aby výměník nezamrzl. Zkontrolujte izolaci venkovních trubek a zdroj tepla v domě. |
| **`E171`** | **Blokace protimrazovou ochranou (3+ zásahy)** | **Tvrdý alarm** (nutný reset) | Protimrazová ochrana sepnula 3× za 30 min — zkontrolujte průtok vody, ucpané potrubí nebo čidlo `T02`. |
| **`E06`** *(nebo `E065`)* | **Příliš velký teplotní spád vody / přehřátí výstupu** | Ochrana | Příliš velký rozdíl `Outlet − Inlet` (`ΔT`) nebo moc horký výstup. Vyčistěte filtr, odvzdušněte systém a ověřte průtok! |
| **`E04`** | **Přehřátí záložního elektrokotle** (rozepnutý `S07`) | 1.–2. výskyt auto-reset; **3+ = Tvrdý alarm** | Vybavil havarijní termostat topného tělesa (často vzduch v tělese nebo malý průtok). Odvzdušněte; některé patrony mají na termostatu malé fyzické resetovací tlačítko. |
| **`TP`** | **Příliš nízká venkovní teplota** (`T07 < A04`, `-20 °C`) | Auto-návrat při `A04 + 2 °C` | Normální ochranná pauza kompresoru v extrémním mrazu; záložní elektrokotel může dál topit. |
| **`E08`** | **Ztráta komunikace displej ↔ hlavní deska** | **Tvrdý alarm** | Zkontrolujte 2žilový RS-485 kabel mezi nástěnným displejem a venkovní jednotkou (uvolněná svorka nebo rušení). |
| **`E051`** | **Nadproudové vypnutí kompresoru** | **Tvrdý alarm** | Kompresor odebíral příliš velký proud — zkontrolujte síťové napětí (`T17`), při opakování volejte servis. |
| **`E081` / `F031` / `F032`** | **Porucha komunikace / motoru DC ventilátoru 1 nebo 2** | **Tvrdý alarm** | Zkontrolujte, zda není vrtule venkovního ventilátoru zablokovaná ledem nebo větvemi! Po uvolnění restartujte jistič; pokud chyba trvá, prověřte kabeláž/motor. |

### 5.2 Chyby teplotních a tlakových senzorů (`P-kódy` a `PP-kódy`)

Když je senzor přerušený nebo ve zkratu (zdravý 5 kΩ NTC má odpor mezi `100 Ω` a `500 kΩ`), na LCD displeji se místo hodnoty ukáže `-.-`:

| Kód | Dotčený senzor | Třída alarmu | Dopad / První kontrola |
| :--- | :--- | :--- | :--- |
| **`P01`** | Vstupní voda — zpátečka (`T01`) | **Alarm** | Zastaví jednotku; zkontrolujte konektor/čidlo `AI/DI 01`. |
| **`P02`** | Výstupní voda (`T02`) | Varování (`No Alarm`) | Zobrazí `-.-`; zkontrolujte konektor/čidlo `AI/DI 02`. |
| **`P03`** | Bojler TUV (`T04`) | **Alarm** | Ovlivňuje ohřev TUV; zkontrolujte čidlo bojleru na `AI/DI 08`. |
| **`P04`** | Venkovní teplota (`T07`) | **Alarm** | Zkontrolujte venkovní čidlo na zadní stěně (`AI/DI 07`). |
| **`P17`** | Teplota sání (`T05`) | Varování (`No Alarm`) | Zkontrolujte čidlo na sacím potrubí kompresoru (`AI/DI 05`). |
| **`P153`** | Teplota výparníku (`T06`) | Varování (`No Alarm`) | Zkontrolujte čidlo na venkovním výměníku (`AI/DI 06`). |
| **`P181`** | Teplota výtlaku (`T03`) | **Alarm** | Zkontrolujte 50 kΩ čidlo na výtlakovém potrubí (`AI/DI 03`). |
| **`P182`** | **Přehřátí výtlaku kompresoru** (`T03 > A05`) | Auto-reset → **3+ Alarm** | Výtlak překročil `110 °C`! Samo se obnoví pod `85 °C`. Při opakování ověřte průtok vody, příliš vysoký cíl bojleru nebo únik chladiva. |
| **`PP1`** | Vysokotlaký snímač (`T09`) | Varování (`No Alarm`) | Zkontrolujte konektor snímače tlaku `AI/DI 22`. |
| **`PP2`** | Nízkotlaký snímač (`T08`) | Varování (`No Alarm`) | Zkontrolujte snímač tlaku `AI/DI 21`; jednotka přejde na pevné časové odmrazování (`D03`/`D04`). |

### 5.3 Chyby invertoru a napájení (`F-kódy`)

Většina `F-kódů` pochází přímo z výkonové desky invertoru (Slave 4):

| Kód | Srozumitelný význam | První kontrola pro uživatele / technika |
| :--- | :--- | :--- |
| **`F07` / `F08` / `F15`** | **Podpětí / Přepětí síťového napětí AC / Výpadek fáze** | Zkontrolujte jističe, `[Electrical] AC - Input Voltage` (normálně `220–240 V`) a stabilitu domovní sítě. |
| **`F05` / `F06`** | **Přepětí / Podpětí DC meziobvodu** | Zkontrolujte `[Electrical] DC - Bus Voltage` (normálně `300–500 V DC`) a AC síť (`220–240 V AC`). Často důsledek kolísání v síti. |
| **`F13` / `F20` / `F26`** | **Přehřátí IPM / IGBT invertoru** (`F20` = varování, `F13`/`F26` = vypnutí) | Zkontrolujte `[Temp] System - Inverter` (`T21`), zda běží venkovní ventilátor a zda není ucpaný venkovní výměník nebo chladič elektroniky! |
| **`F00` / `F21` / `F22`** | **Nadproud IPM / kompresoru / vstupního AC proudu** (`F22` = varování) | Jednou restartujte napájení; při opakování nutná servisní kontrola vinutí kompresoru, sítě a invertoru. |
| **`F01` / `F03` / `F14`** | **Selhání startu kompresoru / Porucha PFC / Slabý magnetismus** | Ověřte stabilní napájení a zkuste vypnout jistič na 5 minut; při opakování nutný servis invertoru / EEV / kompresoru. |
| **`F09` / `F16` / `F17` / `F25`** | **Chyba interního měření napětí/proudu/teploty nebo 15 V větve** | Interní porucha měřicího obvodu invertoru nebo napětí `15 V` (`13.5–16.5 V`) — vyžaduje servisního technika. |
| **`F10` / `F11` / `F12`** | **Chyba interní komunikace invertoru / DSP / hlavní desky** | Vypněte jistič na 5 minut; zkontrolujte propojovací kabel mezi hlavní deskou `PC8002` a deskou invertoru. |
| **`F23` / `F24`** | **Varování EEPROM invertoru (`F23`) / Poškozená EEPROM (`F24`)** | Zkuste restart jističem; trvalá chyba `F24` vyžaduje servis nebo výměnu desky invertoru. |
