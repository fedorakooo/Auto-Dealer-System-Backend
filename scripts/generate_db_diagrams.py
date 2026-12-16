from __future__ import annotations

import html
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "db" / "sql" / "01-schema.sql"
OUTPUT_DIR = ROOT / "db" / "docs"


@dataclass(frozen=True)
class Column:
    name: str
    sql_type: str
    primary_key: bool
    foreign_key: bool
    unique: bool
    not_null: bool
    reference: tuple[str, str] | None


@dataclass(frozen=True)
class Table:
    name: str
    columns: tuple[Column, ...]


ZONES = {
    "identity": (
        "Пользователи и дилерская сеть",
        {
            "users",
            "customers",
            "customer_addresses",
            "employee_profiles",
            "cities",
            "dealerships",
        },
    ),
    "catalog": (
        "Каталог и автомобили",
        {
            "body_types",
            "engines",
            "transmissions",
            "models",
            "features",
            "model_features",
            "model_media",
            "vehicles",
            "vehicle_media",
            "vehicle_status_history",
            "vehicle_price_history",
        },
    ),
    "sales": (
        "Продажи и клиентские операции",
        {
            "orders",
            "order_payments",
            "order_status_history",
            "custom_orders",
            "custom_order_features",
            "favorites",
            "reviews",
            "test_drive_requests",
            "test_drive_status_history",
        },
    ),
    "service": (
        "Сервис и запчасти",
        {
            "service_catalog",
            "service_appointments",
            "service_orders",
            "service_order_items",
            "spare_parts",
            "dealership_part_inventory",
        },
    ),
    "platform": (
        "Служебный контур",
        {"outbox_events", "idempotency_keys"},
    ),
}


def split_items(body: str) -> list[str]:
    items: list[str] = []
    start = 0
    depth = 0
    for index, character in enumerate(body):
        if character == "(":
            depth += 1
        elif character == ")":
            depth -= 1
        elif character == "," and depth == 0:
            items.append(body[start:index].strip())
            start = index + 1
    tail = body[start:].strip()
    if tail:
        items.append(tail)
    return items


def parse_schema(schema: str) -> list[Table]:
    tables: list[Table] = []
    pattern = re.compile(r"CREATE TABLE\s+(\w+)\s*\((.*?)\n\);", re.IGNORECASE | re.DOTALL)

    for match in pattern.finditer(schema):
        table_name, body = match.groups()
        items = split_items(body)
        composite_primary_keys: set[str] = set()
        for item in items:
            primary_key_match = re.fullmatch(r"PRIMARY KEY\s*\(([^)]+)\)", item, re.IGNORECASE)
            if primary_key_match:
                composite_primary_keys.update(column.strip() for column in primary_key_match.group(1).split(","))

        columns: list[Column] = []
        for item in items:
            if re.match(r"^(PRIMARY KEY|UNIQUE|CHECK|CONSTRAINT)\b", item, re.IGNORECASE):
                continue
            column_match = re.match(r"^(\w+)\s+([A-Za-z_]+(?:\s*\([^)]*\))?)\s*(.*)$", item, re.DOTALL)
            if not column_match:
                continue
            name, sql_type, constraints = column_match.groups()
            reference_match = re.search(r"REFERENCES\s+(\w+)\s*\((\w+)\)", constraints, re.IGNORECASE)
            reference = reference_match.groups() if reference_match else None
            columns.append(
                Column(
                    name=name,
                    sql_type=re.sub(r"\s+", "", sql_type).lower(),
                    primary_key="PRIMARY KEY" in constraints.upper() or name in composite_primary_keys,
                    foreign_key=reference is not None,
                    unique="UNIQUE" in constraints.upper(),
                    not_null="NOT NULL" in constraints.upper(),
                    reference=reference,
                )
            )
        tables.append(Table(table_name, tuple(columns)))
    return tables


def dot_escape(value: str) -> str:
    return html.escape(value, quote=True)


def table_label(table: Table) -> str:
    rows = [
        '<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="3">',
        (
            '<TR><TD BGCOLOR="#3674a5" ALIGN="LEFT" COLSPAN="3">'
            f'<FONT COLOR="white" POINT-SIZE="10"><B>{dot_escape(table.name)}</B></FONT>'
            "</TD></TR>"
        ),
    ]
    for index, column in enumerate(table.columns):
        flags = " ".join(
            flag
            for flag, enabled in (
                ("PK", column.primary_key),
                ("FK", column.foreign_key),
                ("UQ", column.unique),
                ("NN", column.not_null),
            )
            if enabled
        )
        flags_text = dot_escape(flags) if flags else "&#160;"
        background = "#f5f8fb" if index % 2 == 0 else "#ffffff"
        rows.append(
            f'<TR><TD PORT="{dot_escape(column.name)}" BGCOLOR="{background}" ALIGN="LEFT">'
            f'<FONT POINT-SIZE="8">{dot_escape(column.name)}</FONT></TD>'
            f'<TD BGCOLOR="{background}" ALIGN="LEFT"><FONT COLOR="#5c6773" POINT-SIZE="7">'
            f"{flags_text}</FONT></TD>"
            f'<TD BGCOLOR="{background}" ALIGN="RIGHT"><FONT FACE="monospace" COLOR="#5c6773" '
            f'POINT-SIZE="7">{dot_escape(column.sql_type)}</FONT></TD></TR>'
        )
    rows.append("</TABLE>")
    return "".join(rows)


