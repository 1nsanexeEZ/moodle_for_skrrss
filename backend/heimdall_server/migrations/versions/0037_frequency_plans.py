"""frequency plans: дополнительные частотные планы РМ создаёт преподаватель

По умолчанию у каждого РМ один частотный план — № 1, он задан в коде. Встроенные планы № 2–6
убраны; новые планы с № 2 преподаватель создаёт сам, они хранятся в frequency_plans. Задание пары
с тех пор хранится в lab_pairs.assignment целиком, а у пар, запущенных раньше по плану № 2–6 без
сохранённого задания, сюда записываются значения того плана — проверка и задание у них не меняются.

Revision ID: 0037
Revises: 0036
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0037"
down_revision: str | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Значения убранных встроенных планов № 2–6 по ключу РМ — как их считал код до этой миграции.
LEGACY_PLANS: dict[str, dict[int, dict]] = {
    "r448tn-c-band": {
        2: {
            "station1": {
                "rx_khz": 3786366,
                "tx_khz": 6114762,
                "ip_address": "192.168.7.1",
                "svlan": 7,
                "pc_address": "192.168.7.207",
            },
            "station2": {
                "rx_khz": 3785238,
                "tx_khz": 6113634,
                "ip_address": "192.168.8.1",
                "svlan": 8,
                "pc_address": "192.168.8.208",
            },
        },
        3: {
            "station1": {
                "rx_khz": 3783366,
                "tx_khz": 6117762,
                "ip_address": "192.168.9.1",
                "svlan": 9,
                "pc_address": "192.168.9.209",
            },
            "station2": {
                "rx_khz": 3782238,
                "tx_khz": 6116634,
                "ip_address": "192.168.10.1",
                "svlan": 10,
                "pc_address": "192.168.10.210",
            },
        },
        4: {
            "station1": {
                "rx_khz": 3780366,
                "tx_khz": 6120762,
                "ip_address": "192.168.11.1",
                "svlan": 11,
                "pc_address": "192.168.11.211",
            },
            "station2": {
                "rx_khz": 3779238,
                "tx_khz": 6119634,
                "ip_address": "192.168.12.1",
                "svlan": 12,
                "pc_address": "192.168.12.212",
            },
        },
        5: {
            "station1": {
                "rx_khz": 3777366,
                "tx_khz": 6123762,
                "ip_address": "192.168.13.1",
                "svlan": 13,
                "pc_address": "192.168.13.213",
            },
            "station2": {
                "rx_khz": 3776238,
                "tx_khz": 6122634,
                "ip_address": "192.168.14.1",
                "svlan": 14,
                "pc_address": "192.168.14.214",
            },
        },
        6: {
            "station1": {
                "rx_khz": 3774366,
                "tx_khz": 6126762,
                "ip_address": "192.168.15.1",
                "svlan": 15,
                "pc_address": "192.168.15.215",
            },
            "station2": {
                "rx_khz": 3773238,
                "tx_khz": 6125634,
                "ip_address": "192.168.16.1",
                "svlan": 16,
                "pc_address": "192.168.16.216",
            },
        },
    },
    "rm2": {
        2: {
            "hub": {
                "rx_khz": 3811306,
                "ip_address": "192.168.17.1",
                "tx_khz": 6087458,
                "svlan": 17,
            },
            "inroute": {"rx_khz": 3810478, "ip_address": "192.168.17.2"},
            "station1": {
                "rx_khz": 3812542,
                "ip_address": "192.168.18.1",
                "tx_khz": 6088694,
                "svlan": 18,
            },
            "station2": {
                "rx_khz": 3812542,
                "ip_address": "192.168.19.1",
                "tx_khz": 6089522,
                "svlan": 19,
            },
        },
        3: {
            "hub": {
                "rx_khz": 3816306,
                "ip_address": "192.168.20.1",
                "tx_khz": 6082458,
                "svlan": 20,
            },
            "inroute": {"rx_khz": 3815478, "ip_address": "192.168.20.2"},
            "station1": {
                "rx_khz": 3817542,
                "ip_address": "192.168.21.1",
                "tx_khz": 6083694,
                "svlan": 21,
            },
            "station2": {
                "rx_khz": 3817542,
                "ip_address": "192.168.22.1",
                "tx_khz": 6084522,
                "svlan": 22,
            },
        },
        4: {
            "hub": {
                "rx_khz": 3821306,
                "ip_address": "192.168.23.1",
                "tx_khz": 6077458,
                "svlan": 23,
            },
            "inroute": {"rx_khz": 3820478, "ip_address": "192.168.23.2"},
            "station1": {
                "rx_khz": 3822542,
                "ip_address": "192.168.24.1",
                "tx_khz": 6078694,
                "svlan": 24,
            },
            "station2": {
                "rx_khz": 3822542,
                "ip_address": "192.168.25.1",
                "tx_khz": 6079522,
                "svlan": 25,
            },
        },
        5: {
            "hub": {
                "rx_khz": 3826306,
                "ip_address": "192.168.26.1",
                "tx_khz": 6072458,
                "svlan": 26,
            },
            "inroute": {"rx_khz": 3825478, "ip_address": "192.168.26.2"},
            "station1": {
                "rx_khz": 3827542,
                "ip_address": "192.168.27.1",
                "tx_khz": 6073694,
                "svlan": 27,
            },
            "station2": {
                "rx_khz": 3827542,
                "ip_address": "192.168.28.1",
                "tx_khz": 6074522,
                "svlan": 28,
            },
        },
        6: {
            "hub": {
                "rx_khz": 3831306,
                "ip_address": "192.168.30.1",
                "tx_khz": 6067458,
                "svlan": 30,
            },
            "inroute": {"rx_khz": 3830478, "ip_address": "192.168.30.2"},
            "station1": {
                "rx_khz": 3832542,
                "ip_address": "192.168.31.1",
                "tx_khz": 6068694,
                "svlan": 31,
            },
            "station2": {
                "rx_khz": 3832542,
                "ip_address": "192.168.32.1",
                "tx_khz": 6069522,
                "svlan": 32,
            },
        },
    },
    "rm3": {
        2: {
            "forward": {"rx_khz": 11305000, "tx_khz": 14105000},
            "tdma1": {"rx_khz": 11310394, "tx_khz": 14110394},
            "tdma2": {"rx_khz": 11311222, "tx_khz": 14111222},
            "hub": {"ip_address": "192.168.40.1", "svlan": 40, "pc_address": "192.168.40.2"},
            "station1": {"ip_address": "192.168.41.1", "svlan": 41, "pc_address": "192.168.41.2"},
            "station2": {"ip_address": "192.168.42.1", "svlan": 42, "pc_address": "192.168.42.2"},
            "station3": {"ip_address": "192.168.43.1", "svlan": 43, "pc_address": "192.168.43.2"},
        },
        3: {
            "forward": {"rx_khz": 11290000, "tx_khz": 14090000},
            "tdma1": {"rx_khz": 11295394, "tx_khz": 14095394},
            "tdma2": {"rx_khz": 11296222, "tx_khz": 14096222},
            "hub": {"ip_address": "192.168.50.1", "svlan": 50, "pc_address": "192.168.50.2"},
            "station1": {"ip_address": "192.168.51.1", "svlan": 51, "pc_address": "192.168.51.2"},
            "station2": {"ip_address": "192.168.52.1", "svlan": 52, "pc_address": "192.168.52.2"},
            "station3": {"ip_address": "192.168.53.1", "svlan": 53, "pc_address": "192.168.53.2"},
        },
        4: {
            "forward": {"rx_khz": 11275000, "tx_khz": 14075000},
            "tdma1": {"rx_khz": 11280394, "tx_khz": 14080394},
            "tdma2": {"rx_khz": 11281222, "tx_khz": 14081222},
            "hub": {"ip_address": "192.168.60.1", "svlan": 60, "pc_address": "192.168.60.2"},
            "station1": {"ip_address": "192.168.61.1", "svlan": 61, "pc_address": "192.168.61.2"},
            "station2": {"ip_address": "192.168.62.1", "svlan": 62, "pc_address": "192.168.62.2"},
            "station3": {"ip_address": "192.168.63.1", "svlan": 63, "pc_address": "192.168.63.2"},
        },
        5: {
            "forward": {"rx_khz": 11260000, "tx_khz": 14060000},
            "tdma1": {"rx_khz": 11265394, "tx_khz": 14065394},
            "tdma2": {"rx_khz": 11266222, "tx_khz": 14066222},
            "hub": {"ip_address": "192.168.70.1", "svlan": 70, "pc_address": "192.168.70.2"},
            "station1": {"ip_address": "192.168.71.1", "svlan": 71, "pc_address": "192.168.71.2"},
            "station2": {"ip_address": "192.168.72.1", "svlan": 72, "pc_address": "192.168.72.2"},
            "station3": {"ip_address": "192.168.73.1", "svlan": 73, "pc_address": "192.168.73.2"},
        },
        6: {
            "forward": {"rx_khz": 11245000, "tx_khz": 14045000},
            "tdma1": {"rx_khz": 11250394, "tx_khz": 14050394},
            "tdma2": {"rx_khz": 11251222, "tx_khz": 14051222},
            "hub": {"ip_address": "192.168.80.1", "svlan": 80, "pc_address": "192.168.80.2"},
            "station1": {"ip_address": "192.168.81.1", "svlan": 81, "pc_address": "192.168.81.2"},
            "station2": {"ip_address": "192.168.82.1", "svlan": 82, "pc_address": "192.168.82.2"},
            "station3": {"ip_address": "192.168.83.1", "svlan": 83, "pc_address": "192.168.83.2"},
        },
    },
}


def upgrade() -> None:
    op.create_table(
        "frequency_plans",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("topology", sa.String(length=20), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("assignment", JSONB(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_frequency_plans")),
        sa.UniqueConstraint("topology", "number", name=op.f("uq_frequency_plans_topology")),
    )
    connection = op.get_bind()
    rows = connection.execute(
        sa.text(
            "SELECT p.id, p.frequency_plan, l.lab_key FROM lab_pairs p "
            "JOIN lab_launches l ON l.id = p.launch_id "
            "WHERE p.assignment IS NULL AND p.frequency_plan > 1"
        )
    ).all()
    for pair_id, plan, lab_key in rows:
        values = LEGACY_PLANS.get(lab_key, {}).get(plan)
        if values is None:
            continue
        connection.execute(
            sa.text("UPDATE lab_pairs SET assignment = CAST(:value AS JSONB) WHERE id = :id"),
            {"value": json.dumps(values), "id": pair_id},
        )


def downgrade() -> None:
    op.drop_table("frequency_plans")
