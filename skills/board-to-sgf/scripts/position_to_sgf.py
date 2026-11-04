#!/usr/bin/env python3
"""Serialize a visually transcribed Go position as SGF FF[4] and optional SVG.

No image recognition is performed here. Rows use X/O/.; coordinates are 1-based
from the top left. Python 3 standard library only. Default: Black to move.
"""

import argparse
import html
import json
from pathlib import Path


def integer(value, low, high, name):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an integer in {low}..{high}")
    return value


def simpletext(value):
    return " ".join(value.split())


def validate(data):
    if not isinstance(data, dict):
        raise ValueError("manifest must be a JSON object")
    allowed = {"size", "rows", "title", "comment", "player", "labels", "marks"}
    unknown = set(data) - allowed
    if unknown:
        raise ValueError(f"unknown fields: {', '.join(sorted(unknown))}")
    size = integer(data.get("size"), 2, 26, "size")
    rows = data.get("rows")
    if not isinstance(rows, list) or len(rows) != size:
        raise ValueError(f"rows must contain exactly {size} strings")
    for i, row in enumerate(rows, 1):
        if not isinstance(row, str) or len(row) != size or set(row) - set("XO."):
            raise ValueError(f"row {i} must have exactly {size} characters from X O .")
    for field in ("title", "comment"):
        if field in data and not isinstance(data[field], str):
            raise ValueError(f"{field} must be text")
    if "player" in data and data["player"] not in ("B", "W"):
        raise ValueError("player must be B or W; omit it to default to Black")
    for field, extra in (("labels", "text"), ("marks", "type")):
        entries = data.get(field, [])
        if not isinstance(entries, list):
            raise ValueError(f"{field} must be a list")
        seen = set()
        for entry in entries:
            if not isinstance(entry, dict) or set(entry) != {"row", "col", extra}:
                raise ValueError(f"each {field} entry needs row, col, {extra}")
            row = integer(entry["row"], 1, size, "row")
            col = integer(entry["col"], 1, size, "col")
            if (row, col) in seen:
                raise ValueError(f"duplicate {field} point: row {row}, col {col}")
            seen.add((row, col))
            if field == "labels":
                if not isinstance(entry[extra], str) or not entry[extra].strip():
                    raise ValueError("label text must be nonempty text")
            elif entry[extra] not in ("CR", "TR", "SQ", "MA"):
                raise ValueError("mark type must be CR, TR, SQ, or MA")
    return data


def coordinate(row, col):
    return chr(96 + col) + chr(96 + row)


def escape(value, composed=False):
    value = value.replace("\\", "\\\\").replace("]", "\\]")
    return value.replace(":", "\\:") if composed else value


def to_sgf(data):
    validate(data)
    props = ["GM[1]", "FF[4]", "CA[UTF-8]", f"SZ[{data['size']}]"]
    if data.get("title"):
        props.append(f"GN[{escape(simpletext(data['title']))}]")
    if data.get("comment"):
        props.append(f"C[{escape(data['comment'])}]")
    props.append(f"PL[{data.get('player', 'B')}]")
    for stone, prop in (("X", "AB"), ("O", "AW")):
        points = [coordinate(r, c) for r, row in enumerate(data["rows"], 1)
                  for c, value in enumerate(row, 1) if value == stone]
        if points:
            props.append(prop + "".join(f"[{point}]" for point in points))
    if data.get("labels"):
        props.append("LB" + "".join(
            f"[{coordinate(item['row'], item['col'])}:{escape(simpletext(item['text']), True)}]"
            for item in data["labels"]))
    for kind in ("CR", "TR", "SQ", "MA"):
        points = [coordinate(item["row"], item["col"])
                  for item in data.get("marks", []) if item["type"] == kind]
        if points:
            props.append(kind + "".join(f"[{point}]" for point in points))
    return "(;" + "\n".join(props) + ")\n"


