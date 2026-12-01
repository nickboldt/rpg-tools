#!/usr/bin/env python3
"""
pdf2statblock.py — convert Dark Matter character-sheet PDFs into Atlas VTT
stat-block markdown (fields of Dark-Matter-Character-Sheet.atlastemplate).

Usage:
    python3 pdf2statblock.py <sheet.pdf> [<out.md>]

Layouts (auto-detected):
    dm-classic : "RACE/SUBRACE" header        (Helix, Crescent, Niner)
    cayde      : "SPECIES" + "HIT DICE" header (Cayde Six)

The Penny sheet (D&D Beyond 2024 format) already has a hand-curated
Stat Blocks/Penny/Penny.md and is not re-converted.

Dependency: pymupdf  (pip install pymupdf)
"""

import os
import re
import sys

import pymupdf

ABILITIES = [
    "Strength",
    "Dexterity",
    "Constitution",
    "Intelligence",
    "Wisdom",
    "Charisma",
]
ABILITY_KEYS = ["str", "dex", "con", "int", "wis", "cha"]

# sheet skill label -> template key
SKILLS = {
    "Acrobatics": "acrobatics",
    "Animal Handling": "animal_handling",
    "Arcana": "arcana",
    "Athletics": "athletics",
    "Data": "data",
    "Deception": "deception",
    "History": "history",
    "Insight": "insight",
    "Intimidation": "intimidation",
    "Investigation": "investigation",
    "Medicine": "medicine",
    "Nature": "nature",
    "Perception": "perception",
    "Performance": "performance",
    "Persuasion": "persuasion",
    "Piloting": "pilot",
    "Pilot": "pilot",
    "Tech": "technology",
    "Religion": "religion",
    "Sleight of Hand": "sleight_of_hand",
    "Stealth": "stealth",
    "Survival": "survival",
    "Technology": "technology",
}

NUM = re.compile(r"^[+-]?\d+$")
DICE = re.compile(r"^\d*d\d+")
FURNITURE = (
    "Wizards of the Coast",
    "Mage Hand Press",
    "magehandpress.com",
    "D&D Beyond",
    "TM & ©",
    "Permission is granted",
)

# ---------------------------------------------------------------- word rows


def page_rows(page):
    """words grouped into visual rows -> [{y, words:[(x0,x1,text)]}]"""
    rows = []
    for w in page.get_text("words"):
        yc = (w[1] + w[3]) / 2
        for r in rows:
            if abs(r["y"] - yc) <= 3.5:
                r["words"].append((w[0], w[2], w[4]))
                break
        else:
            rows.append({"y": yc, "words": [(w[0], w[2], w[4])]})
    rows.sort(key=lambda r: r["y"])
    for r in rows:
        r["words"].sort()
    return rows


def row_text(row, x0=0, x1=10**9):
    return " ".join(t for a, b, t in row["words"] if x0 <= a < x1)


def row_words(row, x0=0, x1=10**9):
    return [(a, b, t) for a, b, t in row["words"] if x0 <= a < x1]


def find_row(rows, *texts):
    for i, r in enumerate(rows):
        txt = row_text(r)
        if all(t in txt for t in texts):
            return i, r
    return None, None


