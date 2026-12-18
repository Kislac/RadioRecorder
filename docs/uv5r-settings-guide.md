# Baofeng UV-5R beállítási útmutató

Ez az útmutató a RadioRecorder `/radio` oldalán megjelenő mezőket magyarázza. Az ellenőrzött írható rádióváltozat az **N5R2407BFB297**. Más UV-5R firmware értékei és viselkedése eltérhetnek; az ismeretlen, csak olvasható mezőket ne értelmezd biztosan azonos funkcióként.

A programozás nem ad rádióengedélyt. Csak az adott országban, frekvencián, üzemmóddal, készülékkel és teljesítménnyel megengedett adást használd. A LOW állás nem igazolja az UV-5R engedélymentes PMR446-megfelelőségét. A CTCSS/DCS nem titkosítás, és nem tesz egy csatornát saját használatúvá.

## Biztonságos munkamenet

1. Ellenőrizd a [programozási bekötést](radio-programming.md); a külső PTT- és hangág legyen leválasztva.
2. Olvasd ki a rádiót, és töltsd le az eredeti képet és JSON-t. Mindig tarts meg változatlan eredeti mentést.
3. Alapból hagyd kikapcsolva az **Azonnali írást**. A módosítások így először a függő listába kerülnek.
4. Ellenőrizd a listát, különösen a TX-frekvenciát, a teljesítményt és a törlendő CH-helyeket. Készülékcsere vagy a rádió billentyűzetén végzett változtatás után olvass újra.
5. Az **Írás a rádióba** megerősítésekor hagyd bekapcsolva a visszaellenőrzést. A legóvatosabb munkamenethez az előzetes összehasonlítást is kapcsold be.
6. Sikeres ellenőrzés után ments új konfigurációt az SD-re. Az SD-mentés a kiolvasott rádióállapotot menti, nem a még csak sorba állított szerkesztéseket.

Az ellenőrzések nélküli ACK csak átvételi nyugta, nem bizonyítja, hogy a kívánt tartalom van a rádióban. Írás közbeni áramkimaradás vagy kábelhiba részleges eredményt hagyhat. Ilyenkor ne indíts vakon újraírást: előbb teljes kiolvasás és összehasonlítás kell.

## Csatornaszerkesztés

A sor elején a ceruza kapcsolja szerkesztésre az oszlopokat. A pipa **egyszerre alkalmazza az egész sort**, az × elveti a még nem alkalmazott szerkesztést. A lap automatikus frissítése nem törli a gépelt értékeket. Az oszlopok szerkesztéskor sem szélesednek ki; keskeny képernyőn ugyanaz a táblázat görgethető vízszintesen mindkét módban. Az **Új csatorna** az első szabad helyet ajánlja fel; 0 és 127 között másik szabad CH is megadható.

Meglévő csatorna CH-számának megváltoztatása áthelyezés: új hely létrehozása és a régi törlése. Foglalt célhelyre nem ír rá. Az áthelyezés nem módosítja automatikusan a kijelző A/B kiválasztott csatornaszámát; azt szükség esetén külön állítsd át. Az új csatorna induló értékei vételre korlátozottak: 145,50000 MHz RX, tiltott TX, LOW, Narrow és kikapcsolt tónusok. A frekvenciát a saját használati esetedhez állítsd be; ez nem általános ajánlás rádiózásra.

