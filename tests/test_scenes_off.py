"""멍때리기 화면(어항·불멍·비멍·바다)은 config "scenes": true 일 때만."""

import importlib
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config  # noqa: E402


def load(cfg: dict):
    with mock.patch.dict(config.CFG, cfg, clear=False):
        for k in ("scenes", "parcels"):
            if k not in cfg:
                config.CFG.pop(k, None)
        import dashboard
        return importlib.reload(dashboard)


class ScenesTest(unittest.TestCase):
    def tearDown(self):
        import dashboard
        importlib.reload(dashboard)  # 다른 테스트에 영향이 없게 원래 설정으로

    def test_off_by_default(self):
        d = load({})
        self.assertFalse(d.SCENES_ON)
        self.assertEqual(d.PAGES, 7)  # 1~7 페이지만 넘김 (어항 없음)
        self.assertNotIn(d.AQUA_PAGE, range(0, 20))

    def test_on_when_enabled(self):
        d = load({"scenes": True})
        self.assertTrue(d.SCENES_ON)
        self.assertEqual(d.PAGES, 8)
        self.assertEqual(d.AQUA_PAGE, 8)

    def test_home_menu_has_no_aquarium_when_off(self):
        d = load({})
        dash = d.Dashboard.__new__(d.Dashboard)
        dash.home_extra, dash.home_more = [], False
        names = [name for _, name, *_ in dash.home_items()]
        self.assertNotIn("어항", names)
        self.assertIn("작업 현황", names)


if __name__ == "__main__":
    unittest.main()
