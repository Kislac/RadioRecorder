# Eszközök és GPIO-kiosztás

Ez a jegyzék a jelenlegi firmware ([src/main.cpp](../src/main.cpp)) lábkiosztását és a tervezett modulokat különíti el. A firmware-ben használt GPIO nem minden esetben jelent igazolt, fizikailag bekötött eszközt. A panel pontos revízióját és a kivezetéseket bekötés előtt ellenőrizni kell; a rádió most nincs az ESP-hez csatlakoztatva. **A lent tervezettként jelölt lábak bekötése nem jelenti azt, hogy a firmware már kezeli a modulokat.**

Az alkatrészenkénti és összesített [bekötési ábrák](wiring/connection-diagrams.md) a táblázat mellett olvashatók; a rádióoldali szaggatott ágak csak mérés után véglegesíthetők.

## Jelenlegi kiosztás

| Eszköz / jel | ESP32-S3 GPIO | Másik oldal, táp / állapot |
| --- | --- | --- |
| ESP32-S3 CAM panel + beépített microSD-foglalat | GPIO38 = SD CMD, GPIO39 = SD CLK, GPIO40 = SD DATA0 | A firmware 1 bites SD_MMC módot használ; nincs külön bekötendő SD-modul. |
| Rádióhang ADC-próbakör | GPIO1 = ADC1_CH0 | A helyi előfeszítő/próbaáramkör bemenete; a rádió hangkimenete **nincs ide kötve**. |
| MAX98357A I2S erősítő | GPIO42 = BCLK, GPIO41 = LRC/WS, **GPIO11 = DIN** | I2S1 TX; VIN = ellenőrzött USB 5 V, GND = ESP GND. A DIN-t a korábbi GPIO48-ról át kell kötni, a kamera leválasztása és a GPIO11 ellenőrzése után. |
| Külön 4 Ω / 3 W hangszóró | nincs GPIO | Csak a MAX98357A SPK+ és SPK- pontjai közé; egyik kivezetés sem GND. |
| Második MAX98357A, rádiós TX hang | **GPIO18 = BCLK, GPIO13 = LRC/WS, GPIO15 = DIN** | A leszerelt PCM5102A korábbi I2S1 TX vezetékei; VIN = ellenőrzött USB 5 V, GND = ESP GND. A rádiós SPK+ / SPK- nem GND és nem közvetlen MIC-bekötés: csak a külön mérendő trafós próbához. A két I2S1 kimenet felváltva aktív. |
| ROT-1AB forgó enkóder | GPIO21 = CLK, GPIO47 = DT, GPIO14 = SW | + = 3V3, GND = ESP GND; SW a kijelző menügombja. |
| Soros monitor | GPIO43 = UART0 TX, GPIO44 = UART0 RX | Panelen lévő USB-soros kapcsolat; nem új külső modul. |
| UV-5R programozási UART1, csak kézi kiolvasás | **GPIO17 = ESP TX**, **GPIO16 = ESP RX** | GPIO17 -> 3,5 mm sleeve (rádió RX), GPIO16 <- 2,5 mm ring (rádió TX), ellenőrzött adat-GND = 2,5 mm sleeve. Kamera leválasztva; a tényleges kivezetést és a 3,3 V-kompatibilis jelszinteket mérni kell. Az UART csak a `/radio` oldalon megerősített indításkor aktív, végül bemenetre engedi a lábakat. Fizikai próba még szükséges. |
| Beépített Wi-Fi | nincs külső GPIO | ESP32-S3 saját perifériája. |
| RELC-1CH-5V-UNI teszt-PTT relé | GPIO10 = kimenet, HIGH nyugalom / LOW aktív | 5 V-os modultáp; az OLED/impulzusgomb legfeljebb 1 másodpercig kapcsol, a webes toggle kézzel lekapcsolásig aktív. A setup előtt a GPIO nem kimenet: a modul megfelelő alapállapotú bemenetét/előfeszítését, a 3,3 V-os HIGH kikapcsoló hatását és a GPIO10 tényleges bekötését a konkrét példányon ellenőrizni kell. COM/NO nincs rádióra kötve. |
| INMP441-M I2S mikrofon | GPIO6 = BCLK, GPIO7 = WS, GPIO8 = SD (I2S0 RX) | L/R = GND (bal csatorna), VDD = 3V3, közös GND. A firmware 22 050 Hz-es sztereó 32 bites I2S-keret bal csatornájából ment 16 bites mono WAV-ot és méri a webes szintet; a tényleges hangút még nincs hardveresen igazolva. |
| [D096-12864-I2C-GV-WH OLED](https://www.hestore.hu/prod_10048304.html) | SDA = GPIO4, SCL = GPIO5 | Bekötve, 3V3 és közös GND; SH1106-ként inicializálva, az RTC-vel közös I2C-buszon. A konkrét vezérlőtípus hardveres igazolása még szükséges. |
| [DS3231+AT24C32 RTCM](https://www.hestore.hu/prod_10038042.html) | SDA = GPIO4, SCL = GPIO5 | Bekötve, 3V3 és közös GND; DS3231 (0x68) UTC-óra támogatott, az AT24C32 EEPROM nincs használatban. A SQW és a 32K órajelkimenet nincs bekötve: egyik sem az elem feszültsége. A tartalék elem és töltőáramkör ellenőrzése szükséges. |

A MAX98357A modulon olvasható fizikai feliratok szerinti bekötés (az `LRC` az I2S `WS` jele):

| MAX98357A felirat | Helyi hangszóró MAX | Rádiós MAX |
| --- | --- | --- |
| LRC | GPIO41 | GPIO13 |
| BCLK | GPIO42 | GPIO18 |
| DIN | GPIO11 | GPIO15 |
| GAIN | javasolt: szabadon; panel ellenőrzendő | javasolt: szabadon; panel ellenőrzendő |
| SD | ESP 3V3 | ESP 3V3 |
| GND | ESP GND | ESP GND |
| Vin | ellenőrzött USB 5 V | ellenőrzött USB 5 V |

Az `SD` 3,3 V-os bekötése mindkét modult engedélyezve tartja; ez nem külön némítás, a firmware csak az I2S órajelet/adatot váltja. A `GAIN` tényleges bekötése nem ismert: a nyitva hagyott láb hatását a konkrét modulon ellenőrizd. Mindkét `SPK+`/`SPK-` hídkimenet külön marad: a helyi a 4 Ω-os hangszóróé, a rádiós csak a külön mérendő trafós próbáé; egyik `SPK-` sem GND. A BCLK/LRC/DIN lábakat ne közösítsd a két modul között.

A `/test` oldali nyers ADC-próba a GPIO1 (rádióhang, előfeszítve), GPIO2 (szabad), GPIO3 (bootstrapping) és GPIO9 (kamera leválasztva) ADC1-bemeneteket engedi. A GPIO1 hangfelvételi driverét használja; GPIO1-en nem konfigurálja át, másik lábról visszatérve helyreállítja a GPIO1 csatornát. Nem ad kalibrált feszültséget, és nem mér aktív hangrögzítés/jelmonitorozás közben. A GPIO4/5 az I2C, GPIO6/7/8 a mikrofon, GPIO10 a PTT lába; ezek nem választhatók.

## Hardveres ellenőrzés alatt álló modul

**Feltétel:** a [helyi panelképen](2026-10-24_11h20_03.png) a GPIO4–11 kamerajelként is szerepelnek. A megvett panel OV5640-es, a kép régebbi kamerakiosztást is tartalmazhat: a kamera szalagkábelét áramtalanítva le kell választani, majd a tényleges panelen kimérni a kivezetéseket és azt, hogy nincs más meghajtó vagy nem megfelelő felhúzás rajtuk. GPIO11 már a hangszóró új DIN-je; GPIO4-en egy korábbi ADC-próba eltérő feszültséget mutatott, ezt a GPIO4/5 I2C-bekötés előtt külön ellenőrizni kell. Az alábbi GPIO-k **jelöltek**, nem kimért végleges kapcsolás.

| Modul | Modul jele -> ESP32-S3 jelölt GPIO | Táp / egyéb vezeték |
| --- | --- | --- |
| Második MAX98357A rádiós hanghoz | BCLK -> **GPIO18**, LRC/WS -> **GPIO13**, DIN -> **GPIO15** (I2S1 TX) | GPIO18 a panel kamerajele is lehet: csak leválasztott kameránál, a tényleges kivezetés ellenőrzése után használd. Az I2S/GND/VIN bekötés és a trafós analóg terhelés fizikai ellenőrzést igényel. |

Az OLED és RTC közös I2C-busza 3,3 V-os legyen: a modulok felhúzóellenállásai és a busz nyugalmi szintje ne vigye 3,3 V fölé az ESP GPIO-jait. Címütközést I2C-szkenneléssel kell kizárni (a DS3231 szokásos címe 0x68; az OLED és az EEPROM tényleges címét a modulon kell ellenőrizni). Az RTC elemtartójába csak a konkrét panel tartalék-elem/esetleges töltőáramkörének ellenőrzése után kerüljön megfelelő elem: a forgalmazó CR2032-t ajánl, de a termékoldal nem igazolja, hogy a panel nem próbálja tölteni a nem tölthető elemet.

A DS3231 nem ad VBAT-feszültséget I2C-n; a SQW és 32K kimenetek sem erre valók (egy "32L" jelölést a panelen külön azonosítani kell). ESP ADC-vel csak az elemtartó VBAT pontjáról vezetett, megfelelően leválasztott és méretezett külön mérővezetékkel lehetne mérni, a modul töltőútjának és a GPIO biztonságos feszültségének ellenőrzése után. A CR2032 nem tölthető. Például egy 210 mAh elem 3 uA *feltételezett* teljes tartalékáramnál elméletben kb. 8 évet adna, de a konkrét panel fogyasztása/szivárgása és elemállapota nem ismert; ez nem mért vagy garantált üzemidő.

Az OLED-et a firmware SH1106-ként kezeli U8g2-vel, de a konkrét modul vezérlőtípusa **még nincs hardveresen igazolva**. A firmware induláskor 0x3C és 0x3D I2C-címet vizsgál, a soros monitor jelzi a választ vagy a hibát. A kijelző hiánya esetén a régi enkóderes gyorsparancsok nem futnak. Az RTC ettől függetlenül inicializálódik; az érvénytelen oszcillátorjelzőt külön hibaként mutatja.

Az I2S1-en a helyi hangszóró MAX98357A BCLK/WS jelei GPIO42/41-en maradnak, DIN = GPIO11. Az I2S0 csak a mikrofon RX-csatornáját foglalja: GPIO6/7 órajel és GPIO8 adatbemenet 22 050 Hz-en. A rádiós MAX98357A külön GPIO18/13/15 vezetékeket kap. A kézi rádiós próbajel és a rádiós WAV ideiglenes I2S1 TX master csatornán jut a második erősítőhöz: előtte a helyi hangszóró csatornája felszabadul, GPIO42/41/11 bemenetté válik, utána visszaáll. A GPIO18/13/15 kiosztásnál a kamera szalagkábele maradjon leválasztva, a konkrét panel kivezetéseit ellenőrizni kell. A 22 050 Hz-es WAV rádiós lejátszása fix 44 100 Hz / 16 bites sztereó Philips, minden mono mintát kétszer ad ki; a kísérleti jel mintavétele, mintamérete és formátuma változtatható. A két MAX tényleges kimenetét külön hardveren kell igazolni.

Először a szabad GPIO-kat és a 3,3/5 V-os tápokat kell rádió nélkül igazolni. A relénél a kiválasztott vezérlési polaritással ellenőrizni kell, hogy tápfelépüléskor, resetkor és hibakor COM–NO nyitva marad; szoftveres leállítás és önálló adásidő-korlát is kell. A relé NO-COM érintkezőjét és a második MAX trafós hangkimenetét sem szabad a rádióhoz kötni, amíg a konkrét jack-kiosztás, PTT és MIC-előfeszítés nincs megmérve. A [meglévő próbábekötések](../README.md) és a [rádióinterfész-jegyzet](UV5R%20audio%20interface.md) további részleteket tartalmaznak.