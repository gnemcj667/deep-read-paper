"""目录译名与原文PDF题名必须独立，长度仅受真实文件系统限制。"""
from pathlib import Path
from contextlib import chdir
import json
import subprocess
import sys
import shutil
import tempfile
import unittest
from unittest.mock import patch

from test_note_generation import valid_analysis

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import generate_note as generator


class TitleNamingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="title-naming-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.addCleanup(lambda: shutil.rmtree(generator._filesystem_path(self.root)))
        self.source = self.root / "source.pdf"
        self.source.write_bytes(b"%PDF-1.4\noriginal paper bytes\n")

    def render(self, title, title_zh):
        data = valid_analysis()
        data["metadata"].update(title=title, title_zh=title_zh)
        return Path(generator.generate_note(
            data, str(self.root / "output"), source_pdf_path=str(self.source)))

    def test_chinese_directory_does_not_translate_or_shorten_the_pdf_title(self):
        title = "Terrestrial water storage: reconstruction/forecasting under climatic and anthropogenic influences across multiple large river basins"
        folder = self.render(title, "气候与人为影响下多个大型流域陆地水储量的重建与预测")
        self.assertEqual(folder.name, "气候与人为影响下多个大型流域陆地水储量的重建与预测")
        pdf = folder / "Terrestrial water storage： reconstruction／forecasting under climatic and anthropogenic influences across multiple large river basins.pdf"
        self.assertEqual(pdf.read_bytes(), self.source.read_bytes())
        self.assertEqual(len(list(folder.glob("*.pdf"))), 1)
        note = (folder / (folder.name + ".md")).read_text(encoding="utf-8")
        self.assertIn(title, note)

    def test_long_legal_titles_survive_a_path_longer_than_260_characters(self):
        folder = self.render("B" * 200, "水" * 140)
        self.assertEqual(folder.name, "水" * 140)
        self.assertEqual((folder / ("B" * 200 + ".pdf")).read_bytes(), self.source.read_bytes())
        self.assertTrue((folder / ("水" * 140 + ".md")).is_file())

    def test_pdf_component_only_loses_characters_beyond_the_ntfs_limit(self):
        folder = self.render("C" * 252, "超长原文标题研究")
        self.assertTrue((folder / ("C" * 251 + ".pdf")).is_file())
        self.assertEqual(len(list(folder.glob("*.pdf"))), 1)
        note = (folder / (folder.name + ".md")).read_text(encoding="utf-8")
        self.assertIn("C" * 252, note)

    def test_utf16_component_limit_never_splits_a_supplementary_character(self):
        folder = self.render("A" + "𠀀" * 126, "扩展字符题名研究")
        self.assertTrue((folder / ("A" + "𠀀" * 125 + ".pdf")).is_file())

    def test_missing_translation_stops_before_creating_an_english_directory(self):
        data = valid_analysis()
        data["metadata"].pop("title_zh", None)
        with self.assertRaisesRegex(ValueError, "title_zh"):
            generator.generate_note(data, str(self.root / "output"), source_pdf_path=str(self.source))
        self.assertFalse((self.root / "output").exists())

    def test_chinese_original_title_can_be_its_own_translation(self):
        folder = self.render("陆地水储量重建研究", "")
        self.assertEqual(folder.name, "陆地水储量重建研究")
        self.assertTrue((folder / "陆地水储量重建研究.pdf").is_file())

    def test_relative_output_uses_its_absolute_length_for_long_paths(self):
        data = valid_analysis()
        data["metadata"].update(title="D" * 100, title_zh="水" * 100)
        with chdir(self.root):
            folder = Path(generator.generate_note(data, "relative-output", source_pdf_path=str(self.source)))
        self.assertEqual((folder / ("D" * 100 + ".pdf")).read_bytes(), self.source.read_bytes())

    def test_source_with_parent_segments_is_not_misreported_missing(self):
        (self.root / "sub").mkdir()
        data = valid_analysis()
        folder = Path(generator.generate_note(data, str(self.root / "output"),
                      source_pdf_path=str(self.root / "sub" / ".." / "source.pdf")))
        self.assertEqual((folder / "Reference uncertainty in water storage reconstruction.pdf").read_bytes(), self.source.read_bytes())

    def test_long_temp_backup_does_not_block_the_main_pdf_archive(self):
        data = valid_analysis()
        data["metadata"].update(title="E" * 220, title_zh="额外备份长路径研究")
        backup = self.root / "backup"
        with patch.object(generator, "TEMP_BACKUP_DIR", backup):
            folder = Path(generator.generate_note(data, str(self.root / "output"),
                          source_pdf_path=str(self.source), temp_backup=True))
        self.assertEqual((folder / ("E" * 220 + ".pdf")).read_bytes(), self.source.read_bytes())
        self.assertEqual((generator._filesystem_path(backup) / ("E" * 220 + ".pdf")).read_bytes(), self.source.read_bytes())

    def test_full_directory_component_and_note_extension_have_separate_limits(self):
        folder = self.render("Full Chinese directory", "水" * 255)
        self.assertEqual(folder.name, "水" * 255)
        self.assertTrue((folder / ("水" * 252 + ".md")).is_file())
        self.assertTrue((folder / "Full Chinese directory.pdf").is_file())

    def test_maximum_length_directory_works_through_the_prepared_cli(self):
        data = valid_analysis()
        data["metadata"]["title_zh"] = "水" * 255
        analysis = self.root / "analysis.json"
        analysis.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        result = subprocess.run([
            sys.executable, "-X", "utf8", "-B",
            str(Path(generator.__file__).with_name("run.py")), "--analysis", str(analysis),
            "--output", str(self.root / "cli-output"), "--input", str(self.source),
        ], capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        folder = generator._filesystem_path(self.root / "cli-output" / ("水" * 255))
        self.assertTrue((folder / ("水" * 252 + ".md")).is_file())


if __name__ == "__main__":
    unittest.main()
