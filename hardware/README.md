# RadioRecorder KiCad prototípus (rev. A)

Nyisd meg a `RadioRecorder.kicad_pro` fájlt KiCad 10-ben, majd a Schematic Editor
ikonnal a kapcsolási rajzot, a PCB Editor ikonnal a nyák-előnézetet.
A helyi `sym-lib-table` és `RadioRecorder.kicad_sym`
könyvtár a rajzzal együtt szükséges; nem kell külön szimbólumcsomagot telepíteni.
A rajz újragenerálása:
`python scripts/generate_kicad_schematic.py` a tároló gyökeréből
(vagy a telepített PlatformIO Python megfelelő útvonalával). A generátor
felülírja a kapcsolási rajzot és a szimbólumkönyvtárat: KiCadben végzett későbbi
kézi módosítás esetén ne futtasd, és ne szerkeszd ugyanazt a nyitott rajzot
egyszerre külső programból.

Ez **elektromos prototípus-rajz és elhelyezési előnézet**, nem gyártási terv.
A rajzon az RX J2 → C3 → T1 → C1 (100 nF) → R1 (10 kΩ) és a
TX U3 → R4 (470 Ω) → T2 → J3 szakaszok látható vezetékkel
vannak összekötve; az előfeszítő R2/R3 és a C2 szűrő a
`ADC_GPIO1` nevű hálóhoz csatlakozik. Az azonos nevű címkék azonos
elektromos hálót jelentenek. A feliratos keretek az ESP, a helyi hang,
a rádiós TX/RX, a mikrofon, az I2C-modulok, a kezelőszervek, a relé és
a rádiós csatlakozók funkcionális csoportjai; a keret önmagában nem
elektromos kapcsolat. U1 a két 20 lábas fejléccel
reprezentált kész ESP32-S3 CAM panel: az SD és az USB/UART0 a modulon található.
A MAX-ok, a mikrofon, az OLED, az RTC és az enkóder kivételével a modulok
szimbóluma **funkcionális**, lábszáma rajzi sorszám, nem hitelesített fizikai
padkiosztás.
A THT ellenállások és kondenzátorok értékei
szerepelnek, de mechanikai méretük/furatuk még mérendő.

Az U1 ESP32-S3 CAM, az U2/U3 MAX98357A modulok és az U4 INMP441-M mikrofon
külön projektbeli footprintöt és STEP-modellt kaptak. Az ESP kapcsolási
szimbólumának bal és jobb oldalán a két fizikai 20 lábas sor felülről lefelé,
az antenna-felül/USB-alul nézetből követi a [pinoutot](../docs/ESP32-S3-N16R8%20CAM%20%E2%80%93%20Pinout%20Documentation.md).
A 40 furat ugyanezt a pin-sorrendet és a STEP-ben látható 25,4 mm-es sorközt követi;
az antennavég és a két USB-aljzat helyét a modell mutatja. A STEP OV2640-es
Freenove összeállítás, ezért a tényleges OV5640-es panel kamerájának mérete
és a 4 mm-es, egyelőre becsült beültetési magasság külön ellenőrzendő.
A mikrofon saját modulon mért 7,62 mm-es
kétsoros tüsketávolságát a modell is megerősíti; a ténylegesen ellenkező oldalra
forrasztott tüskesort felülről GND/VDD/SD és L/R/WS/SCK sorok követik.
A kapcsolási szimbólum két oldalán balról felülről lefelé GND/VDD/SD,
jobbról felülről lefelé L/R/WS/SCK látható; ez a két fizikai sort képezi le,
nem változtatja meg a footprintet vagy az elektromos hálókat.
A mikrofon alatti akusztikus nyílás szabad
hangútját és a 4 mm-es modellmagasságot a beültetett hardveren ellenőrizni kell.

Az U5 OLED csak külső, rajzi modul: a nyákon helyette J6 4 pólusú XH
csatlakozó van, 1 VCC / 2 GND / 3 SCK / 4 SDA kiosztással. Az OLED valós
tűsora kijelző felől balról **VCC/GND/SCK/SDA**; a régi OLED STEP felirata
a VCC és GND sorrendjét fordítva mutatta, ezért nem bekötési útmutató.
Az U6 RTC saját furatos footprintöt és STEP-modellt kapott.
Az RTC hat lába elemtartó felől, bal oldali
tűsorban felülről **GND/VCC/SDA/SCL/SQW/32K**, az utolsó két tű
szándékosan nyitott. Az enkóder U7 csak rajzi modul: a hordozónyákon
helyette J8 öt pólusú XH kábelcsatlakozó van, 1 CLK / 2 DT / 3 SW /
4 ESP 3V3 / 5 ESP GND sorrendben. Az enkóder tűsora a STEP szerint
CLK/DT/SW/+/GND; az RTC most fektetve, három saját Ø2,0 mm-es, nem galvanizált rögzítőfurattal
és egyenes lábú, az eredeti mellett megőrzött STEP-másolattal szerepel a nyákon;
az enkóder a kijelző mellé, kábelen kerül. Az RTC 6,5 mm-es modell-eltartása csak
tervezési érték: a tényleges távtartót, csavarilleszkedést és lábhosszt
beültetés előtt a megvett modullal ellenőrizni kell.

