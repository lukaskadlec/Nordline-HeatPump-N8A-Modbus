**Languages / Jazyky:** [Čeština](ROOM_CONTROL.cz.md) | [English](ROOM_CONTROL.md) &nbsp;•&nbsp; [← Zpět na README](../README.cz.md)

---

# Adaptivní pokojová regulace teploty (diskrétní `I`-regulace, 6h klouzavý průměr)

Integrace obsahuje plně vestavěný **adaptivní regulátor pokojové teploty (diskrétní integrační `I`-regulátor)** bez nutnosti ručních YAML automatizací či pomocných skriptů, navržený s ohledem na ochranu paměti EEPROM desky PC8002 (nejvýše **2 zápisy denně**, a **0 zápisů**, pokud se zaokrouhlená hodnota nezmění).

## Jak regulace funguje

1. **6hodinový časově vážený klouzavý průměr**: Regulátor průběžně sleduje vybrané vnitřní čidlo teploty v Home Assistant (při startu načte posledních 6 hodin historie z Home Assistant Recorderu / REST API) a počítá časově vážený 6hodinový průměr (`[Room] Temp - Indoor 6h Average`). Krátkodobé výpadky čidla (`unavailable` / `unknown`) jsou automaticky vynechány.
2. **Diskrétní integrační (`I`) krok 2× denně**: Dvakrát denně – v časech `[Room] Schedule - Adjust Time 1` (`01:00`) a `[Room] Schedule - Adjust Time 2` (`13:00`) – porovná regulátor `Room Target Setpoint` se 6hodinovým průměrem a přičte krok úměrný odchylce přímo k **aktuálně nastavenému `Heating Setpoint`** (registr `1192`, krok `0.5 °C`):

$$T_{\text{heating,new}} = \text{clamp}\!\Big(\text{round}_{0.5}\big(T_{\text{heating,current}} + I \cdot (T_{\text{room,target}} - \overline{T}_{\text{room,6h}})\big),\ R_{08},\ R_{09}\Big)$$

3. **Proč diskrétní `I`-regulace a nulová trvalá odchylka**: Protože každé vyhodnocení navazuje na předchozí `T_heating_current` místo pevné základny, chová se regulátor jako diskrétní **integrační (`I`)** smyčka. Vzhledem k tomu, že deska PC8002 nemá vestavěnou ekvitermní křivku, která by v mrazech zvyšovala teplotu nízkoteplotní topné vody (viz `R17..R22` v [Specifika firmwaru PC8002](FIRMWARE_QUIRKS.cz.md#6-regulace-podle-zpátečky-water---inlet-spínání-el-dohřevu-a-chování-r17r22-r01r22)), dokáže se tato regulace plynule přizpůsobit podzimnímu (`+10 °C`) i mrazivému zimnímu (`-10 °C`) provozu bez trvalé regulační odchylky. Při dosažení `T_room_6h == Room Target Setpoint` je krok `0.0 °C` a nedojde k **žádnému zápisu do EEPROM**.
4. **Bezpečnostní podmínky**: Vyhodnocení je bezpečně přeskočeno (s důvodem zobrazeným v `[Room] Status - Room Control Status`), pokud je aktivní fyzický LCD ovladač, `Operating Mode` není `Heating` ani `Hot Water + Heating`, `Power State` i `Timer 1 (ON) Enable` jsou vypnuté, neproběhla úvodní synchronizace `Flag 128` nebo chybí platný 6hodinový průměr z pokojového čidla.

## Co je potřeba nastavit (postup pro uživatele)

Veškerá nastavení pokojového regulátoru jsou uložena lokálně v Home Assistant (**nulové opotřebení EEPROM** při jejich ladění):

1. **Vyberte pokojové čidlo**: Nastavte **`[Room] Sensor - Indoor Temp Entity`** na entitu vašeho vnitřního teploměru v Home Assistant *(nebo přes **Nastavení → Zařízení a služby → Nordline Heat Pump → Configure**)*.
2. **Nastavte cílovou teplotu v místnosti**: Zadejte požadovanou teplotu do **`Room Target Setpoint`** (výchozí `21.5 °C`).
3. **Upravte zesílení kroku (`I / Step`)** *(volitelně, výchozí `1.0`)*: Hodnota **`[Room] Control - Integral Gain (I / Step)`** určuje změnu teploty topné vody ve `°C` na `1.0 °C` odchylky v místnosti. Výchozí `1.0` je bezpečný základ; pro akumulační podlahové vytápění lze zvolit `0.5–0.8` (zamezí pomalému překmitu), pro rychlejší radiátory `1.2–2.0`.
4. **Nastavte dva denní časy vyhodnocení** *(volitelně, výchozí `01:00` a `13:00`)*: Dle potřeby upravte **`[Room] Schedule - Adjust Time 1`** a **`[Room] Schedule - Adjust Time 2`**.
5. **Zkontrolujte limity vody a LCD ovladač**: Ověřte, že `[Temp] Limit - R08 Min Heating Setpoint` (`Reg 1198`) a `[Temp] Limit - R09 Max Heating Setpoint` (`Reg 1199`) pokrývají požadovaný rozsah topné vody a že je fyzický LCD panel vypnutý, aby měl emulátor povolen zápis do `Reg 1192`.
6. **Zapněte regulaci**: Přepněte **`Room Temp Control Enable`** na **`ON`**. Výsledek příštího kroku lze kdykoliv předem zkontrolovat v atributu `preview_heating_setpoint` u senzoru `[Room] Temp - Indoor 6h Average`.

## Vestavěné entity

| Název entity | Typ | Výchozí | Popis |
|:---|:---|:---|:---|
| `Room Temp Control Enable` | `switch` | `OFF` | Hlavní vypínač automatické úpravy `Heating Setpoint` 2× denně |
| `Room Target Setpoint` | `number` | `21.5 °C` | Požadovaná pokojová teplota (`15.0–28.0 °C`, krok `0.1 °C`) |
| `[Room] Sensor - Indoor Temp Entity` | `select` | `None` | Výběr entity pokojového teploměru z Home Assistant (lze nastavit i přes tlačítko **Configure** u integrace) |
| `[Room] Control - Integral Gain (I / Step)` | `number` | `1.0` | Diskrétní integrační zesílení kroku `I` (změna teploty vody ve `°C` na `1.0 °C` odchylky v místnosti; `0.1–10.0`) |
| `[Room] Schedule - Adjust Time 1` | `time` | `01:00` | Čas 1. denního vyhodnocení |
| `[Room] Schedule - Adjust Time 2` | `time` | `13:00` | Čas 2. denního vyhodnocení |
| `[Room] Temp - Indoor 6h Average` | `sensor` | — | Živý 6hodinový časově vážený průměr (`°C`) + atribut `preview_heating_setpoint` |
| `[Room] Status - Room Control Status` | `sensor` | — | Diagnostický přehled poslední úpravy nebo důvodu přeskočení |
