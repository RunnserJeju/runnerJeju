"""마이페이지 이벤트 참여 기록. 이벤트 종류마다 참가 테이블이 달라(러닝위크·챌린지런 등)
종류별로 조회해 같은 모양(EventHistoryItemOut)으로 합친다. 상세는 종류별 API가 맡는다.
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import bingo
from app.db import get_db
from app.deps import current_user_id
from app.models import RunningWeek, RunningWeekParticipation
from app.schemas import BINGO_SIZE, EventHistoryItemOut

router = APIRouter(tags=["event-history"])


def _running_weeks(db: Session, user_id: str, now: datetime) -> list[dict]:
    weeks = db.execute(
        select(RunningWeek)
        .join(RunningWeekParticipation, RunningWeekParticipation.running_week_id == RunningWeek.id)
        .where(RunningWeekParticipation.user_id == user_id)
    ).scalars()
    items = []
    for week in weeks:
        board = bingo.board(db, week, user_id, include_inactive=True)
        summary = None
        if board is not None:
            acquired = sum(1 for cell in board["cells"] if cell["acquired"])
            summary = (
                f"{board['completed_lines']}줄 완성 · {acquired}/{BINGO_SIZE * BINGO_SIZE}칸"
            )
        items.append(
            {
                "type": "running_week",
                "id": week.id,
                "title": week.title,
                "image_url": week.image_url,
                "starts_at": week.starts_at,
                "ends_at": week.ends_at,
                "status": "ended" if week.ends_at is not None and week.ends_at < now else "ongoing",
                "summary": summary,
            }
        )
    return items


@router.get("/me/event-history", response_model=list[EventHistoryItemOut])
def list_event_history(
    db: Session = Depends(get_db),
    user_id: str = Depends(current_user_id),
):
    """참가한 이벤트, 최근 시작한 순. 지금은 러닝위크만."""
    now = datetime.now(timezone.utc)
    items = _running_weeks(db, user_id, now)
    # 시작일 없는 회차는 맨 뒤.
    items.sort(
        key=lambda item: item["starts_at"] or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return items