| Mező | Jelentés | Példa / mikor használd |
| --- | --- | --- |
| CH | A memóriahely címe, 0–127. Nem frekvencia és nem szabványos PMR-csatornaszám. | A CH5 bármilyen támogatott beállítást tartalmazhat; a név önmagában nem határozza meg a frekvenciát. |
| Név | Legfeljebb 7 támogatott ASCII-karakter, a kisbetűk nagybetűre alakulnak. | `Basic` a rádióban `BASIC`. Név megjelenítéséhez MDF-A/B = NAME kell. |
| RX MHz | A vételi frekvencia. A kódoló 130–176 és 400–520 MHz közötti értékeket fogad el, 10 Hz felbontással; ez nem garantálja az adott példány teljes sávos működését. | `145.50000` csak példa; az RX és a TX külön mező. |
| TX MHz | A tényleges adási frekvencia. Üres mező esetén TX OFF: ezen a memóriahelyen az adás tiltott. | Csak vételre szánt helyen hagyd üresen. Átjátszónál a kezelő által megadott bemeneti frekvencia kell, nem a vételi frekvencia másolata. |
| RX tónus | A hangszóró csak az egyező CTCSS-hang vagy DCS-kód esetén nyílik. OFF nem szűr kódra. | Hibakereséshez OFF: egy rossz RX-kód elnémíthat egy egyébként erős jelet. |
| TX tónus | Az adáshoz hozzáadott CTCSS/DCS-jelzés. Nem azonos az RX-szűréssel. | Ha az engedélyezetten használt átjátszó 88,5 Hz-et kér, TX = 88,5 Hz; RX csak akkor legyen kódolt, ha a kimenet is ezt sugározza és szűrni szeretnél. |
| Sáv | Narrow vagy Wide FM sávszélesség, nem VHF/UHF választó. | Az adott hálózat csatornaosztásának megfelelő értéket használd. Hibás párosítás halk vagy torz hangot okozhat. |
| Telj. | HIGH vagy LOW adóteljesítmény-kérés. A tényleges wattérték példány-, sáv- és akkufüggő. | A szükséges és megengedett legkisebb teljesítményt válaszd; LOW sem tesz jogszerűvé egy tiltott adást. |
| Scan | Részt vesz-e ez a memóriahely a memória-szkennelésben. | Egy állandóan zajos helyet kikapcsolhatsz a keresésből, de kézzel továbbra is kiválasztható. |
| 23 BCL | Foglalt csatornán tiltja az adást. Nem minden foglaltsági helyzetet észlel, a tónusszűrés sem helyettesíti a belehallgatást. | Közös csatornán hasznos ütközésvédelem; adás előtt ettől függetlenül figyelj a forgalomra. |
| 19 PTT-ID | DTMF-azonosító küldése: OFF, BOT (elején), EOT (végén), BOTH. | Hétköznapi beszédnél OFF, ha a hálózat nem kér kifejezetten azonosítót. |
| 17 S-CODE | A 15 tárolt DTMF-kódcsoport egyike, a felületen 1–15. | S-CODE 3 a 3. kódcsoportot választja; önmagában nem kapcsolja be az azonosító küldését. |

A CTCSS egy alacsony frekvenciájú folyamatos hang, például 88,5 Hz. A DCS például `D023N`; az N normál, az R fordított polaritás. Ugyanazon RX vagy TX oldalon egyszerre csak egy CTCSS- vagy DCS-beállítás használható. A másik állomás ettől még hallhat téged, ha nála nincs vételi tónusszűrés.

## Azonnali írás

A kiemelt kapcsoló bekapcsolásakor **AZONNALI ÍRÁS AKTÍV** jelenik meg. A menümező változtatása azonnal ír; a csatornatáblázatnál a sor pipájára kattintás írja az egész sort egy rádiós műveletben. Gépelés közben nem küld részleges frekvenciát. Ehhez igazolt bekötés, támogatott friss pillanatkép és üres függő lista kell.

Ebben a módban kötelező az érintett 16 bájtos blokkok visszaolvasása. A zöld pipa ezek egyezését jelenti, nem a teljes rádió újraellenőrzését. Egy régi pillanatkép más, ugyanabban a blokkban lévő értéket is visszaírhat, ha közben a rádión módosítottál. A teljes előzetes összehasonlítás ezért itt is hasznos. Hiba esetén az azonnali mód leáll, új teljes olvasás kell.

Példa: több tucat csatorna rendezéséhez hagyd kikapcsolva, és egyben vizsgáld át a listát. Egy már ellenőrzött rádió egyetlen nevének módosításához használható, ha tudod, hogy a pipa után már nincs újabb jóváhagyási ablak.

## Konfigurációk és csatornalista-csere

A fájlok az SD **`/baofeng_uv-5r_configurations`** mappájában vannak. A régi `/radio-backups` mappát a firmware induláskor átnevezi, ha az új név még szabad. Ha mindkettő létezik, megőrzi mindkettőt; a régi fájlokat a Fájlkezelőből másold át ellenőrzött új néven. Semmilyen régi mentést nem ír felül automatikusan.

