**Languages / Jazyky:** [English](README.md) | [Čeština](README.cz.md) &nbsp;•&nbsp; **Průvodce parametry a senzory:** [Čeština (`PARAMETERS_GUIDE.cz.md`)](PARAMETERS_GUIDE.cz.md) | [English (`PARAMETERS_GUIDE.md`)](PARAMETERS_GUIDE.md)

---

# Tepelné čerpadlo vzduch-voda Nordline (N8A) – Integrace Modbus a Home Assistant

Obousměrné monitorování, telemetrie a plné konfigurační řízení pro tepelné čerpadlo **Nordline N8A vzduch-voda** (OEM model **PHNIX Hero H8A**, vybavené řídicí deskou **PC8002 PCB** a nástěnnou LCD jednotkou **Slave 1**).

Tento projekt nabízí dvě cesty nasazení:
1. **Nativní integrace pro Home Assistant (HACS) [Doporučeno]**: Přímé připojení přes lokální sériový port USB (`/dev/ttyUSB*`), nulová závislost na Node-RED či MQTT brokeru, grafická konfigurace (UI Config Flow), 42 telemetrických senzorů, 21 primárních ovládacích prvků, 88 konfiguračních registrů, vestavěný 10sekundový watchdog ticha fyzického LCD.
2. **Alternativa přes Node-RED a MQTT**: Odladěný produkční tok ([`flows.json`](flows.json)) s odstraněným laděním a pomocnými zápisy do souborů, komunikující přes MQTT Discovery.

---

> [!WARNING]
> ### ⚠️ DŮLEŽITÉ UPOZORNĚNÍ: Životnost tepelného čerpadla a limit zápisů do EEPROM
> **Doporučený bezpečný denní limit: maximálně ~10 zápisů za den jednoho parametru!**
> 
> Řídicí mikrokontrolér desky **PC8002 PCB** ukládá veškeré změny konfiguračních parametrů (`Heating Setpoint`, `Cooling Setpoint`, `Hot Water Setpoint`, `Operating Mode`, časovače a servisní registry) přímo do interní energeticky nezávislé paměti **EEPROM**. Tyto paměťové čipy mají fyzicky konečný počet zápisových cyklů (typicky 100 000 až 1 000 000 přepisů paměťové buňky před jejím trvalým poškozením).
> 
> - **Ochrana životnosti hardware**: Omezení změn parametrů na **maximálně 10 zápisů denně na jedno místo** představuje bezpečný limit, který zajistí bezproblémovou a mnohaletou životnost řídicí jednotky tepelného čerpadla.
> - **Varování pro automatizace**: **Nikdy nevytvářejte vysokofrekvenční automatizační smyčky** v Home Assistant (např. automatické přenastavování požadované teploty každou minutu dle dynamických spotových cen elektřiny, drobných odchylek pokojového termostatu či kolísání venkovní teploty).
> - **Doporučená praxe**: Využívejte hysterezi, změny parametrů sdružujte a žádané teploty upravujte pouze při hlavních přechodech denního režimu (např. útlum a komfort 2–4× za den).

---

