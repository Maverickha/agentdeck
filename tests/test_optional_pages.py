"""꺼 둘 수 있는 페이지: 멍때리기(어항·불멍·비멍·바다) "scenes", 게임 "games", 주식 "market.enabled".

모두 기본은 꺼짐. 꺼진 페이지는 ◀ ▶ 넘김 순서와 홈 메뉴에서 빠진다.
"""

import importlib
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config  # noqa: E402

KEYS = ("scenes", "games", "market", "parcels")


def load(cfg: dict):
    """이 설정으로 dashboard 를 다시 읽는다 (이 맥의 config.json 과 상관없이)."""
    with mock.patch.dict(config.CFG, cfg, clear=False):
        for k in KEYS:
            if k not in cfg:
                config.CFG.pop(k, None)
        import dashboard
        return importlib.reload(dashboard)


def home_names(d) -> list[str]:
    dash = d.Dashboard.__new__(d.Dashboard)
    dash.home_extra, dash.home_more = [], False
    return [name for _, name, *_ in dash.home_items()]


class OptionalPagesTest(unittest.TestCase):
    def tearDown(self):
        import dashboard
        importlib.reload(dashboard)  # 다른 테스트에 영향이 없게 원래 설정으로

    def test_all_off_by_default(self):
        d = load({})
        self.assertFalse(d.SCENES_ON or d.GAMES_ON or d.MARKET_ON)
        self.assertEqual(d.PAGE_ORDER, [1, 2, 3, 4, 5])
        self.assertEqual(d.PAGES, 5)
        self.assertNotIn(d.AQUA_PAGE, range(0, 20))
        names = home_names(d)
        for gone in ("어항", "주식", "게임"):
            self.assertNotIn(gone, names)
        self.assertIn("작업 현황", names)

    def test_paging_skips_and_wraps(self):
        d = load({})
        self.assertEqual(d.step_page(5, +1), 1)  # 주식·게임 없이 바로 처음으로
        self.assertEqual(d.step_page(1, -1), 5)
        self.assertEqual(d.step_page(d.HOME_PAGE, +1), 1)
        self.assertEqual(d.step_page(d.HOME_PAGE, -1), 5)
        self.assertEqual(d.page_pos(3), 3)
        self.assertEqual(d.page_pos(d.HOME_PAGE), 0)

    def test_each_switch_turns_its_page_on(self):
        d = load({"scenes": True, "games": True, "market": {"enabled": True}})
        self.assertEqual(d.PAGE_ORDER, [1, 2, 3, 4, 5, 6, 7, 8])
        self.assertEqual(d.AQUA_PAGE, 8)
        names = home_names(d)
        for back in ("어항", "주식", "게임"):
            self.assertIn(back, names)

    def test_only_games(self):
        d = load({"games": True})
        self.assertEqual(d.PAGE_ORDER, [1, 2, 3, 4, 5, 7])
        self.assertEqual(d.step_page(5, +1), 7)
        self.assertEqual(d.page_pos(7), 6)


if __name__ == "__main__":
    unittest.main()
