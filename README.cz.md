**Languages / Jazyky:** [Čeština](README.cz.md) | [English](README.md) &nbsp;•&nbsp; **Průvodce parametry:** [Čeština](PARAMETERS_GUIDE.cz.md) | [English](PARAMETERS_GUIDE.md)

---

# Tepelné čerpadlo Nordline N8A — Integrace Modbus pro Home Assistant

Nativní uživatelská integrace (HACS) pro Home Assistant zajišťující obousměrné monitorování a kompletní řízení tepelného čerpadla vzduch-voda **Nordline N8A** (**PHNIX Hero H8A / deska PC8002**, prodáváno také jako **ECON Hero H8A**, **EvoHeat Evo Flex** a **Automatic Heating AHGR410AW**) přes lokální USB-RS485 převodník.

## Hlavní vlastnosti

- **Přímé lokální řízení po RS-485**: Připojuje se přímo na `/dev/ttyUSB*` (`9600 8N1`) přes grafickou konfiguraci v Home Assistant bez externího brokeru či doplňků.
- **Kompletní pokrytí entit**: 21 hlavních ovládacích prvků, 88 pokročilých konfiguračních registrů a 42 živých telemetrických, reléových a alarmových senzorů.
- **Vestavěná adaptivní pokojová regulace**: Diskrétní integrační (`I`) úprava `Heating Setpoint` 2× denně podle 6hodinového klouzavého průměru pokojové teploty (`≤ 2` zápisy do EEPROM denně, bez YAML automatizací) — viz [Průvodce pokojovou regulací](doc/ROOM_CONTROL.cz.md).
- **Živý odhad COP a výkonů**: Aktuální odhadovaný topný faktor COP, tepelný výkon (`W`) a elektrický příkon (`W`) se samostatně nastavitelným průtokem pro topení a ohřev TUV (`0` zápisů do EEPROM).
- **Hlídání režimu pro elektrokotel (odolné vůči restartu)**: Volitelný lokální přepínač (`Aux Heater Hot Water Only`) řešící chybu vestavěné dezinfekce (`G01..G04`) na desce PC8002 — vyžaduje `R12 = 0 (Not used)`, při sepnutí relé `[Output] (9) Aux Electric Heater` (`O09`) přepne `Operating Mode` na `Hot Water` a po vypnutí bezpečně vrátí předchozí režim (viz [Hlídání režimu pro elektrokotel](#hlídání-režimu-pro-elektrokotel-obejití-chyby-dezinfekce)).
- **Bezpečná koexistence s fyzickým LCD**: Vestavěný 10sekundový watchdog ticha nástěnného panelu, úvodní synchronizace `Flag 128`, 5sekundový zámek zápisu a počítadlo `Daily EEPROM Writes`.

> [!WARNING]
> **Limit životnosti EEPROM (~10 zápisů/den na parametr):** Deska PC8002 ukládá každou změnu nastavení přímo do paměti EEPROM s omezeným počtem přepisů. Nikdy nevytvářejte rychlé automatizace, které průběžně mění žádané teploty — používejte časové plány, hysterezi nebo vestavěnou adaptivní pokojovou regulaci.

![Uživatelské rozhraní Home Assistant](assets/HA_screen.png)

---

## Instalace

### Příprava hardwaru
Připojte galvanicky oddělený USB-RS485 převodník (`A`, `B`, `G`) ke svorkovnici nástěnného LCD ovladače (volitelný kolébkový vypínač na vodiči `V` umožňuje pohodlné přepínání mezi fyzickým LCD a řízením z HA). Fotografie zapojení a detaily najdete v [Průvodci hardwarem a zapojením](doc/HARDWARE_AND_SETUP.cz.md).

### Instalace přes HACS (Doporučeno)
1. V Home Assistant otevřete **HACS → Integrace → ⋮ → Vlastní repozitáře** (Custom repositories).
2. Přidejte `https://github.com/lukaskadlec/Nordline-HeatPump-N8A-Modbus` jako kategorii **Integrace** (Integration).
3. Vyhledejte **Nordline Heat Pump N8A Modbus**, klikněte na **Stáhnout** (Download) a restartujte Home Assistant.
4. Přejděte do **Nastavení → Zařízení a služby → Přidat integraci** a vyhledejte **Nordline Heat Pump N8A Modbus**.
5. Zvolte sériový port (např. `/dev/ttyUSB-TC` nebo `/dev/serial/by-id/...`), přenosovou rychlost (`9600`) a potvrďte **Odeslat**.

### Manuální instalace
Zkopírujte složku `custom_components/nordline_heatpump` do `/config/custom_components/`, restartujte Home Assistant a pokračujte kroky 4–5 výše.

### Docker (Home Assistant Container)
Zpřístupněte USB sériové převodníky bez nebezpečného režimu `privileged` v `docker-compose.yml`:

```yaml
services:
  homeassistant:
    volumes:
      - /dev:/dev
      - /run/udev:/run/udev:ro
    device_cgroup_rules:
      - 'c 188:* rmw'   # /dev/ttyUSB*
      - 'c 166:* rmw'   # /dev/ttyACM*
    group_add:
      - "20"            # dialout
```

---

## Hlídání režimu pro elektrokotel (obejití chyby dezinfekce)

Vestavěná funkce dezinfekce proti bakterii *Legionella* (`G01..G04`) v továrním firmwaru desky **PC8002** nefunguje sama o sobě spolehlivě: při spuštění dezinfekčního cyklu (například v režimu `Heating` nebo `Hot Water + Heating`) řídicí deska sepne relé pomocného elektrického ohřevu **`[Output] (9) Aux Electric Heater` (`O09`)** i tehdy, když je elektrokotel zakázán, aniž by spolehlivě přepla nebo udržela čistý režim ohřevu TUV (`Hot Water`), aby trojcestný ventil směroval teplo do bojleru.

Pro obejití této chyby firmwaru zapněte lokální přepínač **`Aux Heater Hot Water Only`**:

1. **Povinný předpoklad — elektrokotel musí být vypnutý (`R12 = Not used`):** Parametr **`[Temp] Heater - R12 Electric Heating Mode`** (`Reg 1202`) **musí být nastaven na `Not used` (`0`)**, aby běžný elektrický dohřev nespouštěl nechtěné přepínání režimů. Pokud je `R12` nastaveno na `Waterline` nebo `Water tank`, hlídání zůstává neaktivní (a případné aktivní přepnutí ihned vrátí zpět).
2. **Automatické přepnutí na `Hot Water`:** Kdykoli živá telemetrie hlásí `O09 = On` (a aktuální `Operating Mode` ještě není `Hot Water`), integrace přepne **`Operating Mode`** (`Reg 1012`) na **`Hot Water`**, čímž udrží trojcestný ventil směrovaný do bojleru TUV až do vypnutí `O09`, a poté automaticky vrátí původní režim zpět.
3. **Odolnost vůči restartu a ochrana EEPROM:** Původní režim se atomicky uloží do Home Assistant `.storage` ještě **před** zápisem `Hot Water` a maže se až poté, co deska PC8002 potvrdí obnovení původního režimu po Modbusu — náhlý restart ani výpadek napájení tak nikdy nenechá čerpadlo zaseknuté v režimu `Hot Water`. Obsahuje ochranu EEPROM proti rychlému cyklování a živou diagnostiku v entitě **`[System] Status - Aux Heater Mode Guard`**.

---

## Dokumentace

| Průvodce | Čeština | English | Obsah |
| :--- | :--- | :--- | :--- |
| **Hardware, zapojení a bezpečnost** | [HARDWARE_AND_SETUP.cz.md](doc/HARDWARE_AND_SETUP.cz.md) | [HARDWARE_AND_SETUP.md](doc/HARDWARE_AND_SETUP.md) | Architektura, seznam HW, OEM rebrandy, zapojení a vypínač (foto), parametry sériového portu, přehled entit, watchdog a ochrany |
| **Adaptivní pokojová regulace** | [ROOM_CONTROL.cz.md](doc/ROOM_CONTROL.cz.md) | [ROOM_CONTROL.md](doc/ROOM_CONTROL.md) | Princip 6h diskrétní `I`-regulace, vzorec, postup nastavení, vestavěné entity |
| **Průvodce parametry a senzory** | [PARAMETERS_GUIDE.cz.md](PARAMETERS_GUIDE.cz.md) | [PARAMETERS_GUIDE.md](PARAMETERS_GUIDE.md) | Srozumitelný popis každého prvku, živého senzoru (zdravé rozsahy), registru, relé i chybového kódu |
| **Specifika firmwaru PC8002** | [FIRMWARE_QUIRKS.cz.md](doc/FIRMWARE_QUIRKS.cz.md) | [FIRMWARE_QUIRKS.md](doc/FIRMWARE_QUIRKS.md) | Reverzně analyzované zásahy měniče, pevné stavy/PID/ochrany EEV, odmrazování, omezení `R17..R22`, eskalace 3+ chyb |
| **Mapa registrů (270 reg.)** | [heatpump_configuration_registers.cz.txt](heatpump_configuration_registers.cz.txt) | [heatpump_configuration_registers.txt](heatpump_configuration_registers.txt) | Kompletní technická tabulka registrů, měřítka, rozsahy a matice eskalace chyb |
| **Specifikace protokolu RS-485** | [heatpump_rs485_protocol_spec.cz.txt](heatpump_rs485_protocol_spec.cz.txt) | [heatpump_rs485_protocol_spec.txt](heatpump_rs485_protocol_spec.txt) | Struktura rámců Modbus RTU, CRC, synchronizace Flag 128, stavové automaty, surové hex příklady |
| **OEM PDF manuály** | [`doc/`](doc/) | [`doc/`](doc/) | [`Nordline_N8A_Manual.pdf`](doc/Nordline_N8A_Manual.pdf), [`IAW2-0620_1.pdf`](doc/IAW2-0620_1.pdf), [`econset.pdf`](doc/econset.pdf), [`AutomaticHeating.pdf`](doc/AutomaticHeating.pdf), [`EvoHwat_h8a.pdf`](doc/EvoHwat_h8a.pdf) |
