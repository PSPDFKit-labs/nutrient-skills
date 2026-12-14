"""Page edits use inclusive ranges and refer to the same uploaded file throughout."""

import re
from pathlib import Path

from .common import UserError, parse_csv, parse_page_range
from .output import pdf_count, preflight
from .processor import build, remote


def page_count(args) -> int:
    if remote(args.input):
        if not args.page_count or args.page_count < 1:
            raise UserError(
                "For this URL edit, supply --page-count for the exact remote version."
            )
        return args.page_count
    count = pdf_count(Path(args.input))
    if args.page_count is not None and args.page_count != count:
        raise UserError("Supplied page count does not match the input.")
    return count


def index(value: int, count: int) -> int:
    if not -count <= value < count:
        raise UserError("Page index is outside the input PDF.")
    return value % count


def bounds(pages: dict, count: int) -> tuple[int, int]:
    start, end = index(pages["start"], count), index(pages["end"], count)
    if start > end:
        raise UserError("Page range starts after its end.")
    return start, end


def section(source, start, end):
    return {"file": source, "pages": {"start": start, "end": end}}


def rotate(args):
    action = {"type": "rotate", "rotateBy": args.angle}
    if not args.pages:
        build([{"file": args.input}], args.out, actions=[action])
        return
    count = page_count(args)
    start, end = bounds(args.pages, count)
    parts = []
    if start:
        parts.append(section(args.input, 0, start - 1))
    parts.append({**section(args.input, start, end), "actions": [action]})
    if end < count - 1:
        parts.append(section(args.input, end + 1, count - 1))
    build(parts, args.out)


def insert(args):
    blank = {"page": "new", "pageCount": args.count}
    if args.index is None:
        build([{"file": args.input}, blank], args.out)
        return
    count = page_count(args)
    if not 0 <= args.index <= count:
        raise UserError("Insertion index is outside the input PDF.")
    parts = []
    if args.index:
        parts.append(section(args.input, 0, args.index - 1))
    parts.append(blank)
    if args.index < count:
        parts.append(section(args.input, args.index, count - 1))
    build(parts, args.out)


def delete(args):
    count = page_count(args)
    removed = sorted({index(i, count) for i in args.pages})
    if len(removed) == count:
        raise UserError("Deletion must leave at least one page.")
    parts = []
    start = 0
    for stop in [*removed, count]:
        if start < stop:
            parts.append(section(args.input, start, stop - 1))
        start = stop + 1
    build(parts, args.out)


def split(args):
    if not re.fullmatch(r"[\w-][\w .-]*", args.prefix):
        raise UserError("Use a simple filename prefix without directory components.")
    ranges = [parse_page_range(item) for item in parse_csv(args.ranges)]
    if not remote(args.input) or args.page_count is not None:
        count = page_count(args)
        if count < 2:
            raise UserError("Split requires a multi-page PDF.")
        for pages in ranges:
            bounds(pages, count)
    targets = [
        Path(args.out_dir) / f"{args.prefix}-{i:02}.pdf"
        for i in range(1, len(ranges) + 1)
    ]
    preflight(*targets)
    # One paid request per range. Keep earlier results and stop at the first failure.
    for pages, target in zip(ranges, targets):
        build([{"file": args.input, "pages": pages}], str(target))