def physical_dot(tables: list[Table]) -> str:
    table_by_name = {table.name: table for table in tables}
    lines = [
        "digraph database_schema {",
        '  graph [rankdir=TB, bgcolor="#f7f9fb", pad="0.18", nodesep="0.18", ranksep="0.85",',
        "         splines=ortho, overlap=false, compound=true, newrank=true, outputorder=edgesfirst,",
        '         size="16.1,10.9!", ratio=compress, fontname="Arial", fontsize=11];',
        '  node [shape=plain, fontname="Arial"];',
        '  edge [color="#96a3b0", penwidth=0.7, arrowsize=0.45, arrowhead=vee];',
    ]

    assigned: set[str] = set()
    for zone_key, (zone_label, members) in ZONES.items():
        lines.extend(
            [
                f"  subgraph cluster_{zone_key} {{",
                f'    label="{zone_label}";',
                '    color="#c9d3dc"; penwidth=0.8; style="rounded"; margin=10;',
                '    fontname="Arial"; fontsize=11; fontcolor="#334155";',
            ]
        )
        for table_name in sorted(members):
            table = table_by_name.get(table_name)
            if table is None:
                continue
            assigned.add(table_name)
            lines.append(f'    "{table.name}" [label=<{table_label(table)}>];')
        lines.append("  }")

    for table in tables:
        if table.name not in assigned:
            lines.append(f'  "{table.name}" [label=<{table_label(table)}>];')

    for table in tables:
        for column in table.columns:
            if column.reference is None:
                continue
            referenced_table, referenced_column = column.reference
            lines.append(f'  "{table.name}":"{column.name}":e -> "{referenced_table}":"{referenced_column}":w;')
    lines.append("}")
    return "\n".join(lines) + "\n"


def logical_dot() -> str:
    nodes = {
        "user": ("Пользователь", "учётная запись и роль"),
        "customer": ("Клиент", "профиль, адреса, избранное"),
        "dealership": ("Дилерский центр", "персонал, склад, сервис"),
        "model": ("Модель автомобиля", "двигатель, КПП, опции"),
        "vehicle": ("Автомобиль", "VIN, цена, статус, медиа"),
        "order": ("Заказ", "оплата и история статусов"),
        "custom_order": ("Индивидуальный заказ", "конфигурация под клиента"),
        "test_drive": ("Тест-драйв", "заявка и история статусов"),
        "service_order": ("Сервисный заказ", "работы, запись, запчасти"),
    }
    edges = (
        ("user", "customer", "1 : 0..1"),
        ("customer", "order", "1 : N"),
        ("customer", "custom_order", "1 : N"),
        ("customer", "test_drive", "1 : N"),
        ("customer", "service_order", "1 : N"),
        ("dealership", "vehicle", "1 : N"),
        ("dealership", "order", "1 : N"),
        ("dealership", "service_order", "1 : N"),
        ("model", "vehicle", "1 : N"),
        ("model", "custom_order", "1 : N"),
        ("vehicle", "order", "1 : 0..1"),
        ("vehicle", "test_drive", "1 : N"),
        ("vehicle", "service_order", "1 : N"),
    )
    lines = [
        "digraph logical_model {",
        '  graph [rankdir=LR, bgcolor="#f7f9fb", pad="0.35", nodesep="0.55", ranksep="0.9",',
        '         splines=ortho, overlap=false, outputorder=edgesfirst, size="16.1,10.9!", ratio=compress];',
        '  node [shape=plain, fontname="Arial"];',
        '  edge [color="#7c8b99", penwidth=1.0, arrowsize=0.55, arrowhead=none,',
        '        fontname="Arial", fontsize=9, fontcolor="#52606d"];',
    ]
    for node_id, (name, description) in nodes.items():
        label = (
            '<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="7">'
            f'<TR><TD BGCOLOR="#3674a5"><FONT COLOR="white" POINT-SIZE="13"><B>{name}</B></FONT></TD></TR>'
            f'<TR><TD BGCOLOR="white"><FONT COLOR="#52606d" POINT-SIZE="9">{description}</FONT></TD></TR>'
            "</TABLE>"
        )
        lines.append(f'  "{node_id}" [label=<{label}>];')
    for source, target, cardinality in edges:
        lines.append(f'  "{source}" -> "{target}" [xlabel="{cardinality}"];')
    lines.append("}")
    return "\n".join(lines) + "\n"


