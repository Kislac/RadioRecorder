# Bekötési ábrák - ESP32-S3 RadioRecorder

Az ábrák a [jelenlegi GPIO-térkép](../device-gpio-map.md) szerinti **elektromos kapcsolatokat** mutatják, nem a panel fizikai lábainak sorrendjét. A bal/jobb tüskesor pontos sorrendjét a [panel pinoutja](../ESP32-S3-N16R8%20CAM%20%E2%80%93%20Pinout%20Documentation.md) tartalmazza. A folyamatos vonal a kijelölt modulkapcsolat; a szaggatott vonal **csak feltételes, mérés után kialakítható** kapcsolat vagy leválasztási határ. A firmware és az offline tesztek nem igazolják a rádiójack, relé vagy trafó elektromos biztonságát. A kamera szalagkábele maradjon leválasztva; a tényleges panel kivezetéseit és tápfeszültségeit áramtalanítva ellenőrizd.

Az akku/töltés és a végleges rádióhoz köthető analóg illesztés nem része ezeknek a rajzoknak. A két külön MAX98357A azonos I2S1 vezérlőn **felváltva** működik, a jelvezetékük nem közös. `SPK- nem GND`: egyik hídkimenetet se kösd az ESP földjére. A rádióprogramozási adat-GND-t ne kösd be állandóra a trafóval leválasztott hangút mellett.

## ESP32-S3 és microSD

![ESP32-S3 és microSD](esp32-sd.svg)

A microSD a panel resze, kulso SD-modult nem kell parhuzamosan rakotni. Az USB 5 V **nem** ESP GPIO-jelszint; a 3V3 sin es a tapforras tenyleges terhelhetoseget a panelen ellenorizni kell. Az antenna/Wi-Fi es a PSRAM beepitett, nincs kulso modulbekotes.

## Helyi MAX98357A és hangszóró

![Helyi MAX98357A és hangszóró](local-max98357a.svg)

A `GAIN` nincs ESP GPIO-ra kötve; a konkrét modul nyitott alapállapotát ellenőrizd. A GPIO11 kameraérintettsége miatt csak leválasztott kamerával használd. A hangszóró **egyik** vezetékét sem szabad az ESP GND-re kötni.

## 4 ohmos hangszóró

![4 ohmos hangszóró](local-speaker.svg)

Ez a hangszóró kizárólag a helyi MAX két hídkimenete közé kerül, a rádiós MAX és a trafó kimenetével nem közösíthető.

## Rádiós MAX98357A és TX trafó

![Rádiós MAX98357A és TX trafó](radio-max98357a.svg)

`GAIN`: nincs GPIO; konkret panelen ellenorizendo. A 470 ohm + trafo kapcsolasban **hallhato hangot** figyeltek meg, de a MAX kapcsolouzemu hidkimenetenek induktiv terhelese es a radio MIC-bias arama nincs igazolva. `C_TX` helye es erteke csak a MIC-oldali DC-meres utan valaszthato; a rajz **nem** ad vegleges radio-bekotesi engedelyt. [Reszletes, izolalt TX rajz](radio-transmit-isolated.svg).

## Rádió RX trafó és ADC

![Rádió RX trafó és ADC](radio-receive-isolated.svg)

`C3` rádióoldali nem polarizált 22 uF / legalább 25 V csak **kiinduló jelölt**. A rádióoldali terhelt szint, a trafótekercsek és az esetleges további csillapítás mérendő. A 2,5 mm sleeve **nem** az ESP GND; a GPIO1-hez rádió nélkül kipróbált, helyi ADC-előfeszítés tartozik. A részletes RX rajzon a C2 szűrő 4,7 nF-os tervezett értéke szerepel; a korábbi zajpróbában 10 nF volt bekötve. [Részletes, izolált RX rajz](radio-receive-isolated.svg).

## INMP441 mikrofon

![INMP441 mikrofon](inmp441.svg)

A mikrofon itt **helyi hangforras**, nem a radio analog hangkimenetenek bemenete. A fizikai hangminoseg meg merendo.

## OLED kijelző

![OLED kijelző](oled.svg)

A GPIO4/5 busz a DS3231 RTC-vel **kozos**. Ellenorizd a modul felhuzasait, hogy az SDA/SCL nyugalmi szintje ne legyen 3,3 V folott; a konkret kijelzovezerlo meg nem igazolt.

## DS3231 RTC

![DS3231 RTC](ds3231.svg)

Az AT24C32 EEPROM nincs hasznalatban; `SQW` es `32K` nincs GPIO-ra kotve. Nem toltheto CR2032-at csak a modul toltoaramkorenek ellenorzese utan helyezz be.

## ROT-1AB enkóder

![ROT-1AB enkóder](rot-1ab.svg)

Az enkoder `+` csak 3V3, nem USB 5 V; a forgas iranyat a CLK/DT vezetekek dontik el.

## PTT relé

![PTT relé](ptt-relay.svg)

A `COM/NO` **szaraz kontaktus** nem az ESP GND kivezetese. A 3,3 V-os HIGH valodi kikapcsolo hatasat, a modul IN alapallapotat es a reset / tapfelépules alatti elengedest a konkret peldanyon ellenorizd; a firmware nem ved a boot elotti behuzas ellen.

## Rádióprogramozási UART

![Rádióprogramozási UART](radio-uart.svg)

Ez **kulon kabeles uzemmod**: a 2,5 mm sleeve adat-GND es az ESP GND kozotti vezeteket csak a feszultsegszintek es csatlakozok ellenorzese utan, programozashoz kösd be. A 3,5 mm sleeve **nem ESP GND**; a foldre huzasa PTT-t is kapcsolhat. A radio felé meno RX/TX trafos hangag probaja alatt ezt a kabelt **le kell huzni**, mert az adat-GND atszuntetne a hangut galvanikus leválasztasat. A 3,3 V-os UART-kompatibilitas es a 3,5/2,5 mm erintkezok kiosztasa a konkret radion ellenorzendo. [Radio programozasi utmutato](../radio-programming.md).

## Összesített bekötés

![Összesített bekötés](system-overview.svg)

**Ne használd ezt a blokkrajzot vezetéklistaként:** az egyes modulok feliratos lábai a fenti külön ábrákon szerepelnek. A trafó két tekercsét **soha** ne hidald át, a rádiós MAX `SPK-` kimenete ne kapjon GND-t, és a programozókábel adat-GND-je ne maradjon a leválasztott RX/TX hangággal egyszerre bekötve. A rádió MIC-bias, az RX-terhelés, a PTT alapállapot és a konkrét panel furatkiosztása mérés után véglegesíthető.