def nearest_number(rows, i, x0, x1, dy=40, down=True, signed=True, own=False):
    """nearest standalone number word in the x window on rows below/above row i."""
    rng = (
        range(i + 1, min(len(rows), i + dy // 6 + 2))
        if down
        else range(max(0, i - dy // 6 - 1), i)
    )
    if own:
        rng = range(i, rng.stop if down else rng.start)
    for j in rng:
        for a, b, t in rows[j]["words"]:
            if x0 <= a < x1 and NUM.match(t) and (t[0] in "+-" or not signed):
                return t
    return None


def nearest_dice(rows, i, x0, x1, dy=30):
    for j in range(max(0, i - 6), min(len(rows), i + dy // 6 + 2)):
        for a, b, t in rows[j]["words"]:
            if x0 <= a < x1 and re.match(r"^\d+d\d+$", t):
                return t
    return None


def words_above(rows, i, x0, x1, dy=25):
    """joined text of all rows above row i (within dy) in x window"""
    if i <= 0:
        return ""
    y = rows[i]["y"]
    out = []
    for j in range(i - 1, -1, -1):
        if y - rows[j]["y"] > dy:
            break
        out.append(row_text(rows[j], x0, x1))
    return " ".join(s for s in reversed(out) if s)


def words_below(rows, i, x0, x1, dy=25):
    if i >= len(rows) - 1:
        return ""
    y = rows[i]["y"]
    out = ""
    for j in range(i + 1, len(rows)):
        if rows[j]["y"] - y > dy:
            break
        s = row_text(rows[j], x0, x1)
        if s:
            out = s
            break
    return out


def clean_num(s):
    if s is None:
        return None
    s = s.strip()
    return int(s) if s.lstrip("+-").isdigit() else None


# ---------------------------------------------------------------- layout: dm-classic


def parse_dmclassic(doc):
    c = {"layout": "dm-classic"}
    rows = page_rows(doc[0])

    # ---- header block
    i, r = find_row(rows, "RACE/SUBRACE")
    if r:
        rw = {t: a for a, b, t in r["words"]}
        race_x, bg_x = rw["RACE/SUBRACE"], rw.get("BACKGROUND", 313)
        class_x = rw.get("CLASS", 513)
        words_above(rows, i, 200, 600)
        c["name"] = row_text(r, 0, race_x - 5).strip()
        c["race"] = words_above(rows, i, race_x - 10, bg_x - 12).strip()
        c["background"] = words_above(rows, i, bg_x - 12, class_x - 115).strip()
        c["class"] = words_above(rows, i, class_x - 115, class_x + 45).strip()
        lvl = [t for a, b, t in r["words"] if a > class_x and NUM.match(t)]
        c["level"] = clean_num(lvl[-1]) if lvl else None
        c["xp"] = words_above(rows, i, class_x + 40, 600).strip() or None

    i, r = find_row(rows, "SUBCLASS")
    if r:
        sub_x = next(a for a, b, t in r["words"] if t == "SUBCLASS")
        for dy in (25, 40):
            v = words_below(rows, i, sub_x - 70, sub_x + 30, dy=dy).strip()
            if v:
                c["subclass"] = v.replace(" LEVEL", "").strip()
                break

    i, r = find_row(rows, "ALIGNMENT")
    if r:
        al_x = next(a for a, b, t in r["words"] if t == "ALIGNMENT")
        c["alignment"] = words_above(rows, i, al_x - 10, al_x + 130).strip() or None
        if c["alignment"] and c["alignment"].endswith("Neutra"):
            c["alignment"] += "l"

    # ---- ability scores: label -> score below, mod below that
    stats, mods = {}, {}
    label_words = {}
    for r in rows[:40]:
        for a, b, t in r["words"]:
            if (
                t == t.upper()
                and len(t) > 2
                and t in (ab.upper() for ab in ABILITIES)
                and t not in label_words
            ):
                label_words[t] = (r["y"], (a + b) / 2)
    label_words = {k.title(): v for k, v in label_words.items()}
    for ab, (ly, cx) in label_words.items():
        stats[ab] = clean_num(
            nearest_number(
                rows, _row_index(rows, ly), cx - 30, cx + 30, dy=45, signed=False
            )
        )
        mods[ab] = nearest_number(rows, _row_index(rows, ly), cx - 30, cx + 30, dy=90)
    c["stats"] = [stats.get(a) for a in ABILITIES]
    c["mods"] = [mods.get(a) for a in ABILITIES]

    # ---- derived numbers
    i, r = find_row(rows, "CLIMB")
    if r:
        c["ac"] = clean_num(
            nearest_number(rows, i, 390, 472, dy=15, signed=False, own=True)
        )
    i, r = find_row(rows, "INITIATIVE")
    if r:
        c["initiative"] = nearest_number(rows, i, 500, 600, dy=30)
    i, r = find_row(rows, "SPEED")
    if r:
        sp = nearest_number(rows, i, 455, 510, dy=25, signed=False) or words_below(
            rows, i, 455, 520, dy=25
        )
        m = re.search(r"(\d+)", sp or "")
        c["speed"] = int(m.group(1)) if m else None
    i, r = find_row(rows, "SIZE")
    if r:
        sz_x = next(a for a, b, t in r["words"] if t == "SIZE")
        c["size"] = words_below(rows, i, sz_x - 10, sz_x + 60, dy=30).strip() or None
    i, r = find_row(rows, "PROFICIENCY", "BONUS")
    if r:
        c["pb"] = nearest_number(rows, i, 20, 75, dy=35, down=False)
    # hp + hit dice between HIT POINTS and MAX HIT POINTS labels
    hp_vals = []
    i_hp, _ = find_row(rows, "HIT", "POINTS")
    i_max, _ = find_row(rows, "MAX", "HIT", "POINTS")
    if i_hp is not None:
        end = i_max if i_max is not None and i_max > i_hp else i_hp + 12
        for j in range(i_hp + 1, end):
            for a, b, t in rows[j]["words"]:
                if 210 <= a < 350 and NUM.match(t):
                    hp_vals.append(int(t))
    c["hp"] = max(hp_vals) if hp_vals else None
    c["hp_current"] = min(hp_vals) if len(hp_vals) > 1 else None
    i, r = find_row(rows, "HIT", "DICE")
    if r:
        hd_x = next(a for a, b, t in r["words"] if t == "DICE")
        c["hit_dice"] = nearest_dice(rows, i, hd_x - 25, hd_x + 40)

    # ---- saving throws (column ~x145-235: value + "___ Ability")
    saves = {}
    for j, r in enumerate(rows):
        txt = row_text(r, 140, 240)
        m = re.search(
            r"([+-]?\d+)\s*(?:___\s*)?(Strength|Dexterity|Constitution|Intelligence|Widsom|Wisdom|Charisma)",
            txt,
        )
        if m and m.group(2) not in saves:
            key = "wis" if m.group(2).startswith("Wids") else m.group(2)[:3].lower()
            saves[key] = m.group(1)
    c["saves"] = saves

    # ---- skills (column ~x30-115: value near "Skill (Abi)")
    skills = {}
    for j, r in enumerate(rows):
        for a, b, t in r["words"]:
            if 55 <= a < 115:
                for sk in SKILLS:  # noqa: PLC0206 - lookup by first word
                    if t == sk.split()[0]:
                        full = row_text(r, 40, 120)
                        mm = re.match(re.escape(sk) + r"\s*\(", full)
                        if not mm and sk not in ("Sleight of Hand", "Animal Handling"):
                            mm = re.match(re.escape(sk) + r"\s*\(", full)
                        if (
                            mm
                            or (sk + " (") in full
                            or (
                                sk == "Sleight of Hand"
                                and full.startswith("Sleight of Hand (")
                            )
                        ):
                            val = _skill_value(rows, j, sk)
                            if val is not None:
                                skills.setdefault(SKILLS[sk], val)
    c["skills"] = skills

    # ---- passive perception
    c["passive_perception"] = None
    for j, r in enumerate(rows):
        txt = row_text(r, 130, 400)
        m = re.search(r"(\d+)\s+Perception", txt)
        if m:
            c["passive_perception"] = int(m.group(1))
            break

    # ---- proficiencies box (x~148-205, below PROFICIENCIES label)
    prof = []
    i, r = find_row(rows, "PROFICIENCIES")
    if i is not None:
        for j in range(i + 1, min(len(rows), i + 30)):
            txt = row_text(rows[j], 140, 215)
            if txt and not txt.startswith("___"):
                prof.append(txt)
            if "TOOLS" in row_text(rows[j], 0, 215):
                break
    c["proficiencies"] = prof

    # ---- tools / languages (page 1 or 2, "Tools:" / "Languages:")
    c["tools"], c["languages"] = _tools_languages(doc)

    # ---- attacks (mid column, name [bonus] dice type)
    c["attacks"] = _attacks_classic(doc)

    # ---- spell scalars
    c.update(_spell_scalars(doc))
    return c


def _row_index(rows, y):
    best, bi = 1e9, 0
    for i, r in enumerate(rows):
        if abs(r["y"] - y) < best:
            best, bi = abs(r["y"] - y), i
    return bi


def _skill_value(rows, j, sk):
    """value word (x<60) on row j or the row above"""
    for jj in (j, j - 1):
        if jj < 0:
            continue
        for a, b, t in rows[jj]["words"]:
            if 40 <= a < 60 and NUM.match(t):
                return t
    return None


def _tools_languages(doc):
    tools = langs = None
    for page in doc[:3]:
        for b in page.get_text("blocks"):
            txt = b[4]
            m = re.search(r"Tools?:\s*(.+?)(?:\nLanguages?:|\Z)", txt, re.DOTALL)
            if m and tools is None:
                tools = " ".join(m.group(1).split())
            m = re.search(r"Languages?:\s*(.+?)(?:\n[A-Z]|\n\n|\Z)", txt, re.DOTALL)
            if m and langs is None:
                langs = " ".join(m.group(1).split())
    return tools, langs


def _attacks_classic(doc):
    atks = []
    for page in doc[:2]:
        rows = page_rows(page)
        for r in rows:
            txt = row_text(r, 205, 400)
            m = re.match(
                r"([A-Z][\w' -]{2,30}?)\s+([+-]?\d+)?\s*(\d*d\d+[^ ]*)(?:\s+([A-Za-z]+))?$",
                txt.strip(),
            )
            if m and DICE.match(m.group(3)):
                name, atk, dam, typ = (
                    m.group(1).strip(),
                    m.group(2),
                    m.group(3),
                    m.group(4),
                )
                if name.lower() in ("attack bonus", "damage notes", "passive wisdom"):
                    continue
                atks.append(
                    {"name": name, "attack": atk, "damage": dam, "type": typ or ""}
                )
    return atks


def _spell_scalars(doc):
    out = {}
    full = "\n".join(p.get_text() for p in doc)
    m = re.search(r"Spell\s+Attack\s*\((\w+)\)\s*\+?\s*(-?\d+)", full)
    if m:
        out["spellcasting_ability"] = m.group(1)[:3].upper()
        out["spell_attack_bonus"] = "+" + m.group(2).lstrip("+")
    m = re.search(r"Save\s+DC:?\s*(\d+)", full)
    if m:
        out["spell_save_dc"] = int(m.group(1))
    return out


# ---------------------------------------------------------------- layout: cayde

# ---------------------------------------------------------------- layout: ddb2024 (Penny)

SMALL_SPECIES = ("halfling", "gnome", "goblin", "mousefolk", "kobold")


def parse_ddb2024(doc):
    c = {"layout": "ddb2024"}
    rows = page_rows(doc[0])

    i, r = find_row(rows, "CLASS", "&", "LEVEL")
    if r:
        cl_x = next(a for a, b, t in r["words"] if t == "CLASS")
        c["name"] = row_text(r, 0, cl_x - 10).strip()
        above = words_above(rows, i, cl_x - 10, cl_x + 200, dy=25)
        m = re.match(r"(.+?)\s+(\d+)$", above.strip())
        if m:
            c["class"], c["level"] = m.group(1), int(m.group(2))
        else:
            c["class"] = above.strip()
    i, r = find_row(rows, "SPECIES")
    if r:
        sp_x = next(a for a, b, t in r["words"] if t == "SPECIES")
        bg_x = next((a for a, b, t in r["words"] if t == "BACKGROUND"), 383)
        c["race"] = words_above(rows, i, sp_x - 10, bg_x - 8, dy=25).strip()
    i, r = find_row(rows, "BACKGROUND")
    if r:
        bg_x = next(a for a, b, t in r["words"] if t == "BACKGROUND")
        c["background"] = words_above(rows, i, bg_x - 10, 478, dy=25).strip()

    # stats: caps label -> score below
    stats = {}
    label_words = {}
    for r in rows[:70]:
        for a, b, t in r["words"]:
            if (
                t == t.upper()
                and len(t) > 2
                and t in (ab.upper() for ab in ABILITIES)
                and t not in label_words
            ):
                label_words[t] = (r["y"], (a + b) / 2)
    label_words = {k.title(): v for k, v in label_words.items()}
    for ab, (ly, cx) in label_words.items():
        stats[ab] = clean_num(
            nearest_number(
                rows, _row_index(rows, ly), cx - 30, cx + 30, dy=45, signed=False
            )
        )
    c["stats"] = [stats.get(a) for a in ABILITIES]
    c["mods"] = [None if s is None else f"{(s - 10) // 2:+d}" for s in c["stats"]]

    # saves + skills: "[•PEH]? +N Name (ABI)?" in x 95-215
    saves, skills, markers = {}, {}, {}
    for r in rows:
        toks = [(a, t) for a, b, t in row_words(r, 95, 215)]
        txt = " ".join(t for a, t in toks)
        m = re.match(r"^([•PEH])?\s*([+-]\d+)\s+(.+)$", txt)
        if not m:
            continue
        mark, val, rest = m.group(1), m.group(2), m.group(3).strip()
        ms = re.match(r"^(.*?)\s*\(?\s*(STR|DEX|CON|INT|WIS|CHA)\)?\s*$", rest)
        if ms and ms.group(1):
            name = ms.group(1).strip()
            for sk, key in SKILLS.items():
                if name == sk:
                    skills[key] = val
                    if mark:
                        markers[key] = mark
                    break
        else:
            for ab in ABILITIES:
                if rest == ab:
                    saves[ab[:3].lower()] = val
                    break
    c["saves"], c["skills"], c["markers"] = saves, skills, markers

    # AC under ARMOR caps label; HP under Max HP; hit dice near HIT DICE
    i, r = find_row(rows, "ARMOR")
    if i is not None:
        c["ac"] = clean_num(nearest_number(rows, i, 325, 385, dy=45, signed=False))
    i, r = find_row(rows, "Max", "HP")
    if i is not None:
        c["hp"] = clean_num(nearest_number(rows, i, 415, 470, dy=45, signed=False))
    i, r = find_row(rows, "HIT", "DICE")
    if i is not None:
        hd_x = next(a for a, b, t in r["words"] if t == "DICE")
        c["hit_dice"] = nearest_dice(rows, i, hd_x - 30, hd_x + 40)
    c["level"] = c.get("level") or (int(c["hit_dice"][0]) if c.get("hit_dice") else 1)
    # initiative (often blank on sheet -> dex mod); PB on the PROFICIENCY BONUS row
    i, r = find_row(rows, "INITIATIVE")
    ini = nearest_number(rows, i, 232, 288, dy=30) if i is not None else None
    try:
        if ini and abs(int(ini)) > 10:
            ini = None
    except ValueError:
        ini = None
    c["initiative"] = ini or (c["mods"][1] if c.get("mods") else None)
    i, r = find_row(rows, "PROFICIENCY", "BONUS")
    if r:
        c["pb"] = nearest_number(rows, i, 195, 280, dy=1, own=True)
    # speed: number on the row above the SPEED label
    i, r = find_row(rows, "SPEED")
    if i is not None:
        sp = words_above(rows, i, 225, 345, dy=45)
        m = re.search(r"(\d+)", sp or "")
        c["speed"] = int(m.group(1)) if m else None
        c["speed_note"] = (sp or "").strip()

    # size heuristic
    c["size"] = (
        "Small"
        if any(s in (c.get("race") or "").lower() for s in SMALL_SPECIES)
        else "Medium"
    )

    # passives
    for r in rows:
        m = re.search(
            r"(\d+)\s+PASSIVE\s+(PERCEPTION|INSIGHT|INVESTIGATION)",
            row_text(r, 20, 150),
        )
        if m:
            c["passive_" + m.group(2).lower()] = int(m.group(1))

    # weapon table rows
    c["attacks"] = []
    for r in rows:
        txt = row_text(r, 218, 420)
        m = re.match(
            r"^(\*?\s*[A-Z][\w' -]{1,30}?)\s+([+-]?\d+)\s+(\d*d\d+\+?\d*|\d+)\s+([A-Za-z]+)$",
            txt.strip(),
        )
        if m and m.group(1).strip() not in ("NAME",):
            c["attacks"].append(
                {
                    "name": m.group(1).replace("*", "").strip(),
                    "attack": m.group(2),
                    "damage": m.group(3),
                    "type": m.group(4),
                    "notes": "",
                }
            )

    # === ARMOR/WEAPONS/TOOLS/LANGUAGES === blocks
    c["proficiencies"] = []
    for b in doc[0].get_text("blocks"):
        if b[6] != 0 or not b[4].strip().startswith("==="):
            continue
        m = re.match(r"===\s*(\w+)\s*===\s*\n(.*)", b[4], re.DOTALL)
        if not m:
            continue
        kind, val = m.group(1).lower(), " ".join(m.group(2).split())
        if kind == "armor":
            c["armor_training"] = val
        elif kind == "weapons":
            c["weapon_proficiencies"] = val
        elif kind == "tools":
            c["tool_proficiencies"] = val
        elif kind == "languages":
            c["languages"] = val
    return c


def parse_cayde(doc):
    c = {"layout": "cayde"}
    rows = page_rows(doc[0])

    i, r = find_row(rows, "SPECIES")
    if r:
        sp_x = next(a for a, b, t in r["words"] if t == "SPECIES")
        bg_x = (
            next(a for a, b, t in r["words"] if t == "BACKGROUND")
            if any(t == "BACKGROUND" for a, b, t in r["words"])
            else 346
        )
        cl_x = next(a for a, b, t in r["words"] if t == "CLASS")
        c["name"] = row_text(r, 0, sp_x - 5).strip()
        c["race"] = words_above(rows, i, sp_x - 10, bg_x - 5, dy=30).strip()
        c["background"] = words_above(rows, i, bg_x - 10, cl_x - 108, dy=30).strip()
        c["class"] = words_above(rows, i, cl_x - 108, cl_x + 45, dy=30).strip()
        lvl = [t for a, b, t in r["words"] if a > cl_x and NUM.match(t)]
        c["level_sheet"] = clean_num(lvl[-1]) if lvl else None

    i, r = find_row(rows, "SUBCLASS")
    if r:
        sub_x = next(a for a, b, t in r["words"] if t == "SUBCLASS")
        for dy in (25, 40):
            v = words_below(rows, i, sub_x - 70, sub_x + 30, dy=dy).strip()
            if v:
                c["subclass"] = v.replace(" LEVEL", "").strip()
                break

    i, r = find_row(rows, "HIT", "DICE")
    if r:
        hd_x = next(a for a, b, t in r["words"] if t == "DICE")
        c["hit_dice"] = nearest_dice(rows, i, hd_x - 15, hd_x + 40)
        c["initiative"] = nearest_number(rows, i, 455, 510, dy=25)
    c["level"] = (
        int(c["hit_dice"][0])
        if c.get("hit_dice") and "d" in c["hit_dice"]
        else c.get("level_sheet")
    )

    # stats: two label rows
    stats, mods = {}, {}
    label_words = {}
    for r in rows[:60]:
        for a, b, t in r["words"]:
            if (
                t == t.upper()
                and len(t) > 2
                and t in (ab.upper() for ab in ABILITIES)
                and t not in label_words
            ):
                label_words[t] = (r["y"], (a + b) / 2)
    label_words = {k.title(): v for k, v in label_words.items()}
    for ab, (ly, cx) in label_words.items():
        stats[ab] = clean_num(
            nearest_number(
                rows, _row_index(rows, ly), cx - 32, cx + 32, dy=45, signed=False
            )
        )
        mods[ab] = nearest_number(rows, _row_index(rows, ly), cx - 32, cx + 32, dy=90)
    c["stats"] = [stats.get(a) for a in ABILITIES]
    c["mods"] = [mods.get(a) for a in ABILITIES]

    # hp near HIT POINTS / MAX HIT POINTS
    hp_vals = []
    for j, r in enumerate(rows):
        for a, b, t in r["words"]:
            if 280 <= a < 360 and NUM.match(t) and 130 < r["y"] < 210:
                hp_vals.append(int(t))
    c["hp"] = max(hp_vals) if hp_vals else None
    c["hp_current"] = min(hp_vals) if len(hp_vals) > 1 else None

    # AC below the ARMOR/CLASS label stack
    for j, r in enumerate(rows):
        for a, b, t in r["words"]:
            if t == "ARMOR" and 300 < a < 420:
                c["ac"] = clean_num(
                    nearest_number(rows, j, 280, 420, dy=45, signed=False)
                )
                break
    i, r = find_row(rows, "SPEED")
    if r:
        sp_x = next(a for a, b, t in r["words"] if t == "SPEED")
        txt = " ".join(p.words_below if False else "" for p in []) or " ".join(
            row_text(rows[k], sp_x - 20, sp_x + 40)
            for k in range(i + 1, min(i + 6, len(rows)))
            if rows[k]["y"] - rows[i]["y"] <= 35
        )
        m = re.search(r"(\d+)", txt)
        c["speed"] = int(m.group(1)) if m else None
    i, r = find_row(rows, "SIZE")
    if r and any(t == "SIZE" for a, b, t in r["words"]):
        sz_x = next(a for a, b, t in r["words"] if t == "SIZE")
        c["size"] = words_below(rows, i, sz_x - 12, sz_x + 25, dy=25).strip() or None
    c["pb"] = None
    for j, r in enumerate(rows):
        if "PROFICIENCY" in row_text(r) and "BONUS" in row_text(r, 0, 300):
            c["pb"] = nearest_number(rows, j, 20, 80, dy=30)
            break

    # ---- saves + skills: value words in x 30-250, name on same/adjacent row
    saves, skills = {}, {}
    for j, r in enumerate(rows):
        if not (160 < r["y"] < 480):
            continue
        for a, b, t in r["words"]:
            if not (30 < a < 250) or not NUM.match(t) or t[0] not in "+-":
                continue
            cands = [
                " ".join(
                    w[2] for w in r["words"] if b <= w[0] < a + 140 and w[2] != "___"
                )
            ]
            for k in (j + 1, j - 1):
                if 0 <= k < len(rows) and abs(rows[k]["y"] - r["y"]) <= 14:
                    cands.append(
                        " ".join(
                            w[2]
                            for w in rows[k]["words"]
                            if a - 15 <= w[0] < a + 140 and w[2] != "___"
                        )
                    )
            name = next((c for c in cands if c), "").strip()
            name = re.sub(r"^(EX|✔|p|P)\s+", "", name)
            if name.startswith("Saving"):
                ab = (
                    ("str" if a < 110 else "dex" if a < 180 else "con")
                    if r["y"] < 240
                    else ("int" if a < 110 else "wis" if a < 180 else "cha")
                )
                saves.setdefault(ab, t)
            else:
                for sk, key in SKILLS.items():
                    if name == sk or name.startswith(sk + " "):
                        skills.setdefault(key, t)
                        break
    c["saves"], c["skills"], c["markers"] = saves, skills, {}

    # passive perception: number right of/above the "Passive" label
    for j, r in enumerate(rows):
        if any(t == "Passive" for a, b, t in r["words"] if 150 < a < 260):
            for k in range(max(0, j - 3), min(len(rows), j + 2)):
                v = nearest_number(rows, k, 182, 232, dy=1, signed=False, own=True)
                if v and 8 <= int(v) <= 25:
                    c["passive_perception"] = int(v)
                    break
            break

    # attacks: name row contains lone ATTACK; following rows: BONUS +9 dmg; MASTERY notes
    c["attacks"] = _attacks_cayde(doc)
    c["tools"], c["languages"] = _tools_languages(doc)
    c.update(_spell_scalars(doc))
    return c


def _attacks_cayde(doc):
    atks = []
    rows = page_rows(doc[0])
    n = len(rows)
    for j, r in enumerate(rows):
        if [t for a, b, t in row_words(r, 200, 400)] != ["ATTACK"]:
            continue
        # weapon name: first row below with words in the attack column
        name = ""
        for k in range(j + 1, min(j + 4, n)):
            cand = " ".join(
                t for a, b, t in row_words(rows[k], 200, 400) if not NUM.match(t)
            )
            if cand:
                name = cand
                break
        # values: first row below with a dice token
        for k in range(j + 1, min(j + 9, n)):
            toks = row_words(rows[k], 220, 400)
            di = next(
                (i for i, (a, b, t) in enumerate(toks) if re.match(r"^\d+d\d+$", t)),
                None,
            )
            if di is None:
                continue
            atk = next(
                (t for a, b, t in toks[:di] if NUM.match(t) and t[0] in "+-"), None
            )
            dice = toks[di][2]
            rest = toks[di + 1 :]
            extra = [t for a, b, t in rest if re.match(r"^\+\d+$", t)]
            typ = next((t for a, b, t in rest if re.match(r"^[A-Za-z]+$", t)), "")
            dmg = dice + ((" " + " ".join(extra)) if extra else "")
            # notes: rows after the MASTERY, NOTES row
            notes = []
            for m in range(k + 1, min(k + 10, n)):
                t2 = row_text(rows[m], 220, 400)
                if "MASTERY" in row_text(rows[m], 0, 400):
                    continue
                if [t for a, b, t in row_words(rows[m], 200, 400)] == [
                    "ATTACK"
                ] or re.search(r"\d+d\d+", t2):
                    break
                if t2:
                    notes.append(t2)
                if len(notes) >= 4:
                    break
            notes_txt = " ".join(notes)
            notes_txt = re.sub(r"^(BONUS|DAMAGE)\s+", "", notes_txt)
            if name and atk:
                atks.append(
                    {
                        "name": name,
                        "attack": atk,
                        "damage": dmg,
                        "type": typ,
                        "notes": notes_txt,
                    }
                )
            break
    return atks


# ---------------------------------------------------------------- body sections

SHIP_HINTS = (
    "SHIP TRAITS",
    "SHIP NAME",
    "GUNNER",
    "PILOT",
    "ENGINEER",
    "DOGTFIGHTER",
    "MANEUVERABILITY",
    "MEGA DAMAGE",
)

FURNITURE_LABELS = {
    s.lower()
    for s in (
        "Max HP",
        "Current HP",
        "Temp HP",
        "Total",
        "Success",
        "Successes",
        "Failure",
        "Failures",
        "Hit Points",
        "Hit Dice",
        "Death Saves",
        "Armor",
        "Class",
        "Initiative",
        "Speed",
        "Climb",
        "Swim",
        "Fly",
        "Size",
        "Proficiency Bonus",
        "Ability Save DC",
        "Defenses",
        "Heroic Inspiration",
        "Saving Throws",
        "Skills",
        "Passive Perception",
        "Passive Insight",
        "Passive Investigation",
        "Senses",
        "Name",
        "Notes",
        "Player Name",
        "Class & Level",
        "Experience Points",
        "Character Name",
        "Background",
        "Species",
        "Subclass",
        "Level",
        "Alignment",
        "Proficiencies & Training",
        "Attuned Magic Item",
        "Attacks",
        "Attack",
        "Bonus",
        "Damage",
        "Mastery, Notes",
        "Alt",
        "Features & Traits",
        "Attuned Magic Items",
        "Save Dc",
        "Hit",
    )
}
JUNK_TITLES = {
    "str",
    "dex",
    "con",
    "int",
    "wis",
    "cha",
    "pp",
    "gp",
    "sp",
    "cp",
    "ep",
    "dc",
    "hp",
    "ba",
    "r",
    "f",
    "ex",
    "p",
}


def _line_title(txt):
    """a standalone ALL-CAPS or === section title line"""
    core = txt.strip().strip("= ").strip()
    if not core or len(core) > 60:
        return None
    core = re.sub(r"^[\d\s]+", "", core).strip()
    if not core:
        return None
    if core.lower() in FURNITURE_LABELS or core.lower() in JUNK_TITLES:
        return None
    if re.search(r"\d", core):
        return None
    letters = [c for c in core if c.isalpha()]
    if letters and all(c.isupper() for c in letters) and len(core) >= 3:
        return core.strip(":").title()
    return None


def _caps_title(line):
    return _line_title(line)


def _para(txt):
    txt = " ".join(txt.split())
    return txt


GROUPS = [
    (re.compile(r"(species traits|racial traits)$", re.IGNORECASE), "species"),
    (re.compile(r"features$", re.IGNORECASE), "class"),
    (re.compile(r"^feats$", re.IGNORECASE), "feats"),
]
# page-level column labels: always start a fresh group, never inherit
COLUMN_HEADERS = {
    "background notes",
    "magic items",
    "campaign notes",
    "class features",
    "feats",
    "racial traits",
    "species traits",
    "features & traits",
    "inventory",
    "maneuver options",
    "spellcasting",
    "spells",
    "notes",
}


def _group_for(name, inherited):
    for rx, g in GROUPS:
        if rx.search(name):
            return g
    return inherited


ATTACK_ROW = re.compile(r"^\*?\s*[A-Z][\w' -]{2,32}\s+[+-]?\d+\s+(\d*d\d+|\d+)\b")
PROSE_STARTERS = (
    "you",
    "the",
    "when",
    "if",
    "as",
    "at",
    "on",
    "in",
    "once",
    "whenever",
    "each",
    "your",
    "this",
    "that",
    "it",
    "for",
    "to",
    "any",
    "a",
    "an",
    "and",
    "but",
    "or",
    "so",
    "no",
    "yes",
    "not",
)


EQUIP_ROW = re.compile(r"^[\w' -]{2,30}\s+\d+\s+([\d.]+ lb\.?|--)$")
NAME_STOPWORDS = {
    "the",
    "a",
    "an",
    "from",
    "with",
    "your",
    "any",
    "and",
    "or",
    "to",
    "in",
    "on",
    "for",
    "that",
    "this",
    "is",
    "are",
    "it",
    "its",
    "as",
    "at",
    "by",
    "be",
    "was",
}


def _name_ok(phrase):
    words = phrase.split()
    return 1 <= len(words) <= 3 and not (
        {w.lower() for w in words[:2]} & NAME_STOPWORDS
    )


def _name_period(txt, group, prev_end=True):
    """'Thermalsight. You gain ...' — feature lead-in; needs a closed sentence
    before it, otherwise it is just a mid-paragraph line wrap."""
    if group not in ("class", "species", "feats") or not prev_end:
        return None
    m = re.match(r"^([A-Z][\w'& -]{2,40})\.\s+\S", txt.strip())
    if m and _name_ok(m.group(1)):
        return m.group(1)
    return None


def _feature_name(txt, group, prev_end=True):
    """title of a feature paragraph inside a grouped section"""
    if group not in ("class", "species", "feats"):
        return None
    s = txt.strip().lstrip("*\u2022 ").strip()
    if not s or not s[0].isupper() or s.split()[0].lower() in PROSE_STARTERS:
        return None
    if s.startswith(("Casting Time:", "Range:", "Components:", "Duration:")):
        return None
    np = _name_period(s, group, prev_end)
    if np:
        return np
    core = re.split(r"[(\u2022]", s)[0].strip().rstrip(":").strip()
    structured = "(" in s or "\u2022" in s or s.endswith(":")
    if (
        structured
        and len(core.split()) <= 4
        and _name_ok(core)
        and len(s) <= 65
        and re.search(r"[A-Za-z]{3}", s)
    ):
        return s.rstrip(":").strip("\u2022 ")
    if (
        not structured
        and len(core.split()) <= 3
        and _name_ok(core)
        and len(s) <= 48
        and re.search(r"[A-Za-z]{3}", s)
        and not s.endswith((",", ";"))
    ):
        return s.rstrip(":").strip("\u2022 ")
    return None


def _page_units(page):
    """one unit per PDF line: (x0, y0, block_idx, text)"""
    out = []
    d = page.get_text("dict")
    for bi, b in enumerate(d["blocks"]):
        if b.get("type") != 0:
            continue
        for ln in b.get("lines", []):
            txt = "".join(s.get("text", "") for s in ln.get("spans", [])).strip()
            if txt:
                out.append((ln["bbox"][0], ln["bbox"][1], bi, txt))
    return out


def extract_body(doc, mode="char"):
    """PDF lines -> columns -> sections. Returns [(name, group, [paragraphs])].
    mode 'char': skip ship pages; mode 'ship': only ship pages."""
    sections = []
    cur = [None, None, []]

    def open_section(name):
        nonlocal cur
        if cur[0] == name:
            return
        if cur[0] is not None:
            sections.append(cur)
        g = _group_for(name, None)
        if g is None and name.lower() not in COLUMN_HEADERS:
            g = cur[1]  # newspaper flow: inherit down the column chain
        cur = [name, g, []]

    for pno, page in enumerate(doc):
        units = _page_units(page)
        if not units:
            continue
        if pno == 0:
            # page 1 is the stat block; keep the features column and the
            # racial-traits block at the bottom of the middle column
            units = [u for u in units if u[0] >= 395 or (u[0] >= 210 and u[1] >= 560)]
        if not units:
            continue
        ship_page = any(
            re.search(r"SHIP|GUNNER|MANEUVERABILITY|MEGA DAMAGE", u[3]) for u in units
        ) and "SHIP" in " ".join(u[3] for u in units)
        if mode == "ship" and not ship_page:
            continue
        if mode == "char" and ship_page:
            continue
        # new page: flush and start a fresh section chain
        if cur[0] is not None:
            sections.append(cur)
        cur = [None, None, []]
        content = [
            u
            for u in units
            if u[3].strip().lower() not in FURNITURE_LABELS
            and u[3].strip().lower() not in ("name", "qty", "weight")
            and not any(f in u[3] for f in FURNITURE)
        ]
        xs = sorted({round(u[0]) for u in content}) or sorted(
            {round(u[0]) for u in units}
        )
        bounds = [0.0]
        for k in range(1, len(xs)):
            if xs[k] - xs[k - 1] > 60:
                bounds.append((xs[k - 1] + xs[k]) / 2)
        bounds.append(10**9)
        for ci in range(len(bounds) - 1):
            col = sorted(
                (u for u in units if bounds[ci] <= u[0] < bounds[ci + 1]),
                key=lambda u: u[1],
            )
            para, para_block, prev_end, table_mode = [], None, True, False
            for x0, y0, bi, txt in col:
                low = txt.strip().lower()
                if re.match(r"^name\s+qty\s+weight", low) or low in (
                    "name",
                    "qty",
                    "weight",
                ):
                    table_mode = True
                    continue
                if any(f in txt for f in FURNITURE) or low in FURNITURE_LABELS:
                    prev_end = txt.rstrip().endswith((".", "!", "?", ":"))
                    continue
                if table_mode:
                    if _line_title(txt) and not re.match(
                        r"^(weight|qty)", _line_title(txt).lower()
                    ):
                        table_mode = False
                    else:
                        continue
                if not re.search(r"[A-Za-z]", txt) and len(txt) < 12:
                    continue
                if ATTACK_ROW.match(txt.strip()) or EQUIP_ROW.match(txt.strip()):
                    continue
                # flush the paragraph on bullets, block changes, and feature
                # lead-ins ("Thermalsight. You gain ...")
                if para and (
                    bi != para_block
                    or re.match(r"^[*\u2022\-]\s", txt)
                    or _name_period(txt, cur[1], prev_end)
                ):
                    cur[2].append(_para(" ".join(para)))
                    para = []
                title = _line_title(txt)
                if title:
                    open_section(title)
                    prev_end = True
                    continue
                fname = _feature_name(txt, cur[1], prev_end) if not para else None
                if fname:
                    open_section(fname)
                    s = txt.strip().lstrip("*\u2022 ").strip()
                    rest = (
                        s[len(fname) :].lstrip(":.\u2022 ")
                        if s.startswith(fname)
                        else s
                    )
                    if rest:
                        para.append(rest)
                    para_block = bi
                    prev_end = (
                        rest.rstrip().endswith((".", "!", "?", ":")) if rest else True
                    )
                    continue
                if re.match(r"^[\s=_\-\u2014]+$", txt) or re.match(
                    r"^\|.{0,30}$", txt.strip()
                ):
                    continue
                para.append(txt)
                para_block = bi
                prev_end = txt.rstrip().endswith((".", "!", "?", ":"))
            if para:
                cur[2].append(_para(" ".join(para)))
    if cur[0] is not None:
        sections.append(cur)
    # merge consecutive same-name sections; drop junk stubs
    merged = []
    for sec in sections:
        if merged and merged[-1][0] == sec[0]:
            merged[-1][2].extend(sec[2])
        else:
            merged.append(sec)
    out = []
    for name, group, paras in merged:
        paras = [p for p in paras if p]
        if name is None:
            continue
        if name.lower() in JUNK_TITLES and len(paras) <= 2:
            continue
        if not paras and group is None:
            continue
        out.append((name, group, paras))
    return out


# ---------------------------------------------------------------- emit


def skill_mod(c, key):
    ab = {
        "acrobatics": 1,
        "animal_handling": 4,
        "arcana": 3,
        "athletics": 0,
        "data": 3,
        "deception": 5,
        "history": 3,
        "insight": 4,
        "intimidation": 5,
        "investigation": 3,
        "medicine": 4,
        "nature": 3,
        "perception": 4,
        "performance": 5,
        "persuasion": 5,
        "pilot": 1,
        "religion": 3,
        "sleight_of_hand": 1,
        "stealth": 1,
        "survival": 4,
        "technology": 3,
    }[key]
    return c["mods"][ab] if c.get("mods") and c["mods"][ab] else None


def prof_glyph(c, key, val):
    """derive proficiency marker from value - ability mod"""
    if c.get("markers", {}).get(key):
        mk = c["markers"][key]
        return "❖" if mk in ("EX", "E") else "◆"
    mod = skill_mod(c, key)
    pb = clean_num(c.get("pb")) or 0
    if mod is None or val is None or not pb:
        return None
    d = int(val) - int(mod)
    return "❖" if d >= 2 * pb else ("◆" if d >= pb else None)


def yaml_str(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def emit(c, body_sections, template_id):
    level = c.get("level") or 1
    pb = c.get("pb") or (level - 1) // 4 + 2
    pb = f"+{pb}" if isinstance(pb, int) else pb
    size = c.get("size") or "Medium"
    size = {"S": "Small", "M": "Medium", "L": "Large"}.get(size, size)
    dice = c.get("hit_dice") or ""
    dm = re.match(r"(\d+)d(\d+)", dice)
    L = []
    A = L.append
    A("---")
    A("obsidianUIMode: preview")
    A(f'atlas-template: "{template_id}"')
    A("statblock: true")
    A(f"name: {yaml_str(c.get('name') or '')}")
    A(f"species: {yaml_str(c.get('race') or '')}")
    A(f"class: {yaml_str(c.get('class') or '')}")
    A(f"subclass: {yaml_str(c.get('subclass') or '')}")
    A(f"level: {level}")
    A(f"size: {size}")
    A(f"background: {yaml_str(c.get('background') or '')}")
    if c.get("alignment"):
        A(f"alignment: {yaml_str(c['alignment'])}")
    A("xp: 0")
    tags = ["dnd-character"]
    if c.get("race"):
        tags.append(re.sub(r"[^a-z0-9]+", "-", c["race"].lower()).strip("-"))
    if c.get("class"):
        tags.append(re.sub(r"[^a-z0-9]+", "-", c["class"].lower()).strip("-"))
    A("tags: [" + ", ".join(t for t in tags if t) + "]")
    A(f'proficiency_bonus: "{pb}"')
    A(f'pb: "{pb}"')
    A(f"hp: {c.get('hp') or 0}")
    A(f"hp_current: {c.get('hp') or 0}")
    A("hp_temp: 0")
    A(f'hit_dice: "{dice}"')
    A("hit_dice_spent: 0")
    if dm:
        dcount, dsize = int(dm.group(1)), dm.group(2)
        A("hit_dice_pool:")
        A(f'  - name: "Hit Dice (d{dsize})"')
        A("    max: 0")
        A(f'  - name: "{c.get("class", "Class")} (d{dsize})"')
        A(f"    max: {dcount}")
        A("    used: 0")
    A(f'initiative: "{c.get("initiative", "")}"')
    A(f"ac: {c.get('ac', '')}")
    A(f"speed: {c.get('speed', '')}")
    A("stats:")
    for s in c.get("stats") or []:
        A(f"  - {s if s is not None else 0}")
    A("saves:")
    for k in ABILITY_KEYS:
        v = (c.get("saves") or {}).get(k)
        A(f'- {k}: "{(" " + v) if v else " +0"}"')
    # skills
    for key in [
        "acrobatics",
        "animal_handling",
        "arcana",
        "athletics",
        "data",
        "deception",
        "history",
        "insight",
        "intimidation",
        "investigation",
        "medicine",
        "nature",
        "perception",
        "performance",
        "persuasion",
        "pilot",
        "religion",
        "sleight_of_hand",
        "stealth",
        "survival",
        "technology",
    ]:
        v = (c.get("skills") or {}).get(key)
        if v is None:
            continue
        A(f'{key}_override: " {v}"')
        g = prof_glyph(c, key, v)
        if g:
            A(f"{key}_prof: {g}")
    A("damage_resistances: None")
    A("damage_immunities: None")
    A("damage_vulnerabilities: None")
    pp = c.get("passive_perception")
    wis = c.get("mods")[4] if c.get("mods") else "+0"
    itl = c.get("mods")[3] if c.get("mods") else "+0"
    ppi = c.get("passive_investigation") or (10 + (int(itl) if itl else 0))
    pin = c.get("passive_insight") or (10 + (int(wis) if wis else 0))
    ppv = pp or (10 + (int(wis) if wis else 0))
    A(
        f"senses: Passive Perception **{ppv}**, "
        f"Passive Investigation **{ppi}**, Passive Insight **{pin}**, "
    )
    A(f"passive_perception: {ppv}")
    A(f"passive_investigation: {ppi}")
    A(f"passive_insight: {pin}")
    if c.get("languages"):
        A(f"languages: {yaml_str(c['languages'])}")
    profs = c.get("proficiencies") or []
    armors = [p for p in profs if "Armor" in p]
    weapons = [p for p in profs if "Weapon" in p or "Blasters" in p]
    if c.get("tools"):
        A("tool_proficiencies: " + yaml_str(c["tools"]))
    if c.get("armor_training"):
        A("armor_training: " + yaml_str(c["armor_training"]))
    elif armors:
        A("armor_training: " + yaml_str(", ".join(armors)))
    if c.get("weapon_proficiencies") and isinstance(c.get("weapon_proficiencies"), str):
        A("weapon_proficiencies: " + yaml_str(c["weapon_proficiencies"]))
    elif weapons:
        A("weapon_proficiencies: " + yaml_str(", ".join(weapons)))
    A("weapon_mastery:")
    if c.get("attacks"):
        A("actions:")
        for atk in c["attacks"]:
            A(f'- name: "{atk["name"]}"')
            A('  range: ""')
            A(f'  attack: "{atk.get("attack") or ""}"')
            A(f'  damage: "{atk.get("damage") or ""}"')
            A(f'  type: "{atk.get("type") or ""}"')
            A(f'  desc: "{atk.get("notes") or " "}"')
    A("bonus_actions:")
    A("otheractions:")
    # feature name lists from grouped body sections
    from urllib.parse import quote

    list_skip = re.compile(r"(species traits|racial traits|features)$", re.IGNORECASE)
    skip_names = {
        "feats",
        "weight",
        "weight carried",
        "encumbered",
        "push/drag/lift",
        "qty",
        "equipment",
        "magic items",
        "campaign notes",
        "medium",
        "small",
        "large",
        "tiny",
        "inspiration",
        "(milestone)",
        "milestone",
    }
    for v in (
        c.get("class"),
        c.get("race"),
        c.get("background"),
        c.get("subclass"),
        c.get("name"),
    ):
        if v:
            skip_names.add(str(v).lower())
    if c.get("class") and c.get("level"):
        skip_names.add(f"{c['class']} {c['level']}".lower())
    for listname, group in (
        ("class_features", "class"),
        ("species_traits", "species"),
        ("feats", "feats"),
    ):
        names, seen = [], set()
        for n, g, ps in body_sections:
            if (
                g == group
                and n
                and n.lower() not in skip_names
                and not list_skip.search(n)
                and n not in seen
            ):
                seen.add(n)
                names.append(n)
        A(f"{listname}:")
        for n in names:
            A(f'- name: "**[{n}](#{quote(n)})**"')
    A("equipment: []")
    A("currency:")
    for v in c.get("currency") or [0, 0, 0, 0, 0]:
        A(f"  - {v}")
    for k in ("spellcasting_ability", "spell_save_dc", "spell_attack_bonus"):
        if c.get(k) is not None:
            A(f"{k}: {yaml_str(c[k]) if k == 'spellcasting_ability' else c[k]}")
    A("---")
    A("")
    A(f"# {c.get('name') or ''}")
    A("")
    if c.get("level_sheet") and c.get("level_sheet") != level:
        A(
            f"> Note: sheet header prints level {c['level_sheet']}, but hit dice "
            f"({dice}) imply level {level}; using {level}."
        )
        A("")
    char_name = c.get("name") or ""
    for name, group, paras in body_sections:
        title = name if not name.isupper() else name.title()
        paras = [p for p in paras if p != char_name]
        if not paras:
            continue
        A(f"## {title}")
        A("")
        for p in paras:
            A(p)
            A("")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- currency


def parse_currency(doc):
    """find PP/GP/SP/CP label row; join number tokens per label column."""
    for page in doc:
        rows = page_rows(page)
        for i, r in enumerate(rows):
            labels = [
                (a, t) for a, b, t in r["words"] if t in ("PP", "GP", "SP", "CP", "EP")
            ]
            if len(labels) >= 3:
                vals = {}
                for la, lt in labels:
                    toks = []
                    for j in range(i + 1, min(i + 4, len(rows))):
                        if rows[j]["y"] - r["y"] > 18:
                            break
                        toks += [
                            t
                            for a, b, t in rows[j]["words"]
                            if abs(a - la) < 20 and t.isdigit()
                        ]
                    if toks:
                        vals[lt] = int("".join(toks))
                if vals:
                    return [
                        vals.get("CP", 0),
                        vals.get("SP", 0),
                        vals.get("EP", 0),
                        vals.get("GP", 0),
                        vals.get("PP", 0),
                    ]
    return None


# ---------------------------------------------------------------- main


def detect_layout(doc):
    t0 = doc[0].get_text()
    if "CLASS & LEVEL" in t0:
        return "ddb2024"
    if "RACE/SUBRACE" in t0:
        return "dm-classic"
    if "SPECIES" in t0 and "HIT DICE" in t0:
        return "cayde"
    return None


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    ship_only = "--ship" in sys.argv
    if not args:
        print(__doc__)
        sys.exit(1)
    pdf, out = args[0], (args[1] if len(args) > 1 else None)
    doc = pymupdf.open(pdf)
    if ship_only:
        body = extract_body(doc, mode="ship")
        if not body:
            sys.exit("no ship pages found in " + pdf)
        md = (
            "# Ship\n\n"
            + "\n".join(f"## {n}\n\n" + "\n\n".join(ps) for n, g, ps in body)
            + "\n"
        )
        if out:
            os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
            with open(out, "w") as f:
                f.write(md)
            print(f"wrote {out}")
        else:
            print(md)
        return
    layout = detect_layout(doc)
    if layout == "dm-classic":
        c = parse_dmclassic(doc)
    elif layout == "cayde":
        c = parse_cayde(doc)
    elif layout == "ddb2024":
        c = parse_ddb2024(doc)
    else:
        sys.exit("Unknown sheet layout: " + pdf)
    c["currency"] = parse_currency(doc)
    body = extract_body(doc)
    md = emit(c, body, "dark-matter-character-sheet-j4ugap")
    if out:
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        with open(out, "w") as f:
            f.write(md)
        print(f"wrote {out}")
    else:
        print(md)


if __name__ == "__main__":
    main()
