import unittest
from pathlib import Path

from scripts.changelog import prepare

ROOT = Path(__file__).resolve().parents[1]


class ChangelogTests(unittest.TestCase):
    def test_release_matches_first_entry(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        history = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        version = (ROOT / "version").read_text().strip()
        current, archived, title, notes = prepare(readme, history, version)
        self.assertTrue(title.startswith("v" + version))
        self.assertTrue(notes)
        self.assertNotIn("\n### ", notes)
        self.assertEqual(prepare(current, archived, version), (current, archived, title, notes))

    def test_rollover_keeps_three_and_preserves_other_sections(self):
        header = "## 📝 更新日志\n\n[历史更新](CHANGELOG.md)\n\n"
        entries = [f"### 2027/02/01 · v3.0.{n} · 发布\n\n内容 {n}\n\n" for n in range(5, 0, -1)]
        rest = "## 使用方式\n\n### 入门\n\n使用示例\n"
        history = "# 历史更新\n\n### 2027/01/01 · v3.0.0\n\n最早版本\n"
        readme = header + "".join(entries) + rest
        current, archived, title, notes = prepare(readme, history, "3.0.5")
        self.assertEqual(current, header + "".join(entries[:3]) + rest)
        self.assertEqual(archived, history.replace("### 2027", "".join(entries[3:]) + "### 2027"))
        self.assertEqual((title, notes), ("v3.0.5 · 发布", "内容 5"))
        self.assertEqual(prepare(current, archived, "3.0.5"), (current, archived, title, notes))
        with self.assertRaises(ValueError):
            prepare(readme, history, "3.0.4")
