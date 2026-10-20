"""Каталог лабораторных: что можно запустить, для какой дисциплины и как устроена пара.

Всё, что различается между лабораторными, задаётся здесь, а не в API и не в кабинете.
"""

from typing import Final

from heimdall_server.schemas.labs import LabCatalogItem

UHP_DAMA_LAB: Final = LabCatalogItem(
    key="uhp-dama-link",
    discipline="skrrss",
    title="Связь DAMA: центр и станция",
    description=(
        "Преподаватель назначает в паре центр (DAMA hub) и станцию (DAMA station), студенты "
        "настраивают профиль 1. Сервер сам опрашивает модемы и проверяет прямой и обратный "
        "канал, разрешение станции в Return channel и реальную связь между рабочими местами."
    ),
    equipment="Модемы UHP-20X / CEL-20X из раздела «Модемы»",
    integration_status="server_polling",
    team_size=2,
    command_action="configure_modem",
    setup="modems",
    topology="dama",
)

UHP_SCPC_LAB: Final = LabCatalogItem(
    key="uhp-scpc-link",
    discipline="skrrss",
    title="Связь SCPC «точка-точка» между модемами UHP-20X",
    description=(
        "Студенты настраивают свои модемы так, чтобы между ними поднялась связь. Сервер сам "
        "опрашивает модемы и показывает процент выполнения по этапам: профиль, тракты, частоты, "
        "передача, связь, маршрутизация SVLAN и сохранение конфигурации."
    ),
    equipment="Модемы UHP-20X из раздела «Модемы»",
    integration_status="server_polling",
    team_size=2,
    command_action="configure_modem",
    setup="modems",
    topology="scpc",
)

# Первая версия UHP-лабораторной: модем опрашивало приложение студента. В каталоге её больше
# нет, но старые запуски и клиенты продолжают работать.
LEGACY_UHP_LAB: Final = LabCatalogItem(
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
)

LAB_CATALOG: Final[tuple[LabCatalogItem, ...]] = (
    UHP_DAMA_LAB,
    UHP_SCPC_LAB,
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
    LEGACY_UHP_LAB.key: LEGACY_UHP_LAB,
    "uhp-200-link-setup": LEGACY_UHP_LAB,
}
