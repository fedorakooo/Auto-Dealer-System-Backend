# Database diagrams

The diagrams are generated from `db/sql/01-schema.sql`:

- `physical_db_model_a3.pdf` — one-page A3 landscape physical schema with all tables, columns, SQL types, keys, and foreign-key links;
- `physical_db_model_a3.html` — self-contained browser version of the physical schema;
- `physical_db_model.svg` and `physical_db_model.png` — vector and raster previews;
- `logical_er_diagram_a3.pdf` — one-page A3 logical model of the nine main business entities;
- `logical_er_diagram_a3.html`, `.svg`, and `.png` — browser, vector, and raster versions.

Regenerate all artifacts after changing the schema:

```bash
poetry run python scripts/generate_db_diagrams.py
```

The generator fails when the physical schema is outside the coursework target of 30–35 tables.
