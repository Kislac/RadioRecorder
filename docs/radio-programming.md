# Radio Programming USB-n és Wi-Fi-n

A **0.1.47** firmware-től ugyanaz az ESP oldali olvasó/író motor érhető el a `/radio` weboldalon és a `scripts.radio_programmer` Python-klienssel. A rádió továbbra is az ESP **GPIO17 TX -> 3,5 mm sleeve (rádió RX)** és **GPIO16 RX <- 2,5 mm ring (rádió TX)** pontjaira csatlakozik; az ellenőrzött adat-GND a 2,5 mm sleeve. A PC csak az ESP meglévő USB-soros portját használja 115200 baudon, DTR/RTS reset nélkül. Ez nem átlátszó CHIRP-programozókábel: a Python az ESP keretezett API-ját használja.

## Hardveres feltételek

A [bekötési és jelszint-ellenőrzés](testing.md#uv-5r-konfiguráció-kiolvasása) változatlanul kötelező. Az ESP nem 5 V-tűrő; kamera és külső PTT/MIC/DAC/audio ág leválasztva, a rádió saját akkumulátorról működjön. A 3,5 mm sleeve földre zárása adást indíthat. Feltöltés előtt válaszd le a rádiót, és csak külön engedéllyel tölts firmware-t. USB-kliens, soros monitor, OLED viewer és más COM-teszt nem futhat egyszerre ugyanazon a porton.

Az írás első támogatott célja a már kiolvasott **N5R2407BFB297** firmware-azonosító. Más változat továbbra is olvasható, de az írás tiltott. A program nem indít RF-adást; a frekvenciák jogszerű használatáért és a rádió hardverkorlátaiért a kezelő felel.

## PC / VS Code

Telepítés Windows alatt a projekt gyökérkönyvtárából: `py -m pip install -r scripts/requirements-test.txt` (pyserial). Ha a `python` a Microsoft Store álnevére mutat, használd a telepített Python launcherét, a `py` parancsot; a `scripts` könyvtárból előbb `cd ..`. A rádióműveletek külön VS Code taskokként és CLI-parancsokként érhetők el, nem részei a két összesített tesztnek:

- **RadioRecorder: Radio Status (USB, read-only)**: csak az ESP állapotát kérdezi, a rádió UART-ját nem aktiválja.
- **SD alapfájl ellenőrzése (USB, read-only)**: a `default-backup` parancs a tényleges SD-fájlt 128 bájtos darabokban kiolvassa, bájtról bájtra összeveti a forrással, és időbélyeges másolatot ment a `.test-logs/radio-programmer/` mappába. A `--show` az egész JSON-t ki is írja. Foglalt SD vagy felvevő esetén nem olvas; rádió-UART-ot és PTT-t nem aktivál.
- **RadioRecorder: Radio Read (USB)**: COM-port (`auto` vagy például `COM3`), majd `READ UV5R` megerősítés. Mentés a `.test-logs/radio-programmer/radio-backup-<időbélyeg>/` könyvtárba: `radio.img`, `radio.json` és `patch.json` sablon.
- **RadioRecorder: Radio Write (USB, opt-in)**: a módosított `patch.json` elérési útja, COM-port és `WRITE UV5R` megerősítés kell. A kliens újraolvassa a rádiót, külön eredeti mentést készít, és csak az egyező kiinduló revision alapján ír. A sikeresen visszaellenőrzött eredményt külön `-verified` könyvtárba menti.

Parancssorból:

```powershell
py -m scripts.radio_programmer --port COM3 status
py -m scripts.radio_programmer --port COM3 schema
py -m scripts.radio_programmer --port COM3 default-backup --show
py -m scripts.radio_programmer --port COM3 read --confirm-read "READ UV5R"
py -m scripts.radio_programmer --port COM3 write --patch ".test-logs/radio-programmer/radio-backup-.../patch.json" --confirm-write "WRITE UV5R"
```

A sablonban hagyd meg a kiolvasott `revision` értéket, és csak a kívánt változásokat add meg. Példa (a revision helyére a saját mentés értéke kerül):

```json
{
  "revision": "12345678",
  "changes": [
    {"group": "settings", "field": "squelch", "value": 4},
    {"group": "settings", "field": "beep", "value": 0},
    {"group": "vfoA", "field": "frequencyHz", "value": 145500000},
    {"group": "channel", "index": 3, "field": "name", "value": "LOCAL"},
    {"group": "channel", "index": 3, "field": "txHz", "value": null}
  ]
}
```

Legfeljebb 32 változás, 4096 bájt/patch. Az értékek egész számok, nem logikai JSON-értékek: kapcsolók 0/1, frekvenciák Hz-ben, VFO-offset 1000 Hz-es egységre illesztve. A `schema` listázza az engedélyezett csoportokat, mezőket és maximumokat; a firmware ezen felül a frekvenciasávot, tónuskódot, szövegkaraktereket és a meglévő csatornát is ellenőrzi. Csatorna-TX `null` értéke tiltja az adást. A `bandwidthRaw` VFO-nál 0=Wide/1=Narrow, csatornánál 0=Narrow/1=Wide. Az S-CODE nyers indexe 0–14; CTCSS például 885=88,5 Hz, DCS 1–105 normál és 106–210 fordított kódindex, 0/65535 kikapcsolt. Csatornanév legfeljebb hét támogatott nagybetűs ASCII karakter.

A kliens nem írja felül a meglévő mentéskönyvtárat, és minden futás PASS/FAIL/SKIP összesítést és időbélyeges `.test-logs/radio-programmer/radio-programmer-*.log` naplót készít. A `--log-dir` egyedi naplógyökeret ad meg; ezen belül is a `radio-programmer/` almappába kerülnek a naplók és az automatikus mentések. A sablon üres változáslistájával írás nem indul. Eltérő revision esetén készíts friss mentést és vizsgáld felül a változásokat; a régi revision egyszerű lecserélése nem biztonságos felülvizsgálat.

## Web / PC nélkül

Nyisd meg az ESP `/radio` oldalát. A bekötési megerősítés után a **Kapcsolat ellenőrzése** gomb csak a rádió programozási azonosító kézfogását próbálja ki: nem olvas memóriablokkot és nem ír adatot. Ez aktív soros kommunikáció, nem passzív feszültségmérés; a bekötést és a 3,3 V-os jelszintet továbbra is előzetesen kell igazolni. A korábban kiolvasott mentés és a függőben lévő módosítások megmaradnak. A PTT és más rádióművelet közben a próba nem indítható.

A **Beállítások kiolvasása** a teljes támogatott memóriát olvassa, és a művelet eltelt idejét is mutatja. Töltsd le az eredeti `.img` és JSON mentést. A 0–40 rádiómenü számozott táblázatban látható, az A/B VFO-k külön értékeivel. Az **Új érték** mezők alapból módosítást állítanak sorba; a sor melletti × csak az adott mezőt veszi ki. Az **Azonnali írás** jelölővel a táblázatban végzett változtatás azonnal a rádióba kerül, majd csak a módosított 16 bájtos blokkokat olvassa vissza; a sorban zöld pipa vagy hiba esetén piros × jelenik meg. Hiba után új teljes kiolvasás szükséges. A többi blokkot ez nem ellenőrzi. Az ugyanahhoz a tónushoz tartozó DCS és CTCSS egymást kizárja. A külön **További mezők módosítása** részen globális, VFO-, meglévő csatorna- vagy DTMF-mező választható. A MEM-CH/DEL-CH/RESET és a csak olvasható mezők nem módosíthatók.

A sorba állított változásokhoz a bekötési jelölő és az **Írás a rádióba** megerősítő ablaka szükséges. Az **Előzetes összehasonlítás** alapból nincs bejelölve, így alapból kimarad; a **Visszaellenőrzés írás után** alapból be van jelölve. Az ablak felsorolja a módosításokat, az ellenőrzések állapotát és kockázatait. Az azonnali mód külön jóváhagyó ablak nélkül ír, és mindig ellenőrzi az érintett blokkokat; az előzetes összehasonlítás ott is bekapcsolható. A web és USB nem indíthat egyszerre rádióműveletet; a PTT tiltott aktív rádióművelet alatt.

A **Rádiómentések az SD-kártyán** részen csak a szerkeszthető beállítások, csak a csatornák vagy mindkettő menthető. Opcionális név nélkül helyi dátum és idő lesz a fájlnév; meglévő mentést nem ír felül. A JSON-fájlok az SD `/baofeng_uv-5r_configurations` mappájába kerülnek. Betöltéskor előbb teljes kiolvasás indul, ha még nincs pillanatkép, majd csak sorba állítás történik. Új célhelyhez minden csatornamező szükséges. Az opcionális **Csatornalista cseréje** a fájlból hiányzó helyeket külön törlési tételként állítja sorba; alapból ezek megmaradnak. A betöltés kikapcsolja az azonnali módot. Hosszú lista esetén a megerősítés után a böngésző legfeljebb 32 mezős csomagokban előkészíti a változásokat az ESP RAM-jában, majd **egyetlen rádiós munkamenetben** ír, és alapértelmezésben teljesen visszaellenőriz. A visszaellenőrzés kikapcsolható, ilyenkor az eredmény `unverified`, és új kiolvasás szükséges. Az előkészítés tokenhez és revisionhöz kötött, 120 másodperc után lejár. Írási hiba után nincs automatikus újraírás: részleges módosítás maradhat. A művelet nem atomi. Más modell mentése elutasított. A teljes eredeti `.img` mentést továbbra is őrizd meg.

A firmware a [rádió alapfájlját](../configurations/radio-defaults.json) és a [Kislac-konfigurációt](../configurations/Kislac_WithPMR446.json) beágyazza, majd elérhető SD esetén indításkor létrehozza vagy tartalmi eltérés esetén frissíti a `/baofeng_uv-5r_configurations/Default-PMR446.json` és `/baofeng_uv-5r_configurations/Kislac_WithPMR446.json` fájlokat. Csak ezeket a fenntartott fájlokat kezeli: saját mentésekhez nem nyúl. A mappa látható a webes és OLED-fájlkezelőben; a weben a JSON megtekinthető és szerkeszthető, verzióütközés-védelemmel és másolatként mentéssel. Módosított beépített fájlt más néven ments el, mert a következő indítás visszaállítja a firmware-ben lévő tartalmat. A lista oldalnyitáskor, mentés után és visszatéréskor frissül; a fájlátvitel a weboldal portján történik. A csatornanevek kisbetűi betöltéskor nagybetűre alakulnak a rádió karakterkészlete miatt. Az írás ideiglenes fájlba, visszaolvasásos ellenőrzéssel és hiba utáni helyreállítással történik; SD-hibánál a rendszer tovább indul, újrapróbálás a következő indításkor történik. A másolás és a betöltés nem írja a rádiót.

A sablon a [Miklor UV-5R referencia](https://www.miklor.com/COM/kc9hi/5RMenus.html) menü-alapértékeiből és a felhasználó által választott eltérésekből indul ki; **nem hiteles, teljes gyári mentés az N5R2407BFB297 változatról**. A tényleges beállításokat és csatornaneveket a módosítható [forrásfájl](../configurations/radio-defaults.json) tartalmazza. Az ismeretlen mezőket változatlanul hagyja, gyári resetet nem hajt végre. A jelenlegi alap részleges csatornamező-listákat tartalmaz, ezért új hely létrehozásához teljes, rádióból mentett konfiguráció vagy a csatornaszerkesztő használható. A csere kapcsoló az alap betöltésénél is törlésre jelöli a fájlból hiányzó helyeket.

Az UV-5R frekvenciabeállíthatósága és LOW fokozata nem igazolja az engedélymentes PMR446 adás jogszerűségét: a típus jellemzően nem felel meg a PMR446 teljesítmény- és antennakövetelményeinek. Az adás megfelelőségét használat előtt külön tisztázni kell; a sablon nem indít adást.

## Írási védelem és korlátok

Az ESP a kiinduló és a kívánt képet RAM-ban tartja. A weben az előzetes teljes összehasonlítás alapból kikapcsolt; bekapcsolva bármely eltérés esetén az adott művelet **egyetlen írási blokkot sem küld**. Csak az engedélyezett mezők változott, 16 bájtos főmemória-blokkjait írja. A normál visszaellenőrzés a teljes képet, az azonnali mód csak az érintett blokkokat olvassa és hasonlítja össze. Csak sikeres összehasonlítás után lesz `writeVerified=true`; a `verificationScope` különbözteti meg a két esetet.

Az előzetes összehasonlítás kihagyásakor a korábbi mentés többi bájtja is bekerül az érintett 16 bájtos blokkokba: az azóta megváltoztatott más mezők felülíródhatnak. A kézfogás azonosítóját a program továbbra is összeveti a mentéssel, de ez **nem egyedi készülékazonosító**: másik, azonos típusú rádió is elfogadható lehet. Kihagyott visszaellenőrzésnél a rádió ACK-ja nem bizonyítja az eredményt; az állapot `unverified`, a mentés nem használható további íráshoz, és új teljes kiolvasás szükséges. A Python USB-kliens továbbra is mindkét ellenőrzést használja.

A **0.1.109** firmware a teljes és az írás előtti/utáni 64 bájtos olvasási blokkok nyugtázása után 50 helyett **40 ms** szünetet tart; a rádió baudsebessége 9600 marad. Ez a megszokott modern mentésnél elméletileg körülbelül egy másodpercet takarít meg, de a tényleges gyorsulás és a 40 ms megbízhatósága rádiópéldányonként hardveres mérést igényel. A 16 bájtos **írási** blokkok utáni 50 ms nem változott. Rövid vagy hibás válasznál a firmware hibát jelez; nincs automatikus rádió-EEPROM-újraírás.

A **0.1.48** firmware az első írás utáni ellenőrző blokknál a bevezető ACK-kal és az ACK nélkül érkező választ is kezeli, a fejléc/cím/hossz ellenőrzésének megtartásával. A korábbi kód mindig kérte ezt a plusz ACK-bájtot, ezért egy egyébként teljes, 68 bájtos válaszra is hiányos blokk hibát adhatott. Ez szimulátorral reprodukált és javított eset; a konkrét rádió nyers válaszának hardveres ellenőrzése külön próba. Ha a napló `verify read=0 written=16` után hibázik, az egy blokk nyugtázott írását, de sikertelen teljes visszaellenőrzést jelent. **Ne ismételd automatikusan az írást:** külön kiolvasással ellenőrizd a kívánt értéket. Valóban hiányos ellenőrző válasznál a hiba megadja a blokk címét, a kapott/várt bájtszámot és a már nyugtázott írás méretét.

A kalibráció, frekvenciahatárok, firmware-azonosító, alternatív indítási szövegek, a két kihagyandó főmemória-blokk és ismeretlen mezők nem írhatók. A két normál MSG-sor kivétel: a képen `0x1828–0x1835`, a rádióban `0x1EE0–0x1EED` a módosítható 14 bájt. A 16 bájtos `0x1EE0` blokk utolsó két bájtja változatlanul megőrzött, a többi kiegészítő blokk tiltott. A teljes és a módosítottblokk-visszaellenőrzés erre a blokkra is érvényes. A csatornatáblázat új helyet is létrehozhat; az opcionális konfigurációlista-csere a fájlból hiányzó helyeket törlésre állítja sorba. RESET és nyers `.img` feltöltés nincs. Részletes magyarázat és példák: [UV-5R beállítási útmutató](uv5r-settings-guide.md).

Írás közben ne kapcsold ki a tápot és ne húzd ki a vezetéket. Hiányzó ACK vagy hibás visszaellenőrzés után **részleges módosítás maradhat**; nincs automatikus újrapróbálkozás vagy automatikus visszaállítás. Őrizd meg az eredeti mentést. A firmware legfeljebb 120 másodpercet enged az írási műveletre; a 10 másodperces task watchdog végig engedélyezett, a főciklus együttműködve fut.

A revision egy konzisztenciaazonosító, nem hitelesítés. A nyílt AP-n nincs felhasználói jogosultságkezelés; csak megbízható próbahálózaton használd. A webes írás azonos eredetű `application/json` kérést és külön megerősítést vár, de ez nem véd a hálózat jogosult kliensétől.

## API és ellenőrzés

HTTP: `GET /api/radio`, `GET /api/radio/schema`, `GET /api/radio/image`, `POST /api/radio/check?confirm=1`, `POST /api/radio/read?confirm=1`, valamint JSON patch törzzsel `POST /api/radio/write?confirm=WRITE%20UV5R`. Hosszú listához az azonos eredetű `POST /api/radio/stage?confirm=WRITE%20UV5R` `begin`, sorszámozott `append`, majd `commit` kéréseket fogad; csak a `commit` indít rádióműveletet. A patch opcionális logikai mezői `skipPreflight` (API-alapérték `false`; a weboldal alapból `true` értéket küld), `verifyAfterWrite` (alapból `true`) és `verifyChangedOnly` (alapból `false`; csak egy változásra, bekapcsolt visszaellenőrzéssel engedélyezett). Az eltelt kiolvasási időt a `readElapsedMs`, az ellenőrzés terjedelmét a `verificationScope`, az írást a `stage`, `bytesWritten`, `writeBytes`, `writeVerified` jelzi. A hibás vagy elavult patch nem indít műveletet.

USB-kérés: `@RR {"id":42,"command":"status"}` és newline; válasz: `RR_REPLY 42 <JSON>`. Parancsok: `hello`, `status`, `settings`, `schema`, `image` (`offset`, `count` legfeljebb 128), `default-backup` (a rögzített SD-alapfájl `offset`/`count` szerint, hexadecimális adattal), `read` (`confirm=true`), `write` (`confirm="WRITE UV5R"`, `patch` objektum). Az SD-olvasó nem fogad el fájlnevet vagy tetszőleges elérési utat. A JSON-válaszokat a Python a háttérlogok közül, azonosító szerint választja ki. Legfeljebb 4607 karakteres keret, 5 másodperces bemeneti időtúllépés; hibánál a keret maradékát newline-ig eldobja, nem hajtja végre régi soros parancsként. A korábbi OLED-keret és egybetűs parancsok változatlanok.

Offline ellenőrzés: `python -m unittest discover -s test -p 'test_*.py' -v`, majd `pio run -e esp32-s3-devkitc-1`. A natív teszt a tényleges C++ állapotgépet és mezőkódolót szimulált UART-tal futtatja, a Python-kliens tesztje darabolt COM-válaszokat használ. A localhost webes előnézetben az írás is csak szimuláció; a letölthető bináris továbbra sem rádiókép. Valódi írás, USB-COM és Wi-Fi AP teszt csak külön opt-innel és időbélyeges naplóval történjen; a normál read-only smoke tesztek nem programozzák a rádiót.

A natív protokollteszt az írás utáni ACK-előtagot a szimulált rádió saját állapotából határozza meg, nem a firmware parserének `firstBlock` jelzőjéből. Ellenőrzött esetek: első visszaolvasás ACK-kal/ACK nélkül, darabolt válasz, valóban rövid blokk, hibás memóriaérték és változatlan írásdarabszám a visszaellenőrzés alatt.
