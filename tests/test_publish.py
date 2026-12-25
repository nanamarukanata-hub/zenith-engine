from pathlib import Path
import shutil
import tempfile
import unittest
from xml.etree import ElementTree
import zipfile

from tests.test_store import cli as raw
from zenith_engine.base import ZenithError, load, save
from zenith_engine.publish import build, plain
from zenith_engine.publish.book import kanji
from zenith_engine.publish.epub import inline
from zenith_engine.store import Work, rights

ROOT = Path(__file__).resolve().parents[1]


def cli(*argv, code=0):
    got, out, err = raw(*map(str, argv))
    assert got == code, (argv, out, err)
    return out


OPF = {"o": "http://www.idpf.org/2007/opf", "d": "http://purl.org/dc/elements/1.1/"}


class Publish(unittest.TestCase):
    def setUp(self):
        self.box = tempfile.TemporaryDirectory()
        self.addCleanup(self.box.cleanup)
        self.root = Path(self.box.name) / "w"
        shutil.copytree(ROOT / "examples/lost-property", self.root)

    def config(self, **more):
        save(self.root / "zenith.json", dict(load(self.root / "zenith.json"), **more))

    def test_epub_is_whole(self):
        self.config(author="A & B", publisher="版元", chapters={"2": "二つ目"})
        (self.root / "表紙.png").write_bytes(b"\x89PNG")
        cli("--work", self.root, "rights", "add", "--name", "表紙.png", "--kind", "design", "--license", "自作", "--by", "human")
        cli("--work", self.root, "publish", "epub", "--out", self.root / "a.epub", "--cover", self.root / "表紙.png")
        with zipfile.ZipFile(self.root / "a.epub") as book:
            first = book.infolist()[0]
            self.assertEqual((first.filename, first.compress_type, book.read(first)), ("mimetype", zipfile.ZIP_STORED, b"application/epub+zip"))
            names = set(book.namelist())
            for name in names:
                if name.endswith((".xhtml", ".opf", ".xml")):
                    ElementTree.fromstring(book.read(name))
            opf = ElementTree.fromstring(book.read("OEBPS/package.opf"))
            listed = {i.get("href"): i for i in opf.iterfind(".//o:item", OPF)}
            self.assertEqual({"OEBPS/" + h for h in listed}, names - {"mimetype", "META-INF/container.xml", "OEBPS/package.opf"})
            self.assertEqual({i.get("idref") for i in opf.iterfind(".//o:itemref", OPF)}, {i.get("id") for h, i in listed.items() if h.endswith(".xhtml")})
            self.assertEqual(opf.find("o:spine", OPF).get("page-progression-direction"), "rtl")
            self.assertEqual(opf.find(".//d:creator", OPF).text, "A & B")
            nav = book.read("OEBPS/nav.xhtml").decode()
            for title in ("第一章　百七番", "第二章　二つ目", "表紙", "奥付"):
                self.assertIn(title, nav)
        code = opf.find(".//d:identifier", OPF).text
        cli("--work", self.root, "publish", "epub", "--yoko", "--out", self.root / "b.epub")
        with zipfile.ZipFile(self.root / "b.epub") as book:
            again = ElementTree.fromstring(book.read("OEBPS/package.opf"))
            self.assertEqual((again.find(".//d:identifier", OPF).text, again.find("o:spine", OPF).get("page-progression-direction")), (code, "ltr"))
            self.assertNotIn("vertical-rl", book.read("OEBPS/style.css").decode())

    def test_marks(self):
        self.assertEqual(inline("｜紅蓮の炎《ヘル》"), "<ruby>紅蓮の炎<rp>（</rp><rt>ヘル</rt><rp>）</rp></ruby>")
        self.assertEqual(inline("冴えない彼女《ヒロイン》と"), "冴えない<ruby>彼女<rp>（</rp><rt>ヒロイン</rt><rp>）</rp></ruby>と")
        self.assertEqual(inline("山へ《《柴刈り》》に"), '山へ<em class="dots">柴刈り</em>に')
        self.assertEqual(inline("12日！？ 2026年"), '<span class="tcy">12</span>日<span class="tcy">!?</span> 2026年')
        self.assertEqual(inline("12日！？", tate=False), "12日！？")
        self.assertEqual(inline("A&B<x>"), "A&amp;B&lt;x&gt;")
        self.assertEqual([kanji(n) for n in (0, 9, 10, 11, 20, 42, 105)], ["〇", "九", "十", "十一", "二十", "四十二", "一〇五"])

    def test_only_accepted_and_untouched_scenes(self):
        card = load(self.root / "plan/c03s1.json")
        save(self.root / "plan/c04s1.json", dict(card, id="c04s1", at=[4, 1], beats=[{"id": "look", "who": "kozue", "do": "札を見る"}], threads=[], use=[]))
        chapters, waiting = build(Work(self.root))
        self.assertEqual(([c.number for c in chapters], waiting), ([1, 2, 3], ["c04s1（第4章 場面1）"]))
        self.assertIn("第三章　二人目の父親", plain(Work(self.root), chapters))
        with (self.root / "accepted/c01s1.txt").open("a", encoding="utf-8") as f:
            f.write("足した行。\n")
        with self.assertRaisesRegex(ZenithError, "c01s1"):
            build(Work(self.root))

    def test_commercial_work_stops_without_licence(self):
        save(self.root / "canon/src.json", {"sources": {"song": {"kind": "fan", "origin": "歌詞集", "locator": "p.3"}}})
        out = cli("--work", self.root, "publish", "text", code=1)
        self.assertIn("song", out)
        self.assertFalse((self.root / "out").exists())
        cli("--work", self.root, "rights", "add", "--name", "song", "--license", "利用契約")
        self.assertEqual([r["name"] for r in rights.missing(Work(self.root))], ["song"])  # 証拠の場所が要る
        cli("--work", self.root, "rights", "add", "--name", "song", "--license", "利用契約", "--proof", "契約書棚 12番")
        cli("--work", self.root, "publish", "text")
        self.config(commercial=False, derivative=True)
        self.assertIn("原作", cli("--work", self.root, "publish", "text"))

    def test_summary_counts_the_last_version(self):
        s = rights.summary(Work(self.root))
        self.assertEqual((s["場面"], s["字数"], s["AIの文がそのまま残る割合"]), (3, 6176, 1.0))


if __name__ == "__main__":
    unittest.main()