A **Mentés SD-re** először választóablakot nyit. Válassz rádióbeállításokat, csatornabeállításokat vagy mindkettőt, és opcionálisan adj fájlnevet; név nélkül időbélyeg készül. A mentés csak az ablak mentési gombjával indul, a **Mégse** nem ír az SD-re. Újranyitáskor ismét választani kell a tartalomról. Az ablak megnyitása óta megváltozott rádióállapot esetén a mentés elutasított, hogy ne egy észrevétlenül lecserélt pillanatkép kerüljön a fájlba.

A sikeres mentést zöld toast is jelzi. A hiba- és sikerértesítések alul középen, mobilon az alsó navigáció fölött jelennek meg, és bezárhatók.

A jelenlegi default csak a CH1–CH16 helyek PMR01–PMR16 adatait tartalmazza, HIGH adóteljesítménnyel (`powerRaw: 0`). CH0-ra nem ad beállítást: normál betöltéskor az megmarad, csatornalista-cserénél törlésre kerül. A HIGH érték nem teszi jogszerűvé az engedélymentes PMR446-adást UV-5R-rel; a jogszabályi és készülékmegfelelőséget külön ellenőrizd. Az alapfájl módosítása és az ESP firmware-feltöltése önmagában nem programozza át a rádió EEPROM-ját.

| Betöltési mód | A fájlban szereplő csatorna | A fájlból hiányzó csatorna |
| --- | --- | --- |
| Normál, alapértelmezett | A megadott mezői módosulnak. Új hely csak teljes csatornamező-készletből hozható létre. | Változatlan marad. |
| Csatornalista cseréje | A megadott mezői módosulnak; a kihagyott mezők meglévő helyen megmaradnak. | Törlés kerül a függő listába. |

Az **Értékek betöltése** először választóablakot nyit: **Rádióbeállítások**, **Csatornabeállítások** vagy **Mindkettő**. Csak a fájlban rendelkezésre álló tartalom választható, és kötelező választani. A csere checkbox csak csatornák választásakor látható; csak beállításokra váltva és új megnyitáskor is törlődik a pipája. A **Mégse** nem állít sorba semmit. A hibák, köztük a függő módosítások miatti tiltás, bezárható, 10 másodpercig látható toast értesítésben jelennek meg; ugyanaz a folyamatos automatikus hiba nem ismétlődik minden lekérdezésnél.

Példa: a fájl CH0–CH16 helyeket ír le, a rádió CH0–CH32 helyeket tartalmaz. Normál betöltéskor CH17–CH32 megmarad. A csere kapcsolóval CH17–CH32 törlése is megjelenik az írás előtti listában. A csere a pontos azonosítóhalmazt veszi: ha a fájlból CH5 is hiányzik, az is törlendő, nem csak a legnagyobb szám utáni helyek. Üres csatornalistájú fájllal a csere minden meglévő csatornát törlésre jelöl; ezért a megerősítő lista ellenőrzése elengedhetetlen. Csak beállításokat tartalmazó fájllal a csere elutasított.

A fájl betöltése mindig csak sorba állít, és kikapcsolja az azonnali módot. A törlés a rádióban csak az **Írás a rádióba** külön jóváhagyása után történik. A törlés a csatornarekeszt és a hozzá tartozó nevet üríti, nem gyári reset és nem kalibrációtörlés.

A `Default-PMR446.json` és a `Kislac_WithPMR446.json` firmware által kezelt fájl: webes módosításukat a következő indulás felülírja. Tartós saját változathoz **Mentés másolatként** kell. Forrásaik a [configurations/radio-defaults.json](../configurations/radio-defaults.json) és a [configurations/Kislac_WithPMR446.json](../configurations/Kislac_WithPMR446.json), egységesen egy beállítás/sor formátumban; módosításuk csak új firmware build/feltöltés után változtatja meg a beágyazott alapot. A PMR-csatornák részleges mezőlistái nem minden üres hely létrehozására alkalmasak; teljes, rádióból mentett csatornakonfiguráció használható ehhez. A Kislac-változat CH0-ja teljes mezőkészletet tartalmaz.

