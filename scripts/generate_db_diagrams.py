from __future__ import annotations

import html
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = ROOT / "db" / "migrations"
OUTPUT_DIR = ROOT / "db" / "docs"

# Same major version as the database service in docker-compose.yaml and CI.
POSTGRES_IMAGE = "postgres:12"
POSTGRES_START_TIMEOUT_SECONDS = 60
GRAPHVIZ_IMAGE = "auto-dealer-graphviz"
# Liberation Sans has the same metrics as Arial, so labels fit their boxes in the browser too.
GRAPHVIZ_DOCKERFILE = """\
FROM debian:bookworm-slim
RUN apt-get update \\
    && apt-get install -y --no-install-recommends graphviz fonts-liberation fonts-dejavu-core \\
    && rm -rf /var/lib/apt/lists/*
"""

CATALOG_QUERY = """
SELECT json_agg(json_build_object(
    'name', c.relname,
    'columns', (
        SELECT json_agg(json_build_object(
            'name', a.attname,
            'type', format_type(a.atttypid, a.atttypmod),
            'serial', coalesce(pg_get_expr(d.adbin, d.adrelid) LIKE 'nextval(%', false),
            'not_null', a.attnotnull,
            'primary_key', EXISTS (
                SELECT 1 FROM pg_constraint k
                WHERE k.conrelid = c.oid AND k.contype = 'p' AND a.attnum = ANY (k.conkey)
            ),
            'foreign_key', EXISTS (
                SELECT 1 FROM pg_constraint k
                WHERE k.conrelid = c.oid AND k.contype = 'f' AND a.attnum = ANY (k.conkey)
            ),
            'unique', EXISTS (
                SELECT 1 FROM pg_constraint k
                WHERE k.conrelid = c.oid AND k.contype = 'u' AND k.conkey = ARRAY[a.attnum]
            )
        ) ORDER BY a.attnum)
        FROM pg_attribute a
        LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
        WHERE a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
    ),
    'foreign_keys', (
        SELECT coalesce(json_agg(json_build_object(
            'column', source.attname,
            'referenced_table', k.confrelid::regclass::text,
            'referenced_column', target.attname
        ) ORDER BY k.conkey, k.conname), '[]'::json)
        FROM pg_constraint k
        JOIN pg_attribute source ON source.attrelid = k.conrelid AND source.attnum = k.conkey[1]
        JOIN pg_attribute target ON target.attrelid = k.confrelid AND target.attnum = k.confkey[1]
        WHERE k.conrelid = c.oid AND k.contype = 'f'
    )
) ORDER BY c.relname)
FROM pg_class c
WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p')
"""

# Catalog type names mapped to the spelling used in the migrations.
TYPE_ALIASES = {
    "character varying": "varchar",
    "timestamp with time zone": "timestamptz",
    "numeric": "decimal",
}
SERIAL_TYPES = {"integer": "serial", "bigint": "bigserial"}


@dataclass(frozen=True)
class Column:
    name: str
    sql_type: str
    primary_key: bool
    foreign_key: bool
    unique: bool
    not_null: bool


@dataclass(frozen=True)
class ForeignKey:
    """Foreign key link; a composite key is represented by its first column pair."""

    column: str
    referenced_table: str
    referenced_column: str