## Obsah
1. [Adaptivní pokojová regulace teploty (diskrétní I-regulace, 6h klouzavý průměr)](#adaptivní-pokojová-regulace-teploty-diskrétní-i-regulace-6h-klouzavý-průměr)
2. [Architektura systému](#architektura-systému)
3. [Požadavky na hardware](#požadavky-na-hardware)
4. [Kompatibilita hardwaru a OEM rebrandy](#kompatibilita-hardwaru-a-oem-rebrandy)
5. [Zapojení a přídavný vypínač napájení](#zapojení-a-přídavný-vypínač-napájení)
6. [Metoda A: Nativní HACS integrace (Doporučeno)](#metoda-a-nativní-hacs-integrace-doporučeno)
7. [Metoda B: Alternativa přes Node-RED a MQTT](#metoda-b-alternativa-přes-node-red-a-mqtt)
8. [Nastavení sériového portu](#nastavení-sériového-portu)
9. [Integrace do Home Assistant a uživatelské rozhraní](#integrace-do-home-assistant-a-uživatelské-rozhraní)
10. [Bezpečnostní a ochranné mechanismy](#bezpečnostní-a-ochranné-mechanismy)
11. [Pevně zakódovaná logika firmwaru PC8002 a specifika řízení](#pevně-zakódovaná-logika-firmwaru-pc8002-a-specifika-řízení)
12. [Referenční dokumentace](#referenční-dokumentace)

---

## Adaptivní pokojová regulace teploty (diskrétní I-regulace, 6h klouzavý průměr)

Obě varianty nasazení – **Metoda A (HACS)** i **Metoda B (Node-RED a MQTT)** – obsahují plně integrovaný **adaptivní regulátor pokojové teploty (diskrétní integrační `I`-regulátor)** bez nutnosti ručních YAML automatizací či pomocných skriptů, navržený s ohledem na ochranu paměti EEPROM desky PC8002 (nejvýše **2 zápisy denně**, a **0 zápisů**, pokud se zaokrouhlená hodnota nezmění).

### Jak regulace funguje
1. **6hodinový časově vážený klouzavý průměr**: Regulátor průběžně sleduje vybrané vnitřní čidlo teploty v Home Assistant (při startu načte posledních 6 hodin historie z Home Assistant Recorderu / REST API) a počítá časově vážený 6hodinový průměr (`[Room] Temp - Indoor 6h Average`). Krátkodobé výpadky čidla (`unavailable` / `unknown`) jsou automaticky vynechány.
2. **Diskrétní integrační (`I`) krok 2× denně**: Dvakrát denně – v časech `[Room] Schedule - Adjust Time 1` (`01:00`) a `[Room] Schedule - Adjust Time 2` (`13:00`) – porovná regulátor `Room Target Setpoint` se 6hodinovým průměrem a přičte krok úměrný odchylce přímo k **aktuálně nastavenému `Heating Setpoint`** (registr `1192`, krok `0.5 °C`):

$$T_{\text{heating,new}} = \text{clamp}\!\Big(\text{round}_{0.5}\big(T_{\text{heating,current}} + I \cdot (T_{\text{room,target}} - \overline{T}_{\text{room,6h}})\big),\ R_{08},\ R_{09}\Big)$$

3. **Proč diskrétní `I`-regulace a nulová trvalá odchylka**: Protože každé vyhodnocení navazuje na předchozí `T_heating_current` místo pevné základny, chová se regulátor jako diskrétní **integrační (`I`)** smyčka. Vzhledem k tomu, že deska PC8002 nemá vestavěnou ekvitermní křivku, která by v mrazech zvyšovala teplotu nízkoteplotní topné vody (viz `R17..R22` níže), dokáže se tato regulace plynule přizpůsobit podzimnímu (`+10 °C`) i mrazivému zimnímu (`-10 °C`) provozu bez trvalé regulační odchylky. Při dosažení `T_room_6h == Room Target Setpoint` je krok `0.0 °C` a nedojde k **žádnému zápisu do EEPROM**.
4. **Bezpečnostní podmínky**: Vyhodnocení je bezpečně přeskočeno (s důvodem zobrazeným v `[Room] Status - Room Control Status`), pokud je aktivní fyzický LCD ovladač, `Operating Mode` není `Heating` ani `Hot Water + Heating`, `Power State` i `Timer 1 (ON) Enable` jsou vypnuté, neproběhla úvodní synchronizace `Flag 128` nebo chybí platný 6hodinový průměr z pokojového čidla.

### Co je potřeba nastavit (postup pro uživatele)
Veškerá nastavení pokojového regulátoru jsou uložena lokálně v Home Assistant / retained MQTT stavu (**nulové opotřebení EEPROM** při jejich ladění):

1. **Vyberte pokojové čidlo**: Nastavte **`[Room] Sensor - Indoor Temp Entity`** na entitu vašeho vnitřního teploměru v Home Assistant *(v HACS lze nastavit také přes **Nastavení → Zařízení a služby → Nordline Heat Pump → Configure**)*.
2. **Nastavte cílovou teplotu v místnosti**: Zadejte požadovanou teplotu do **`Room Target Setpoint`** (výchozí `21.5 °C`).
3. **Upravte zesílení kroku (`I / Step`)** *(volitelně, výchozí `1.0`)*: Hodnota **`[Room] Control - Integral Gain (I / Step)`** určuje změnu teploty topné vody ve `°C` na `1.0 °C` odchylky v místnosti. Výchozí `1.0` je bezpečný základ; pro akumulační podlahové vytápění lze zvolit `0.5–0.8` (zamezí pomalému překmitu), pro rychlejší radiátory `1.2–2.0`.
4. **Nastavte dva denní časy vyhodnocení** *(volitelně, výchozí `01:00` a `13:00`)*: Dle potřeby upravte **`[Room] Schedule - Adjust Time 1`** a **`[Room] Schedule - Adjust Time 2`**.
5. **Zkontrolujte limity vody a LCD ovladač**: Ověřte, že `[Temp] Limit - R08 Min Heating Setpoint` (`Reg 1198`) a `[Temp] Limit - R09 Max Heating Setpoint` (`Reg 1199`) pokrývají požadovaný rozsah topné vody a že je fyzický LCD panel vypnutý, aby měl emulátor povolen zápis do `Reg 1192`.
6. **Zapněte regulaci**: Přepněte **`Room Temp Control Enable`** na **`ON`**. Výsledek příštího kroku lze kdykoliv předem zkontrolovat v atributu `preview_heating_setpoint` u senzoru `[Room] Temp - Indoor 6h Average`.

### Vestavěné entity (HACS i Node-RED)

| Název entity | Typ | Výchozí | Popis |
|:---|:---|:---|:---|
| `Room Temp Control Enable` | `switch` | `OFF` | Hlavní vypínač automatické úpravy `Heating Setpoint` 2× denně |
| `Room Target Setpoint` | `number` | `21.5 °C` | Požadovaná pokojová teplota (`15.0–28.0 °C`, krok `0.1 °C`) |
| `[Room] Sensor - Indoor Temp Entity` | `select` | `None` | Výběr entity pokojového teploměru z Home Assistant (v HACS lze nastavit i přes tlačítko **Configure** u integrace) |
| `[Room] Control - Integral Gain (I / Step)` | `number` | `1.0` | Diskrétní integrační zesílení kroku `I` (změna teploty vody ve `°C` na `1.0 °C` odchylky v místnosti; `0.1–10.0`) |
| `[Room] Schedule - Adjust Time 1` | `time` | `01:00` | Čas 1. denního vyhodnocení |
| `[Room] Schedule - Adjust Time 2` | `time` | `13:00` | Čas 2. denního vyhodnocení |
| `[Room] Temp - Indoor 6h Average` | `sensor` | — | Živý 6hodinový časově vážený průměr (`°C`) + atribut `preview_heating_setpoint` |
| `[Room] Status - Room Control Status` | `sensor` | — | Diagnostický přehled poslední úpravy nebo důvodu přeskočení |

> [!NOTE]
> **Automatické načtení senzorů v Node-RED**: V **Metodě B (`flows.json`)** si prvek `[Room] Sensor - Indoor Temp Entity` automaticky načte seznam všech teplotních senzorů z Home Assistant, pokud Node-RED běží jako **Home Assistant Add-on** (`SUPERVISOR_TOKEN`), pokud je v Node-RED připojen balíček `node-red-contrib-home-assistant-websocket`, nebo pokud u samostatného Docker kontejneru nastavíte proměnné prostředí `HA_URL` a `HA_TOKEN` (jako čistě MQTT záloha je podporován i přímý zápis teploty do tématu `nodered/heatpump/nodered_heatpump_001/room/current_temp/set`).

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
+-----------------------+                    |  - HACS integrace (Přímo) |
                                             |  NEBO Node-RED -> MQTT    |
                                             +---------------------------+
```

1. **Hlavní řídicí deska (PC8002 PCB - Master)** cyklicky každou sekundu vysílá broadcasty se stavem (`00, 16, 07` a `00, 16, 08`) a dotazuje se LCD displeje (`01, 03, 0B, B9, 00, 15`).
2. **Přímé sériové připojení**: Hostitelský systém je ke sběrnici připojen prostřednictvím galvanicky odděleného USB-RS485 převodníku.
3. **Pasivní odposlech**: Pokud je fyzický LCD ovladač aktivní, Home Assistant nebo Node-RED pouze pasivně naslouchá živé telemetrii na sběrnici.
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
   - Raspberry Pi, Intel NUC, Home Assistant Yellow/Green nebo virtuální stroj s Home Assistant OS / Supervised.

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

![Zapojení kabelu](assets/cable_connection.JPEG)

### 2. Instalace přídavného vypínače napájení
Jelikož je RS-485 sběrnice s jedním Masterem, současné odpovídání dvou zařízení na adresu Slave 1 způsobuje elektrické kolize a chyby rámců (framing/CRC errors).

Pro čisté přepínání mezi fyzickým ovládáním a automatizací byl do série s napájecí svorkou **V** zapojen červený kolébkový vypínač:

![Přídavný vypínač](assets/custom_power_switch.JPEG)

- **Vypínač ZAPNUT (ON)**: Fyzický LCD displej je napájen a odpovídá na dotazy řídicí desky (Master). Softwarová emulace se automaticky vypne a systém přechází do čistě pasivního režimu odposlechu.
- **Vypínač VYPNUT (OFF)**: Fyzický LCD displej je bez napájení. Po 10 sekundách ticha na sběrnici vyprší 10sekundový watchdog a softwarový emulátor LCD automaticky převezme odpovídání na dotazy Masteru i zpracování příkazů z Home Assistant.

---

## Metoda A: Nativní HACS integrace (Doporučeno)

Nativní uživatelská komponenta (`custom_components/nordline_heatpump`) komunikuje přímo s převodníkem USB-RS485 a nevyžaduje Node-RED ani MQTT broker.

### Vlastnosti:
- **Všech 109 registrů a 42 telemetrických senzorů**: Automaticky vytvoří přehledné entity pro veškeré parametry.
- **Vestavěná pokojová P-regulace (`Room Temp Control Enable`)**: Automatická úprava `Heating Setpoint` 2× denně podle časově váženého 3hodinového klouzavého průměru vybraného pokojového čidla teploty v Home Assistant (bez nutnosti psát YAML skripty či pomocníky).
- **Vestavěný 10sekundový watchdog**: Automaticky detekuje ticho fyzického LCD panelu a hladce převezme řízení.
- **Výpočet COP, tepelného výkonu a elektrického příkonu v reálném čase**: Senzory `[System] Efficiency - Estimated COP`, `[System] Power - Estimated Thermal Output` (`W`) a `[System] Power - Estimated Electrical Input` (`W`) s nastavitelným průtokem `[COP] Config - Water Flow Rate` (`0` zápisů do EEPROM).
- **Sledování zápisů do EEPROM (`Daily EEPROM Writes`)**: Diagnostický senzor počítající denní zápisy do energeticky nezávislé paměti.

### Instalace přes HACS (Doporučeno):
1. V Home Assistant otevřete **HACS** -> **Integrace**.
2. Klikněte na tři tečky (⋮) v pravém horním rohu a vyberte **Vlastní repozitáře** (Custom repositories).
3. Vyplňte údaje o repozitáři:
   - **Repozitář**: `https://github.com/lukaskadlec/Nordline-HeatPump-N8A-Modbus`
   - **Typ / Kategorie**: `Integrace` (Integration)
4. Klikněte na **Přidat** (Add).
5. V HACS vyhledejte **Nordline Heat Pump N8A Modbus** a klikněte na **Stáhnout** (Download).
6. Restartujte Home Assistant.
7. V Home Assistant přejděte do **Nastavení** -> **Zařízení a služby** -> **Přidat integraci**.
8. Vyhledejte **Nordline Heat Pump N8A Modbus**.
9. Zvolte váš sériový port (např. `/dev/ttyUSB-TC` nebo `/dev/serial/by-id/...`), přenosovou rychlost (`9600`) a potvrďte tlačítkem **Odeslat**.
10. Zařízení tepelného čerpadla se okamžitě zobrazí se všemi ovládacími prvky, senzory a konfiguračními přepínači!

### Manuální instalace (Alternativa):
1. Zkopírujte složku `custom_components/nordline_heatpump` do vašeho adresáře `/config/custom_components/` v Home Assistant:
   ```bash
   cp -r custom_components/nordline_heatpump /config/custom_components/
   ```
2. Restartujte Home Assistant a postupujte podle kroků 7–10 výše.

### Konfigurace pro Docker (Home Assistant Container):
Pokud provozujete Home Assistant v Dockeru (Docker / Docker Compose), zajistěte v `docker-compose.yml` přístup k USB sériovému převodníku a udev autodetekci:

```yaml
services:
  homeassistant:
    image: ghcr.io/home-assistant/home-assistant:stable
    # ...
    volumes:
      # ...
      - /dev:/dev             # Zpřístupňuje uzly zařízení pro hot-plugging
      - /run/udev:/run/udev:ro # Umožňuje automatickou detekci hardware v Home Assistant
    device_cgroup_rules:
      - 'c 188:* rmw'         # USB-to-serial převodníky (/dev/ttyUSB*)
      - 'c 166:* rmw'         # Zařízení CDC-ACM (/dev/ttyACM*)
    group_add:
      - "20"                  # Skupina dialout pro Debian/Ubuntu
```

> [!TIP]
> Tato konfigurace umožňuje kontejneru komunikovat s USB sériovými převodníky (`/dev/ttyUSB*`) dynamicky bez nutnosti spouštět celý kontejner v nebezpečném režimu `privileged`. Zajišťuje stálá přístupová práva i po odpojení/znovupřipojení převodníku nebo restartu hostitele.

---

## Metoda B: Alternativa přes Node-RED a MQTT

Pro instalace, které již provozují Node-RED, je k dispozici odladěný produkční tok (`flows.json`) s odstraněným laděním a pomocnými soubory.

### Požadavky:
1. **Home Assistant**: s aktivovanou integrací **MQTT**.
2. **Mosquitto Broker**: nainstalovaný a spuštěný.
3. **Node-RED**: s balíčky palety `node-red-contrib-buffer-parser` a `node-red-node-serialport`.

### Nastavení:
1. V Node-RED otevřete nabídku vpravo nahoře -> **Importovat**.
2. Vyberte a importujte soubor [`flows.json`](flows.json).
3. Nakonfigurujte uzel `mqtt` broker (IP adresa a přihlašovací údaje).
4. Zkontrolujte cestu k sériovému portu v uzlu `/dev/ttyUSB-TC`.
5. Klikněte na **Nasadit** (Deploy). Telemetrie a zprávy MQTT Discovery se odešlou automaticky.

![Snímek toku v Node-RED](assets/Node_Red_screen.png)

---

## Nastavení sériového portu

V konfiguračním uzlu `serial-port` v Node-RED (nebo konfiguraci HACS integrace) se používají tyto parametry sběrnice:

| Vlastnost | Hodnota | Popis |
|:---|:---|:---|
| **Sériový port** | `/dev/ttyUSB-TC` *(nebo váš port / COM)* | Cesta k zařízení v Linuxu nebo symlink |
| **Přenosová rychlost** | `9600` | Rychlost Modbus sběrnice tepelného čerpadla |
| **Datové bity** | `8` | Standardní Modbus RTU |
| **Parita** | `None` | Bez paritního bitu |
| **Stop bity** | `1` | 1 stop bit |
| **Řízení toku** | DTR: auto, RTS: auto, CTS: auto, DSR: auto | Bez hardwarového handshakingu |
| **Rozdělení vstupu** | Po odmlce trvající **`40 ms`** | Zajišťuje doručení celistvých rámců |
| **Doručovat jako** | `binary buffers` | Nativní binární objekty typu Buffer |
| **Časový limit odezvy**| `1000 ms` | Výchozí limit 1 sekunda |
![Nastavení sériového portu](assets/serial_port_setting.png)

---

## Integrace do Home Assistant a uživatelské rozhraní

Po nasazení toku uzel `Create HA mqtt device` publikuje konfigurační zprávy MQTT Discovery do tématu `homeassistant/#`. Tepelné čerpadlo se v Home Assistant zobrazí jako jedno ucelené zařízení s názvem **Heat Pump**:

![Uživatelské rozhraní Home Assistant](assets/HA_screen.png)

### Logické řazení a taxonomie entit:
Entity jsou strukturovány tak, aby se na kartách zařízení Home Assistant přirozeně a logicky řadily:
- **Ovládací prvky (21 hlavních prvků v kartě Ovládání)**: Přehledné názvy bez závorek pro rychlé ovládání:
  - `Power State` (Vypínač: `switch.hp_power_state`)
  - `Operating Mode` (Provozní režim: `select.hp_operating_mode`)
  - `Heating Setpoint`, `Hot Water Setpoint`, `Cooling Setpoint` (Požadovaná teplota topení, TUV, chlazení)
  - `Fast Mute (8h)`, `Mute Timer Enable / Start / End` (Rychlý tichý režim, plánovač tichého režimu)
  - `Electric Heater`, `Daily Timer 1 & 2 Schedules` (Záložní elektrokotel, denní časovače 1 a 2)
  - `Pump Running Mode / Interval / Duration` (Režim, interval a doba běhu čerpadla)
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
  - `[System]`: `Status - Freq Set`, `Status - Freq Actual`, `Status - Power ON/OFF`, `Status - Status`, `Efficiency - Estimated COP`, `Power - Estimated Thermal Output`, `Power - Estimated Electrical Input`
  - `[Output]`: `(1) Compressor` .. `(13) 3-way Valve`
  - `[Alarm]`: `S01 High Pressure` .. `S07 Heater Overload` & `Detail - Code`

---

## Bezpečnostní a ochranné mechanismy

1. **Dvoustupňový 10sekundový watchdog ticha LCD ovladače**:
   - **Okamžité vypnutí emulace**: Jakýkoliv příchozí paket `01, 03, 42 Display Reply` z fyzického LCD ovladače okamžitě deaktivuje emulaci v paměti (`flow.set("lcd_emulator_enabled", false)`).
   - **Aktivace po 10 sekundách ticha**: Emulátor LCD v Node-RED začne odpovídat na dotazy Masteru teprve tehdy, pokud po dobu nejméně 10 sekund nebyl zachycen žádný paket od fyzického LCD panelu.
   - **Ochrana při opětovném zapnutí**: Pokud je fyzický vypínač zapnut, hned první přijatý paket okamžitě odpojí emulátor Node-RED, čímž je zaručena nulová kolize na lince RS-485.
2. **Ochrana proti neúplné synchronizaci při startu (Flag 128 / 0x8000)**:
   - Při startu toku Node-RED nebo převzetí emulace zařadí do fronty příznak Flag 128, kterým si od řídicí desky vyžádá vyčtení všech 270 konfiguračních registrů.
   - Zápisy parametrů z Home Assistant jsou **zablokovány**, dokud nejsou všechny registry načteny v paměti, což brání nechtěnému přepsání parametrů výchozími nulami.
3. **Validace kontrolních součtů CRC-16 a rámců**:
   - Každý přijatý rámec je před dekódováním nebo přeposláním ověřen pomocí algoritmu Modbus CRC-16.
4. **Doporučení pro zápisy do konfiguračních registrů a ochrana paměti EEPROM**:
   > [!WARNING]
   > **Doporučený denní limit: maximálně ~10 zápisů denně na jedno místo**
   > 
   > Řídicí mikrokontrolér desky PC8002 PCB ukládá veškeré konfigurační parametry (`Heating Setpoint`, `Cooling Setpoint`, `Hot Water Setpoint`, `Operating Mode`, časovače a pokročilé servisní registry) přímo do interní energeticky nezávislé paměti **EEPROM**. Tyto paměti mají fyzicky omezený počet zápisových cyklů (typicky 100 000 až 1 000 000 přepisů paměťové buňky před jejím nevratným poškozením).
   > 
   > - **Ochrana životnosti hardware**: Omezení změn parametrů na **maximálně 10  zápisů denně na jedno místo** představuje bezpečný provozní limit, který zajistí bezproblémovou a mnohaletou životnost řídicí jednotky tepelného čerpadla.
   > - **Varování pro automatizace**: Nikdy nevytvářejte vysokofrekvenční automatizační smyčky v Home Assistant (např. automatické přenastavování požadované teploty každou minutu dle spotových cen elektřiny, drobných odchylek pokojového termostatu či kolísání venkovní teploty).
   > - **Doporučená praxe**: Využívejte hysterezi, změny parametrů sdružujte a teploty upravujte pouze při hlavních přechodech denního režimu (např. útlum a komfort 2–4× za den).
5. **5sekundový ochranný zámek zápisu a ochrana mezipaměti**:
   - Chrání rozpracované zápisy parametrů před souběhem (race condition) během asynchronního Modbus handshake.
   - Při změně nastavení uživatelem či automatizací v Home Assistant (např. `Operating Mode`, `Heating Setpoint` nebo `Power State`) se aktivuje 5sekundové ochranné okno.
   - Příchozí cyklické všesměrové rámce Masteru (`00 16 07 ...`) nebo zápisové bloky FC 16, které dorazí dříve, než Master stihne zpracovat novou odpověď Slave 1, nemohou přepsat staged mezipaměť starými hodnotami.
   - Zámek se uvolní okamžitě po potvrzení Masterem (potvrzovací rámec vymazání registru 3011) nebo bezpečně vyprší po 5,0 sekundách, což eliminuje problikávání stavu v uživatelském rozhraní HA.

---

## Pevně zakódovaná logika firmwaru PC8002 a specifika řízení

Na základě reverzního inženýrství z vysokofrekvenční (~2,4 s) telemetrie Modbus RTU na **řídicí desce PC8002 PCB** jsou níže uvedená chování **pevně zakódována přímo v interním firmwaru mikrokontroléru tepelného čerpadla**. Tyto algoritmy přebíjejí nebo upravují uživatelsky nastavené PID a odmrazovací parametry (`H06..H10`, `E01..E20`, `D01..D11`) bez ohledu na to, zda je jednotka řízena fyzickým LCD panelem nebo přes Home Assistant.

### 1. Nadřazené zásahy frekvenčního měniče a 3minutová ochrana kompresoru (`H06..H10`)
- **3minutová ochrana proti cyklování (min. doba chodu i klidu)**: Dle `IAW2-0620_1.pdf` (str. 41) nemůže kompresor při dosažení žádané teploty vypnout dříve než po **`3 minutách`** chodu (změna `Operating Mode`, bezpečnostní ochrana a ruční `Power State = OFF` vypnou ihned) a po vypnutí nemůže znovu nastartovat dříve než po **`3 minutách`** klidu za **všech** okolností.
- **Startovací mazací náběh (`~50–51 Hz`)**: Každý start kompresoru okamžitě vyjede na `50–51 Hz` po dobu ~60–90 sekund pro zajištění cirkulace oleje, než je řízení předáno frekvenčnímu PID regulátoru (`H06/H07/H08 Frequency Control P/I/D Value`) a minimálnímu limitu `H09 Min Compressor Frequency` (`30 Hz`).
- **Periodický 2hodinový proplach pro návrat oleje (`H10 Max Compressor Frequency`)**: Po **120 minutách** nepřetržitého provozu na nízkých otáčkách (např. ustálených `30 Hz`) firmware potlačí frekvenční PID a zvýší `Freq Set` / `Freq Actual` na `H10` (např. `30 → 40 → 50 Hz`) po dobu ~3 minut, aby strhl chladivový olej z výparníku a sacího potrubí zpět do vany kompresoru.
  - *Dopad na ladění*: Tento skok o `+20 Hz` dočasně sníží `Suction Pressure` (`T08`) o `~0,8–1,3 bar`, než stihne zareagovat EEV ventil. Pokud jsou prahy `D05 Sliding High Point LP` / `D06 Sliding Low Point LP` nastaveny příliš blízko běžnému sacímu tlaku při `30 Hz`, **každý 2hodinový návrat oleje vyvolá falešné odmrazování**.

### 2. Pevné polohy EEV ventilu a podnulový offset (`E05`, `E09`, `E10`)
- **Předstartovní otevření a vypínací sekvence**:
  - ~69 sekund před sepnutím kompresoru se EEV (`Valve - Steps`) otevře naplno na **`480 steps`** pro vyrovnání tlaků a při startu kompresoru přejde na počáteční startovní otevření.
  - Při běžném vypnutí se EEV otevře na **`480 steps` na 2 minuty** a poté se zcela uzavře na **`0 steps`**.
- **Pevný offset `+50 steps` pod nulou a 3minutová prodleva**:
  - Prvních **~185 sekund (~3 minuty)** po startu kompresoru nebo ukončení odmrazování je automatická PID regulace přehřátí neaktivní a EEV drží pevnou polohu: **`E05 Initial Steps in Heat`** při `Ambient` `T07 >= 0.0 °C`, nebo **`E05 + 50 steps`** při `T07 < 0.0 °C`.
  - *Specifikum po odmrazování*: Sálavé teplo z ohřátého výměníku často drží `T07 >= 0.0 °C` v okamžiku ukončení odmrazování, takže EEV nejprve klesne z `E10 Defrost Steps` (`480`) na `E05`. Zhruba **o 30–45 sekund později**, jakmile rozběhnutý ventilátor nasaje mrazivý venkovní vzduch přes `T07 < 0.0 °C`, firmware uprostřed prodlevy přidá **`+50 steps`** (`E05 → E05 + 50`) a tuto širší polohu podrží před uvolněním PID regulace.
- **Aktivní provozní dolní doraz (`E09 Min Initial Steps`)**: Přestože je v dokumentaci výrobce označen jako *Min Initial Steps*, registr **`E09` (default `100`) funguje trvale jako tvrdá dolní mez otevření za běhu** ve všech automatických PID i ochranných režimech. Zvýšení `E09` (např. na `130`, pokud ustálený topný provoz nikdy nevyžaduje `< 135 steps`) fyzicky zabrání přechodovým ochranám přiškrtit výparník.

### 3. Pevně zakódované výtlačné ochrany EEV (`±8 steps / 30 s`, obcházejí PID)
Firmware PC8002 obsahuje dvě nadřazené ochranné rampy kompresoru, které **zcela pozastaví PID regulátor přehřátí (`E15/E16/E17 Control P/I/D Value`)**:

- **Ochrana proti nízkému přehřátí výtlaku / zaplavení kompresoru (`-8 steps` každých `30.0 s`)**:
  - **Spuštění**: Pokud zaplavení výparníku kapalným chladivem (`Superheat Suction` `T14 <= 0 °C`, typicky způsobené příliš vysokým `E05 + 50` během 3minutového startu) ochladí plášť kompresoru tak, že **`Superheat Discharge` `T15` (`T03 - T_sat(T09)`) zůstane `< 10.0 °C`** nepřetržitě po dobu ~3–4 minut.
  - **Akce**: Firmware ignoruje `Superheat Suction` (`T14`) a přivírá EEV o **`-8 steps` každých `30.0 s`** až na doraz `E09` – a pokračuje v přivírání **i tehdy, když `T14` vystoupá na `15–20 °C`** a `Suction Pressure` (`T08`) se propadne pod `3.0 bar`.
  - **Uvolnění**: Běžný 15s PID regulátor se obnoví teprve ve chvíli, kdy `Superheat Discharge` (`T15`) stoupne zpět na **`>= 15.0 °C`** (např. `T03 >= 46 °C` při `18.5 bar`), a to počátečním skokem omezeným na **`+32..+35 steps`**.
  - *Past při ladění*: Změkčení `E15`/`E16`/`E17` bez současného snížení předimenzovaného `E05` studené starty *zhorší*, protože pomalejší stahování ventilu po 3minutové prodlevě nechá `T15` klesnout pod `10 °C` a spustí tuto rampu `-8 steps / 30 s`.

- **Ochrana proti vysoké teplotě výtlaku (`+8 steps` každých `30.0 s`)**:
  - **Spuštění**: Kdykoliv **`Refrig - Discharge` (`T03`) dosáhne `>= 90.0 °C`** (hluboko pod limitem `A05 Safe Discharge Temp = 110 °C`, typicky v závěru ohřevu TUV na `50 Hz`).
  - **Akce**: Firmware odstaví PID přehřátí a otevírá EEV o **`+8 steps` každých `30.0 s`** pro zchlazení výtlaku (a pokud se `T03` přiblíží `~95 °C`, sníží `Freq Set` směrem k `30 Hz`).
  - **Uvolnění**: Po dosažení vrcholu drží EEV zvýšené otevření, dokud **`T03` neklesne pod `80.0 °C`** (hystereze `10 °C`), a poté se vrátí do PID regulace počátečním skokem omezeným na **`-31 steps`**. *(Pokud toto zchlazení zaplaví výparník natolik, že `T15` klesne pod `10 °C`, může následně spustit opačnou rampu `-8 steps / 30 s`.)*

### 4. Architektura PID regulátoru přehřátí (`15.0 s` vzorkování, pásmové přepínání a kvantizace `0.1 bar`)
- **Diskrétní perioda `15.0 s`**: Automatická regulace přehřátí EEV (`E01 Adjustment Mode = Auto`) se vyhodnocuje jednou za **`14.9–15.0 sekund`**.
- **Posun cílového přehřátí v mrazu (`E02 + E03 + E04`)**: Při venkovních teplotách pod `~0 °C` firmware přičítá kompenzační registry `E03 Superheat Comp 1 Heat` a `E04 Superheat Comp 2 Heat` k `E02 Superheat in Heating` (např. `E02 = 4.0 °C` s `E03 = 0.5 °C` reguluje kolem efektivního cíle `~4.5–4.7 °C`).
- **Dvoupásmové přepínání zesílení**:
  - **Jemné pásmo (`~2.5 °C <= T14 <= 7.5 °C`)**: Proporcionální a derivační zásahy jsou silně potlačeny pro klidný ustálený chod. Regulaci nese integrační složka, kde **`E16 Control I Value` funguje jako dělitel integrační časové konstanty** (`Δu_I ≈ error / E16` steps za `15 s` – menší `E16` = rychlejší integrace; `E16 = 4` dává `±1 step / 15 s` při `error = 4 °C`).
  - **Vnější pásmo (`T14 < 2.5 °C` nebo `T14 > 7.5 °C`)**: Překročení hranice `2.5 °C` nebo `7.5 °C` aktivuje polohový skok vnějšího pásma o velikosti `≈ ±(1.35 * E15 + 0.13 * E17)` steps (při prvním kroku PID omezený na `~±33 steps`) a plnou proporcionální strmost (`~E15` steps/°C). Při příliš vysokých `E15` a `E17` za vysokého výtlačného tlaku TUV (`Discharge Pressure` `T09 > 30 bar`, dopravní zpoždění výparníku ~28 s) způsobuje přechod přes `2.5 °C` trvalé kmitání o `±18..25 steps` s periodou ~3 minuty.
- **Kmitání od kvantizace tlakového čidla (`0.1 bar` → skok přehřátí o `0.5 °C`)**:
  - `Superheat Suction` (`T14`) se počítá z `Refrig - Suction` (`T05`) mínus saturační teplota chladiva R410A odvozená z převodníku **`Suction Pressure` (`T08`) s rozlišením `0.1 bar`** (nikoliv z NTC čidla `Refrig - Evaporator` `T06`).
  - Protože u R410A platí `dT_sat / dP ≈ 5.0 °C/bar` v pásmu `4.5–6.5 bar`, **překlopení jediné desetiny baru (`0.1 bar`)** na převodníku `T08` způsobí okamžitý skok `T14` o **`±0.5 °C`**, i když je `T05` naprosto stabilní. Setrvává-li `T14` poblíž hranice `7.5 °C` nebo `2.5 °C` při agresivním `E15`/`E17`, šum `0.1 bar` překlápí skok vnějšího pásma tam a zpět každých `15 s`.

### 5. Stavový automat odmrazování a skryté interakce (`D01..D11`)
- **Klouzavý nízkotlaký práh (`D05..D08`) a potvrzovací filtr**: Při `D09 Sliding Defrost = On` (`1`) se nízkotlaký práh odmrazování lineárně interpoluje mezi body `(D08, D06)` a `(D07, D05)` a mimo rozsah `D08..D07` zůstává konstantní. Krátkodobé poklesy tlaku (5–20 s) jsou odfiltrovány; `T08` musí zůstat pod prahem nepřetržitě po dobu interního potvrzovacího časovače (~60–90 s) **a zároveň** kumulativní doba běhu kompresoru od startu nebo posledního odmrazování musí překročit **`D03 Defrost Cycle`** (při poruše `PP2` snímače `T08` jednotka přejde na pevný časový cyklus `D03`/`D04`).
- **Současná podmínka ukončení odmrazování (`D01` AND `D02`)**: Normální ukončení vyžaduje současné splnění **obou** podmínek: `Refrig - Evaporator` `T06 >= D01 Exit Defrost Temp` **a zároveň** `Discharge Pressure` `T09 >= D02 Exit Defrost Pressure` (jinak jednotka běží na `D11 Defrost Frequency = 70 Hz` až do vypršení `D04 Max Defrost Time`). Při nízkoteplotním vytápění do podlahy/radiátorů (`25–32 °C`) nutí tovární hodnota `D02 = 25.0 bar` kompresor na `70 Hz` zbytečně přehřívat venkovní výměník na `+25..+36 °C` dlouho poté, co veškerá námraza roztála při `D01` (`13 °C`).
- **Pevná sekvence 4cestného ventilu (`55 s` + `5 s`), 3min prodleva po odmrazení a mimořádná pravidla (`IAW2-0620_1.pdf` str. 38)**:
  - Vstup i výstup z odmrazování probíhá přes `30 Hz` po dobu `55 s`, vypnutí ventilátoru a přepnutí `(3) 4-way Valve` (`O03`), prodlevu `5 s` a náběh na `D11` (`70 Hz`) či startovací frekvenci, kterou po odmrazování drží **`3 minuty`** před obnovením vyhodnocování `Water - Inlet`.
  - Vypnutí `Power State = OFF` uprostřed odmrazování cyklus **nepřeruší** (jednotka nejprve odmrazování dokončí); porucha `S02 Low Pressure` je během odmrazování **maskována**; v režimu ohřevu TUV odebírá jednotka teplo pro odmrazování ze strany nádrže TUV.

### 6. Regulace podle zpátečky (`Water - Inlet`), spínání el. dohřevu a chování `R17..R22` (`R01..R22`)
- **Hysterezní pásmo na zpátečce (`Water - Inlet` `T01`)**: Vytápění (`Heating Setpoint` `R02`) i chlazení (`Cooling Setpoint` `R03`) regulují výhradně podle **teploty vratné vody `T01` (`Water - Inlet`)**, nikoliv výstupní vody `T02` (`Water - Outlet`):
  - Topení spíná při `T01 < R02 - R04` (`Power-on Return Diff`) a vypíná při `T01 >= R02 + R05` (`Standby Temp Diff`); chlazení spíná při `T01 > R03 + R04` a vypíná při `T01 <= R03 - R05`; TUV reguluje dle `Water - Boiler` `T04` (`< R01 - R04` až `>= R01 + R05`).
- **Dvoustupňové spínání elektrického dohřevu (`R12..R16`, `H14`)**: Dle `IAW2-0620_1.pdf` (str. 12, 35–36) hodnota `R12 Electric Heating Mode = 0` zakazuje dohřev i přepínač `Electric Heater` (`H14`; `1 = Waterline` interní patrona, `2 = Water tank` externí těleso; blokováno též v režimu `Cooling`). Při poklesu teploty pod `Setpoint - R13` (`5.0 °C`) je automatický dohřev nad `Ambient` `T07 >= R14` (`2.0 °C`) blokován, v pásmu `R16 <= T07 < R14` sepne se zpožděním **`R15` (`30 min`)** a pod `T07 < R16` (`-5.0 °C`) spíná **okamžitě (`0 min`)**.
- **Popis Outdoor Reset (ODR) v `IAW2-0620_1.pdf` vs. ověřené chování `R17..R22` na Nordline N8A**:
  - V OEM anglickém manuálu `IAW2-0620_1.pdf` (str. 36) jsou registry `R17..R22` popsány jako body venkovní kompenzace Outdoor Reset (`R17 = 0.0 °C` počátek ODR topení, `R18 = -15.0 °C` konec ODR topení, `R19 = 45.0 °C` max. teplota vody / cílová zpátečka; `R20 = 55.0 °C`, `R21 = 55.0 °C`, `R22 = 45.0 °C` kompenzace při vysoké AT).
  - **Empiricky ověřeno na firmwaru Nordline N8A (`35005-310738`, `H11 = 17`)**: **Registry `R17..R22` nikdy nezvyšují nízkoteplotní `Heating Setpoint` (`R02 < R19`) v mrazech** (i při `Ambient` `T07 = -9.9 °C` s `R02 = 26.5 °C`, `R17 = 0 °C`, `R18 = -15 °C`, `R19 = 45 °C` zůstala vypínací mez zpátečky přesně `R02 + R05 = 29.5 °C`).
  - Ve skutečnosti `R17..R22` tvoří **ochranný omezovací strop maximální požadované teploty (Envelope Rollback)** proti přehřátí výtlaku (`A05 Exhaust Temp Protect Setup = 110 °C` / `P182`) a vysokotlaké poruše (`E11` / `S01 High Pressure`):
    - **Omezení v mrazech (`R17`, `R18`, `R19`)**: Klesá-li `Ambient` `T07` od **`R17 Compensation-ON Low AT` (`0.0 °C`)** k **`R18 Compensation-OFF Low AT` (`-15.0 °C`)**, jakákoliv cílová teplota (`Hot Water Setpoint` `R01` nebo `Heating Setpoint` `R02`) nastavená **nad `R19`** je lineárně **snižována** ke stropu **`R19 Low-AT Max-Compensation Aim` (`45.0 °C`)** (podlahové vytápění `25–35 °C` zůstává nedotčeno, zatímco `R01 = 50–55 °C` se pod `0 °C` snižuje směrem k `45.0 °C`).
    - **Omezení v extrémním horku (`R20`, `R21`, `R22`)**: Symetricky snižuje cílové teploty `> R22` směrem k **`45.0 °C`** při `Ambient` `T07` kolem **`55.0 °C`**.

### 7. Zrušení tichého režimu, externí suché kontakty a eskalace alarmů `3+` (`IAW2-0620_1.pdf`)
- **Ventilátor a zrušení tichého režimu (`F10..F13`, `Fast Mute (8h)`)**: Venkovní ventilátor spíná `10 s` před kompresorem a vypíná `30 s` po něm. Ruční přepnutí `Fast Mute (8h)` během aktivního `Mute Timer Enable` (`F10`) zruší časový tichý režim; dojde-li v tichém režimu k poruše `E11` (HP) nebo `E12` (LP), `Fast Mute (8h)` se ukončí a **`Mute Timer Enable` (`F10`) se trvale deaktivuje až do odpojení a znovupřipojení síťového napájení**.
- **Externí vodičové řízení (`H02`) a výstraha pro vstupy `S04`, `S05`**: Nastavení `H02 Master/Slave Unit = 1 (Slave)` předá řízení z LCD/Modbusu na vodičové vstupy `S04` (dálkové ON/OFF) a `S05` (Topení/Chlazení). **VÝSTRAHA**: Svorky `S04` a `S05` jsou určeny **výhradně pro beznapěťové (suché) kontakty relé** – přivedení jakéhokoliv cizího napětí okamžitě zničí řídicí desku PC8002.
- **Varování `No Alarm` vs. zablokování `3+ Alarm` (`Reg 2085` / `RO11`)**: Ochrany `E11` (HP), `E04` (přehřátí el. dohřevu), `E032` (průtok), `P182` (přehřátí výtlaku `T03 > A05`, auto-reset `< A05 - 25 °C`) a `E19` (primární nezámrz) se při 1./2. vybavení samy obnoví bez alarmu (`No Alarm`) a teprve při **`>= 3` výskytech během 30 minut** zablokují jednotku trvalým alarmem s ručním resetem (`E171` u nezámrzu). Nekritické chyby čidel (`P02`, `P17`, `P153`, `PP1`, `PP2`) a varování měniče (`F14`, `F20`, `F22`, `F23`) zobrazí `-.-` bez sepnutí alarmového relé `RO11`.

---

## Referenční dokumentace

- **[`PARAMETERS_GUIDE.cz.md`](PARAMETERS_GUIDE.cz.md) / [Anglická verze (`PARAMETERS_GUIDE.md`)](PARAMETERS_GUIDE.md)**: Srozumitelný uživatelský průvodce vysvětlující **každý ovládací prvek, živý senzor (včetně zdravých hodnot), konfigurační registr, bezpečnostní spínač a chybový kód** — co znamená a jak jej bezpečně číst a nastavit.
- [`heatpump_configuration_registers.cz.txt`](heatpump_configuration_registers.cz.txt) / [Anglická verze (`heatpump_configuration_registers.txt`)](heatpump_configuration_registers.txt): Kompletní servisní mapa 270 registrů, rozsahy parametrů, řídicí logika a matice eskalace chyb (`v1.3.0`).
- [`heatpump_rs485_protocol_spec.cz.txt`](heatpump_rs485_protocol_spec.cz.txt) / [Anglická verze (`heatpump_rs485_protocol_spec.txt`)](heatpump_rs485_protocol_spec.txt): Podrobná specifikace reverzního inženýrství protokolu Modbus, časování rámců a stavové automaty.
- Výrobní a OEM manuály k desce `PC8002` ve složce [`doc/`](doc/): [`Nordline_N8A_Manual.pdf`](doc/Nordline_N8A_Manual.pdf), [`IAW2-0620_1.pdf`](doc/IAW2-0620_1.pdf), [`econset.pdf`](doc/econset.pdf), [`AutomaticHeating.pdf`](doc/AutomaticHeating.pdf) a [`EvoHwat_h8a.pdf`](doc/EvoHwat_h8a.pdf).