A két konfiguráció PONMSG = MSG és AUTOLK = ON értéket ad. A default indítószövege `Welcome` / `PMR446`, a Kislac-változaté `CLR SKY` / `PMR446`. A `Clear Sky` kilenc karaktere nem fér egy hétkarakteres sorba, ezért a rövidített felirat szerepel. Ez nem egyedi vagy hitelesített készülékazonosító. Az AUTOLK a rádió inaktivitás utáni automatikus billentyűzára, nem azonnali zárolási parancs. A Kislac-változatban CH0 = 420,42000 MHz RX/TX, Narrow, HIGH, kikapcsolt tónusokkal; ABR, WT-LED, RX-LED és TX-LED mind OFF. A 420,42000 MHz használhatóságát és az adási jogosultságot külön kell ellenőrizni; a konfiguráció betöltése nem indít adást.

Az **MSG 1 / MSG 2** sorokban a normál indítószöveg egyenként legfeljebb hét nyomtatható ASCII-karakterre módosítható. Ékezetes karakter nem támogatott; üres mező alkalmazása törli az adott sort. A módosítás a többi mezőhöz hasonlóan sorba állítható vagy azonnali módban írható, és a beállításokat tartalmazó JSON-mentésekbe is bekerül. Az alternatív „6 + bekapcsolás” szövegek és a firmware-azonosító továbbra sem írhatók. A tényleges megjelenéshez PONMSG = MSG és a rádió következő bekapcsolása szükséges.

## A rádió 0–40 menüpontja

A VFO A/B frekvenciamód és a tárolt memóriahelyek beállításai eltérnek. Egy VFO TXP vagy W/N átállítása nem írja át automatikusan az összes tárolt csatornát. Memóriacsatornához a csatornatáblázat saját mezőit használd.

