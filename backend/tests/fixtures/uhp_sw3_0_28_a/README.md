# Страницы UHP «ACM S2 SCPC/Hub SW3», ПО 3.0.28 — модем A (РМ № 1)

HTML-ответы модема UHP с прошивкой «UHP ACM S2 SCPC/Hub SW3», Ver 3.0.28-D2 от 14.08.2014,
SN 21623985, адрес 10.215.17.101 (Site name «UHP_11»). Сняты 2026-11-06 только GET-запросами на
порт 80 тех же страниц, что читает Heimdall. Заголовки HTTP отрезаны, переводы строк приведены к
LF, разметка не менялась. Такие модемы стоят на РМ № 1 («Р-448ТН, С-диапазон, без КА»), вариант
веб-интерфейса — `uhp-sw3.0` (`heimdall_server/uhp/variants.py`). Пара — `../uhp_sw3_0_28_b`.

Модем **не настроен под занятие**: в профиле 1 (SCPC modem, Valid, Autorun, в работе) — заводские
частоты Ku-диапазона (RX 11 440 000 кГц, 1100 кСимв/с; TX 14 500 000 кГц, 1000 кСимв/с,
S2-mode ACM-SF, S2-8P-3/4), Site setup: Receive LO 10 000 000 без SpInv, Transmit LO 13 050 000,
Carrier search bw 1800. Демодулятор несущую не принимает (уровень −61 дБм), модулятор поднят,
TX level −1 дБм. Профиль 4 — SCPC modem без Valid/Autorun.

| Файл | Страница | Раздел меню |
|---|---|---|
| `ss40.html` | `/ss40` | Overview |
| `ss37.html` | `/ss37` | Network → Overview |
| `ss33.html` | `/ss33` | System → Demodulator |
| `ss32.html` | `/ss32` | System → Modulator |
| `ss52.html` | `/ss52` | Maintenance → Log |
| `cc2.html` | `/cc2` | Site setup |
| `cc3.html` | `/cc3` | Profiles |
| `cb3_1.html` | `/cb3?da=1` | профиль 1, Basic |
| `cr3_1.html` | `/cr3?da=1` | профиль 1, TDM/SCPC RX |
| `ct3_1.html` | `/ct3?da=1` | профиль 1, TDM/SCPC TX |
| `cm3_1.html` | `/cm3?da=1` | профиль 1, Modulator |
| `cl3_1.html` | `/cl3?da=1` | профиль 1, TLC |
| `ca3_1.html` | `/ca3?da=1` | профиль 1, ACM |
| `cc4.html` | `/cc4` | Advanced → IP routing |
| `cc1.html` | `/cc1` | System → Save/load |

Чем страницы отличаются от UHP-20X 3.5:

- `ss40`: SW «UHP ACM S2 SCPC/Hub SW3», версия с суффиксом «-D2»; строка интерфейса
  «Demodulator» (без «-1»), Demodulator-2 нет;
- `ss33`: нет «Input: RX-x»; колонки `InLvl | SpI | State | Mod. | LDPC | SRoff | C/N | RX-offset`;
- `ss32`: «Modulation: 8PSK  FEC: 3/4» вместо «MODCOD/Rolloff/Pilots»;
- `cc2`: одна строка приёма «Receive» (поля как у Rx1: df, dn, do, dp, dr), Rx2 нет; `dq` —
  подстройка частоты приёма TDMA;
- `cc3`: лишняя колонка «Check», Autorun — «+» текстом, а не флажок;
- `cr3`: только «Demodulator enable» (`df`), частота, SymRate, Standard; нет Input select (`dj`)
  и LNB voltage (`dl`);
- `ct3`: S2-mode (`dd`: CCM / ACM-LF / ACM-SF) и FEC/MODCOD (`de`: «S2-QP-5/6», «DVB 3/4»),
  нет Pilots (`dg`) и Rolloff (`df`);
- `cm3`: TX level (−dBm) 1.0–36.0 (у 3.5 — до 46.0); вкладка «ACM» вместо «TDM ACM».
