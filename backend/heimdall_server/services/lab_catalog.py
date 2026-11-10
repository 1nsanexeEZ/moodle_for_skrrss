"""Каталог практических занятий (РМ): что можно запустить, для какой дисциплины и как устроена пара.

У занятий с модемами team_size — сколько модемов в паре (у РМ № 2 и РМ № 3 — в группе).

Всё, что различается между занятиями, задаётся здесь, а не в API и не в кабинете. В кабинете
раздел называется «Практические занятия», в коде и API — по-прежнему labs.
"""

from typing import Final

from heimdall_server.schemas.labs import LabCatalogItem
from heimdall_server.services.rm2_progress import ROLES as RM2_ROLES
from heimdall_server.services.rm2_progress import TOPOLOGY as RM2_TOPOLOGY
from heimdall_server.services.rm3_progress import ROLES as RM3_ROLES
from heimdall_server.services.rm3_progress import TOPOLOGY as RM3_TOPOLOGY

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

# Частоты, адреса и SVLAN станций № 1 и № 2 заданы заданием (services/r448tn_progress.STATIONS).
R448TN_C_BAND_LAB: Final = LabCatalogItem(
    key="r448tn-c-band",
    discipline="skrrss",
    title="РМ № 1. Настройка Р-448ТН: С-диапазон, без КА",
    description=(
        "Студенты по заданию настраивают на модеме своей станции Site setup, профиль SCPC modem "
        "и IP routing, уровень передачи подбирают по C/N у корреспондента. Сервер сам "
        "опрашивает модемы станций № 1 и № 2 и считает процент выполнения по этапам."
    ),
    equipment="Модемы UHP-20X станций Р-448ТН из раздела «Модемы»",
    integration_status="server_polling",
    team_size=2,
    command_action="configure_modem",
    setup="modems",
    topology="r448tn",
)

# Значения задания, роли и правила проверки — в services/rm2_progress.
RM2_LAB: Final = LabCatalogItem(
    key="rm2",
    discipline="skrrss",
    title="РМ № 2. Точка-многоточка",
    description=(
        "Группа из 4 модемов: центр (DAMA hub), inroute (DAMA inroute) и две станции. Сервер сам "
        "опрашивает модемы и считает процент выполнения по этапам."
    ),
    equipment="Группа из 4 модемов раздела «Модемы»",
    integration_status="server_polling",
    team_size=len(RM2_ROLES),
    command_action="configure_modem",
    setup="modems",
    topology=RM2_TOPOLOGY,
)

# Значения задания, роли и правила проверки — в services/rm3_progress.
RM3_LAB: Final = LabCatalogItem(
    key="rm3",
    discipline="skrrss",
    title="РМ № 3. Звезда",
    description=(
        "Группа из 4 модемов: центр (MF hub) настраивает один курсант, три станции (Star station) "
        "— другой, за тремя компьютерами. Сервер сам опрашивает модемы и считает процент "
        "выполнения по этапам."
    ),
    equipment="Группа из 4 модемов CEL-20X раздела «Модемы»",
    integration_status="server_polling",
    team_size=len(RM3_ROLES),
    command_action="configure_modem",
    setup="modems",
    topology=RM3_TOPOLOGY,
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

RADIO_LAB: Final = LabCatalogItem(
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
)

# Порядок — как в кабинете. Остальные занятия (DAMA, SCPC, радиосвязь) из каталога убраны:
# новые запуски не создаются, но старые запуски и их оценки продолжают работать.
LAB_CATALOG: Final[tuple[LabCatalogItem, ...]] = (R448TN_C_BAND_LAB, RM2_LAB, RM3_LAB)

# Ключ из первой версии каталога: запуски, созданные под ним, продолжают работать.
LABS_BY_KEY: Final[dict[str, LabCatalogItem]] = {
    **{lab.key: lab for lab in LAB_CATALOG},
    **{lab.key: lab for lab in (UHP_DAMA_LAB, UHP_SCPC_LAB, RADIO_LAB)},
    LEGACY_UHP_LAB.key: LEGACY_UHP_LAB,
    "uhp-200-link-setup": LEGACY_UHP_LAB,
}

# Занятия, где вместо пары модемов группа. Размер группы — по её ролям.
_GROUP_SIZES: Final[dict[str, int]] = {RM2_TOPOLOGY: len(RM2_ROLES), RM3_TOPOLOGY: len(RM3_ROLES)}


def modems_in_group(topology: str | None) -> int:
    """Сколько модемов в группе занятия: у РМ № 2 и РМ № 3 по составу ролей, у остальных пара."""
    return _GROUP_SIZES.get(topology or "", 2)
