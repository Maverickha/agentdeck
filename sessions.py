"""세션 보기 (3페이지 '세션' 보기): 에이전트 세션 하나를 한 칸에.

프로젝트 보기는 같은 프로젝트의 세션을 한 칸으로 합치고, 세션 보기는 세션마다 칸을 나눠
어느 워크트리에서 무슨 일을 하고 있는지, 그 상태가 얼마나 됐는지 보여준다.

  윗줄  : 어디서 (워크트리 이름, 워크트리가 아니면 프로젝트 이름)
  가운데: 상태 + 경과 시간 (결정 1분 / 완료 3분 / 작업 12분)
  아랫줄: 마지막으로 시킨 일 (훅이 남긴 task. 없으면 프로젝트 이름)

순서: 결정 필요 → 완료 → 작업 중. 대기(확인한 완료 포함) 세션은 보여주지 않는다.

세션 정보는 훅 방식(hook_agents)이 남긴 기록을 쓴다. Herdr 방식이면 스페이스·탭 이름으로 대신한다.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass

from remote_herdr import StudioState

PER_PAGE = 10
_WT = re.compile(r"/\.claude/worktrees/([^/]+)")
_HASH = re.compile(r"-[0-9a-f]{6}$")


@dataclass
class Session:
    term: str
    project: str
    where: str  # 윗줄
    state: str  # attention / done / working / idle (눌러서 확인한 알림은 idle)
    task: str
    since: float | None
    started: float
    remote: bool = False


def worktree_name(cwd: str) -> str:
    """'.../.claude/worktrees/login-retry-fix-498262/web' → 'login-retry-fix'."""
    m = _WT.search(cwd or "")
    return _HASH.sub("", m.group(1)) if m else ""


def build(studio: StudioState, details: dict[str, dict]) -> list[Session]:
    """화면용 상태(알림 확인 반영)에서 최상위 세션만 꺼낸다.
    하위 작업자(top=False)와 대기 세션(눌러서 확인한 완료 포함)은 뺀다."""
    out: list[Session] = []
    for w in studio.workspaces:
        for m in w.members:
            if not m.top:
                continue
            state = w.state_of(m.term)
            if state == "idle":
                continue
            d = details.get(m.term) or {}
            project = d.get("project") or w.name
            where = worktree_name(d.get("cwd", "")) or project
            if not d:  # Herdr: 탭 이름이 있으면 그걸로 구분
                where = w.tab_names.get(m.tab or "", "") or w.name
            out.append(Session(term=m.term, project=project, where=where, state=state,
                               task=d.get("task", ""), since=d.get("since"), started=d.get("started", 0.0),
                               remote=d.get("_ssh") is not None))
    return order(out)


_RANK = {"attention": 0, "done": 1, "working": 2, "idle": 3}


def order(items: list[Session]) -> list[Session]:
    """결정 필요 → 완료 → 작업 중 (확인할 칸이 늘 앞에, 넘쳐도 첫 화면에).
    결정·완료는 오래 기다린 것부터, 작업 중은 시작한 순서대로 (칸 위치가 덜 바뀌게)."""
    def key(s: Session):
        rank = _RANK.get(s.state, 3)
        when = (s.since or s.started) if rank < 2 else s.started
        return rank, when, s.term

    return sorted(items, key=key)


def slots(items: list[Session], offset: int) -> tuple[list[Session], int]:
    """(이 화면의 세션들, 남은 개수). 넘치면 마지막 칸을 '더보기'로 쓰므로 9개씩 넘긴다."""
    if len(items) <= PER_PAGE:
        return items, 0
    step = PER_PAGE - 1
    offset = offset % len(items)
    shown = items[offset:offset + step]
    return shown, len(items) - len(shown)


def elapsed(since: float | None, now: float | None = None) -> str:
    if not since:
        return ""
    sec = max(0, (now or time.time()) - since)
    if sec < 60:
        return "방금"
    if sec < 3600:
        return f"{int(sec // 60)}분"
    if sec < 86400:
        return f"{int(sec // 3600)}시간"
    return f"{int(sec // 86400)}일"


def counts(items: list[Session]) -> dict[str, int]:
    c = {"attention": 0, "done": 0, "working": 0, "idle": 0}
    for s in items:
        c[s.state] = c.get(s.state, 0) + 1
    return c