| # / név | Mire való? | Mikor melyiket? |
| --- | --- | --- |
| 0 SQL | Zajzár küszöbe, 0–9; 0 nyitott vétel. | A legalacsonyabb stabilan csendes értékkel kezdj. A túl magas küszöb gyenge jelet is elnémít. |
| 1 STEP | Kézi VFO-hangolás lépése kHz-ben. | A hálózat frekvenciarácsához igazítsd. A 12,5 kHz STEP nem állítja át a sávszélességet. |
| 2 TXP | VFO adóteljesítmény: HIGH/LOW. | Indulj a szükséges legkisebb, engedélyezett fokozattal. |
| 3 SAVE | Vételi energiatakarékosság, OFF vagy 1:1–1:4. | Hosszú akkuidőhöz hasznos; fontos rövid hívások elejének elkapásához OFF lehet célszerűbb. |
| 4 VOX | Hangra induló automatikus adás, OFF vagy 1–10. | Programozáshoz és nem felügyelt hangkörnyezethez OFF. Bekapcsolva zaj is adást indíthat. |
| 5 W/N | VFO Wide/Narrow FM-sávszélesség. | A használt hálózat előírása szerint, nem szabad hangerőszabályzóként használni. |
| 6 ABR | Háttérvilágítás időzítése; OFF vagy másodpercek. | Rövid idő kíméli az akkumulátort; sötétben hosszabb könnyebben kezelhető. |
| 7 TDR | Két megjelenített frekvencia felváltott figyelése. | Két forráshoz ON, egy fontos csatorna megszakítás nélküli figyeléséhez OFF. Nem két egyidejű, független vevő. |
| 8 BEEP | Gombnyomás hangjelzése. | Csendes használathoz OFF, kezelési visszajelzéshez ON. |
| 9 TOT | Folyamatos adás időkorlátja, 15 másodperces lépcsők. | Például 60 s rövid beszélgetésekhez. Nem azonos a RadioRecorder saját PTT-időkorlátjával. |
| 10 R-DCS | VFO vételi DCS-szűrés. | Csak ismert küldött kódnál, különben OFF. Kiváltja az RX CTCSS-t. |
| 11 R-CTCS | VFO vételi CTCSS-szűrés. | Hibakereséskor OFF; ismert csoportkód szűrésére ON. Kiváltja az RX DCS-t. |
| 12 T-DCS | VFO adási DCS-kód. | Csak ha a fogadó rendszer kéri. Kiváltja a TX CTCSS-t. |
| 13 T-CTCS | VFO adási CTCSS-hang. | Például egy engedélyezetten használt átjátszó előírt nyitóhangja. |
| 14 VOICE | Hangos menübemondás, OFF/ENG/CHI. | OFF a csendes működéshez; a nyelv a rádió funkciója, nem a web nyelve. |
| 15 ANI-ID | Tárolt automatikus DTMF-azonosító, legfeljebb öt számjegy. | Csak a rendszerüzemeltetővel egyeztetett azonosító. A küldési mód külön beállítás. |
| 16 DTMFST | Helyi DTMF-visszahallgatás. | OFF csendes; DT-ST kézi hangok, ANI-ST azonosítóhangok, DT+ANI mindkettő. |
| 17 S-CODE | VFO PTT-ID kódcsoportja, 1–15. | Csak a tárolt kód kiválasztása; a PTT-ID külön kapcsolja a küldést. |
| 18 SC-REV | Szkennelés folytatása. | TO: idő után továbblép; CO: vivő megszűnése után folytat; SE: találatnál megáll. |
| 19 PTT-ID | Azonosítókód küldése OFF/BOT/EOT/BOTH. | OFF, ha nincs előírt azonosítás; BOT az elején, EOT a végén, BOTH mindkettőnél. |
| 20 PTT-LT | PTT-ID késleltetési kód. | Csak ismert rendszerhez hangold; a nyers érték időegységét az adott firmware szerint kell ellenőrizni. |
| 21 MDF-A | Felső sor memóriakijelzése CH/NAME/FREQ. | NAME beszédes címkéhez, FREQ frekvenciaellenőrzéshez. |
| 22 MDF-B | Alsó sor memóriakijelzése. | Az A sortól függetlenül választható. |
| 23 BCL | Foglaltság miatti adástiltás. | Megosztott csatornán hasznos; a memóriahely saját BCL-je eltérhet. |
| 24 AUTOLK | Automatikus billentyűzár. | Zsebben hordáshoz ON; gyakori kézi állításhoz OFF kényelmesebb. |
| 25 SFT-D | VFO adási frekvenciaeltolás OFF/+/−. | Szimplexhez OFF; átjátszóhoz az előírt irány és OFFSET. Memóriacsatornán RX/TX külön szerepel. |
| 26 OFFSET | VFO eltolás MHz-ben, 1 kHz felbontással. | Csak példa: RX 145,600 és −0,600 esetén TX 145,000 MHz; tényleges használathoz a helyi átjátszó hiteles adatai és engedély szükséges. |
| 27 MEM-CH | A rádió billentyűzetének memória-mentési művelete. | Nem állandó mező; weben az Új csatorna és a sor alkalmazása helyettesíti, nem ez a menüsor indít műveletet. |
| 28 DEL-CH | A rádió billentyűzetének törlési művelete. | Nem állandó mező; a web a konfigurációlista cseréjével tud hiányzó helyeket törölni. |
| 29 WT-LED | Készenléti háttérvilágítás színe. | OFF/BLUE/ORANGE/PURPLE, kezelési ízlés szerint. |
| 30 RX-LED | Vételi háttérvilágítás színe. | Vétel vizuális megkülönböztetésére. |
| 31 TX-LED | Adási háttérvilágítás színe. | Eltérő színnel könnyebb észrevenni az adást; nem helyettesíti az RF-ellenőrzést. |
| 32 AL-MOD | Riasztás: SITE/TONE/CODE. | SITE helyi jelzés; TONE/CODE rádióadást is kiválthat. Óvatos alap a SITE. |
| 33 BAND | VFO sávjelző, csak olvasható. | A megfelelő RX-frekvencia állításával a kódoló frissíti a sávjelzőt; az ismeretlen nyers értéket ne írd át. |
| 34 TDR-AB | Kettős figyelés melletti adási prioritás. | A vagy B rögzített oldal, OFF az aktív oldal követése; adás előtt a kijelzett oldalt is ellenőrizd. |
| 35 STE | Adásvégi zajzárcsattanás csökkentése. | Kompatibilis rádiópárnál segíthet, eltérő rendszernél teszteld, ne tekintsd általános zajszűrésnek. |
| 36 RP-STE | Átjátszóhoz tartozó adásvégi zajcsökkentés OFF/1–10. | Ismert kompatibilitás nélkül OFF a kiszámítható kiindulás. |
| 37 RPT-RL | Átjátszós adásvégi késleltetés, OFF vagy 100–1000 ms. | Csak ha az adott rendszer igényli; feleslegesen hosszabbíthatja a zárást. |
| 38 PONMSG | Indulókijelzés FULL vagy MSG. | MSG a tárolt indulóüzenetet mutatja; a két normál sor az MSG 1 / MSG 2 mezőben szerkeszthető. |
| 39 ROGER | Adásvégi hangjelzés. | Közös és átjátszós használatnál jellemzően OFF, hacsak nincs rá külön igény. |
| 40 RESET | Gyári visszaállítási művelet. | A web nem hajtja végre. Nem megfelelő hibaelhárítási első lépés, mert beállításokat veszthetsz el. |