A `RadioRecorder.kicad_pcb` **140 × 125 mm-es, kizárólag prototípus**
lap: az alkatrészek és csatlakozók külön mozgatható kontúrokként szerepelnek; az LS1 hangszóró
csak a kapcsolási rajzon látható, footprint és J4 nyáki csatlakozó nélkül.
A négy sarokban H1–H4 jelű, M3-as csavarhoz való Ø3,2 mm-es,
nem galvanizált szerelőfurat van, 5 mm-re a lap szélétől (25/155 × 25/140 mm).
H1–H4 a kapcsolási rajzon is `Mechanical:MountingHole` szimbólumként szerepelnek,
és a már elhelyezett nyáki footprintökhöz vannak kapcsolva; a
**Kapcsolási rajz frissítése a nyákon** művelet így nem törli őket.
Ezek nem elektromos alkatrészek és nem csatlakoznak hálózathoz; a végleges
csavarfej/távtartó helyigényét és a házzal való illeszkedést még ellenőrizni kell.
A `RadioRecorder-placement-preview.svg` a nyák szerkesztő nélkül is
megnyitható, nagyítható elhelyezési nézete.
A mostani elhelyezésen az ESP két USB-portja ténylegesen kifelé, a bal
nyákél felé néz (270°-os U1); a befelé fordult antenna alatt B.Cu
réz- és sávtiltó terület van. A két 180°-kal elfordított
TRRS jack az alsó nyákél felé néz. A RX/TX alkatrészeket funkcionálisan
csoportosítottuk; az RX alkatrészek egy részét a bal alsó sarokba
helyeztük, a keretet és a szerelőfuratokat kompaktabbra vettük.
Az alsó `B.Cu` rétegen részleges, 0,4 mm széles huzalozás és
`/ESP_GND` földkitöltés van, felső rézvezeték és via nélkül. A KiCad DRC
**17 nyitott kapcsolatot** mutat. A W1 külön furatpáros huzalátkötés
és két rövid `B.Cu` szakasz zárja a GPIO16–JP2/1 UART RX kapcsolatot.
A W1 3D modellje szerkeszthető középvonalból regenerálható. A helyi KiCad
ablakban külön állítható a rézmag, a színes szigetelés és a huzal
geometriája; a generátor menti a vágási hosszt. Lásd a
[huzalátkötések munkamenetét](../docs/pcb-mechanical.md#3d-huzalátkötések).
A többi átkötés és a fizikai illeszkedés még nincs igazolva, így ez nem
kész, gyártható egyoldalas nyák.
A két TRRS breakout saját, a megadott STEP-hez igazított, 2,54 mm-es
furatsorú footprintöt és ideiglenes magasságú 3D-modellt kapott; a fotó
18,4 × 12,6 mm-es és a STEP 17,75 × 12,75 mm-es panelje nem teljesen
egyezik. Az ESP, MAX, mikrofon, RTC, trafók és TRRS-modulok
F.SilkS padfeliratokat kaptak; a trafón csak a még nem kimért logikai
A/B jelölés szerepel. A J6 OLED-csatlakozó 1-es padja négyszögletes.
Az eredeti mechanikai helyfoglalás
az RTC fektetett beültetése és az állítva szerelt modulok helyigénye, valamint a
passzívak testmérete részben **becslés**, nem gyártási adat. A korábbi
hangszóró- és relémodul-testkontúr helyett az LS1 külső hangszóró közvetlenül
az U2 helyi MAX `SPK+`/`SPK-` csavaros kimenetére csatlakozik; a nyákon
a J5 négytűs XH relévezérlő, a J6 négytűs XH külső OLED,
a J7 kéttűs XH külső táp, a J8 öttűs XH enkóderkábel és a JP1/JP2 hárompines programozói fejlécek
szerepelnek. J5 kiosztása
`IN1 / 5V / GND / IN2`; IN1 a GPIO10, IN2 a GPIO12 kivezetésre megy.
J5/J6/J7/J8 a KiCad gyári, 2,50 mm-es JST-XH footprintjét és STEP-modelljét
használják. A belinkelt XH-2A egy másik gyártó terméke; a burkolat,
reteszelés és a kábelpár tényleges illeszkedését még ellenőrizni kell.
J7 kiosztása `1 USB_5V / 2 ESP_GND`: szabályozott, helyes polaritású 5 V
külső betáplálásra szolgál. Az USB-t és a külső 5 V-ot **soha nem szabad
együtt használni**: nincs visszatáplálás-, túláram- vagy fordított
polaritás elleni külön védelem. A kiválasztott XH-2A érintkezőnként 3 A-es;
a teljes rendszer csúcsáramát még fizikai méréssel ellenőrizni kell.
Az új relémodul kétcsatornás, aktív LOW-os 5 V-os típus; az IN2-t a
firmware még nem vezérli. A fizikai modul és a COM/NO/NC érintkezők nincsenek
a nyákon. A rajzon SW1 az IN1-hez tartozó, nyitott COM–NO érintkező
J2 SLEEVE és J3 SLEEVE között (PTT); SW2 az IN2 nyitott érintkezője
J2 SLEEVE és ESP GND között (csak programozói adatföld).
JP1/JP2 az egykori J1 helyére kerülő, valódi 1×3-as nyáki
jumperfejlécek. Mindkettőn 1 = ESP UART, 2 = rádiós adatpont,
3 = bekötetlen parkoló tüske. Az átkötő 1–2 állásában
GPIO17 → J3 SLEEVE, illetve J2 RING1 → GPIO16; a 2–3 állás
nem köti össze az ESP-t a rádióval. Nincs állandó nyáki rövidzár.
SW1/SW2 továbbra is csak rajzi, nyákon kívüli érintkezők:
COM/NO csatlakozó nincs a hordozónyákon. Hangüzem előtt mindkét
átkötőt 2–3 parkoló állásba kell áthelyezni (vagy el kell távolítani).
Mindkét csatorna bekapcsolási és resetkori nyugalmi állapota,
valamint a 3,3 V-os HIGH szint hatása még ellenőrizendő.
Az U1 két 20 lábas sora a felhasználó által megadott és a STEP-ben is látható
25,4 mm-es sorközt és 2,54 mm-es soron belüli osztást követi; a STEP
paneltest 28,2 × 51,26 mm, az antennarész túlnyúlik rajta. Az R1–R4 furatai 12,70 mm-re,
a C1/C2 kerámiák furatai 5,08 mm-re vannak; a C3-hoz kiválasztott
[Panasonic ECEA1EN220XI](https://industrial.panasonic.com/ww/products/pt/aluminum-cap-lead/models/ECEA1EN220XI)
22 µF / 25 V bipoláris kondenzátor két furata 2,50 mm-es, teste Ø5 × 11 mm.
A furatátmérőt és a tényleges beültetést ellenőrizni kell. Az R1–R4 modellje 12,70 mm-es raszterű, 9 × 3,2 mm-es
szemléltető DIN0309 STEP; nem azonosítottuk a valós ellenállástesteket.
A C1/C2 kerámia STEP-je 5,00 mm-es, a furatok osztása 5,08 mm; J5/J6/J7
gyári KiCad JST-XH STEP-modellje nem a belinkelt XH-2A saját modellje.
C3 polaritásjel nélküli Ø5 × 11 mm-es
KiCad STEP-testet kapott, de annak 2,00 mm-es modelltű-osztása nem egyezik
a 2,50 mm-es alkatrész- és furatosztással; a pontos 3D-lábhelyek nem hitelesek.
T1/T2 a megadott
korábbi raszterbecslés helyett a felhasználó által kimért **7,2 × 10,8 mm-es**
négyfuratos geometriát kapta. A rajzi logikai A/B lábak hálói a nyákra
kerültek; a felhasználó visszaigazolta az 1–2 és 3–4 fizikai tekercspárt.
Az A/B oldal 1:1 trafóként felcserélhető, de a rádióoldali szintek
és terhelés továbbra is ellenőrzendők.
Az EI14 3D-modell öt tűs, a saját négytűs trafóval nem egyezik: csak
szemléltetés, a lábakat kizárólag a négypadú footprint szerint kell fúrni.
J2/J3 négy furata a STEP szerinti 2,54 mm-es
rasztert és eltolást követi, de a tényleges panelen még mérendő;
**mindegyik érintkező hálója szándékosan üres**.
Az elektromos padok 1,0 mm-es furata és 1,9 mm-es rézfelülete ideiglenes
méretezés; az XH 2/4 pólusú footprint furata 1,00/0,95 mm, a tényleges
csatlakozóval ellenőrzendő. Ellenőrizni kell a
tényleges lábátmérőket és a szigetelési közöket. Az ESP, a MAX-ok, a
mikrofon és az RTC furatos footprintöt kapott; az
R1–R4, C1–C3 projektkönyvtári, J5–J8 gyári KiCad JST-XH footprint,
még mechanikailag ellenőrzendő footprint.

Az U1/R1–R4/C1/C2 igazolt *funkcionális* csatlakozásai a KiCad netlist
alapján a padokon elnevezett hálókat kapnak; a KiCad légvonalai
(`ratsnest`) mutatják a tervezett, **még nem vezetett** kapcsolatokat.
Nincs vezetősáv, via vagy ground pour. A DRC várhatóan nyitott
kapcsolatokat jelent; ez itt a tervezési szakasz része, nem hiba
eltüntetésére váró gyártási jóváhagyás. A rajz és a nyák még nem
szinkronizálható minden modulhoz érvényes footprintekkel;
a KiCad „Update PCB from Schematic” művelet a rajzi és nyáki referenciákat,
valamint az ismert hálókat már összerendelte, de a többi helyőrző mechanikai
illeszkedését és fizikai lábkiosztását ez nem igazolja.
Az LS1 `Exclude from board` beállítása miatt a rajzi `SPK+` és `SPK-`
háló az U2 8/9 padján marad, de nem keletkezik új nyáki hangszórópad.
A rajzon jelölt két külső, szabad vezeték közvetlenül az U2 MAX
csavaros kimenetétől az LS1 hangszóróhoz megy, nem nyáki rézvezetés.
A korábban exportált `freerouting.dsn`/`.ses` J4-et tartalmazhat: az új
nyákhoz új DSN-export szükséges, a korábbi fájlokat ne importáld vissza.
Az előnézet újragenerálásához a KiCad saját Pythonjával futtasd a
`scripts/generate_kicad_board.py` fájlt; ez felülírja a nyákfájlt, tehát
kézi áthelyezések után ne futtasd. A parancs az SVG-előnézetet is frissíti.

J2 és J3 mellé a rajzon rádióoldali TRS érintkezőkiosztás került;
nem kell hozzájuk új nyáki TRRS alkatrész. A `SLEEVE`/`RING2` párokat
a dugó is rövidre zárja, és a jelenlegi nyáktervben is közös hálón vannak.
Az RX blokkban J2 `TIP` → C3 (bipoláris DC-blokkoló) → T1 1–2 rádióoldali
tekercs → J2 `SLEEVE/RING2`, majd a leválasztott 3–4 tekercs → C1
(100 nF) → R1 (10 kΩ) és R2/R3 (10 kΩ) + C2 (4,7 nF) → GPIO1.
A TX blokk jeliránya MAX U3 `SPK+` → R4 (470 Ω) → T2 1–2 → `SPK-`;
a külön 3–4 tekercs J3 `RING1` (MIC+) és `SLEEVE/RING2` (MIC−)
érintkezőire megy. A rajzon J2 és J3 mindkét közös TRS-érintkezője
azonos háló, nem ESP GND. A felhasználó a két tekercspárt és a
TRS-érintkezőket visszaigazolta; a MIC-bias, az RX terhelés és az
erősítő/trafó együttműködése továbbra is csak mérésre váró próbakapcsolás.
A 2,5 mm-es `RING1` immár külön `RADIO_TX_DATA` háló, a J3 `TIP`
(+3,3 V) továbbra is nyitott. JP1/JP2 2–3 parkoló állásban is nyitottak
normál hangüzemben; SW1 és SW2 **soha nem kapcsolhat egyszerre**, mert
GPIO17 TX az ESP GND felé záródhat. A relévezérlő firmware az IN2-t
még nem kezeli; külön fizikai reteszelés és rádió nélküli szint-,
indulási és PTT-próba nélkül a kapcsolás nem építési jóváhagyás.

Az [elektromos feltételek](../docs/device-gpio-map.md), a
[mechanikai hiányok](../docs/pcb-mechanical.md) és a
[rádióoldali biztonsági feltételek](../docs/functional-hardware.md)
érvényesek. Különösen ellenőrizendő a tényleges ESP-panel lábkiosztása,
a két TRRS kábel csatlakozási viselkedése, a relé resetkori állapota
és a MIC-bias/terhelés. A rádiót a rajz alapján ne
csatlakoztasd és ebből ne készíts gyártási fájlokat.
