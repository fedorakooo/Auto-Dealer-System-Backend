# Database diagrams

The physical diagram is generated from the schema that `db/migrations/` produces:

- `physical_db_model_a3.pdf` — one-page A3 landscape physical schema with all tables, columns, SQL types, keys, and foreign-key links;
- `physical_db_model_a3.html` — self-contained browser version of the physical schema;
- `physical_db_model.svg` and `physical_db_model.png` — vector and raster previews.

Regenerate it after adding a migration:

```bash
python scripts/generate_db_diagrams.py
```

The generator applies every migration to a throwaway `postgres:12` container and reads tables, columns, and keys from the PostgreSQL catalog. It needs only the Python standard library and:

- Docker — runs PostgreSQL and Graphviz; the first run builds a small local `auto-dealer-graphviz` image;
- Chrome, Chromium, or Edge — prints the PDF; set `CHROME_PATH` if the browser is not found.

Every table must belong to exactly one zone. When a migration adds, renames, or drops a table, the generator fails until `ZONES` in the script is updated.

How to read the flags:

- `PK`, `FK`, `NN` — primary key, foreign key, `NOT NULL`; `NN` is omitted for primary key columns, which are always `NOT NULL`;
- `UQ` — the column is unique on its own; composite unique constraints and partial unique indexes are not shown;
- a composite foreign key is drawn as one link, and all its columns are marked `FK`.

The logical model of the ten main business entities is drawn by hand from `db/migrations/`:

- `logical_er_diagram.excalidraw` — editable source, open it at [excalidraw.com](https://excalidraw.com);
- `logical_er_diagram.png` — image exported from the source.

When a migration changes these entities or their relations, edit the source and export the PNG again.

![Logical data model](logical_er_diagram.png)
