**Languages / Jazyky:** [Čeština](HARDWARE_AND_SETUP.cz.md) | [English](HARDWARE_AND_SETUP.md) &nbsp;•&nbsp; [← Zpět na README](../README.cz.md)

---

# Hardware, zapojení, architektura a bezpečnostní mechanismy

Podrobné hardwarové požadavky, zapojení RS-485, kompatibilita OEM rebrandů, parametry sériové linky, přehled entit v Home Assistant a ochranné mechanismy integrace **Nordline N8A (PHNIX Hero H8A / PC8002 PCB)**.

## Obsah
1. [Architektura systému](#architektura-systému)
2. [Požadavky na hardware](#požadavky-na-hardware)
3. [Kompatibilita hardwaru a OEM rebrandy](#kompatibilita-hardwaru-a-oem-rebrandy)
4. [Zapojení a přídavný vypínač napájení](#zapojení-a-přídavný-vypínač-napájení)
5. [Nastavení sériového portu](#nastavení-sériového-portu)
6. [Uspořádání a taxonomie entit v Home Assistant](#uspořádání-a-taxonomie-entit-v-home-assistant)
7. [Bezpečnostní a ochranné mechanismy](#bezpečnostní-a-ochranné-mechanismy)

---

## Architektura systému

```text
+-----------------------+                    +---------------------------+
| Fyzický nástěnný LCD  |                    | USB-RS485 převodník       |
| ovladač (Slave ID 1)  |<---+          +--->| (např. /dev/ttyUSB-TC)    |
+-----------------------+    |          |    +---------------------------+
                             |  RS-485  |                  |
+-----------------------+    | dvoudrát |                  v
| Řídicí deska čerpadla |----+ sběrnice +    +---------------------------+
| (PC8002 PCB)          |                    |  Home Assistant           |
+-----------------------+                    |  Nativní HACS integrace   |
                                             +---------------------------+
```

1. **Hlavní řídicí deska (PC8002 PCB - Master)** cyklicky každou sekundu vysílá broadcasty se stavem (`00, 16, 07` a `00, 16, 08`) a dotazuje se LCD displeje (`01, 03, 0B, B9, 00, 15`).
2. **Přímé sériové připojení**: Hostitelský systém je ke sběrnici připojen prostřednictvím galvanicky odděleného USB-RS485 převodníku.
3. **Pasivní odposlech**: Pokud je fyzický LCD ovladač aktivní, Home Assistant pouze pasivně naslouchá živé telemetrii na sběrnici.
4. **Koexistence a watchdog (10s)**: Pokud je fyzický LCD ovladač odpojen nebo vypnut přídavným vypínačem po dobu delší než 10 sekund, softwarový emulátor LCD automaticky převezme odpovídání na dotazy Masteru a synchronizaci parametrů z Home Assistant.

---

## Požadavky na hardware

Pro zprovoznění tohoto řešení budete potřebovat:
1. **Tepelné čerpadlo Nordline N8A** (nebo kompatibilní jednotku s řídicí deskou PC8002 PCB – viz [OEM rebrandy](#kompatibilita-hardwaru-a-oem-rebrandy)).
2. **USB-RS485 adaptér**:
   - Důrazně doporučujeme galvanicky oddělený USB-RS485 převodník na bázi FTDI, CH340 nebo CP2102, který ochrání váš hostitelský systém před zemními smyčkami a přepětím.
3. **Stíněný kroucený kabel**:
   - Dvoudrátový nebo třídrátový kabel pro propojení signálů `A (Data+)`, `B (Data-)` a volitelně `G (GND)` sběrnice RS-485.
4. **Přídavný kolébkový vypínač napájení (volitelný, ale doporučený)**:
   - Malý přepínač instalovaný do krytu nástěnné LCD jednotky přerušující napájecí vodič `V (VCC)`.
   - Umožňuje okamžité a bezpečné přepínání mezi fyzickým nástěnným panelem a emulací.
5. **Domácí server pro Home Assistant**:
   - Raspberry Pi, Intel NUC, Home Assistant Yellow/Green nebo virtuální stroj s Home Assistant OS / Supervised / Container.

---

## Kompatibilita hardwaru a OEM rebrandy

Tepelné čerpadlo **NORDline N8A** vychází z řady **PHNIX Hero Series**, konkrétně z OEM modelového označení **H8A** (v některých katalozích uváděno zjednodušeně jako **H8**), vyráběného společností **Guangdong PHNIX Eco-Energy Solution Ltd.**

### Další komerční rebrandy modelu H8A
Protože společnost PHNIX působí globálně jako ODM/OEM dodavatel, identická platforma byla distribuována pod různými obchodními názvy:
- **ECON / Clima Control** (jižní Evropa): Prodáváno přímo jako **ECON Hero H8A**.
- **EvoHeat** (Austrálie / Oceánie): Prodáváno v rámci invertorové řady **Evo Flex**.
- **Automatic Heating** (mezinárodní trh): Uváděno na trh pod řadou monoblokových invertorů **AHGR410AW**.

---

## Zapojení a přídavný vypínač napájení

### 1. Zapojení svorkovnice
Uvnitř nástěnného LCD ovladače se nachází 6pólová svorkovnice:

| Svorka | Funkce | Zapojení vodiče |
|:------:|:-------|:----------------|
| **G** | Zem (GND) | Společná zem s adaptérem RS-485 / tepelným čerpadlem |
| **B** | RS-485 Data - | Připojeno k lince RS-485 **B / D-** |
| **A** | RS-485 Data + | Připojeno k lince RS-485 **A / D+** |
| **T** | TX (Interní) | Nezapojeno |
| **R** | RX (Interní) | Nezapojeno |
| **V** | Napájení (+12V/+24V) | Připojeno přes **přídavný vypínač napájení** |

![Zapojení kabelu](../assets/cable_connection.JPEG)

### 2. Instalace přídavného vypínače napájení
Jelikož je RS-485 sběrnice s jedním Masterem, současné odpovídání dvou zařízení na adresu Slave 1 způsobuje elektrické kolize a chyby rámců (framing/CRC errors).

Pro čisté přepínání mezi fyzickým ovládáním a automatizací byl do série s napájecí svorkou **V** zapojen červený kolébkový vypínač:

![Přídavný vypínač](../assets/custom_power_switch.JPEG)

- **Vypínač ZAPNUT (ON)**: Fyzický LCD displej je napájen a odpovídá na dotazy řídicí desky (Master). Softwarová emulace se automaticky vypne a systém přechází do čistě pasivního režimu odposlechu.
- **Vypínač VYPNUT (OFF)**: Fyzický LCD displej je bez napájení. Po 10 sekundách ticha na sběrnici vyprší 10sekundový watchdog a softwarový emulátor LCD automaticky převezme odpovídání na dotazy Masteru i zpracování příkazů z Home Assistant.

---

## Nastavení sériového portu

Sběrnice RS-485 používá následující fyzické parametry sériové linky (nastavované v průvodci integrací v Home Assistant):

| Vlastnost | Hodnota | Popis |
|:---|:---|:---|
| **Sériový port** | `/dev/ttyUSB-TC` *(nebo `/dev/serial/by-id/...`)* | Cesta k zařízení v Linuxu nebo trvalý symlink |
| **Přenosová rychlost** | `9600` | Rychlost Modbus RTU sběrnice tepelného čerpadla |
| **Datové bity** | `8` | Standardní Modbus RTU |
| **Parita** | `None` | Bez paritního bitu |
| **Stop bity** | `1` | 1 stop bit |
| **Řízení toku** | `None` | Bez hardwarového handshakingu |
| **Mezera mezi rámci** | **`40 ms`** | Odmlka oddělující celistvé Modbus RTU pakety |

---

## Uspořádání a taxonomie entit v Home Assistant

Po přidání integrace se tepelné čerpadlo v Home Assistant automaticky zobrazí jako jedno ucelené zařízení **Nordline Heat Pump** se všemi entitami:

![Uživatelské rozhraní Home Assistant](../assets/HA_screen.png)

Entity jsou strukturovány tak, aby se na kartách zařízení Home Assistant přirozeně a logicky řadily:
- **Ovládací prvky (21 hlavních prvků v kartě Ovládání)**: Přehledné názvy bez závorek pro rychlé ovládání:
  - `Power State`, `Operating Mode`
  - `Heating Setpoint`, `Hot Water Setpoint`, `Cooling Setpoint` (požadovaná teplota topení, TUV, chlazení)
  - `Fast Mute (8h)`, `Mute Timer Enable / Start / End` (rychlý tichý režim, plánovač tichého režimu)
  - `Electric Heater`, `Daily Timer 1 & 2 Schedules` (záložní elektrokotel, denní časovače 1 a 2)
  - `Pump Running Mode / Interval / Duration` (režim, interval a doba běhu čerpadla)
  - `Room Temp Control Enable`, `Room Target Setpoint` *(lokální adaptivní pokojová I-regulace)*
- **Konfigurace (88 pokročilých servisních registrů + nastavení `[Room]` a `[COP]`)**: Seskupeno podle kategorií s jednotnou předponou:
  - `[System]`, `[Protect]`, `[Fan]`, `[Defrost]`, `[EEV]`, `[Disinf]`, `[Pump]`, `[Temp]`, `[Room]`, `[COP]`
- **Senzory a diagnostika (42 telemetrických senzorů + diagnostika)**:
  - `[Temp]`: `Water (Inlet, Outlet, Boiler)`, `Refrig (Suction, Discharge, Evaporator, Superheat Suction, Superheat Discharge)`, `System (Ambient, Inverter, Module Protection)`
  - `[Room]`: `Temp - Indoor 6h Average`, `Status - Room Control Status`
  - `[Pressure]`: `Refrig - Suction Pressure`, `Refrig - Discharge Pressure`
  - `[Electrical]`: `AC - Input Voltage`, `AC - Input Current`, `DC - Bus Voltage`, `Comp - Compressor Current`
  - `[Fan]`: `Motor - Speed`, `Motor - Speed Set`
  - `[EEV]`: `Valve - Steps`
  - `[System]`: `Status - Freq Set`, `Status - Freq Actual`, `Status - Power ON/OFF`, `Status - Status`, `Efficiency - Estimated COP`, `Power - Estimated Thermal Output`, `Power - Estimated Electrical Input`, `Daily EEPROM Writes`, `LCD Bus Control Status`
  - `[Output]`: `(1) Compressor` .. `(13) 3-way Valve`
  - `[Alarm]`: `S01 High Pressure` .. `S07 Heater Overload` & `Detail - Code`

Podrobný popis každého ovládacího prvku, senzoru, registru i chybového kódu najdete v [`PARAMETERS_GUIDE.cz.md`](../PARAMETERS_GUIDE.cz.md).

---

## Bezpečnostní a ochranné mechanismy

1. **Dvoustupňový 10sekundový watchdog ticha LCD ovladače**:
   - **Okamžité vypnutí emulace**: Jakýkoliv příchozí paket `01, 03, 42 Display Reply` z fyzického LCD ovladače okamžitě deaktivuje softwarovou emulaci (`lcd_emulator_enabled = False`).
   - **Aktivace po 10 sekundách ticha**: Emulátor LCD v integraci začne odpovídat na dotazy Masteru teprve tehdy, pokud po dobu nejméně 10 sekund nebyl zachycen žádný paket od fyzického LCD panelu.
   - **Ochrana při opětovném zapnutí**: Pokud je fyzický vypínač zapnut, hned první přijatý paket okamžitě odpojí softwarový emulátor, čímž je zaručena nulová kolize na lince RS-485.
2. **Ochrana proti neúplné synchronizaci při startu (Flag 128 / 0x8000)**:
   - Při startu integrace nebo převzetí emulace zařadí do fronty příznak Flag 128, kterým si od řídicí desky vyžádá vyčtení všech 270 konfiguračních registrů.
   - Zápisy parametrů z Home Assistant jsou **zablokovány**, dokud nejsou všechny registry načteny v paměti, což brání nechtěnému přepsání parametrů výchozími nulami.
3. **Validace kontrolních součtů CRC-16 a rámců**:
   - Každý přijatý rámec je před dekódováním nebo přeposláním ověřen pomocí algoritmu Modbus CRC-16.
4. **Doporučení pro zápisy do konfiguračních registrů a ochrana paměti EEPROM**:
   > [!WARNING]
   > **Doporučený denní limit: maximálně ~10 zápisů denně na jedno místo**
   >
   > Řídicí mikrokontrolér desky PC8002 PCB ukládá veškeré konfigurační parametry (`Heating Setpoint`, `Cooling Setpoint`, `Hot Water Setpoint`, `Operating Mode`, časovače a pokročilé servisní registry) přímo do interní energeticky nezávislé paměti **EEPROM**. Tyto paměti mají fyzicky omezený počet zápisových cyklů (typicky 100 000 až 1 000 000 přepisů paměťové buňky před jejím nevratným poškozením).
   >
   > - **Ochrana životnosti hardware**: Omezení změn parametrů na **maximálně 10 zápisů denně na jedno místo** představuje bezpečný provozní limit, který zajistí bezproblémovou a mnohaletou životnost řídicí jednotky tepelného čerpadla.
   > - **Varování pro automatizace**: Nikdy nevytvářejte vysokofrekvenční automatizační smyčky v Home Assistant (např. automatické přenastavování požadované teploty každou minutu dle spotových cen elektřiny, drobných odchylek pokojového termostatu či kolísání venkovní teploty).
   > - **Doporučená praxe**: Využívejte hysterezi, změny parametrů sdružujte a teploty upravujte pouze při hlavních přechodech denního režimu (např. útlum a komfort 2–4× za den).
5. **5sekundový ochranný zámek zápisu a ochrana mezipaměti**:
   - Chrání rozpracované zápisy parametrů před souběhem (race condition) během asynchronního Modbus handshake.
   - Při změně nastavení uživatelem či automatizací v Home Assistant (např. `Operating Mode`, `Heating Setpoint` nebo `Power State`) se aktivuje 5sekundové ochranné okno.
   - Příchozí cyklické všesměrové rámce Masteru (`00 16 07 ...`) nebo zápisové bloky FC 16, které dorazí dříve, než Master stihne zpracovat novou odpověď Slave 1, nemohou přepsat staged mezipaměť starými hodnotami.
   - Zámek se uvolní okamžitě po potvrzení Masterem (potvrzovací rámec vymazání registru 3011) nebo bezpečně vyprší po 5,0 sekundách, což eliminuje problikávání stavu v uživatelském rozhraní HA.
