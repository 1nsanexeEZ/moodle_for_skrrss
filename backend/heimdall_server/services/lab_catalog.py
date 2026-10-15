"""Каталог лабораторных: что можно запустить, для какой дисциплины и как устроена пара.

Всё, что различается между лабораторными, задаётся здесь, а не в API и не в кабинете.
"""

from typing import Final

from heimdall_server.schemas.labs import LabCatalogItem

LAB_CATALOG: Final[tuple[LabCatalogItem, ...]] = (
    LabCatalogItem(
        key="uhp-20x-link-setup",
        discipline="skrrss",
        title="Проверка пары спутниковых модемов UHP-20X",
        description=(
            "Только чтение состояния двух модемов по подтверждённым страницам веб-интерфейса. "
            "Связь между модемами автоматически пока не подтверждается."
        ),
        equipment="UHP-20X (прошивка из предоставленного pcapng)",
        integration_status="read_only",
        team_size=2,
        command_action="collect_observation",
    ),
    LabCatalogItem(
        key="radio-net-basic",
        discipline="skrs",
        title="Радиосвязь на одной частоте (заготовка)",
        description=(
            "Две станции эмулятора в приложении студента: питание, частота, режим и передача. "
            "Сервер видит состояние станций пары и зафиксированные передачи. "
            "Это заготовка для проверки цепочки, учебный сценарий будет позже."
        ),
        equipment="Программный эмулятор радиостанции (приложение студента)",
        integration_status="simulator",
        team_size=2,
        command_action="operate_station",
    ),
)

# Ключ из первой версии каталога: запуски, созданные под ним, продолжают работать.
LABS_BY_KEY: Final[dict[str, LabCatalogItem]] = {
    **{lab.key: lab for lab in LAB_CATALOG},
    "uhp-200-link-setup": LAB_CATALOG[0],
}
