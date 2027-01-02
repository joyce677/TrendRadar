"""发布时保留 README 中最新三版，将其余版本按原顺序移到历史更新。"""

import argparse
import re
from pathlib import Path


def prepare(readme, archive, version):
    section = re.search(r"^## 📝 更新日志\n.*?(?=^## |\Z)", readme, re.MULTILINE | re.DOTALL)
    if not section:
        raise ValueError("README 缺少更新日志")
    entries = list(
        re.finditer(
            r"^### \d{4}/\d{2}/\d{2} · (v\d+\.\d+\.\d+)(?: · [^\n]+)?$",
            section[0],
            re.MULTILINE,
        )
    )
    tags = [entry[1] for entry in entries]
    if len(tags) < 3 or tags[0] != f"v{version}" or len(set(tags)) != len(tags):
        raise ValueError("更新日志应按新到旧列出至少三个不同版本，首条须匹配 version")
    title = entries[0][0].split(" · ", 1)[1]
    notes = section[0][entries[0].end() : entries[1].start()].strip()
    if not notes:
        raise ValueError("当前版本缺少发布说明")
    if len(entries) > 3:
        cut = section.start() + entries[3].start()
        head, marker, rest = archive.partition("\n### ")
        if not marker:
            raise ValueError("历史更新缺少归档位置")
        archive = head + "\n" + readme[cut : section.end()].rstrip() + "\n\n### " + rest
        readme = readme[:cut].rstrip() + "\n\n" + readme[section.end() :]
    return readme, archive, title, notes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--notes", type=Path, help="同时生成 GitHub Release 正文")
    args = parser.parse_args()
    readme_path, archive_path = Path("README.md"), Path("CHANGELOG.md")
    readme = readme_path.read_text(encoding="utf-8")
    archive = archive_path.read_text(encoding="utf-8")
    current = Path("version").read_text(encoding="utf-8").strip()
    updated, history, title, notes = prepare(readme, archive, current)
    if updated != readme:
        archive_path.write_text(history, encoding="utf-8")
        readme_path.write_text(updated, encoding="utf-8")
    if args.notes:
        args.notes.write_text(notes + "\n", encoding="utf-8")
    print(title)
