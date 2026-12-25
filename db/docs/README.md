# Database diagrams

The physical diagram is generated from `db/sql/01-schema.sql`:

- `physical_db_model_a3.pdf` — one-page A3 landscape physical schema with all tables, columns, SQL types, keys, and foreign-key links;
- `physical_db_model_a3.html` — self-contained browser version of the physical schema;
- `physical_db_model.svg` and `physical_db_model.png` — vector and raster previews.

Regenerate it after changing the schema:

```bash
poetry run python scripts/generate_db_diagrams.py
```

The generator fails when the physical schema is outside the coursework target of 30–35 tables.

The logical model of the ten main business entities is drawn by hand from `db/migrations/`:

- `logical_er_diagram.excalidraw` — editable source, open it at [excalidraw.com](https://excalidraw.com);
- `logical_er_diagram.png` — image exported from the source.

When a migration changes these entities or their relations, edit the source and export the PNG again.

![Logical data model](logical_er_diagram.png)
