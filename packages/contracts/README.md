# Contracts

Canonical schemas shared by the API, prompts, fixtures, and generated TypeScript types.

## Stage 1

`stage1.schema.json` is the canonical Stage 1 perception/OCR output.

- **No calories/macros** except transcribed `label_ocr[].per_100g` / `per_serving`.
- `photos[]` roles are client-supplied: `top_down`, `angle_45`, `scale`, `label`, `leftover`, `other`.
- `scale_readings[].reading_id` maps to `items[].scale_reading_id`; `tare_reset` resets the cumulative baseline.
- `label_ocr[]` is an array; each label maps to an item via `label_id` / `item_temp_id`.
- `items[].eaten_fraction` handles shared/leftover portions per item.
- `items[].photo_ids` records which views support the item.
- `box_norm` is optional `[x1,y1,x2,y2]` normalized 0–1.

## Source of truth

The Python Pydantic models in `apps/api/` must generate a schema byte-compatible with this file. Keep this file in sync and add a CI test that compares the generated schema.

## Versioning

- Bump `schema_version` for breaking changes.
- Store `schema_version` on every `meals` row and every `llm_calls` row.
- Fixtures live in `tests/fixtures/stage1/`.

## Prompting

Send the schema via DeepInfra/MiMo/OpenCode Go `response_format.json_schema` with `strict: true` and `additionalProperties: false`. Do not send `detail`.