@dataclass(frozen=True)
class Table:
    name: str
    columns: tuple[Column, ...]
    foreign_keys: tuple[ForeignKey, ...]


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
            "dealership_media",
            "dealership_reviews",
            "dealership_review_comments",
        },
    ),
    "catalog": (
        "Каталог и автомобили",
        {
            "body_types",
            "engines",
            "transmissions",
            "models",
            "trims",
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


def run_docker(*arguments: str, stdin: str | None = None) -> bytes:
    """Runs a Docker command and returns its standard output."""
    result = subprocess.run(
        ["docker", *arguments],
        input=None if stdin is None else stdin.encode("utf-8"),
        capture_output=True,
    )
    if result.returncode != 0:
        raise SystemExit(f"docker {arguments[0]} failed: {result.stderr.decode('utf-8', 'replace').strip()}")
    return result.stdout


def wait_for_postgres(container: str) -> None:
    # The init-time server listens only on the Unix socket, so probe TCP to skip it.
    deadline = time.monotonic() + POSTGRES_START_TIMEOUT_SECONDS
    probe = ["docker", "exec", container, "pg_isready", "-q", "-h", "127.0.0.1", "-U", "postgres"]
    while subprocess.run(probe, capture_output=True).returncode != 0:
        if time.monotonic() > deadline:
            raise SystemExit("PostgreSQL did not start in time")
        time.sleep(0.3)


@contextmanager
def throwaway_postgres() -> Iterator[str]:
    """Starts an isolated PostgreSQL container and removes it afterwards."""
    container = f"auto-dealer-schema-{uuid.uuid4().hex[:12]}"
    try:
        run_docker(
            "run",
            "--detach",
            "--rm",
            "--network=none",
            "--tmpfs=/var/lib/postgresql/data",
            "--env=POSTGRES_HOST_AUTH_METHOD=trust",
            f"--name={container}",
            POSTGRES_IMAGE,
            "-c",
            "fsync=off",
        )
        wait_for_postgres(container)
        yield container
    finally:
        subprocess.run(["docker", "rm", "--force", container], capture_output=True)


def run_psql(container: str, sql: str) -> str:
    options = ("--no-psqlrc", "--quiet", "--tuples-only", "--no-align", "--single-transaction")
    command = ("psql", "--username=postgres", "--set=ON_ERROR_STOP=1", *options, "--file=-")
    return run_docker("exec", "--interactive", container, *command, stdin=sql).decode("utf-8")


def column_type(catalog_type: str, serial: bool) -> str:
    if serial:
        return SERIAL_TYPES.get(catalog_type, catalog_type)
    base, separator, modifier = catalog_type.partition("(")
    return TYPE_ALIASES.get(base, base) + separator + modifier


def load_tables() -> list[Table]:
    """Applies all migrations to an empty database and reads the resulting tables from its catalog."""
    with throwaway_postgres() as container:
        for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
            print(f"Applying {path.name}")
            run_psql(container, path.read_text(encoding="utf-8"))
        catalog = json.loads(run_psql(container, CATALOG_QUERY))

    return [
        Table(
            name=table["name"],
            columns=tuple(
                Column(
                    name=column["name"],
                    sql_type=column_type(column["type"], column["serial"]),
                    primary_key=column["primary_key"],
                    foreign_key=column["foreign_key"],
                    unique=column["unique"],
                    # A primary key is always NOT NULL, so the flag would only add noise.
                    not_null=column["not_null"] and not column["primary_key"],
                )
                for column in table["columns"]
            ),
            foreign_keys=tuple(ForeignKey(**foreign_key) for foreign_key in table["foreign_keys"]),
        )
        for table in catalog
    ]


def check_zones(tables: list[Table]) -> None:
    """Fails when the zones and the migrated schema list different tables."""
    zoned = [name for _, members in ZONES.values() for name in members]
    actual = {table.name for table in tables}
    problems = {
        "tables without a zone": actual - set(zoned),
        "zone entries without a table": set(zoned) - actual,
        "tables in several zones": {name for name in zoned if zoned.count(name) > 1},
    }
    messages = [f"{problem}: {', '.join(sorted(names))}" for problem, names in problems.items() if names]
    if messages:
        raise SystemExit("Update ZONES; " + "; ".join(messages))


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
            table = table_by_name[table_name]
            lines.append(f'    "{table.name}" [label=<{table_label(table)}>];')
        lines.append("  }")

    for table in tables:
        for key in table.foreign_keys:
            lines.append(f'  "{table.name}":"{key.column}":e -> "{key.referenced_table}":"{key.referenced_column}":w;')
    lines.append("}")
    return "\n".join(lines) + "\n"


def restore_svg_scale(svg: str) -> str:
    """Replaces the scale that Graphviz rounds to two decimals, which clips the right edge of the drawing."""
    view_box = re.search(r'viewBox="0\.00 0\.00 ([\d.]+) [\d.]+"', svg)
    background = re.search(r'<polygon [^>]*points="(-?[\d.]+),\S+ \S+ \S+ (-?[\d.]+),', svg)
    if view_box is None or background is None:
        raise ValueError("Graphviz output does not contain a view box and a background")
    scale = float(view_box[1]) / (float(background[2]) - float(background[1]))
    return re.sub(r"scale\([\d.]+ [\d.]+\)", f"scale({scale:.6f} {scale:.6f})", svg, count=1)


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


def run_dot(dot_source: str, *options: str) -> bytes:
    return run_docker(
        "run", "--rm", "--interactive", "--network=none", GRAPHVIZ_IMAGE, "dot", *options, stdin=dot_source
    )


def find_chrome() -> str:
    """Returns a Chromium-based browser executable; CHROME_PATH overrides the lookup."""
    program_files = [os.environ.get(name, "") for name in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
    candidates = [
        os.environ.get("CHROME_PATH", ""),
        "google-chrome",
        "google-chrome-stable",
        "chromium",
        "chromium-browser",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        *(str(Path(root, "Google", "Chrome", "Application", "chrome.exe")) for root in program_files if root),
        *(str(Path(root, "Microsoft", "Edge", "Application", "msedge.exe")) for root in program_files if root),
    ]
    for candidate in candidates:
        executable = shutil.which(candidate) if candidate else None
        if executable:
            return executable
    raise SystemExit("Chrome, Chromium or Edge is required to print the PDF; set CHROME_PATH to its executable")


def print_pdf(chrome: str, html_path: Path, pdf_path: Path) -> None:
    pdf_path.unlink(missing_ok=True)
    # A separate profile keeps a running browser from taking over the headless command.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        subprocess.run(
            [
                chrome,
                "--headless",
                "--disable-gpu",
                "--no-sandbox",
                "--no-first-run",
                "--no-pdf-header-footer",
                f"--user-data-dir={profile}",
                f"--print-to-pdf={pdf_path}",
                html_path.as_uri(),
            ],
            check=True,
            capture_output=True,
        )
    if not pdf_path.exists():
        raise SystemExit(f"{chrome} did not create {pdf_path}")


def render(name: str, dot_source: str, title: str, description: str, summary: str) -> None:
    chrome = find_chrome()
    run_docker("build", "--quiet", f"--tag={GRAPHVIZ_IMAGE}", "-", stdin=GRAPHVIZ_DOCKERFILE)
    svg = accessible_svg(restore_svg_scale(run_dot(dot_source, "-Tsvg").decode("utf-8")), name, title, description)
    png = run_dot(dot_source, "-Tpng", "-Gdpi=200")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    html_path = OUTPUT_DIR / f"{name}_a3.html"
    (OUTPUT_DIR / f"{name}.dot").write_text(dot_source, encoding="utf-8")
    (OUTPUT_DIR / f"{name}.svg").write_text(svg, encoding="utf-8")
    (OUTPUT_DIR / f"{name}.png").write_bytes(png)
    html_path.write_text(
        html_document(svg, title, "Auto Dealer System · схема БД", summary),
        encoding="utf-8",
    )
    print_pdf(chrome, html_path, OUTPUT_DIR / f"{name}_a3.pdf")


def main() -> None:
    tables = load_tables()
    check_zones(tables)

    render(
        "physical_db_model",
        physical_dot(tables),
        "Физическая модель базы данных",
        f"Полная физическая схема PostgreSQL с колонками, типами, ключами и связями. Таблиц: {len(tables)}.",
        f"PostgreSQL · таблиц: {len(tables)} · PK/FK/UQ/NN · формат A3 landscape",
    )
    print(f"Generated the physical diagram from {len(tables)} tables")


if __name__ == "__main__":
    main()
