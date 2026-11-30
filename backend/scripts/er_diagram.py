"""Print a Mermaid ER diagram generated from the SQLAlchemy models.

python -m scripts.er_diagram > ../docs/er-diagram.mmd
"""

from __future__ import annotations

import app.models  # noqa: F401  (registers tables)
from app.database.base import Base


def _type(column) -> str:  # noqa: ANN001
    name = type(column.type).__name__.lower()
    return {"utcdatetime": "datetime", "uuid": "uuid", "enum": "string", "json": "json"}.get(name, name)


def _single_unique(table) -> set[str]:  # noqa: ANN001
    return {list(u.columns)[0].name for u in table.constraints if u.__class__.__name__ == "UniqueConstraint" and len(u.columns) == 1}


def render() -> str:
    lines = ["erDiagram"]
    for table in Base.metadata.sorted_tables:
        lines.append(f"    {table.name} {{")
        for column in table.columns:
            keys = []
            if column.primary_key:
                keys.append("PK")
            if column.foreign_keys:
                keys.append("FK")
            if column.name in _single_unique(table):
                keys.append("UK")
            lines.append(f"        {_type(column)} {column.name}{' ' + ','.join(keys) if keys else ''}")
        lines.append("    }")
    for table in Base.metadata.sorted_tables:
        unique_single = _single_unique(table)
        for column in table.columns:
            for fk in column.foreign_keys:
                parent = fk.column.table.name
                child_card = "|o" if column.name in unique_single else "}o"
                parent_card = "|o" if column.nullable else "||"
                lines.append(f'    {parent} {parent_card}--{child_card} {table.name} : "{column.name}"')
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(render(), end="")
