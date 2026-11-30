"""세션 보기: 훅 기록(할 일·상태 시각) → 세션 목록 → 칸."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "hooks"))
import agent_hook  # noqa: E402

import sessions  # noqa: E402
from pages import page_sessions  # noqa: E402
from remote_herdr import StudioState, Workspace  # noqa: E402


def studio(*specs):
    """specs: (프로젝트, term, 상태, top)"""
    groups: dict[str, Workspace] = {}
    for name, term, status, *top in specs:
        groups.setdefault(name, Workspace(name)).add(term, "claude-code", status, top[0] if top else True)
    return StudioState(True, list(groups.values()), "hooks")


class HookRecordTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.p = patch.object(agent_hook, "DIR", self.dir)
        self.p.start()

    def tearDown(self):
        self.p.stop()

    def read(self):
        return json.loads(Path(self.dir, "claude-code-s1.json").read_text())

    def write(self, status, at, **extra):
        agent_hook._write({"id": "claude-code-s1", "status": status, "updated": at, **extra})

    def test_since_kept_while_status_same_and_reset_on_change(self):
        self.write("working", 100)
        self.write("working", 160)
        self.assertEqual(self.read()["since"], 100)
        self.write("done", 200)
        self.assertEqual(self.read()["since"], 200)
        self.assertEqual(self.read()["started"], 100)

    def test_task_kept_across_tool_events(self):
        self.write("working", 100, task="로그인 버그 고쳐줘")
        self.write("working", 110)  # PreToolUse 에는 task 가 없다
        self.assertEqual(self.read()["task"], "로그인 버그 고쳐줘")

    def test_task_line(self):
        self.assertEqual(agent_hook.task_line("\n<command>x</command>\n  로그인   버그  수정\n둘째 줄"), "로그인 버그 수정")
        self.assertEqual(len(agent_hook.task_line("가" * 100)), agent_hook.TASK_MAX)
        self.assertEqual(agent_hook.task_line(None), "")


class SessionListTest(unittest.TestCase):
    def test_worktree_name(self):
        cwd = "/Users/me/myapp/.claude/worktrees/login-retry-fix-498262/web"
        self.assertEqual(sessions.worktree_name(cwd), "login-retry-fix")
        self.assertEqual(sessions.worktree_name("/Users/me/myapp"), "")

    def test_build_uses_details_and_drops_sub_workers(self):
        st = studio(("myapp", "local:a", "working"), ("myapp", "local:b", "done"),
                    ("myapp", "local:c", "working", False), ("myapp", "local:d", "idle"))
        details = {
            "local:a": {"project": "myapp", "cwd": "/x/myapp/.claude/worktrees/dark-mode-3e8c2e",
                        "task": "다크 모드", "since": 50, "started": 1, "_ssh": None},
            "local:b": {"project": "myapp", "cwd": "/x/myapp", "started": 2, "_ssh": "studio"},
        }
        items = sessions.build(st, details)
        # 하위 작업자(c)·대기(d)는 빠지고, 완료가 작업 중보다 앞
        self.assertEqual([s.term for s in items], ["local:b", "local:a"])
        self.assertEqual(items[1].where, "dark-mode")
        self.assertEqual(items[1].task, "다크 모드")
        self.assertEqual(items[0].where, "myapp")
        self.assertEqual(items[0].state, "done")
        self.assertTrue(items[0].remote)

    def test_alerts_first_even_when_few(self):
        st = studio(("p", "w1", "working"), ("p", "d1", "done"), ("p", "a_new", "blocked"),
                    ("p", "w0", "working"), ("p", "a_old", "blocked"))
        details = {"w1": {"started": 2}, "w0": {"started": 1}, "d1": {"started": 3, "since": 50},
                   "a_new": {"started": 4, "since": 90}, "a_old": {"started": 5, "since": 10}}
        items = sessions.build(st, details)
        # 결정(오래 기다린 것부터) → 완료 → 작업 중(시작 순서)
        self.assertEqual([s.term for s in items], ["a_old", "a_new", "d1", "w0", "w1"])

    def test_acked_done_disappears(self):
        from remote_herdr import apply_ack

        st = studio(("p", "d1", "done"), ("p", "w1", "working"))
        st = apply_ack(st, {("d1", "done")})  # 칸을 눌러 확인함 → 대기
        self.assertEqual([s.term for s in sessions.build(st, {})], ["w1"])

    def test_overflow_puts_alerts_first_and_pages_by_nine(self):
        specs = [("p", f"t{i}", "working") for i in range(11)] + [("p", "late", "blocked")]
        details = {f"t{i}": {"started": i} for i in range(11)} | {"late": {"started": 99}}
        items = sessions.build(studio(*specs), details)
        self.assertEqual(items[0].term, "late")
        shown, rest = sessions.slots(items, 0)
        self.assertEqual((len(shown), rest), (9, 3))
        shown, rest = sessions.slots(items, 9)
        self.assertEqual((len(shown), rest), (3, 9))

    def test_elapsed(self):
        self.assertEqual(sessions.elapsed(100, 130), "방금")
        self.assertEqual(sessions.elapsed(0, 130), "")
        self.assertEqual(sessions.elapsed(100, 100 + 12 * 60), "12분")
        self.assertEqual(sessions.elapsed(100, 100 + 3 * 3600), "3시간")


class SessionPageTest(unittest.TestCase):
    def test_tiles(self):
        st = studio(("myapp", "a", "blocked"), ("webapp", "b", "working"))
        details = {"a": {"project": "myapp", "task": "배포 승인할까요", "since": 1, "started": 1},
                   "b": {"project": "webapp", "since": 1, "started": 2}}
        items = sessions.build(st, details)
        with patch("sessions.time.time", return_value=1 + 5 * 60):
            p = page_sessions(st, items, blink_on=False)
        self.assertEqual((p[0].header, p[0].title, p[0].sub), ("myapp", "결정 5분", "배포 승인할까요"))
        self.assertEqual((p[1].header, p[1].title), ("webapp", "작업 5분"))
        self.assertEqual(p[2].title, "")

    def test_more_tile_flags_hidden_alerts(self):
        specs = [("p", f"t{i}", "working") for i in range(10)] + [("p", "z", "done")]
        details = {f"t{i}": {"started": i} for i in range(10)} | {"z": {"started": 99}}
        st = studio(*specs)
        items = sessions.build(st, details)
        p = page_sessions(st, items, blink_on=False, offset=9)  # 두 번째 화면: 완료 세션은 앞 화면에
        self.assertEqual(p[9].title, "+9")
        self.assertEqual(p[9].sub, "알림 있음")

    def test_empty_and_offline(self):
        self.assertEqual(page_sessions(StudioState(True, []), [], False)[0].title, "없음")
        idle_only = studio(("p", "i1", "idle"))
        self.assertEqual(sessions.build(idle_only, {}), [])
        self.assertEqual(page_sessions(StudioState(False, []), [], False)[0].title, "OFF")



class DesktopSessionFocusTest(unittest.TestCase):
    def test_opens_desktop_session_link(self):
        import hook_agents

        with patch.object(hook_agents.subprocess, "run") as run:
            self.assertTrue(hook_agents.open_desktop_session("local_ef531705-9c75-4164-8df7-c5fac67c7a49"))
        run.assert_called_once()
        self.assertEqual(run.call_args[0][0],
                         ["open", "claude://code/continue?session=local_ef531705-9c75-4164-8df7-c5fac67c7a49"])

    def test_rejects_other_ids(self):
        import hook_agents

        with patch.object(hook_agents.subprocess, "run") as run:
            for bad in ("", "7629a988-4ca0", "local_x&session=y", "local_" + "a" * 65):
                self.assertFalse(hook_agents.open_desktop_session(bad))
        run.assert_not_called()

    def test_focus_session_prefers_desktop_link(self):
        import hook_agents

        rec = {"_ssh": None, "bundle": "com.anthropic.claudefordesktop", "tty": "??",
               "host_session": "local_abc-123"}
        with patch.dict(hook_agents._sessions, {"local:x": rec}), \
                patch.object(hook_agents.subprocess, "run") as run:
            self.assertTrue(hook_agents.focus_session("local:x"))
        self.assertEqual(run.call_args[0][0], ["open", "claude://code/continue?session=local_abc-123"])

    def test_hook_records_host_session(self):
        with patch.dict(os.environ, {"CLAUDE_CODE_HOST_SESSION_ID": "local_abc-123"}), \
                patch.object(agent_hook, "_ps", return_value=""), patch.object(agent_hook, "_project", return_value="p"):
            rec = agent_hook._base("claude-code", "s1", "/tmp")
        self.assertEqual(rec["host_session"], "local_abc-123")


class WorkingLookTest(unittest.TestCase):
    def test_working_tile_is_filled_and_animated(self):
        from d200 import render_icon
        from pages import WORKING_BG

        st = studio(("p", "a", "working"), ("p", "b", "idle"))
        items = sessions.build(st, {"a": {"started": 1, "since": 1}, "b": {"started": 2}})
        frames = [page_sessions(st, items, blink_on=False, tick=t) for t in range(4)]
        self.assertEqual(frames[0][0].bg, WORKING_BG)
        self.assertEqual([f[0].chase for f in frames], [0, 1, 2, 3])
        self.assertIsNone(frames[0][1].chase)  # 대기 칸은 움직이지 않는다
        pngs = {render_icon(f[0]) for f in frames}
        self.assertEqual(len(pngs), 4)  # 장면마다 막대 위치가 다르다
        self.assertEqual(render_icon(frames[0][1]), render_icon(frames[3][1]))

if __name__ == "__main__":
    unittest.main()
