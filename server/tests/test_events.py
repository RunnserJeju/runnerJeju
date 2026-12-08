"""이벤트 라우터 테스트 — 운영자 CRUD, 앱 노출 규칙, 값 검증.

옛 test_missions.py를 이벤트로 옮겼다(missions → events, 0033). DB 없이 Session의
최소 인터페이스만 흉내내는 FakeSession을 쓴다(test_notices.py와 같은 방침).
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.admin import events as admin_events
from app.models import Event
from app.routers import events as events_router
from app.schemas import EventCreate, EventOrder, EventUpdate

NOW = datetime(2026, 9, 2, 12, 0, tzinfo=timezone.utc)
DAY = timedelta(days=1)


def _event(**over) -> Event:
    fields = dict(
        id=uuid.uuid4(),
        title="가을 챌린지",
        body="자세한 내용은 https://example.com 에서 확인하세요.",
        image_url=None,
        starts_at=None,
        ends_at=None,
        is_active=True,
        visibility="public",
        sort_order=0,
        created_at=NOW,
    )
    fields.update(over)
    return Event(**fields)


class _FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def scalars(self):
        return self._rows

    def scalar(self):
        # 라우터가 scalar()로 읽는 건 맨 앞 순서(min(sort_order))뿐이다.
        orders = [row.sort_order for row in self._rows if row.sort_order is not None]
        return min(orders) if orders else None


class FakeSession:
    def __init__(self, events: list[Event] | None = None):
        self._events = list(events or [])
        self.added: list[object] = []
        self.deleted: list[object] = []

    def execute(self, _stmt):
        return _FakeResult(list(self._events))

    def get(self, _model, event_id):
        return next((e for e in self._events if e.id == event_id), None)

    def add(self, obj):
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        self.added.append(obj)
        self._events.append(obj)

    def delete(self, obj):
        self.deleted.append(obj)
        self._events = [e for e in self._events if e is not obj]

    def commit(self):
        pass

    def refresh(self, _obj):
        pass


class TestAdminCrud:
    def test_creates_with_all_fields(self):
        db = FakeSession()
        payload = EventCreate(
            title="가을 챌린지",
            body="본문",
            starts_at=NOW,
            ends_at=NOW + DAY,
            is_active=False,
        )

        result = admin_events.create_event(payload, db)

        assert result.title == "가을 챌린지" and result.body == "본문"
        assert result.starts_at == NOW and result.ends_at == NOW + DAY
        assert result.is_active is False
        assert result in db.added

    def test_update_replaces_fields(self):
        e = _event(title="옛", sort_order=3)
        db = FakeSession([e])

        admin_events.update_event(
            e.id, EventUpdate(title="새", body="새 본문", is_active=False), db
        )

        assert e.title == "새" and e.body == "새 본문"
        assert e.is_active is False
        # 순서는 수정으로 안 바뀐다 — 순서 저장(PUT /admin/events/order)으로만.
        assert e.sort_order == 3

    def test_delete(self):
        e = _event()
        db = FakeSession([e])

        admin_events.delete_event(e.id, db)

        assert e in db.deleted

    def test_404_when_missing(self):
        with pytest.raises(HTTPException) as exc:
            admin_events.update_event(
                uuid.uuid4(), EventUpdate(title="t", body="b"), FakeSession()
            )
        assert exc.value.status_code == 404


class TestEventOrder:
    def test_new_event_goes_first(self):
        db = FakeSession([_event(sort_order=0), _event(sort_order=1)])

        result = admin_events.create_event(EventCreate(title="새", body="본문"), db)

        assert result.sort_order == -1

    def test_old_admin_sort_order_is_ignored(self):
        # 옛 운영툴은 sort_order를 같이 보낸다. 받지 않고 맨 앞에 붙인다.
        payload = EventCreate.model_validate({"title": "t", "body": "b", "sort_order": 9})
        result = admin_events.create_event(payload, FakeSession())
        assert result.sort_order == -1

    def test_reorder_renumbers_from_zero(self):
        a, b, c = _event(sort_order=-1), _event(sort_order=0), _event(sort_order=1)
        db = FakeSession([a, b, c])

        result = admin_events.reorder_events(EventOrder(ids=[c.id, a.id, b.id]), db)

        assert [e.id for e in result] == [c.id, a.id, b.id]
        assert (c.sort_order, a.sort_order, b.sort_order) == (0, 1, 2)

    def test_reorder_rejects_stale_list(self):
        a, b = _event(), _event()
        db = FakeSession([a, b, _event()])

        with pytest.raises(HTTPException) as exc:
            admin_events.reorder_events(EventOrder(ids=[b.id, a.id]), db)

        assert exc.value.status_code == 409


class TestVisibility:
    def test_hidden_scheduled_and_expired_are_not_visible(self):
        assert events_router.is_visible(_event(), NOW, is_admin=False)
        assert not events_router.is_visible(_event(is_active=False), NOW, is_admin=False)
        assert not events_router.is_visible(_event(starts_at=NOW + DAY), NOW, is_admin=False)
        assert not events_router.is_visible(_event(ends_at=NOW - DAY), NOW, is_admin=False)

    def test_admin_only_event_is_visible_to_admin_only(self):
        e = _event(visibility="admin")
        assert not events_router.is_visible(e, NOW, is_admin=False)
        assert events_router.is_visible(e, NOW, is_admin=True)
        # 공개 범위는 기간과 별개 — 운영자라도 기간 밖이면 안 보인다.
        assert not events_router.is_visible(
            _event(visibility="admin", ends_at=NOW - DAY), NOW, is_admin=True
        )

    def test_list_hides_ended_unless_asked(self):
        live = _event(title="진행 중")
        ended = _event(title="종료", ends_at=datetime.now(timezone.utc) - DAY)
        db = FakeSession([live, ended])

        # 옛 앱(include_ended 없음)은 예전처럼 종료된 이벤트를 받지 않는다.
        old = events_router.list_events(db=db, user_id="u", is_admin=False)
        assert [(e.title, e.ended) for e in old] == [("진행 중", False)]

        new = events_router.list_events(
            include_ended=True, db=db, user_id="u", is_admin=False
        )
        assert [(e.title, e.ended) for e in new] == [("진행 중", False), ("종료", True)]

    def test_ended_list_still_respects_off_scope_and_start(self):
        past = datetime.now(timezone.utc) - DAY
        db = FakeSession(
            [
                _event(ends_at=past, is_active=False),
                _event(ends_at=past, visibility="admin"),
            ]
        )

        assert events_router.list_events(
            include_ended=True, db=db, user_id="u", is_admin=False
        ) == []

    def test_app_detail_404_when_ended(self):
        e = _event(ends_at=datetime.now(timezone.utc) - DAY)

        with pytest.raises(HTTPException) as exc:
            events_router.get_event(e.id, FakeSession([e]), user_id="u", is_admin=False)
        assert exc.value.status_code == 404

    def test_app_detail_404_when_hidden(self):
        e = _event(is_active=False)

        with pytest.raises(HTTPException) as exc:
            events_router.get_event(e.id, FakeSession([e]), user_id="u", is_admin=False)
        assert exc.value.status_code == 404


class TestEventSchema:
    def test_rejects_end_before_start(self):
        with pytest.raises(ValidationError):
            EventCreate(title="t", body="b", starts_at=NOW, ends_at=NOW - DAY)

    def test_rejects_blank_body(self):
        with pytest.raises(ValidationError):
            EventCreate(title="t", body="")
