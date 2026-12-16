# Domain Docs

How the engineering skills should consume this repo's domain documentation
when exploring the codebase.

## Before exploring, read these

- `GLOSSARY.md` at the repo root.
- ADRs in `docs/adr/` that touch the area you're about to work in.

If these files do not exist, proceed silently. Do not flag their absence or
suggest creating them upfront. Domain-modeling creates them lazily when
terms or decisions actually get resolved.

## File structure

This repository uses a single-context layout:

- `GLOSSARY.md` at the repository root.
- `docs/adr/` for architecture decision records.

## Use the glossary's vocabulary

When naming a domain concept in an issue title, proposal, hypothesis, or
test name, use the term defined in `GLOSSARY.md`. Avoid synonyms the
glossary explicitly rejects.

If a concept is missing, reconsider whether the project uses it or note
the gap for domain-modeling.

## Flag ADR conflicts

If your output contradicts an existing ADR, surface the conflict explicitly
rather than silently overriding it.

## Coding style

Follow the user’s coding style and the existing conventions in the relevant codebase when writing or changing code.
