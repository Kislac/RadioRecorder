# RadioRecorder mechanikai alkatrészjegyzék (rev. A, tervezési adatok)

A raszter itt a 2,54 mm-es breadboard osztása. A felhasználó által megadott távolságok
nem helyettesítik a konkrét alkatrész tolómérős mérését és a lábak folytonossági
ellenőrzését. Az alábbi értékek **furatközéppontok**, hacsak a sor másként nem jelzi.
A Cherry Blossom tervében lévő foglalat vagy szitakontúr önmagában nem igazolja,
hogy a megvett modult mechanikailag és elektromosan be lehet ültetni.

| Alkatrész | Fizikai adat / raszter | Forrás és ellenőrzendő részlet |
| --- | --- | --- |
| H1–H4 szerelőfuratok | A 100 × 75 mm-es PCB-n nem galvanizált **Ø3,2 mm** M3-furatok; középpontok (97; 24,5), (115; 25), (25; 90,8), (116; 91) mm | A bal felső sarokban az ESP foglal helyet, ezért H1 a felső él mentén beljebb került. A `Mechanical:MountingHole` szimbólumok a meglévő `MountingHole_3.2mm_M3` footprintökhöz kapcsolódnak. Az NPTH padoknak nincs elektromos hálójuk. A csavarfej, alátét, távtartó és ház tényleges helyigényét ellenőrizni kell. |
| ESP32-S3 CAM fejlesztőpanel | 2 x 20 láb, soronként 2,54 mm; a két sor távolsága a felhasználó szerint és a STEP-ben is **10 raszter = 25,4 mm**. A STEP paneltestének kontúrja **28,2 x 51,26 mm**; az antenna a felső végén kb. 6 mm-rel túlnyúlik. | A [panel rajza](ESP32-S3-N16R8%20CAM%20%E2%80%93%20Pinout%20Documentation.md) a feliratok sorrendjét adja, nem a tényleges lábak folytonossági megfeleltetését. A Freenove STEP OV2640-es kamerát tartalmaz, a saját panel OV5640-es: a kamera és a 4 mm-es, ideiglenes beültetési magasság eltérhet. Beültetés előtt mérni kell a tényleges panelt, a tüskék átmérőjét, az USB és az antenna helyét, és az antenna alatti rézmentes területet meg kell tervezni. |
| R1–R4, köztük a TX 470 ohm és az ADC 10 kohm-ok | Lyukon keresztüli (THT), felhasználói becslés szerint **12,70 mm** lábtávolság (5 raszter) | Projekt-footprint, szemléltető KiCad DIN0309 STEP-modellel (9 × 3,2 mm test, 12,70 mm lábtávolság); a testkontúr ehhez igazodik. Az ellenállások tényleges testhosszát, lábátmérőjét, hajlítási ráhagyását és szükséges furatát meg kell mérni. |
| C1 100 nF, C2 4,7 nF kerámia | A felhasználó által megadott **5,08 mm** lábtávolság (2 raszter) | Projekt-footprint; szemléltető, Ø5 mm-es KiCad kerámia STEP 5,00 mm-es modell-osztással. A pontos kerámiatest-méret és lábátmérő még ellenőrizendő. Nem polarizált. |
| [C3 Panasonic ECEA1EN220XI](https://industrial.panasonic.com/ww/products/pt/aluminum-cap-lead/models/ECEA1EN220XI), bipoláris 22 uF / 25 V | **2,50 mm** lábtávolság, **Ø5 × 11 mm** test | A nem polarizált projekt-footprint furatai a gyártói osztásúak, a F.Fab kontúr Ø5 mm, nincs `+` jelölés. A KiCad szemléltető STEP-je Ø5 × 11 mm-es, de **2,00 mm-es modelltű-osztású**: a modell lábai 0,25 mm-rel eltérnek a padoktól; furatgyártáshoz a footprint mérvadó, a modell nem azonos a Panasonic gyári modelljével. A lábátmérőt, beültetést és tűréseket valódi alkatrésszel ellenőrizni kell. A rádióoldali 22 uF elektromosan még csak mérésre váró jelölt, 1-es padja továbbra sem rádiókontaktus. |
| RX T1 és TX T2, megvett EI14 600:600 ohm transzformátorok | Négy 0,5 x 0,5 mm-es tű. A felhasználó új tolómérős adata a legtávolabbi **külső élek** között 7,7 x 11,3 mm; ebből a négy tű **középponttávolsága 7,2 x 10,8 mm**, nem a korábbi 10,16 x 12,70 mm-es raszterbecslés. | A megadott STEP **öt tűs**, a négy szélső tűje is más helyen van, ezért kizárólag a test szemléltetése, nem a négylábú alkatrész pontos 3D modellje. A felhasználó megerősítette, hogy az 1–2 és 3–4 padok külön tekercspárok; az A/B oldal felcserélhető, a páron belüli lábak nem keverhetők. A 600 ohm névleges AC impedancia, nem DC ellenállás; a rádióoldalt ne közösítsd ESP GND-vel. |
| INMP441-M helyi mikrofon | Hat láb **2x3** elrendezésben; a két sor **7,62 mm**, soron belül **2,54 mm**. A STEP modell kerek panelje 14,3 mm átmérőjű, a két füllel kb. 15,07 mm széles. | A felhasználó a saját modulján 7,62 mm-es sorközt mért; a megadott STEP modell furatközéppontjai is ezt és a 2,54 mm-es osztást adják. A saját, mikrofonlapkával kifelé szerelt modul alkatrészoldali nézetében a felső sor balról GND, VDD, SD, az alsó L/R, WS, SCK; a footprint ezt a tényleges bekötést követi. A megadott PDF a MEMS lapka, nem a hordozómodul adatlapja. A 3D modell tűmagasságát, furatok tűrését és az akusztikus nyílás szabad útját beültetés előtt ellenőrizni kell. |
| Két darab TRRS breakout (RX és TX) | A [fotón](wiring/2026-12-19_09h12_10.png) feliratozott panel **18,4 x 12,6 mm**; egy oldalán négy érintkező felülről: `SLEEVE`, `RING2`, `RING1`, `TIP`. A megadott STEP paneljének határa **17,75 x 12,75 mm**, a négy furatközéppont 2,54 mm-es osztású; a STEP eredeti koordinátáiban `x=+7,566 mm`, elforgatva a bal oldalra kerülnek. | A KiCad J2/J3 padjai a STEP szerinti, elforgatott `x=-7,566 mm`, `y=-3,858/-1,318/1,222/3,762 mm` helyen vannak; a modell 2 mm-es ideiglenes magasságban áll. A jack nyílása a nyákkal párhuzamos; a mostani 180°-os elforgatással az alsó nyákél felé néz. A fotó és a STEP panelmérete eltér, a modell nem feliratozott: a tényleges panel pin-sorának szélhez viszonyított helye, tüskéje, dugóhelyigénye és a kábel rádióérintkező-kiosztása **nem igazolt**. A breakout sleeve-je nem ESP GND. |
| Két MAX98357A modul | Helyi és rádiós I2S vezérlés külön; a hét bemeneti felirat sorrendje a [GPIO-térképen](device-gpio-map.md) | Pontos modulméret, furatkiosztás, SPK+/- kimeneti hely és hangszóró/trafo csatlakozás még mérendő. Az eddigi egy 1x7 foglalat csak a bemeneteket ábrázolja, nem a teljes modult. `SPK-` nem GND. |
| Külső OLED, DS3231 RTC, ROT-1AB enkóder | Az OLED U5 és az enkóder U7 nem a PCB része: J6 XH-4 és J8 XH-5 kábelen csatlakoznak. J6 kijelzőoldali sorrendje VCC/GND/SCK/SDA; J8 sorrendje 1 CLK, 2 DT, 3 SW, 4 ESP 3V3, 5 ESP GND. Az RTC 1×6 tüskesora 2,54 mm-es; J8 gyári KiCad JST-XH footprintje **2,50 mm** osztású, Ø0,95 mm furatokkal. Funkcionális bekötés a [GPIO-térképen](device-gpio-map.md). | A korábbi OLED STEP GND/VCC felirata nem használható a kábelhez. Az RTC **elemtartó felől, tűsor balra, felülről: GND/VCC/SDA/SCL/SQW/32K**, az utolsó két tű nem kap hálózati funkciót. U6 most **fektetve**, az elemtartóval a hordozónyáktól kifelé kerül be; az eredeti, hajlított lábú STEP megmarad, mellette külön egyenes lábú modell van. A modell helyi koordinátáiban a hat láb `x=-18,03`, `y=-6,35…+6,35 mm`, a három távtartófurat `(-11,6; -9)`, `(-11,6; +9) mm`, `(14,9; +9) mm`, a modell szerinti Ø2,0 mm-es NPTH furattal; U6 a hordozónyákon `(105; 50) mm`-re került. A 6,5 mm-es modellmagasság és a hozzá illő távtartó, csavarátmérő, tűhossz és az elemtartó helyigénye **csak tervezési kiindulás**: a saját modullal mérni kell. Az Ø2,0 mm-es modulfurat nem garantálja az M2-es csavar szerelési hézagát. J8 a `(86; 27) mm`-es helyre került; a végleges kábelkivezetést a házzal és a kijelző melletti enkóderrel együtt kell megtervezni. A JST-XH STEP nem igazolja a megvett dugó illeszkedését: a két kábelvég 1-es lábának helyét és a 2,50/2,54 mm-es különbséget mérni kell. |
| Külső 4 ohm / 3 W hangszóró | LS1 csak rajzi szimbólum; közvetlen bekötés a helyi U2 MAX `SPK+` és `SPK-` csavaros kimenetére | J4 fejléc és hangszóró-footprint nincs a hordozónyákon. Egyik kivezetés sem GND; a kábel terhelhetőségét és a csavaros bekötés rögzítését ellenőrizni kell. |
| [RELC-2CH-5V](https://www.hestore.hu/prod_10035501.html) külső relémodul | J5 XH 4 pólusú, 2,50 mm osztás: 1 IN1 → GPIO10, 2 5V → USB_5V, 3 GND → ESP GND, 4 IN2 → GPIO12 | A modul maga és a COM/NO/NC érintkezők **nincsenek a hordozónyákon**. Az aktív LOW relé 5 V-os tápja fizikai vizsgálatot igényel. Az IN2-t a firmware még nem kezeli. GPIO12 kamera-láb is lehet; az ESP 3,3 V-os HIGH szintjének kikapcsoló hatása, a bekapcsolás/reset alatti mindkét csatorna és a táp visszatáplálásának hiánya rádiótól leválasztott fizikai mérést igényel. A relét csak felügyelt, rádiótól lecsatlakoztatott méréshez helyezd feszültség alá. |
| J6 OLED-kábel, J7 alternatív 5 V bemenet és J8 enkóderkábel | J6 XH-4: 1 VCC/3V3, 2 GND, 3 SCK/SCL, 4 SDA. J7 [XH-2A](https://www.hestore.hu/prod_10041646.html), 2 pólusú: 1 szabályozott +5 V (`USB_5V`), 2 ESP GND. J8 XH-5: 1 CLK, 2 DT, 3 SW, 4 3V3, 5 GND. | A belinkelt XH-2A 2,50 mm-es, 3 A-es; a KiCad `Connector_JST` 2/4/5 pólusú **JST-XH** footprintje és STEP-modellje rendelkezésre áll, a furatok Ø1,00/0,95 mm-esek. A Hestore XH fizikai illeszkedése és reteszelése a JST modellhez nem igazolt. USB és külső 5 V **nem** csatlakozhat egyszerre (nincs tápválasztás, polaritásvédelem vagy visszatáplálás-gátlás). A csúcsáramot ellenőrizni kell. |
| JP1/JP2 programozói átkötések | Két külön, szabványos 1×3 / 2,54 mm-es furatos fejléc a korábbi J1 helyett; JP1 1 GPIO17, 2 J3 SLEEVE; JP2 1 GPIO16, 2 J2 RING1; mindkét 3-as pad bekötetlen | Az átkötő 1–2 állásban összeköt, 2–3 állásban csak a rádióoldali 2-es tüskét kapcsolja a bekötetlen parkolóhoz, az ESP UART leválik. Hangüzem előtt mindkettőt parkolni vagy eltávolítani kell. A részleges nyáknyomvonalak nem igazolják a teljes bekötést; a konkrét fejléc és átkötő mechanikája külön ellenőrzendő. |

## Hangút és felülvizsgálati határ

- A GPIO1 ADC-előfeszítő kör a felhasználó szerint a 600 ohmos trafóval **működő valós bekötés**; a Cherry `ADC TEST ONLY` címke és az RX trafó nélküli rajz ennek nem felel meg. Az ADC nyugalmi pontja kb. 1,65 V. A tényleges trafóláb-párok és a rádióhoz menő csatlakozás külön ellenőrzendők; működő ADC-ből nem következik jóváhagyott rádióoldali bekötés.
- RX tervezési kapcsolat: rádió oldali 2,5 mm SPK tip -> külön soros, megfelelően méretezett DC-blokkoló C3 -> T1 egyik **kimért** teljes tekercse -> ugyanazon SPK sleeve; a másik tekercs -> ADC C1 (100 nF), 10 kohm soros ellenállás, 10 kohm / 10 kohm előfeszítés és 4,7 nF szűrő -> GPIO1, visszavezetés kizárólag ESP GND-re. A C3 értéke és a rádió szintje még nem igazolt.
- TX tervezési kapcsolat: a külön rádiós MAX `SPK+` -> 470 ohm -> T2 egyik **kimért** teljes tekercse -> ugyanazon MAX `SPK-`. A másik tekercs és a MIC-bias/leválasztás a [TX próbajegyzet](functional-hardware.md#leválasztott-rádiós-hangutak---tervezési-rajzok-nem-kész-bekötés) szerint mérendő; nincs jóváhagyott közvetlen rádió-MIC kapcsolat. A PTT-relé COM/NO külön áramkör.
- A két TRRS breakoutot RX és TX helynek szánjuk; a `TIP/RING1/RING2/SLEEVE` -> konkrét 2,5/3,5 mm rádióérintkező és a közös PTT-viselkedés megfeleltetése **nem igazolt**. A sleeve nem köthető **állandóan** ESP GND-re: az IN2 külső, alaphelyzetben nyitott reléje csak programozáskor zárhat. Az IN1/PTT és IN2 egyidejű zárását külön meg kell akadályozni; a levehető UART-vezetékeket hangpróba előtt húzd le.

Gyártás előtt: minden beültetendő modulról méretezett, felülnézeti fotó vagy
adatlap, pin-1 jelölés, furatátmérő és panelmagasság kell; T1/T2 tekercspárok
folytonosságmérése; a TRRS-kábel érintkezőinek kimérése a rádiótól lecsatlakoztatva.
Addig a Cherry kapcsolási rajz és a mechanikai helyek csak ellenőrzendő prototípusok,
nyákútvonalat vagy gyártási Gerbert nem szabad véglegesnek tekinteni.

A házméret és a kezelőpanel-kiosztás későbbi feladat. A jelenlegi elhelyezésen
az ESP U1 270°-kal elfordítva a **bal** nyákél felé néző két USB-aljzattal
szerepel: a csatlakozók rajzi kontúrja kb. 1,5 mm-re van a laptól. A korábbi
90°-os állásban valójában az antenna nézett kifelé, az USB befelé. Az antenna
most a panel belsejében van; alatta a `B.Cu` rézkitöltés és a sávok számára
tiltott, `(72,3; 23)`–`(83,2; 53)` mm-es terület van. A tényleges modul
antennája körüli szükséges szabad teret és az USB-dugók behelyezhetőségét
fizikailag ellenőrizni kell;
J2/J3 180°-kal elfordítva az **alsó** él felé néznek, a trafóik mellett.
Az RTC fektetve, 90°-kal elfordítva a jobb oldalon `(105; 50)` mm-nél
van; az XH enkódercsatlakozó `(86; 27)` mm-nél, az OLED csatlakozó a bal
oldalon. A **100 × 75 mm-es** lapon az U2 MAX modul 180°-kal elfordult:
az SPK+ és SPK− kapcsok az alsó nyákél felé állnak. A 0,4 mm széles sávok
kizárólag a `B.Cu` rétegen futnak, via nélkül. Ugyanitt egy kitöltött
`ESP_GND` zóna van, 0,5 mm-es hézaggal, eltávolított bekötetlen
rézszigetekkel és az antenna alatti tiltással. A rádióoldali hanghálók
és a MAX `SPK−` pontjai nincsenek a zónára kötve. A maradék kapcsolatokat
a forrasztási oldalra tervezett szigetelt huzalok zárják.
A felül is látható furatos padok ellenére az
egyoldalas, házilag nem galvanizált panelnél a forraszthatóságot és a
tényleges kapcsolatokat az alsó oldalon kell ellenőrizni.

A KiCad terv jelenlegi állapota: a korábbi 0805 passzív alkatrészek helyett ideiglenes
12,70 mm-es THT ellenállás-, 5,08 mm-es THT kerámia- és 2,50 mm-es bipoláris kondenzátor-footprintek vannak;
a két TRRS breakout hangérintkezőinek hálói a felhasználó által
visszaigazolt TRS-kiosztást követik; J2 RING1 a `RADIO_TX_DATA`
pad-háló, de csak a hárompines JP2 fejléc 1–2 állású átkötőjével jut a GPIO16-ra.
J3 TIP továbbra is nyitott. Az IN1/PTT és IN2/adat-GND külső
COM–NO érintkezői csak rajzi kapcsolók; a nyákon nem jelentek meg.
A két trafó a mért négyfuratos geometriát kapta; a felhasználó
visszaigazolta, hogy az 1–2 és a 3–4 két külön tekercspár. Az A/B
oldalak 1:1 trafóként felcserélhetők, de az egyes pár lábai nem.
A mikrofon 2x3-as footprintje a mért sorközt és a saját, a modellhez képest
fordítva beforrasztott tüskesorú modul alkatrészoldali lábkiosztását követi;
a STEP modell a mikrofonlapkával felfelé és a hosszú tüskékkel lefelé,
4 mm-rel a hordozónyák fölé kerül.
A helyi MAX hangszóró-kimenete az LS1 csak rajzi hangszóróhoz tartozik;
az LS1 fizikai vezetékei közvetlenül a MAX modul csavaros kimenetére kerülnek;
a rádióoldali TRRS hangérintkezők a rajzon a leválasztott trafókra
csatlakoznak; ez a MIC-bias és rádióoldali terhelés mérését nem helyettesíti.
Az ESP, MAX, mikrofon, RTC, trafó és a két TRRS modul padjai
F.SilkS feliratot kaptak a saját nézet szerinti kiosztással. A külső OLED
J6 kábele a valós modul VCC/GND sorrendjét követi a korábbi STEP hibás
felirata helyett; a trafón
az A/B felirat csak a **nem ellenőrzött logikai** tekercskiosztás neve.

## 3D huzalátkötések

A jelenlegi prototípus átkötéseit az alsó oldalon kell forrasztani.
A KiCad csak a két furat közé valóban beépített huzallal egyező
folytonosságot mutat. A huzalokat a modulok előtt szereld, alul forraszd,
és az alkatrészoldalon vágd a nyák síkjába (`tail: 0`): egyes furatok
szándékosan az alkatrész-kontúron belül vannak. Csak ezek a konkrét
furat–alkatrész párok kaptak KiCad DRC-kivételt; a többi furat- és
réztávolság-ellenőrzés aktív. A [vágási listából](../hardware/RadioRecorder.wires.json)
huzalonként olvasható ki a vágási hossz és az alsó felülettől mért
középvonal-magasság. A középvonal vízszintes, függőleges és 45°-os
szakaszokból áll; a STEP ezek fordulóit lekerekíti. A legmélyebb huzal
külső felülete 15,0 mm-re ér a panel alá; a házban kiindulásként legalább
17 mm szabad helyet hagyj,
majd ellenőrizd a ténylegesen beültetett huzalokkal. A geometriai
ellenőrzés legfeljebb 2 mm-re kiálló alsó alkatrészlábakkal számolt.
Ellenőrizd a forrasztások helyigényét, valamint mérd át a tápág
folytonosságát és terhelés alatti feszültségesését.

1. A kapcsolási rajzon helyezz el egy `WIRE_BRIDGE` szimbólumot. A nyákon
   rendelj hozzá egy elölnézetben álló, két azonos számú furatos padból álló
   footprintet (KiCad 10: *Duplicate pad numbers are jumpers*). A két
   rövid rézbekötést külön kell megrajzolni a megfelelő hálózaton.
2. A PCB Editorban grafikus vonalszakaszokkal rajzolj folytonos, elágazás
   nélküli középvonalat furatközéptől furatközépig. A `Wire.Front` (`User.1`)
   az alkatrészoldal, a `Wire.Back` (`User.2`) az alsó oldal; a rétegek
   átnevezhetők a *Board Editor Layers* alatt. Keresztezésnél az útvonalak
   ne osztozzanak közös törésponton. Ezek a rétegek nem gyártandó rézrétegek.
3. Mentsd a lapot. Ha telepítve van a helyi bővítmény, válaszd a PCB Editor
   **Tools → External Plugins → RadioRecorder Wire Bridges** menüpontját.
   Másik gépen ehhez hozz létre egy `radiorecorder_wire_bridges.py` fájlt
   a KiCad felhasználói `scripting/plugins` mappájában (Windows alatt
   alapértelmezésben `Dokumentumok\KiCad\10.0\scripting\plugins`). A
   tartalma legyen az alábbi, a saját tárolód útvonalával:

   ```python
   import sys

   scripts = r"C:\03_Offwork\Projects\RadioRecorder\scripts"
   if scripts not in sys.path:
       sys.path.insert(0, scripts)

   from kicad_wire_gui import WireBridgeAction

   WireBridgeAction().register()
   ```

   A telepítés után indítsd újra a KiCadet. Bővítmény nélkül a PCB Editor
   **Tools → Scripting Console** ablakából is indítható:

   ```python
   import sys; sys.path.insert(0, r"C:\03_Offwork\Projects\RadioRecorder\scripts"); import kicad_wire_gui; kicad_wire_gui.show()
   ```

   Ha a konzolban már betöltötted a modult, szkriptfrissítés után nem kell
   újraindítani a KiCadet: `import importlib; importlib.reload(kicad_wire_gui); kicad_wire_gui.show()`.

4. A GUI a két `Wire` rétegről felismeri a huzalokat. Állítsd be a
   rézátmérőt, a szigetelés **egyoldali falvastagságát**, a magasságot,
   a hajlítási sugarat és a forrasztási vég hosszát. A hajlítási
   átmérő a sugár kétszerese. A szigeteléshez használhatod a színválasztót
   vagy a **Presets** listát. Nyomj **Generate STEP**-et, majd a 3D
   nézetben használd a **Reload Board** műveletet. Nem kell bezárni a
   PCB Editort; ha vannak nem mentett változások, ments, és nyisd meg
   újra a generátort.

A rézmag mindig rézszínű. A színes köpeny a két lehajlás között fut;
a lehajlások, furatok és a forrasztási végek csupaszok. A külső
átmérő a rézátmérő és a falvastagság kétszeresének összege.
A [huzalkonfiguráció](../hardware/RadioRecorder.wires.json) generáláskor
menti a `length_mm` és `effective_height_mm` értékeket, amelyek a GUI
következő megnyitásakor újragenerálás nélkül láthatók. Ha változik a rajz
vagy a beállítás, generálj újra vágás előtt.

Parancssorból, **bezárt** PCB Editor mellett:

   ```powershell
   & "$env:LOCALAPPDATA\Programs\KiCad\10.0\bin\python.exe" scripts\generate_kicad_wires.py hardware\RadioRecorder.kicad_pcb --apply
   ```

A `--apply` elhagyása csak ellenőriz és kiírja a méreteket. A CLI a
konfiguráció `ref` és `side` (`front` vagy `back`) mezőit használja.
Opcionális mezők: `diameter` (0,8 mm réz), `insulation` (0,2 mm fal;
0 esetén csupasz), `height` (2,5 mm a panel felületétől a középvonalig),
`bend_radius` (1,2 mm), `tail` (1,0 mm az ellenkező oldalra kilógó vég,
0 az ellenkező felülettel síkban végződő huzalhoz)
és `color` (`#E69F00`). A STEP a `hardware/3d_models/wire_bridges`
mappába kerül; külön CAD-program nem szükséges.

Azonos oldalon a generátor először a kért magasságon, a lekerekített
3D nyomvonalak és a külső huzalátmérők alapján ellenőrzi a távolságot.
Ha nincs meg a 0,4 mm-es ráhagyás, szükség szerint megemeli a
konfigurációban későbbi huzal teljes vízszintes szakaszát.
Ha a furatoknál vagy a másik oldalra
kilógó végeknél továbbra is ütközés lenne, a szkript hibát jelez.
Alkatrész- és házütközést nem ellenőriz: azt külön kell ellenőrizni.
A kiírt vágási hossz a kerekített hajlításokkal és a forrasztási végekkel
együtt értendő, szerelési ráhagyás nélkül.