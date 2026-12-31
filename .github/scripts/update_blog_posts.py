"""Update the Latest blog posts section in README.md from a local Atom feed XML."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

START_MARKER = "<!--START_SECTION:blog-posts-->"
END_MARKER = "<!--END_SECTION:blog-posts-->"
ATOM_NS = {"atom": "http://www.w3.org/2005/Atom"}
CST = timezone(timedelta(hours=8))
MAX_POSTS = 5
EXCLUDED_TERMS = {
    "算法蒟蒻的成长记录",
    "题解",
    "牛客",
    "LeetCode",
    "Codeforces",
    "AtCoder",
    "AcWing",
    "洛谷",
}
EXCLUDED_TITLE_RE = re.compile(r"每日一题|刷题笔记|题解")


def is_solution_post(entry: ET.Element, title: str) -> bool:
    for cat_el in entry.findall("atom:category", ATOM_NS):
        term = (cat_el.attrib.get("term") or "").strip()
        if term in EXCLUDED_TERMS:
            return True
    return bool(EXCLUDED_TITLE_RE.search(title))


def parse_posts(feed_path: Path, limit: int = MAX_POSTS) -> list[str]:
    root = ET.parse(feed_path).getroot()
    lines: list[str] = []
    for entry in root.findall("atom:entry", ATOM_NS):
        if len(lines) >= limit:
            break
        title_el = entry.find("atom:title", ATOM_NS)
        title = (title_el.text or "").strip() if title_el is not None else ""
        if is_solution_post(entry, title):
            continue

        link = ""
        for link_el in entry.findall("atom:link", ATOM_NS):
            href = (link_el.attrib.get("href") or "").strip()
            rel = link_el.attrib.get("rel")
            if href and (rel in (None, "alternate")):
                link = href
                if rel == "alternate":
                    break
        if not title or not link:
            continue

        date_el = entry.find("atom:published", ATOM_NS)
        if date_el is None or not date_el.text:
            date_el = entry.find("atom:updated", ATOM_NS)
        date_str = ""
        if date_el is not None and date_el.text:
            raw = date_el.text.strip().replace("Z", "+00:00")
            date_str = datetime.fromisoformat(raw).astimezone(CST).strftime("%Y-%m-%d")

        escaped_title = title.replace("[", r"\[").replace("]", r"\]")
        prefix = f"{date_str} " if date_str else ""
        lines.append(f"-   {prefix}[{escaped_title}]({link})")
    return lines


def main() -> int:
    if len(sys.argv) != 3:
        print("Usage: update_blog_posts.py <atom.xml> <README.md>", file=sys.stderr)
        return 2

    feed_path = Path(sys.argv[1])
    readme_path = Path(sys.argv[2])
    posts = parse_posts(feed_path)
    if not posts:
        print("No posts parsed from feed; leaving README unchanged.")
        return 0

    content = readme_path.read_text(encoding="utf-8")
    pattern = re.compile(
        rf"({re.escape(START_MARKER)})(.*?)({re.escape(END_MARKER)})",
        flags=re.DOTALL,
    )
    if not pattern.search(content):
        print("Blog post markers not found in README.md", file=sys.stderr)
        return 1

    replacement_body = "\n" + "\n".join(posts) + "\n"
    updated = pattern.sub(lambda m: f"{m.group(1)}{replacement_body}{m.group(3)}", content, count=1)
    if updated != content:
        readme_path.write_text(updated, encoding="utf-8")
        print(f"Updated {len(posts)} blog posts in {readme_path}.")
    else:
        print("Blog posts section already up to date.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
