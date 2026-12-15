"""封裝檢查：避免 Windows 啟動檔因系統碼頁而亂碼（曾實際發生於繁中 Windows）。"""
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class PackagingTests(unittest.TestCase):
    def read(self, name):
        with open(os.path.join(ROOT, name), "rb") as f:
            return f.read()

    def test_start_bat_is_ascii_with_crlf(self):
        b = self.read("start.bat")
        self.assertTrue(all(c < 128 for c in b), "start.bat 必須純 ASCII，否則在 cp950 等系統碼頁會亂碼")
        self.assertEqual(b.count(b"\n"), b.count(b"\r\n"), "start.bat 必須使用 CRLF 換行")
        self.assertIn(b"pause", b)                      # 失敗時要停住讓使用者看到訊息
        self.assertIn(b"ESCAPE_OPEN_BROWSER", b)

    def test_requirements_include_flask_and_gunicorn(self):
        t = self.read("requirements.txt").decode().lower()
        self.assertIn("flask", t)
        self.assertIn("gunicorn", t)

    def test_app_py_prints_ascii_only_banner(self):
        src = self.read("app.py").decode("utf-8")
        tail = src[src.index('if __name__ == "__main__":'):]
        prints = [ln for ln in tail.splitlines() if "print(" in ln]
        self.assertGreaterEqual(len(prints), 3)
        for ln in prints:                                # 註解可以是中文，但實際輸出到主控台的文字需為 ASCII
            self.assertTrue(all(ord(c) < 128 for c in ln), ln)


if __name__ == "__main__":
    unittest.main()


class OriginalFileTests(unittest.TestCase):
    def test_original_m_py_is_untouched(self):
        """原始 M.py 必須保持與上傳版本逐位元相同（SHA-256）。"""
        import hashlib
        with open(os.path.join(ROOT, "M.py"), "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        self.assertEqual(digest, "40152aa3e308d5f808e0865b310e10c14b2ff714cf18a40838979942c3644802")
