# Contracts

Canonical schemas shared by the API, prompts, and examples.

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

This JSON Schema is loaded directly by the API and used for provider `response_format`. There is no Pydantic-generated duplicate. Keep `examples/stage1.example.json` valid; `scripts/check_repo.py` validates it.

The web and Android clients hand-write response types because they consume Stage 3/4 API payloads, not this Stage 1 schema. If those types drift, add a contract test rather than a second schema.

## Versioning

- Bump `schema_version` for breaking changes.
- Store `schema_version` on every `meals` row and every `llm_calls` row.

## Prompting

Send the schema via DeepInfra/MiMo/OpenCode Go `response_format.json_schema` with `strict: true` and `additionalProperties: false`. Do not send `detail`.
