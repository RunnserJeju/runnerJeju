"""챌린지런·공용 신청 폼·커뮤니티 배너 테스트.

DB 없이 Session의 최소 인터페이스만 흉내내는 FakeSession을 쓴다(test_events.py와 같은 방침).
신청 여부 조회(applied)는 쿼리 대신 monkeypatch로 바꾼다.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app import forms
from app.models import ChallengeRun, ChallengeRunApplication, CommunityBanner
from app.routers import challenge_runs as challenge_router
from app.routers import community_banners as banner_router
from app.schemas import ApplicationCreate, ChallengeRunCreate, CommunityBannerCreate

NOW = datetime.now(timezone.utc)
DAY = timedelta(days=1)

ANSWERS = {
    "name": " 홍길동 ",
    "phone": "010-1234-5678",
    "gender": "male",
    "age": 30,
    "region": "경기도 화성시",
}
AGREED = {"privacy": 1, "location": 1}


# --- 공용 폼 -----------------------------------------------------------------


def test_validate_answers_normalizes():
    result = forms.validate_answers(forms.CHALLENGE_RUN_FORM, ANSWERS)
    assert result == {
        "name": "홍길동",
        "phone": "01012345678",
        "gender": "male",
        "age": 30,
        "region": "경기도 화성시",
    }


@pytest.mark.parametrize("region", ["서울특별시", "제주특별자치도 서귀포시", " 경기도 화성시 "])
def test_region_accepts(region):
    result = forms.validate_answers(forms.CHALLENGE_RUN_FORM, {**ANSWERS, "region": region})
    assert result["region"] == region.strip()


@pytest.mark.parametrize(
    "region",
    [
        "경기도",  # 도는 시·군까지 골라야 한다
        "서울특별시 강남구",  # 특별시는 시·도까지만
        "경기도 제주시",
        "서울",
        "jeju",
    ],
)
def test_region_rejects(region):
    with pytest.raises(forms.FormError, match="지역"):
        forms.validate_answers(forms.CHALLENGE_RUN_FORM, {**ANSWERS, "region": region})


def test_form_out_carries_region_options():
    out = forms.CHALLENGE_RUN_FORM.to_out()
    regions = out["options"]["region"]
    assert regions[0] == {"name": "제주특별자치도", "children": ["제주시", "서귀포시"]}
    assert {"name": "서울특별시", "children": []} in regions
    assert len(regions) == 17


@pytest.mark.parametrize(
    "override",
    [
        {"name": "  "},
        {"phone": "123"},
        {"gender": "other"},
        {"age": 0},
        {"age": True},
        {"age": "30"},
        {"region": "seoul"},
    ],
)
def test_validate_answers_rejects_bad_values(override):
    with pytest.raises(forms.FormError):
        forms.validate_answers(forms.CHALLENGE_RUN_FORM, {**ANSWERS, **override})


def test_validate_answers_rejects_missing_and_extra():
    missing = {k: v for k, v in ANSWERS.items() if k != "phone"}
    with pytest.raises(forms.FormError, match="연락처"):
        forms.validate_answers(forms.CHALLENGE_RUN_FORM, missing)
    with pytest.raises(forms.FormError):
        forms.validate_answers(forms.CHALLENGE_RUN_FORM, {**ANSWERS, "instagram": "x"})


def test_build_agreements_records_version_and_time():
    result = forms.build_agreements(forms.CHALLENGE_RUN_FORM, AGREED, NOW)
    assert result == {
        "privacy": {"version": 1, "agreed_at": NOW.isoformat()},
        "location": {"version": 1, "agreed_at": NOW.isoformat()},
    }


def test_build_agreements_requires_every_required_consent():
    with pytest.raises(forms.FormError, match="위치정보"):
        forms.build_agreements(forms.CHALLENGE_RUN_FORM, {"privacy": 1}, NOW)


def test_build_agreements_rejects_old_version():
    with pytest.raises(forms.ConsentMismatch):
        forms.build_agreements(forms.CHALLENGE_RUN_FORM, {"privacy": 1, "location": 0}, NOW)


def test_form_spec_rejects_unknown_field():
    with pytest.raises(ValueError):
        forms.FormSpec(fields=("name", "shoe_size"), consents=())


# --- 챌린지런 ------------------------------------------------------------------


def _challenge(**over) -> ChallengeRun:
    fields = dict(
        id=uuid.uuid4(),
        title="1월 챌린지런",
        description="매주 5km",
        purchase_url="https://shop.example.com/special",
        apply_starts_at=NOW - DAY,
        apply_ends_at=None,
        starts_at=NOW + 10 * DAY,
        ends_at=NOW + 40 * DAY,
        is_active=True,
        visibility="public",
    )
    fields.update(over)
    return ChallengeRun(**fields)


class FakeSession:
    def __init__(self, objects=()):
        self._objects = {obj.id: obj for obj in objects}
        self.added: list[object] = []
        self.committed = False

    def get(self, _model, obj_id):
        return self._objects.get(obj_id)

    def add(self, obj):
        self.added.append(obj)

    def commit(self):
        self.committed = True

    def rollback(self):
        pass


@pytest.fixture
def applied_users(monkeypatch):
    """신청한 (challenge_id, user_id) 묶음. add된 신청도 여기 반영된다."""
    applied: set[tuple[uuid.UUID, str]] = set()
    monkeypatch.setattr(
        challenge_router,
        "applied",
        lambda _db, challenge_id, user_id: (challenge_id, user_id) in applied,
    )
    return applied


@pytest.mark.parametrize(
    ("over", "is_admin", "expected"),
    [
        ({}, False, True),
        ({"is_active": False}, True, False),
        ({"visibility": "admin"}, False, False),
        ({"visibility": "admin"}, True, True),
        ({"apply_starts_at": NOW + DAY, "starts_at": NOW + 2 * DAY}, False, False),
        ({"ends_at": NOW - DAY}, False, False),
        # 챌린지 시작 뒤에도 종료 전이면 보인다.
        ({"starts_at": NOW - DAY}, False, True),
    ],
)
def test_is_visible(over, is_admin, expected):
    assert challenge_router.is_visible(_challenge(**over), NOW, is_admin=is_admin) is expected


def test_detail_hides_purchase_url_until_applied(applied_users):
    challenge = _challenge()
    db = FakeSession([challenge])

    out = challenge_router.get_challenge_run(challenge.id, db, "u1", False)
    assert out["applied"] is False
    assert out["purchase_url"] is None
    assert out["form"]["fields"] == list(forms.CHALLENGE_RUN_FIELDS)
    assert [c["key"] for c in out["form"]["consents"]] == ["privacy", "location"]

    applied_users.add((challenge.id, "u1"))
    out = challenge_router.get_challenge_run(challenge.id, db, "u1", False)
    assert out["applied"] is True
    assert out["purchase_url"] == "https://shop.example.com/special"


def test_detail_404_when_not_visible(applied_users):
    challenge = _challenge(visibility="admin")
    with pytest.raises(HTTPException) as exc:
        challenge_router.get_challenge_run(challenge.id, FakeSession([challenge]), "u1", False)
    assert exc.value.status_code == 404


def test_apply_saves_application(applied_users):
    challenge = _challenge()
    db = FakeSession([challenge])

    def add(obj):
        db.added.append(obj)
        applied_users.add((obj.challenge_run_id, obj.user_id))

    db.add = add
    payload = ApplicationCreate(answers=ANSWERS, agreements=AGREED)
    out = challenge_router.apply(challenge.id, payload, db, "u1", False)

    assert db.committed
    (saved,) = db.added
    assert isinstance(saved, ChallengeRunApplication)
    assert saved.answers["phone"] == "01012345678"
    assert set(saved.agreements) == {"privacy", "location"}
    assert saved.expires_at - datetime.now(timezone.utc) > timedelta(days=364)
    assert out["applied"] is True
    assert out["purchase_url"] == "https://shop.example.com/special"


def test_apply_twice_conflicts(applied_users):
    challenge = _challenge()
    applied_users.add((challenge.id, "u1"))
    payload = ApplicationCreate(answers=ANSWERS, agreements=AGREED)
    with pytest.raises(HTTPException) as exc:
        challenge_router.apply(challenge.id, payload, FakeSession([challenge]), "u1", False)
    assert exc.value.status_code == 409


def test_apply_bad_answer_is_422(applied_users):
    challenge = _challenge()
    payload = ApplicationCreate(answers={**ANSWERS, "age": 0}, agreements=AGREED)
    with pytest.raises(HTTPException) as exc:
        challenge_router.apply(challenge.id, payload, FakeSession([challenge]), "u1", False)
    assert exc.value.status_code == 422


def test_apply_old_consent_is_409(applied_users):
    challenge = _challenge()
    payload = ApplicationCreate(answers=ANSWERS, agreements={"privacy": 1, "location": 0})
    with pytest.raises(HTTPException) as exc:
        challenge_router.apply(challenge.id, payload, FakeSession([challenge]), "u1", False)
    assert exc.value.status_code == 409


def test_apply_after_end_is_404(applied_users):
    challenge = _challenge(starts_at=NOW - 3 * DAY, apply_starts_at=NOW - 5 * DAY, ends_at=NOW - DAY)
    payload = ApplicationCreate(answers=ANSWERS, agreements=AGREED)
    with pytest.raises(HTTPException) as exc:
        challenge_router.apply(challenge.id, payload, FakeSession([challenge]), "u1", False)
    assert exc.value.status_code == 404


def _create(**over) -> dict:
    fields = dict(
        title="1월 챌린지런",
        apply_starts_at="2026-12-15T00:00:00+09:00",
        starts_at="2027-01-03T00:00:00+09:00",
        ends_at="2027-01-31T00:00:00+09:00",
    )
    fields.update(over)
    return fields


def test_apply_after_apply_deadline_conflicts(applied_users):
    # 보이긴 하지만(종료 전) 신청 마감은 지났다.
    challenge = _challenge(apply_ends_at=NOW - timedelta(hours=1))
    db = FakeSession([challenge])
    out = challenge_router.get_challenge_run(challenge.id, db, "u1", False)
    assert out["can_apply"] is False

    payload = ApplicationCreate(answers=ANSWERS, agreements=AGREED)
    with pytest.raises(HTTPException) as exc:
        challenge_router.apply(challenge.id, payload, db, "u1", False)
    assert exc.value.status_code == 409


def test_detail_can_apply_without_deadline(applied_users):
    challenge = _challenge()
    out = challenge_router.get_challenge_run(challenge.id, FakeSession([challenge]), "u1", False)
    assert out["can_apply"] is True


def test_create_payload_checks_apply_deadline():
    ChallengeRunCreate(**_create(apply_ends_at="2027-01-02T23:59:00+09:00"))
    with pytest.raises(ValidationError):
        ChallengeRunCreate(**_create(apply_ends_at="2026-12-14T00:00:00+09:00"))
    with pytest.raises(ValidationError):
        ChallengeRunCreate(**_create(apply_ends_at="2027-02-01T00:00:00+09:00"))


def test_create_payload_checks_period_and_url():
    ChallengeRunCreate(**_create(purchase_url="https://shop.example.com"))
    with pytest.raises(ValidationError):
        ChallengeRunCreate(**_create(starts_at="2026-12-14T00:00:00+09:00"))
    with pytest.raises(ValidationError):
        ChallengeRunCreate(**_create(ends_at="2027-01-03T00:00:00+09:00"))
    with pytest.raises(ValidationError):
        ChallengeRunCreate(**_create(purchase_url="shop.example.com"))
    # 시간대 없는 시각은 받지 않는다.
    with pytest.raises(ValidationError):
        ChallengeRunCreate(**_create(apply_starts_at="2026-12-15T00:00:00"))
    assert ChallengeRunCreate(**_create(purchase_url="  ")).purchase_url is None


# --- 커뮤니티 배너 -------------------------------------------------------------


def _banner(**over) -> CommunityBanner:
    fields = dict(
        id=uuid.uuid4(),
        title="챌린지런 배너",
        image_url="https://cdn.example.com/banner.png",
        link_url=None,
        starts_at=None,
        ends_at=None,
        is_active=True,
        visibility="public",
        sort_order=0,
        created_at=NOW,
    )
    fields.update(over)
    return CommunityBanner(**fields)


@pytest.mark.parametrize(
    ("over", "is_admin", "expected"),
    [
        ({}, False, True),
        ({"image_url": None}, True, False),
        ({"is_active": False}, True, False),
        ({"visibility": "admin"}, False, False),
        ({"visibility": "admin"}, True, True),
        ({"starts_at": NOW + DAY}, False, False),
        ({"ends_at": NOW - DAY}, False, False),
    ],
)
def test_banner_is_visible(over, is_admin, expected):
    assert banner_router.is_visible(_banner(**over), NOW, is_admin=is_admin) is expected


@pytest.mark.parametrize(
    "link",
    [
        "https://example.com",
        "app:running-week",
        f"app:challenge-run/{uuid.uuid4()}",
        None,
        "",
    ],
)
def test_banner_link_accepts(link):
    CommunityBannerCreate(title="배너", link_url=link)


@pytest.mark.parametrize(
    "link", ["example.com", "app:unknown", "app:challenge-run/abc", "javascript:alert(1)"]
)
def test_banner_link_rejects(link):
    with pytest.raises(ValidationError):
        CommunityBannerCreate(title="배너", link_url=link)
