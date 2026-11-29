"""Rust가 읽는 검색 벡터를 현재 Python 모델에서 다시 만들어 대조한다."""
from pathlib import Path
import subprocess
import sys
import unittest


class SearchVectorTest(unittest.TestCase):
    def test_checked_in_fixture_matches_current_model_byte_for_byte(self):
        generator = Path(__file__).resolve().parents[1] / "bench" / "search_vector.py"
        subprocess.run([sys.executable, str(generator), "--check"], check=True)
