# pdf2statblock

Convert Dark Matter / D&D Beyond character-sheet PDFs into Atlas VTT
stat-block markdown (fields of the
`Dark-Matter-Character-Sheet.atlastemplate`).

## Usage

```bash
pip install pymupdf

python3 pdf2statblock.py <sheet.pdf> <output.md>   # character sheet
python3 pdf2statblock.py --ship <sheet.pdf> Ship.md  # ship pages only
```

Run without an output path to print to stdout.

## Supported layouts (auto-detected)

| Layout | Marker | Example sheets |
| --- | --- | --- |
| `dm-classic` | `RACE/SUBRACE` header | classic D&D Beyond / Dark Matter export |
| `ddb2024` | `CLASS & LEVEL` header | D&D Beyond 2024-rules export |
| `cayde` | `SPECIES` + `HIT DICE` header | custom Gunslinger sheet |

## What it extracts

- Frontmatter for every template field it can find: identity (name,
  species, class, subclass, level, background, alignment), ability
  scores, saving throws, skill overrides with derived ◆/❖ proficiency
  glyphs, AC, initiative, speed, HP (always the max), hit dice and pool,
  passives, languages, armor/weapon/tool proficiencies, weapon attacks,
  currency, spell scalars.
- Body sections rebuilt from the PDF's multi-column layout in reading
  order: class features, species traits, feats, background notes,
  spells, ship traits — with `class_features` / `species_traits` /
  `feats` name lists filled for Atlas.

Ship pages shared by several sheets are excluded from character files;
emit them once with `--ship`.

## Notes

- The PDF is the source of truth: values are sheet-faithful, not
  synced with live D&D Beyond data (a stale PDF yields stale values).
- HP always exports the sheet's maximum; damaged current values are
  dropped.
- Proficiency glyphs are derived from `value − ability modifier` when
  the sheet marks them with vector graphics (filled dots) rather than
  text.

## Reproducible run

```bash
for pdf in Sheets/*.pdf; do
  python3 pdf2statblock.py "$pdf" "Stat Blocks/$(basename "${pdf%.pdf}")/$(basename "${pdf%.pdf}").md"
done
```