def to_svg(data):
    validate(data)
    size, step, margin = data["size"], 40, 45
    end = margin + (size - 1) * step
    width = end + margin
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{width}" viewBox="0 0 {width} {width}">',
             '<rect width="100%" height="100%" fill="#f5d9ac"/>',
             '<g stroke="#333" stroke-width="1">']
    for i in range(size):
        pos = margin + i * step
        parts.extend([f'<path d="M {margin} {pos} H {end}"/>',
                      f'<path d="M {pos} {margin} V {end}"/>'])
    parts.append('</g><g font-family="sans-serif" font-size="12" text-anchor="middle">')
    for i in range(size):
        pos = margin + i * step
        parts.extend([f'<text x="{pos}" y="23">{i + 1}</text>',
                      f'<text x="19" y="{pos + 4}">{i + 1}</text>'])
    parts.append('</g>')
    stars = {19: (4, 10, 16), 13: (4, 7, 10), 9: (3, 7)}.get(size, ())
    for row in stars:
        for col in stars:
            parts.append(f'<circle cx="{margin + (col - 1) * step}" cy="{margin + (row - 1) * step}" r="3" fill="#222"/>')
    if size == 9:
        parts.append(f'<circle cx="{margin + 4 * step}" cy="{margin + 4 * step}" r="3" fill="#222"/>')
    for r, row in enumerate(data["rows"]):
        for c, stone in enumerate(row):
            if stone != ".":
                fill = "#171717" if stone == "X" else "#fff"
                parts.append(f'<circle cx="{margin + c * step}" cy="{margin + r * step}" r="18" fill="{fill}" stroke="#222" stroke-width="1.3"/>')
    for item in data.get("labels", []) + data.get("marks", []):
        row, col = item["row"] - 1, item["col"] - 1
        x, y = margin + col * step, margin + row * step
        ink = "#fff" if data["rows"][row][col] == "X" else "#111"
        if "text" in item:
            if data["rows"][row][col] == ".":
                parts.append(f'<rect x="{x - 13}" y="{y - 13}" width="26" height="26" fill="#f5d9ac"/>')
            label = html.escape(simpletext(item["text"]))
            parts.append(f'<text x="{x}" y="{y}" dy=".35em" fill="{ink}" font-family="sans-serif" font-size="20" text-anchor="middle">{label}</text>')
        else:
            kind = item["type"]
            style = f'fill="none" stroke="{ink}" stroke-width="2"'
            if kind == "CR":
                parts.append(f'<circle cx="{x}" cy="{y}" r="10" {style}/>')
            elif kind == "SQ":
                parts.append(f'<rect x="{x - 9}" y="{y - 9}" width="18" height="18" {style}/>')
            elif kind == "TR":
                parts.append(f'<path d="M {x} {y - 11} L {x + 10} {y + 8} L {x - 10} {y + 8} Z" {style}/>')
            else:
                parts.append(f'<path d="M {x - 9} {y - 9} L {x + 9} {y + 9} M {x - 9} {y + 9} L {x + 9} {y - 9}" {style}/>')
    parts.append('</svg>')
    return "\n".join(parts) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--preview", type=Path, help="optional .svg preview")
    args = parser.parse_args()
    paths = [args.manifest.resolve(), args.output.resolve()]
    if args.preview:
        paths.append(args.preview.resolve())
    if len(paths) != len(set(paths)):
        parser.error("manifest, output, and preview must use different paths")
    if args.output.suffix.lower() != ".sgf":
        parser.error("output must have a .sgf extension")
    if args.preview and args.preview.suffix.lower() != ".svg":
        parser.error("preview must have a .svg extension")
    try:
        data = validate(json.loads(args.manifest.read_text(encoding="utf-8")))
        sgf = to_sgf(data)
        svg = to_svg(data) if args.preview else None
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(sgf, encoding="utf-8")
        if args.preview:
            args.preview.parent.mkdir(parents=True, exist_ok=True)
            args.preview.write_text(svg, encoding="utf-8")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    counts = {stone: sum(row.count(stone) for row in data["rows"]) for stone in "XO"}
    print(f"{args.output}: {data['size']}x{data['size']}, black={counts['X']}, white={counts['O']}, player={data.get('player', 'B')}")


if __name__ == "__main__":
    main()
