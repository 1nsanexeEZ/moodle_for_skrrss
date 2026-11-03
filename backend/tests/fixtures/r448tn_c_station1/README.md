# Страницы UHP-20X — станция № 1 занятия «Р-448ТН, С-диапазон, без КА»

HTML-ответы модема UHP-20X (Software 3.5.0.43 от 14.03.2019, SN 40336391, адреса 10.215.17.101 и
10.0.0.191), снятые curl'ом 2026-11-03 с модема, настроенного по заданию «Р-448ТН, С-диапазон,
без КА» для станции № 1. Все запросы — GET на порт 80. Заголовки HTTP отрезаны, переводы строк
приведены к LF, разметка не менялась.

| Файл | Страница | Раздел меню |
|---|---|---|
| `ss40.html` | `/ss40` | Overview |
| `ss37.html` | `/ss37` | Network → Overview |
| `ss33.html` | `/ss33` | System → Demodulator |
| `ss32.html` | `/ss32` | System → Modulator |
| `cc2.html` | `/cc2` | Site setup |
| `cc3.html` | `/cc3` | Profiles |
| `cb3_1.html` | `/cb3?da=1` | профиль 1, Basic |
| `cr3_1.html` | `/cr3?da=1` | профиль 1, TDM/SCPC RX |
| `ct3_1.html` | `/ct3?da=1` | профиль 1, TDM/SCPC TX |
| `cm3_1.html` | `/cm3?da=1` | профиль 1, Modulator |
| `cl3_1.html` | `/cl3?da=1` | профиль 1, TLC (флажок TLC enable — поле `dh`) |
| `ca3_1.html` | `/ca3?da=1` | профиль 1, TDM ACM (флажок ACM enable — поле `db`) |
| `cc4.html` | `/cc4` | Advanced → IP routing |
| `cc1.html` | `/cc1` | System → Save/load |

Настройки по заданию: Transmit LO 4 750 000 кГц, Rx1 LO 5 150 000 кГц со SpInv, Carrier search bw
800 кГц; профиль 1 SCPC modem (Valid, Autorun, в работе): RX 3 789 366 кГц, TX 6 111 762 кГц,
690 кСимв/с, SF QPSK 5/6, TX on, TLC и TDM ACM выключены; IP routing: адрес 192.168.29.1 /24,
Tx map сети 192.168.34.0 /24 в SVLAN 29, SVLAN Rx 34. Связь со станцией № 2 поднята.

Отличия от задания: на Rx1 включено питание LNB (Power), на Transmit включена опорная 10 МГц,
уровень передачи (−20 дБм) не подобран — C/N корреспондента (станция № 2) 34.2 дБ вместо 6–8 дБ. Свой
демодулятор в момент снимка показывал C/N 12.1 дБ (`ss33`; на `ss40` — 12.0 дБ).
