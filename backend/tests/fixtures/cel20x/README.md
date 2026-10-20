# Страницы реального CEL-20X

HTML-ответы модема CEL-20X (Software 3.8.1.40 от 21.02.2023, SN 20097360, адрес 10.215.17.103),
снятые 20.10.2026 с того же набора страниц только для чтения, что опрашивает сервер. Модем работал
в профиле 2 Star station без захвата несущей.

Отличия от UHP-20X 3.5.0.43 (`../uhp20x`), которые учитывает разбор:

- в Overview `SW: CEL-20X` вместо `SW: UHP-20X`;
- в Routing table после Destination есть колонка RIP — колонки ищутся по заголовку;
- у профиля Star station Demodulator 1 нельзя выключить: поле `df` скрытое (`value=1`).

| Файл | Страница |
|---|---|
| `ss40.html`, `ss37.html`, `ss33.html`, `ss32.html` | состояние |
| `cc2.html`, `cc3.html`, `cc4.html`, `cc1.html` | Site setup, Profiles, Routing table, Save/load |
| `cb3_2.html`, `cr3_2.html`, `ct3_2.html`, `cm3_2.html` | вкладки профиля 2 |