def accessible_svg(svg: str, slug: str, title: str, description: str) -> str:
    svg = re.sub(r"<\?xml.*?\?>\s*", "", svg, flags=re.DOTALL)
    svg = re.sub(r"<!DOCTYPE.*?>\s*", "", svg, flags=re.DOTALL)
    svg = svg.replace(
        "<svg ",
        f'<svg role="img" aria-labelledby="{slug}-title {slug}-desc" ',
        1,
    )
    svg_opening = re.search(r"<svg\b[^>]*>", svg)
    if svg_opening is None:
        raise ValueError("Graphviz output does not contain an SVG root")
    opening_end = svg_opening.end()
    accessibility = (
        f'<title id="{slug}-title">{html.escape(title)}</title><desc id="{slug}-desc">{html.escape(description)}</desc>'
    )
    return svg[:opening_end] + accessibility + svg[opening_end:]


def html_document(svg: str, title: str, eyebrow: str, summary: str) -> str:
    return f"""<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)}</title>
  <style>
    @page {{ size: A3 landscape; margin: 8mm; }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; background: #f7f9fb; color: #263746; font-family: Arial, sans-serif; }}
    main {{ width: 100%; padding: 20px 24px 16px; }}
    .eyebrow {{
      margin: 0 0 4px;
      color: #5c6773;
      font: 600 11px/1.2 monospace;
      letter-spacing: .12em;
      text-transform: uppercase;
    }}
    h1 {{ margin: 0; font-size: 26px; line-height: 1.15; font-weight: 600; }}
    .summary {{ margin: 6px 0 14px; color: #5c6773; font-size: 12px; }}
    .diagram {{ width: 100%; overflow-x: auto; }}
    .diagram svg {{ display: block; width: 100%; min-width: 1584px; height: auto; }}
    @media print {{
      body, main {{ margin: 0; padding: 0; overflow: hidden; }}
      .eyebrow, h1, .summary {{ display: none; }}
      .diagram {{ overflow-x: visible; }}
      .diagram svg {{ min-width: 0; width: auto; height: auto; max-width: 100%; max-height: 281mm; margin: 0 auto; }}
    }}
  </style>
</head>
<body>
  <main>
    <p class="eyebrow">{html.escape(eyebrow)}</p>
    <h1>{html.escape(title)}</h1>
    <p class="summary">{html.escape(summary)}</p>
    <div class="diagram">{svg}</div>
  </main>
</body>
</html>
"""


def render(name: str, dot_source: str, title: str, description: str, summary: str) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    dot_path = OUTPUT_DIR / f"{name}.dot"
    svg_path = OUTPUT_DIR / f"{name}.svg"
    png_path = OUTPUT_DIR / f"{name}.png"
    pdf_path = OUTPUT_DIR / f"{name}_a3.pdf"
    html_path = OUTPUT_DIR / f"{name}_a3.html"

    dot_path.write_text(dot_source, encoding="utf-8")
    subprocess.run(["dot", "-Tsvg", str(dot_path), "-o", str(svg_path)], check=True)
    subprocess.run(["dot", "-Tpng", "-Gdpi=200", str(dot_path), "-o", str(png_path)], check=True)

    svg = accessible_svg(svg_path.read_text(encoding="utf-8"), name, title, description)
    svg_path.write_text(svg, encoding="utf-8")
    html_path.write_text(
        html_document(svg, title, "Auto Dealer System · схема БД", summary),
        encoding="utf-8",
    )
    subprocess.run(
        [
            "google-chrome",
            "--headless",
            "--disable-gpu",
            "--no-sandbox",
            "--no-pdf-header-footer",
            f"--print-to-pdf={pdf_path}",
            html_path.as_uri(),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )


def main() -> None:
    tables = parse_schema(SCHEMA_PATH.read_text(encoding="utf-8"))
    if not 30 <= len(tables) <= 35:
        raise SystemExit(f"Expected 30–35 tables, found {len(tables)}")

    render(
        "physical_db_model",
        physical_dot(tables),
        "Физическая модель базы данных",
        "Полная физическая схема PostgreSQL из 34 таблиц с колонками, типами, ключами и связями.",
        f"PostgreSQL · {len(tables)} таблицы · PK/FK/UQ/NN · формат A3 landscape",
    )
    render(
        "logical_er_diagram",
        logical_dot(),
        "Логическая модель автодилерской системы",
        "Девять ключевых бизнес-сущностей и кардинальности основных отношений между ними.",
        "Концептуальный уровень · 9 сущностей · основные кардинальности",
    )
    print(f"Generated physical and logical diagrams from {len(tables)} tables")


if __name__ == "__main__":
    main()