## További mezők és nyers értékek

- **VFO FREQ A/B:** a két frekvenciamódú oldal RX-frekvenciája.
- **Active line:** a kiválasztott A vagy B kezelési oldal, nem önálló csatornamásolat.
- **VFO/MR:** szabad frekvenciahangolás vagy tárolt memóriahelyek használata.
- **MR A / MR B:** az A/B oldal tárolt CH-indexe. Csak létező és megfelelő csatornát válassz; törlés után állítsd át, ha szükséges.
- **Keypad lock:** a tárolt aktuális billentyűzár, az AUTOLK az automatikus működés beállítása.
- **FM:** a műsorszóró FM rádió funkciójának engedélyezése; nem a kétirányú FM üzemmód kapcsolója.
- **DTMF code1–code15:** az S-CODE mezővel választott legfeljebb öt karakteres kódcsoportok. Csak ismert hálózati igényre állítsd.
- **ANI transmit:** az ANI automatikus küldési módja, külön az egyes csatornák PTT-ID-jétől.
- **DTMF tone duration / gap:** a tárolt értékből `50 + 10 × érték` ms. Például 3 = 80 ms. A fogadó rendszer követelménye szerint hangold.
- **Alarm code:** legfeljebb három karakteres riasztási kód; nem általános hívócsatorna-beállítás.
- **Firmware, alternatív indulószövegek, globális STEP/SHIFT/BAND, RX ROGER és egyes engedélyezési jelzők:** információs, csak olvasható adatok. A két normál MSG-sor szerkeszthető. A hiányzó vagy ismeretlen érték nem feltétlenül hibás rádió.

A JSON frekvenciái egész Hz-ek: `145500000` = 145,50000 MHz. A TX `null` adástiltás. A tónus `885` = 88,5 Hz; `0`/`65535` = OFF. A DCS nyers 1–105 normál, 106–210 fordított kódindex, nem közvetlenül a feliratozott DCS-szám. S-CODE index 0–14 = felületi 1–15. Csatorna W/N: 0 Narrow / 1 Wide; VFO W/N: 0 Wide / 1 Narrow. A két kódolást ne cseréld fel.

## Gyakori helyzetek

**Erős jel látszik, még sincs hang:** ellenőrizd a hangerőt, az RX-frekvenciát és a sávszélességet, kapcsold OFF-ra az RX tónust, csökkentsd a SQL-t. A rossz vételi tónus gyakori ok; az adási tónus átállítása ezt nem javítja.

**Másik rádió hall téged, te nem hallod őt:** hasonlítsátok össze mindkét oldalon az RX/TX frekvenciát és az RX/TX tónust külön-külön. A megegyező csatornanév nem bizonyítja azonos beállítás használatát.

**Csak vételre szánt megfigyelőcsatorna:** TX mező üres, RX tónus OFF, VOX OFF, megfelelő RX és sávszélesség. A webes programozás és a PTT/hangvezetékes integráció külön dolog: a bekötési figyelmeztetések továbbra is érvényesek.

**Tiszta, azonos csatornalista több azonos rádión:** először teljes csatornakonfigurációt ments. A másik rádióról is készíts külön eredeti mentést, olvasd ki, töltsd be a fájlt a csere kapcsolóval, és ellenőrizd a törléseket. A készülékazonosítás nem egyedi sorozatszám; a csatlakoztatott rádiót mindig fizikailag is azonosítsd.

Műszaki részletek, mentési formátum és USB-parancsok: [rádióprogramozás](radio-programming.md). A hardveres próbák és naplók szabályai: [tesztelés](testing.md).