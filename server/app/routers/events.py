"""커뮤니티 이벤트(#70) — 앱용 목록·상세. 운영툴은 app.admin.events에 있다."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import current_user_id, current_user_is_admin
from app.models import Event
from app.schemas import EventListItemOut, EventOut

router = APIRouter(tags=["events"])


def is_visible(event: Event, now: datetime, *, is_admin: bool) -> bool:
    """공지와 같은 규칙에 공개 범위가 더해진다. 꺼져 있거나 노출 기간 밖이면 앱에 안 뜨고,
    visibility='admin'인 이벤트는 운영자 계정에만 뜬다."""
    return is_listed(event, now, is_admin=is_admin) and not is_ended(event, now)


def is_listed(event: Event, now: datetime, *, is_admin: bool) -> bool:
    """종료 여부를 빼고 본 노출 규칙. 꺼져 있거나, 운영자 전용인데 일반 사용자거나,
    시작 전이면 목록에 아예 없다."""
    if not event.is_active:
        return False
    if event.visibility != "public" and not is_admin:
        return False
    if event.starts_at is not None and event.starts_at > now:
        return False
    return True


def is_ended(event: Event, now: datetime) -> bool:
    """종료일이 지났다. 꺼짐(is_active)과는 다르다 — 종료는 목록에 회색으로 남고(#148),
    꺼짐은 목록에서 아예 빠진다."""
    return event.ends_at is not None and event.ends_at < now


@router.get("/events", response_model=list[EventListItemOut])
def list_events(
    include_ended: bool = False,
    db: Session = Depends(get_db),
    user_id: str = Depends(current_user_id),
    is_admin: bool = Depends(current_user_is_admin),
):
    """지금 노출 중인 이벤트. sort_order 오름차순, 같으면 최신순.

    include_ended면 종료일이 지난 이벤트도 ended=true로 함께 준다(#148). 회색 처리를
    모르는 옛 앱은 이 값을 보내지 않으므로 예전처럼 종료된 이벤트를 받지 않는다.

    소량이라 공지처럼 전부 읽어 파이썬에서 거른다.
    """
    now = datetime.now(timezone.utc)
    events = db.execute(
        select(Event).order_by(Event.sort_order, Event.created_at.desc())
    ).scalars()
    items: list[EventListItemOut] = []
    for event in events:
        if not is_listed(event, now, is_admin=is_admin):
            continue
        ended = is_ended(event, now)
        if ended and not include_ended:
            continue
        items.append(
            EventListItemOut.model_validate(event).model_copy(update={"ended": ended})
        )
    return items


@router.get("/events/{event_id}", response_model=EventOut)
def get_event(
    event_id: uuid.UUID,
    db: Session = Depends(get_db),
    user_id: str = Depends(current_user_id),
    is_admin: bool = Depends(current_user_is_admin),
):
    """상세. 노출 중이 아니면 없는 것과 같이 404."""
    event = db.get(Event, event_id)
    if event is None or not is_visible(event, datetime.now(timezone.utc), is_admin=is_admin):
        raise HTTPException(status_code=404, detail="이벤트를 찾을 수 없어요.")
    return event
