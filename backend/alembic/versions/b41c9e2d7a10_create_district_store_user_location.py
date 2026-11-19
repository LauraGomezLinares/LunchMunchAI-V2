"""crear ubicacion manual y comercios geograficos

Revision ID: b41c9e2d7a10
Revises: 217000085741
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b41c9e2d7a10"
down_revision: Union[str, None] = "217000085741"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "district",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("nombre", sa.String(length=80), nullable=False),
        sa.Column("provincia", sa.String(length=80), nullable=False),
        sa.Column("latitud", sa.Float(), nullable=False),
        sa.Column("longitud", sa.Float(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("nombre"),
    )
    op.create_index(op.f("ix_district_nombre"), "district", ["nombre"], unique=True)

    op.create_table(
        "store",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("nombre", sa.String(length=120), nullable=False),
        sa.Column("tipo", sa.String(length=20), nullable=False),
        sa.Column("direccion", sa.String(length=255), nullable=False),
        sa.Column("latitud", sa.Float(), nullable=False),
        sa.Column("longitud", sa.Float(), nullable=False),
        sa.Column("district_id", sa.Uuid(), nullable=True),
        sa.Column(
            "referencial", sa.Boolean(), nullable=False, server_default=sa.true()
        ),
        sa.ForeignKeyConstraint(["district_id"], ["district.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_store_district_id"), "store", ["district_id"], unique=False
    )

    with op.batch_alter_table("user") as batch_op:
        batch_op.add_column(sa.Column("district_id", sa.Uuid(), nullable=True))
        batch_op.create_foreign_key(
            "fk_user_district_id", "district", ["district_id"], ["id"]
        )
        batch_op.create_index(
            op.f("ix_user_district_id"), ["district_id"], unique=False
        )
        batch_op.add_column(
            sa.Column("direccion_referencia", sa.String(length=255), nullable=True)
        )

    op.create_index(
        "ix_pantryitem_usuario_id_fecha_caducidad",
        "pantryitem",
        ["usuario_id", "fecha_caducidad"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_pantryitem_usuario_id_fecha_caducidad",
        table_name="pantryitem",
    )
    with op.batch_alter_table("user") as batch_op:
        batch_op.drop_index(op.f("ix_user_district_id"))
        batch_op.drop_constraint("fk_user_district_id", type_="foreignkey")
        batch_op.drop_column("direccion_referencia")
        batch_op.drop_column("district_id")
    op.drop_index(op.f("ix_store_district_id"), table_name="store")
    op.drop_table("store")
    op.drop_index(op.f("ix_district_nombre"), table_name="district")
    op.drop_table("district")
