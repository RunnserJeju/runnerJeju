import uuid
from datetime import date, datetime

from sqlalchemy import (
    text,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

# 경로(path)는 JSONB에 [{"lat": .., "lng": .., ...}, ...] 형태로 그대로 저장한다.
#
# PostGIS geography(LineString) 대신 JSONB를 쓴 이유: 현재 클라이언트가 쓰는 API에는
# 공간 질의(예: 내 주변 코스 검색)가 없고, 경로는 "그려주기 / 순서대로 비교하기"에만
# 쓰인다. 둘 다 JSONB로 충분하다. 주변 검색 같은 공간 질의가 실제로 필요해지는 시점에
# geography 컬럼을 추가하는 편이 낫다.


class User(Base):
    __tablename__ = "users"
    # 운영 웹 회원 목록이 가입일 최신순 + id 2차키로 페이지네이션한다. 복합 인덱스로
    # 정렬을 인덱스 순서대로 읽어 전체 정렬을 피한다(PostgreSQL은 이 오름차순 인덱스를
    # 역방향으로 읽어 DESC 정렬도 처리한다). 나중에 keyset로 바꿔도 그대로 재사용한다.
    __table_args__ = (Index("ix_users_created_at_id", "created_at", "id"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    # 카카오/애플 둘 다 로그인 provider이므로 둘 중 하나만 있어도 되게 nullable이다.
    kakao_id: Mapped[str | None] = mapped_column(
        String(100), unique=True, index=True, default=None
    )
    apple_id: Mapped[str | None] = mapped_column(
        String(100), unique=True, index=True, default=None
    )
    google_id: Mapped[str | None] = mapped_column(
        String(100), unique=True, index=True, default=None
    )
    # 탈퇴 시 Apple 쪽 연결을 끊는(revoke) 데 쓰는 refresh 토큰(app/apple_auth.py).
    # 로그인 때 authorization code를 교환해 채운다. 탈퇴 시 함께 지운다.
    apple_refresh_token: Mapped[str | None] = mapped_column(Text, default=None)
    nickname: Mapped[str | None] = mapped_column(String(100), default=None)
    profile_image_url: Mapped[str | None] = mapped_column(String(500), default=None)
    # provider가 동의항목으로 내려줄 때만 채워진다. 로그인 식별자가 아니라
    # 참고용 정보라 unique 제약은 안 건다 (카카오/애플 두 provider가 같은
    # 사람이라도 별개 계정이라 같은 이메일을 가질 수 있다).
    email: Mapped[str | None] = mapped_column(String(255), default=None)

    # 'user' | 'admin' — 코스 등록(admin 전용) 권한 구분용.
    role: Mapped[str] = mapped_column(String(20), default="user")

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # 최근 로그인/토큰 리프레시 시각. 로그인(_issue_tokens)과 refresh에서 갱신한다.
    # 활성 이용자 통계·휴면 판정의 근거. 요청마다 갱신하지 않는다(무상태 인증 유지).
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )
    # 채워지면 탈퇴(익명화)된 계정. PII가 스크럽된 husk이고 provider id도 null이라
    # 재로그인 시 새 계정이 생긴다. 회원 목록·활성 통계에서 이 값으로 거른다. 활동
    # (완주·찜)은 익명으로 남겨 역사적 집계에 유지한다.
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )


class RefreshToken(Base):
    """발급된 refresh token 1개. 로그아웃 시 revoked_at을 채워 폐기한다."""

    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


# 코스 카테고리. 아트런·로드런·트레일런·챌린지런. 값을 늘리면 schemas.CourseCategory와
# ck_courses_category(마이그레이션)도 같이 바꾼다.
COURSE_CATEGORIES: tuple[str, ...] = ("art", "road", "trail", "challenge")


class Course(Base):
    """관리자가 코스 명단(courses/courses.yaml)을 기준으로 올리는 러닝 코스.

    컬럼은 명단 시트가 가진 항목과 1:1이다. 코스 수정이나 재업로드를 코드로
    다루지 않는다 — 고칠 일이 생기면 DB에서 직접 고치거나 다시 올린다.
    """

    __tablename__ = "courses"
    __table_args__ = (
        CheckConstraint(
            "category IN ('art', 'road', 'trail', 'challenge')", name="ck_courses_category"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    name: Mapped[str] = mapped_column(String(200))

    # 필수. COURSE_CATEGORIES 중 하나(DB CHECK로도 막는다). 태그와 별개로 코스를 크게 나눈다.
    category: Mapped[str] = mapped_column(String(20))

    # 'public' | 'admin'. admin이면 role='admin'인 앱 사용자에게만 내려간다(테스트
    # 코스). 기본값 없음 — NULL은 공개가 아니라서 일반 사용자에게 보이지 않는다.
    visibility: Mapped[str | None] = mapped_column(String(20), default=None)

    # 왕복 기준 km, 소수 첫째 자리까지(예: 8.3). GPX 실측이 아니라 명단에 적힌
    # 안내값이다. 러닝 진행률처럼 정확도가 필요한 계산은 이 값이 아니라 path에서
    # 직접 거리를 재서 쓴다. asdecimal=False라 파이썬에서는 float로 다룬다.
    distance_km: Mapped[float] = mapped_column(Numeric(5, 1, asdecimal=False))

    # 1=★, 2=★★, 3=★★★ — 클라이언트 CourseDifficulty.value와 값이 같아야 한다.
    difficulty: Mapped[int] = mapped_column(SmallInteger)

    # "해안도로,제주시,동쪽" 처럼 쉼표로 이어 붙인다. 태그로 코스를 걸러내는
    # 화면이 아직 없어서 별도 테이블이나 배열 타입까지 갈 이유가 없었다.
    tags: Mapped[str | None] = mapped_column(String(200), default=None)

    address: Mapped[str] = mapped_column(String(300))

    # 주차장/화장실을 코스당 여러 개 담는다. 각 원소는
    # {"name": str|null, "address": str, "lat": float, "lng": float}.
    # 좌표는 등록 시점에 주소를 변환(app/geocoding.py)해 넣는다. path와 같은 JSONB 전략.
    parkings: Mapped[list] = mapped_column(JSONB, default=list)
    restrooms: Mapped[list] = mapped_column(JSONB, default=list)

    description: Mapped[str | None] = mapped_column(String(2000), default=None)

    # 예상 소요시간(분). 명단에 없는 코스가 있어 nullable이다. 왕복 안내값인
    # distance_km처럼 실측이 아니라 안내용이라 분 단위 정수로 충분하다.
    estimated_time_min: Mapped[int | None] = mapped_column(Integer, default=None)

    # 대표 썸네일. 배너와 같은 Supabase Storage public URL(app.storage)이다. 값은
    # 전용 엔드포인트(PUT/DELETE /courses/{id}/thumbnail)가 업로드·교체·삭제하며
    # 채우고, 코스 등록/수정(GPX·메타데이터)은 이 컬럼을 건드리지 않는다.
    thumbnail_url: Mapped[str | None] = mapped_column(String(500), default=None)

    # 썸네일 말고 더 보여 줄 이미지(public URL, 보여 줄 순서대로). 전용 엔드포인트
    # (POST/PUT /admin/courses/{id}/images)만 바꾼다.
    image_urls: Mapped[list] = mapped_column(JSONB, default=list)

    path: Mapped[list] = mapped_column(JSONB, default=list)

    # 업로드한 GPX 파일 바이트 그대로. path는 리샘플본이라 원본 점이 남지 않아서
    # 따로 둔다 — 판정·지도는 path만 보고, 이건 GPX 내려받기(GET /courses/{id}/gpx)
    # 전용이다. 원본 없이 올라간 옛 코스는 NULL.
    #
    # deferred: 코스 목록 같은 일반 조회가 파일 바이트까지 끌어오지 않게, 이 속성에
    # 접근할 때만 따로 읽는다.
    original_gpx: Mapped[bytes | None] = mapped_column(
        LargeBinary, default=None, deferred=True
    )

    created_by: Mapped[str | None] = mapped_column(String(100), default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # 이 코스에 연결된 협력업체(순서대로). 목록 응답이 코스마다 업체를 따로 조회하지
    # 않게 selectin으로 한 번에 불러온다(링크 → 업체는 CoursePartner.partner가 join).
    # 연결을 바꿀 때는 이 컬렉션을 교체한다 — 빠진 링크는 delete-orphan으로 지워진다.
    partner_links: Mapped[list["CoursePartner"]] = relationship(
        order_by="CoursePartner.sort_order",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class Partner(Base):
    """협력업체. 운영 웹에서 따로 관리하고 코스에는 course_partners로 연결한다.

    업체 정보는 여기에만 있다 — 코스에 복사하지 않으므로 고치면 연결된 모든 코스에
    바로 반영되고, 한 업체를 여러 코스에 걸 수 있다.
    """

    __tablename__ = "partners"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(200))

    # 한글 주소는 안내용이라 선택이다. 지도 마커는 좌표만 있으면 찍힌다.
    address: Mapped[str | None] = mapped_column(String(300), default=None)
    lat: Mapped[float] = mapped_column(Float)
    lng: Mapped[float] = mapped_column(Float)

    comment: Mapped[str | None] = mapped_column(Text, default=None)
    # 계정명이나 URL. 서버가 형식을 해석하지 않는다.
    instagram: Mapped[str | None] = mapped_column(String(200), default=None)
    # 예) "러너 인증 시 아메리카노 10% 할인". 쿠폰 혜택처럼 자유 텍스트다.
    benefit: Mapped[str | None] = mapped_column(String(500), default=None)
    # 쿠폰 사용 번호(숫자 4자리, 업체마다 다름). 직원이 유저 폰에 입력하면 이 업체에서
    # 쓴 것으로 처리된다. 비어 있으면 이 업체에서는 쿠폰을 쓸 수 없다. 앱에 내려가지 않는다.
    coupon_pin: Mapped[str | None] = mapped_column(String(4), unique=True, default=None)

    # 'public' | 'admin' | 'none'. admin은 role='admin'인 앱 사용자에게만, none은 앱 어디에도
    # 안 내려간다(협력업체 목록·코스의 연결 업체·홈 큐레이션 모두). 쿠폰 번호 사용은 막지 않는다.
    visibility: Mapped[str] = mapped_column(String(20), default="public", server_default="public")

    # 목록 카드 썸네일과 상세 갤러리 이미지(순서대로). 코스와 같은 구조, 전용 엔드포인트가 채운다.
    thumbnail_url: Mapped[str | None] = mapped_column(String(500), default=None)
    image_urls: Mapped[list] = mapped_column(JSONB, default=list)

    # 아직 정해지지 않은 부가 정보(영업시간·업종 등)를 담는 자리. 형태가
    # 굳어지면 컬럼으로 승격한다(user_log.detail과 같은 전략).
    detail: Mapped[dict] = mapped_column(JSONB, default=dict)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class CoursePartner(Base):
    """코스 ↔ 협력업체 연결. 코스나 업체가 지워지면 연결도 함께 지워진다(CASCADE)."""

    __tablename__ = "course_partners"

    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("courses.id", ondelete="CASCADE"),
        primary_key=True,
    )
    # 복합 PK의 두 번째 열이라 PK 인덱스로는 "이 업체가 걸린 코스"를 못 찾는다.
    partner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("partners.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    # 코스 안에서 업체를 보여줄 순서(운영 웹에서 고른 순서).
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    partner: Mapped[Partner] = relationship(lazy="joined")


class CourseCuration(Base):
    """앱 홈 '러닝 코스 큐레이션'에 띄울 코스. 운영 웹 '홈 구성'에서 고른다.

    홈에 나오는 건 몇 개뿐이라 코스 테이블에 컬럼을 두지 않고 고른 것만 행으로 둔다.
    코스가 지워지면 함께 지워진다(CASCADE).
    """

    __tablename__ = "course_curations"

    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("courses.id", ondelete="CASCADE"),
        primary_key=True,
    )
    # 홈에서 보여줄 순서(작을수록 앞).
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    # 운영자가 쓰는 큐레이션 설명. 앱 노출 방식은 아직 정하지 않았다.
    describe: Mapped[str | None] = mapped_column(Text, default=None)
    # 형태 미정 부가 정보(Partner.detail과 같은 전략).
    detail: Mapped[dict] = mapped_column(JSONB, default=dict)


class PartnerCuration(Base):
    """앱 홈 '추천 협력 업체'에 띄울 업체. 운영 웹 '홈 구성'에서 고른다.

    [CourseCuration]과 같은 이유로 따로 둔다. 업체가 지워지면 함께 지워진다(CASCADE).
    """

    __tablename__ = "partner_curations"

    partner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("partners.id", ondelete="CASCADE"),
        primary_key=True,
    )
    # 홈에서 보여줄 순서(작을수록 앞).
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    # 운영자가 쓰는 큐레이션 설명. 앱 노출 방식은 아직 정하지 않았다.
    describe: Mapped[str | None] = mapped_column(Text, default=None)
    # 형태 미정 부가 정보(Partner.detail과 같은 전략).
    detail: Mapped[dict] = mapped_column(JSONB, default=dict)


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[str] = mapped_column(String(100), index=True)

    # 코스를 따라 달린 경우에만 채워진다. 자유 러닝이면 None.
    course_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("courses.id"), default=None, index=True
    )

    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    distance_meters: Mapped[float] = mapped_column(Float)
    duration_sec: Mapped[int] = mapped_column(Integer)

    path: Mapped[list] = mapped_column(JSONB, default=list)

    # 이어달리기로 붙인 구간들(붙인 순). 한 구간은 {segment_id, started_at, ended_at,
    # distance_meters, duration_sec, point_count, appended_at}. segment_id로 같은 구간이
    # 두 번 붙는 것(업로드 재시도)을 막고, 나중에 기록을 다시 나눌 근거가 된다.
    continuations: Mapped[list] = mapped_column(
        JSONB, default=list, server_default="[]"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # 이어달리기로 기록이 바뀐 마지막 시각. 한 번도 안 바뀌었으면 None.
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )

    course: Mapped[Course | None] = relationship()


class Verification(Base):
    """러닝 경로가 코스와 일치하는지에 대한 검증 결과."""

    __tablename__ = "verifications"
    __table_args__ = (UniqueConstraint("run_id", "course_id", name="uq_verification_run_course"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("runs.id"), index=True
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("courses.id"), index=True
    )

    # 'pending' | 'inProgress' | 'matched' | 'mismatched' | 'failed'
    # 클라이언트 VerificationStatus.name과 값이 같아야 한다(특히 camelCase인 inProgress).
    status: Mapped[str] = mapped_column(String(20), default="pending")

    match_rate: Mapped[float | None] = mapped_column(Float, default=None)
    detail: Mapped[str | None] = mapped_column(String(500), default=None)

    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )

    run: Mapped[Run] = relationship()
    course: Mapped[Course] = relationship()


class StampDefinition(Base):
    """스탬프 종류. 도전과제처럼 "조건 종류 + 조건 값"을 데이터로 갖는다.

    판정 코드는 조건 종류마다 한 번만 쓴다(app/stamp_rules.py). 새 스탬프가 기존
    종류로 표현되면 행만 추가하면 되고(개발자가 DB에 직접, 코스 스탬프만 코스 등록 때 자동), 새로운 종류의 조건이 생길 때만 코드를 더한다.
    코스는 조건 값의 하나일 뿐이라 외래키로 묶지 않는다 — 코스를 지우면 그 코스를
    조건으로 가진 스탬프는 노출을 끈다(admin/courses).
    """

    __tablename__ = "stamp_definitions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(100))
    # 획득 조건 안내. 앱이 스탬프 상세·빙고 칸에 그대로 보여준다.
    description: Mapped[str | None] = mapped_column(Text, default=None)
    # 도안(Supabase Storage public URL). PUT/DELETE /admin/stamps/{id}/image가 채운다.
    # 발급 기록은 이 값을 조회 시 참조하므로 도안을 바꾸면 이미 딴 스탬프에도 반영된다.
    image_url: Mapped[str | None] = mapped_column(String(500), default=None)

    # 'course_complete' {"course_id": str}
    # | 'running_week_course' {"running_week_id": str, "course_id": str} (러닝위크 기간에 그 코스 완주)
    # | 'bingo_lines' {"running_week_id": str, "lines": int} | 'manual' {}. stamp_rules.CONDITION_TYPES와 같아야 한다.
    condition_type: Mapped[str] = mapped_column(String(30))
    condition_params: Mapped[dict] = mapped_column(JSONB, default=dict)

    # 지우지 않고 끈다 — 발급 기록이 이 행을 가리킨다.
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Stamp(Base):
    """사용자가 받은 스탬프(발급 기록). 스탬프 종류당 한 번만 받는다."""

    __tablename__ = "stamps"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "stamp_definition_id", name="uq_stamp_user_definition"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[str] = mapped_column(String(100), index=True)
    stamp_definition_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stamp_definitions.id"), index=True
    )
    # 달려서 받은 스탬프면 그 러닝. 운영자 지급 등은 None.
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("runs.id"), default=None
    )
    acquired_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    definition: Mapped[StampDefinition] = relationship(lazy="joined")


class Favorite(Base):
    """사용자가 찜한 코스. (user_id, course_id)로 유일 — 같은 코스를 두 번 찜해도
    행은 하나다. 서버에 저장하므로 기기를 바꿔도 찜이 유지된다."""

    __tablename__ = "favorites"
    __table_args__ = (
        UniqueConstraint("user_id", "course_id", name="uq_favorite_user_course"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    # Stamp/Run과 같게 토큰 sub(문자열)를 그대로 담는다.
    user_id: Mapped[str] = mapped_column(String(100), index=True)
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("courses.id"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    course: Mapped[Course] = relationship()


class Notice(Base):
    """홈 화면 공지사항. 이미지가 있으면 상단 배너 캐러셀에도 실린다.

    옛 banners 테이블(이미지만 있던 별도 리소스)은 0017에서 이쪽으로 합쳤다 —
    배너가 곧 공지 내용이라 두 번 등록할 이유가 없었다.
    """

    __tablename__ = "notices"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)

    # 배너 이미지(Supabase Storage public URL, app.storage). null이면 텍스트 공지만,
    # 있으면 홈 상단 캐러셀에도 실린다. PUT/DELETE /admin/notices/{id}/image로 관리.
    image_url: Mapped[str | None] = mapped_column(String(500), default=None)

    # 상세 아래 버튼. 외부 주소(http/https, 운영툴 입력) 또는 앱 화면(`app:running-week` 등,
    # 개발자가 DB에 직접 넣음 — 운영툴은 못 바꾼다, admin/notices). label null이면 앱 기본 문구.
    link_url: Mapped[str | None] = mapped_column(String(500), default=None)
    link_label: Mapped[str | None] = mapped_column(String(40), default=None)

    # 앱을 켜자마자 팝업으로 띄울지. 켜진 공지가 여럿이면 앱이 sort_order 순으로 하나씩
    # 띄운다(하나를 닫으면 다음 것).
    show_on_launch: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )

    # 노출 순서(작을수록 앞). 홈 배너·공지 목록·실행 시 팝업이 모두 이 순서를 따른다.
    # 운영툴에서 통째로 다시 매기고(PUT /admin/notices/order), 새 공지는 맨 앞에 붙는다.
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    # 노출 기간. 둘 다 nullable이고 null은 "제한 없음"이다 — starts_at=None은 즉시부터,
    # ends_at=None은 무기한. 앱은 지금 시각이 이 구간 안인 공지만 본다(routers/notices).
    starts_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )
    ends_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class RunningWeek(Base):
    """러닝위크. 정기적으로 여는 행사 한 회차이고, 5x5 빙고판을 갖는다(#70).

    노출 규칙은 공지와 같다 — starts_at/ends_at은 null이면 "제한 없음", is_active로
    따로 끌 수 있다. 공개 중이면 앱 커뮤니티 상단에 image_url 배너가 뜬다.

    빙고 칸은 이 회차 전용 스탬프(running_week_course)로 채운다. 칸 전용 테이블은 두지 않고
    칸 순서대로 스탬프 종류 id 25개만 담고, 칸이 채워졌는지는 조회 때 발급 기록(stamps)에서
    계산한다. 배열 안 id에는 외래키가 없어서
    저장할 때 서버가 실제 스탬프 종류인지 확인한다(admin/running_weeks).
    """

    __tablename__ = "running_weeks"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    # 회차(1, 2, …). 러닝위크 전용 스탬프가 몇 회차 것인지 구분하는 데이터이고 앱에는 안 내린다.
    round: Mapped[int] = mapped_column(Integer, unique=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text, default=None)
    # 커뮤니티 상단 배너(Supabase Storage public URL). PUT/DELETE /admin/running-weeks/{id}/image.
    image_url: Mapped[str | None] = mapped_column(String(500), default=None)

    starts_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )
    ends_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # 'public' | 'admin'. admin이면 role='admin'인 앱 사용자에게만 내려간다(코스와 같다).
    # 기본 admin — 운영자가 확인한 뒤 공개로 바꾼다.
    visibility: Mapped[str] = mapped_column(String(20), default="admin")

    # 칸 0~24에 놓을 스탬프 종류 id(문자열). 비어 있으면 빙고판을 아직 안 짠 것.
    bingo_stamp_ids: Mapped[list] = mapped_column(JSONB, default=list)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class RunningWeekParticipation(Base):
    """러닝위크 참가 신청. 사용자·회차당 하나이고, 수정은 아직 없다.

    이름·연락처는 개인정보라 동의를 받고, 신청일로부터 1년 뒤 폐기한다. 폐기는 아직
    자동이 아니다 — expires_at이 지난 행을 운영자가 DB에서 직접 지운다. 폼 항목이
    회차마다 바뀔 수 있어 어떤 폼으로 받았는지 form_version을 남긴다.
    """

    __tablename__ = "running_week_participations"
    __table_args__ = (
        UniqueConstraint(
            "running_week_id", "user_id", name="uq_running_week_participation_user"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    running_week_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("running_weeks.id", ondelete="CASCADE"), index=True
    )
    # 토큰 sub(문자열). Stamp/Run과 같다.
    user_id: Mapped[str] = mapped_column(String(100), index=True)

    name: Mapped[str] = mapped_column(String(50))
    phone: Mapped[str] = mapped_column(String(20))
    # 'male' | 'female'
    gender: Mapped[str] = mapped_column(String(10))
    age: Mapped[int] = mapped_column(SmallInteger)
    # 'jeju'(도민) | 'non_jeju'(도외)
    residence: Mapped[str] = mapped_column(String(20))

    form_version: Mapped[int] = mapped_column(SmallInteger, default=1)
    agreed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Event(Base):
    """커뮤니티 이벤트. 그림 한 장(선택)과 게시글이다(#70).

    운영툴에서 등록한다. 본문에 붙여 넣은 링크(https://...)나 [글자](https://...)는
    앱이 눌러서 열 수 있게 그린다. 노출 규칙은 공지와 같다 — starts_at/ends_at은 null이면
    "제한 없음"이고 is_active로 따로 끌 수 있다.

    옛 missions(이벤트 미션, 앱 노출 없이 데이터 0건)를 0033에서 이 테이블로 바꿨다.
    """

    __tablename__ = "events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    # Supabase Storage public URL. PUT/DELETE /admin/events/{id}/image로 관리.
    image_url: Mapped[str | None] = mapped_column(String(500), default=None)

    starts_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )
    ends_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # 'public' | 'admin'. 러닝위크와 같다 — admin이면 운영자 계정에만 보인다.
    visibility: Mapped[str] = mapped_column(String(20), default="admin")
    # 앱 목록 순서. 작을수록 위, 같으면 최신순. 운영툴에서 통째로 다시 매기고
    # (PUT /admin/events/order), 새 이벤트는 맨 앞에 붙는다 — 공지와 같다.
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class CommunityBanner(Base):
    """커뮤니티 탭 상단 배너 한 장. 특정 기능(러닝위크·챌린지런)에 묶이지 않고, 누르면 갈 곳을
    link_url로 정한다 — 외부 주소(https://…)나 앱 화면(app:challenge-run/{id} 등).

    노출 규칙은 이벤트와 같다 — starts_at/ends_at은 null이면 "제한 없음", is_active로 따로
    끄고, visibility='admin'이면 운영자 계정에만 보인다. 러닝위크 배너(running_weeks.image_url)는
    아직 따로 있고, 앱 캐러셀이 둘을 함께 보여준다.
    """

    __tablename__ = "community_banners"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    # 운영툴에서 구분하는 이름. 앱에는 이미지만 보인다.
    title: Mapped[str] = mapped_column(String(200))
    # Supabase Storage public URL. PUT/DELETE /admin/community-banners/{id}/image로 관리.
    # 비어 있으면 앱에 내려가지 않는다(그릴 것이 없다).
    image_url: Mapped[str | None] = mapped_column(String(500), default=None)
    link_url: Mapped[str | None] = mapped_column(String(500), default=None)

    starts_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )
    ends_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    visibility: Mapped[str] = mapped_column(String(20), default="admin")
    # 캐러셀 순서. 작을수록 앞, 같으면 최신순. 새 배너는 맨 앞에 붙는다(이벤트와 같다).
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ChallengeRun(Base):
    """챌린지런 한 건. 외부 브랜드와 함께 여는 기간제 러닝 챌린지다.

    - apply_starts_at ~ ends_at: 앱에 보이는 기간
    - apply_starts_at ~ apply_ends_at: 신청을 받는 기간. apply_ends_at이 비면 ends_at까지 받는다
    - starts_at ~ ends_at: 챌린지 진행 기간(러닝 인증을 받는 기간). 시작 전에는 앱이
      "○월 ○일 오픈 예정"으로 보여준다
    - purchase_url: 신청을 마친 사람에게만 내려가는 구매 링크
    - rules: 러닝 인증 규칙(app.challenge_stamps.Rules). 비면 신청만 받는 챌린지다
    """

    __tablename__ = "challenge_runs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text, default=None)
    purchase_url: Mapped[str | None] = mapped_column(String(500), default=None)

    apply_starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    apply_ends_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # 'public' | 'admin'. 기본 admin — 운영자 계정으로 확인한 뒤 공개로 바꾼다.
    visibility: Mapped[str] = mapped_column(String(20), default="admin")
    # {"min_distance_m": 5000, "per_day": 1, "per_week": 3, "period_days": 7, ...}
    rules: Mapped[dict | None] = mapped_column(JSONB, default=None)
    # 신청 폼 항목(schemas.ChallengeFormConfig). 비면 기본 항목(app.forms.CHALLENGE_RUN_FORM).
    form: Mapped[dict | None] = mapped_column(JSONB, default=None)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ChallengeStamp(Base):
    """챌린지 스탬프 한 개 — 사용자가 러닝을 인증해 받은 것. 코스 스탬프(stamps)와 별개로
    챌린지 화면에만 찍힌다.

    인증 근거는 앱 기록(run_id) 또는 가민·순토 활동(source + activity_id) 중 하나다. 같은
    근거로 한 챌린지에서 두 번 받지 못한다. 회차는 period_starts_at(그 회차의 시작 시각)으로
    가린다 — 운영자가 오픈 전에 미리 인증해 본 스탬프는 실제 회차와 겹치지 않아 집계에서 빠진다.
    """

    __tablename__ = "challenge_stamps"
    __table_args__ = (
        Index(
            "uq_challenge_stamp_run",
            "challenge_run_id",
            "run_id",
            unique=True,
            postgresql_where=text("run_id IS NOT NULL"),
        ),
        Index(
            "uq_challenge_stamp_activity",
            "challenge_run_id",
            "source",
            "activity_id",
            unique=True,
            postgresql_where=text("activity_id IS NOT NULL"),
        ),
        Index("ix_challenge_stamps_challenge_user", "challenge_run_id", "user_id"),
        # 코스형: 같은 코스로는 한 번.
        Index(
            "uq_challenge_stamp_course",
            "challenge_run_id",
            "user_id",
            "course_id",
            unique=True,
            postgresql_where=text("course_id IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    challenge_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("challenge_runs.id", ondelete="RESTRICT")
    )
    user_id: Mapped[str] = mapped_column(String(100))
    # 거리형 'app' | 'garmin' | 'suunto', 코스형 'course'
    source: Mapped[str] = mapped_column(String(20))
    # 코스형이면 완주한 코스.
    course_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("courses.id"), default=None
    )
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("runs.id", ondelete="SET NULL"), default=None
    )
    activity_id: Mapped[str | None] = mapped_column(String(100), default=None)
    url: Mapped[str | None] = mapped_column(String(500), default=None)

    run_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # 러닝을 시작한 날(KST). 하루 개수 제한에 쓴다.
    run_date: Mapped[date] = mapped_column(Date)
    period_starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    distance_meters: Mapped[float] = mapped_column(Float)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ChallengeGoalAchievement(Base):
    """챌린지 목표 달성 기록 — (사람, 목표, 회차)당 한 번. 보상(스탬프·쿠폰)은 달성 순간에 주고,
    나중에 스탬프가 지워져 목표 아래로 내려가도 이 기록과 보상은 그대로 둔다.

    goal_index는 rules.goals 안 순서다. 기간 전체 목표는 period_starts_at에 챌린지 시작 시각을 넣는다.
    """

    __tablename__ = "challenge_goal_achievements"
    __table_args__ = (
        UniqueConstraint(
            "challenge_run_id",
            "user_id",
            "goal_index",
            "period_starts_at",
            name="uq_challenge_goal_achievement",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    challenge_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("challenge_runs.id", ondelete="RESTRICT"), index=True
    )
    user_id: Mapped[str] = mapped_column(String(100))
    goal_index: Mapped[int] = mapped_column(Integer)
    # 달성 당시 목표 이름(규칙이 바뀌어도 CSV에 남게).
    label: Mapped[str] = mapped_column(String(50))
    period_starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # 'none' | 'stamp' | 'coupon'. 쿠폰은 추첨이라 낙첨이면 user_coupon_id가 비어 있다.
    reward_type: Mapped[str] = mapped_column(String(20))
    user_coupon_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_coupons.id", ondelete="SET NULL"), default=None
    )
    achieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ChallengeRunApplication(Base):
    """챌린지런 참가 신청. 사용자·챌린지당 하나이고, 수정·취소는 아직 없다.

    입력값은 공용 신청 폼(app.forms)으로 받아 answers에 담는다 — 항목이 기능·브랜드마다
    달라질 수 있어 컬럼으로 두지 않는다. 동의는 항목별 버전과 시각을 agreements에 남긴다
    ({"privacy": {"version": 1, "agreed_at": "…"}, …}). 신청일로부터 1년 뒤 폐기한다
    (expires_at, 폐기는 아직 수동).

    앞으로 생길 다른 기능의 신청 테이블도 answers/agreements/expires_at을 같은 모양으로 둔다.
    """

    __tablename__ = "challenge_run_applications"
    __table_args__ = (
        UniqueConstraint(
            "challenge_run_id", "user_id", name="uq_challenge_run_application_user"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    # 신청이 있는 챌린지는 지우지 않는다(삭제 API 없음) — 개인정보 기록을 지키기 위해서다.
    challenge_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("challenge_runs.id", ondelete="RESTRICT"), index=True
    )
    # 토큰 sub(문자열). Stamp/Run과 같다.
    user_id: Mapped[str] = mapped_column(String(100), index=True)

    answers: Mapped[dict] = mapped_column(JSONB, default=dict)
    agreements: Mapped[dict] = mapped_column(JSONB, default=dict)

    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class AdminUser(Base):
    """운영 웹에 로그인하는 운영자 계정. 앱 사용자(users)와 완전히 별개다 —
    앱은 소셜 로그인 전용이라 비밀번호가 없고, 운영자는 아이디/비밀번호로 로그인한다.

    가입 API는 없다. 운영자는 소수라 tools/create_admin.py로 직접 시드한다.
    disabled_at을 채우면 로그인·기존 세션이 모두 막힌다(계정 비활성화).
    """

    __tablename__ = "admin_users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    # bcrypt 해시(app/admin/security.py). 평문은 어디에도 저장하지 않는다.
    password_hash: Mapped[str] = mapped_column(String(100))
    display_name: Mapped[str | None] = mapped_column(String(100), default=None)
    # 채워지면 비활성 계정 — 로그인 거부 + 기존 세션 무효(require_admin_session).
    disabled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class AdminAction(Base):
    """운영툴에서 한 행위 로그(app/admin/audit.py). 지급·회수·완주 인정처럼 데이터를 바꾸는
    행위만 남긴다. 운영자 계정이 지워져도 로그는 남도록 username을 같이 적는다."""

    __tablename__ = "admin_actions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    admin_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("admin_users.id", ondelete="SET NULL"), default=None
    )
    admin_username: Mapped[str] = mapped_column(String(50))
    action: Mapped[str] = mapped_column(String(50))
    target_type: Mapped[str] = mapped_column(String(30))
    target_id: Mapped[str | None] = mapped_column(String(100), default=None)
    # 영향을 받은 앱 사용자(토큰 sub 문자열). 회원 상세의 "운영 처리 이력"이 이걸로 찾는다.
    user_id: Mapped[str | None] = mapped_column(String(100), index=True, default=None)
    detail: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class AdminSession(Base):
    """운영자 로그인 세션 1개. 로그인 시 발급, 로그아웃/만료 시 무효화한다.

    쿠키에는 불투명 랜덤 토큰이 실리고, 여기엔 그 토큰의 sha256 해시만 저장한다
    (비밀번호와 같은 논리 — DB가 유출돼도 원본 세션 토큰은 드러나지 않는다).
    앱의 RefreshToken과 같은 패턴이되, 쿠키 기반이라 별도 테이블로 둔다.
    """

    __tablename__ = "admin_sessions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    admin_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("admin_users.id"), index=True
    )
    # 쿠키 토큰의 sha256 hex(64자). 조회 키라 unique + index.
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class UserLog(Base):
    """사용자 행동 로그. 코스 조회·러닝 시작/이탈·배너 클릭 같은 '신호'를 한 테이블에 모은다.

    상태(runs/stamps/favorites)는 각자 테이블에 두고, 여기는 "눌렀다/봤다/그만뒀다"만
    쌓는다. 종류는 log_name으로 구분하고 부가 정보는 detail(JSONB)에 로그마다 다르게
    담는다 — course_id/run_id도 필요한 로그만 detail에 넣는다(app/user_log.py 참고).

    옛 course_views(하루 1회 중복제거)는 log_name='course_detail_open'으로 여기에
    편입됐다. 중복제거는 저장이 아니라 조회 시(user_id·KST 날짜 DISTINCT)에 한다.
    탈퇴해도 행은 지우지 않는다 — user_id는 랜덤 UUID 문자열이라 users에서 PII를
    비우면 익명 활동으로 남는다.
    """

    __tablename__ = "user_log"
    __table_args__ = (
        Index("ix_user_log_name_created", "log_name", "created_at"),
        Index("ix_user_log_user_created", "user_id", "created_at"),
        Index("ix_user_log_session", "session_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    # 토큰 sub(문자열, FK 아님) — Stamp/Run/Favorite과 같다. 로그인 전 로그는 null.
    user_id: Mapped[str | None] = mapped_column(String(100), default=None)
    # 앱 실행 단위 식별자(클라 생성). 서버가 직접 쓰는 로그는 null.
    session_id: Mapped[str | None] = mapped_column(String(36), default=None)
    log_name: Mapped[str] = mapped_column(String(50))
    detail: Mapped[dict] = mapped_column(JSONB, default=dict)
    # 'android' | 'ios'
    platform: Mapped[str | None] = mapped_column(String(10), default=None)
    app_version: Mapped[str | None] = mapped_column(String(20), default=None)
    # 서버 수신 시각. 앱이 배치로 보내면 한 묶음이 거의 같은 값을 갖는다.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # 앱에서 발생한 시각(기기 시계). 옛 앱·서버가 직접 쓰는 로그는 null.
    user_time: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )


class Coupon(Base):
    """쿠폰 템플릿(종류). 행은 코드(마이그레이션)가 심고 운영툴은 수정만 한다.

    지급 조건은 스탬프처럼 trigger_type으로 가른다(app/coupon_rules.py). 조건이 늘면
    규칙 코드와 행 하나를 같이 더한다 — 운영툴에서 만들어 봤자 지급할 방법이 없다.

    혜택(benefit)은 자유 텍스트다 — 커머스가 없어 서버가 자동 적용하지 않고, 유저가
    협력업체에서 쓰는 증표다. 발급된 쿠폰은 이 템플릿을 라이브 참조하므로(혜택/이름을
    복사하지 않음) 운영자가 나중에 고치면 발급분에도 즉시 반영된다.
    """

    __tablename__ = "coupons"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(String(2000), default=None)
    # 예) "아메리카노 1잔", "굿즈 교환권". 서버가 해석하지 않는다.
    benefit: Mapped[str] = mapped_column(String(500))
    # 유효기간. null이면 무기한. now > valid_until이면 발급분이 '만료'(사용 불가)로 계산된다.
    valid_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )

    # 'manual' | 'course_complete' | 'bingo_complete' | 'bingo_lines'. coupon_rules.TRIGGER_TYPES와
    # 같아야 한다.
    trigger_type: Mapped[str] = mapped_column(String(30), default="manual")
    # 조건별 파라미터. bingo_lines: {lines}. 나머지는 None.
    trigger_params: Mapped[dict | None] = mapped_column(JSONB, default=None)
    # 조건을 채웠을 때 지급될 확률(%). 100이면 확정. 추첨 결과는 CouponDraw에 남겨 다시 뽑지 않는다.
    win_rate_percent: Mapped[int] = mapped_column(Integer, default=100)
    # 총 발급 수량. None이면 무제한. 발급 행 수가 원본이고 이 값은 상한(coupon_rules.issue_with_stock).
    stock: Mapped[int | None] = mapped_column(Integer, default=None)
    # 'partner_pin': 앱에서 업체 번호 입력 → 사용완료. 'kakao_channel': 카카오톡 채널로 문의하고
    # 운영자가 운영툴에서 지급완료 처리. coupon_rules.REDEEM_TYPES와 같아야 한다.
    redeem_type: Mapped[str] = mapped_column(String(20), default="partner_pin")
    # 켜져 있을 때만 자동 지급한다. 기본 꺼짐 — 러닝위크 기간에 운영자가 켠다.
    # 이미 발급된 쿠폰은 꺼도 그대로 쓸 수 있다.
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # 쓸 수 있는 업체. 비어 있으면 모든 업체.
    partners: Mapped[list["CouponPartner"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )


class CouponPartner(Base):
    """쿠폰 ↔ 사용 가능 업체. 쿠폰이나 업체가 지워지면 연결도 지워진다(CASCADE)."""

    __tablename__ = "coupon_partners"

    coupon_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("coupons.id", ondelete="CASCADE"),
        primary_key=True,
    )
    partner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("partners.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )


class UserCoupon(Base):
    """유저에게 발급된 쿠폰 한 장. 템플릿(coupons)을 라이브 참조한다.

    used_at이 있으면 사용완료, expired_at이 있으면 만료, 둘 다 없으면 사용 가능.
    만료는 coupons.valid_until이 지난 걸 서버가 알아챈 시점(내 쿠폰 조회·사용 시도)에
    expired_at으로 남긴다. 그 전이라도 valid_until이 지났으면 만료로 취급한다.

    user_id는 Stamp/Run/Favorite과 같게 토큰 sub(문자열)를 담는다(FK 아님).
    """

    __tablename__ = "user_coupons"
    __table_args__ = (
        UniqueConstraint("coupon_id", "user_id", "grant_key", name="uq_user_coupon_grant"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    coupon_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("coupons.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[str] = mapped_column(String(100), index=True)
    # 사용자가 알려 주는 식별 코드("AB6D"). 운영툴 경품 지급 처리가 이걸로 찾는다.
    code: Mapped[str] = mapped_column(String(4), unique=True)
    # 자동 발급의 중복 방지 키(코스완료: "course:{course_id}", 빙고판 완성: "bingo:{week_id}",
    # 빙고 줄 리워드: "bingo_lines:{week_id}:{lines}"). 운영자 수동 지급은 None.
    grant_key: Mapped[str | None] = mapped_column(String(100), default=None)
    # 달려서 받은 쿠폰이면 그 러닝. 완주 결과 화면이 "이번에 받은 쿠폰"을 찾는 데 쓴다.
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("runs.id", ondelete="SET NULL"), default=None
    )
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )
    expired_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )
    # 운영자가 회수한 시각·사유. 회수된 쿠폰은 앱에 내려가지 않고 사용도 막힌다. 지우지 않는 건
    # "왜 없어졌나"를 나중에 답하기 위해서다. 사용한 쿠폰은 회수할 수 없다.
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )
    revoked_reason: Mapped[str | None] = mapped_column(String(200), default=None)
    # 어느 업체에서 썼는지. 업체가 지워지면 None으로 남는다.
    used_partner_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("partners.id", ondelete="SET NULL"),
        default=None,
        index=True,
    )


class CouponDraw(Base):
    """쿠폰 추첨 기록. (쿠폰, 사용자, grant_key)당 한 번 — 낙첨해도 같은 조건으로 다시 뽑지 않는다.

    result: 'won'(쿠폰 발급) | 'lost' | 'sold_out'(재고 소진으로 추첨 없이 미지급).
    """

    __tablename__ = "coupon_draws"
    __table_args__ = (
        UniqueConstraint("coupon_id", "user_id", "grant_key", name="uq_coupon_draw"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    coupon_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("coupons.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[str] = mapped_column(String(100), index=True)
    grant_key: Mapped[str] = mapped_column(String(100))
    result: Mapped[str] = mapped_column(String(10))
    user_coupon_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_coupons.id", ondelete="SET NULL"), default=None
    )
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("runs.id", ondelete="SET NULL"), default=None
    )
    drawn_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class CrashReport(Base):
    """앱 크래시·ANR·iOS 멈춤 한 건. 원본 덤프는 비공개 Storage(dump_path)에, 여기는 요약만.

    id는 앱이 만든다 — 업로드를 재시도해도 같은 건이 두 번 쌓이지 않는다. 크래시 순간에는
    앱이 아무것도 못 하므로 다음 실행 때 올라온다(occurred_at이 실제 시각).
    """

    __tablename__ = "crash_reports"
    __table_args__ = (Index("ix_crash_reports_occurred", "occurred_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[str | None] = mapped_column(String(100), default=None, index=True)
    session_id: Mapped[str | None] = mapped_column(String(36), default=None)
    platform: Mapped[str | None] = mapped_column(String(10), default=None)
    # 올린 앱의 버전. 크래시 난 버전과 다를 수 있다(업데이트 직후) — context에 따로 담기도 한다.
    app_version: Mapped[str | None] = mapped_column(String(20), default=None)
    device: Mapped[str | None] = mapped_column(String(100), default=None)
    os_version: Mapped[str | None] = mapped_column(String(100), default=None)
    # android_crash | android_native | android_anr | ios_crash | ios_hang | dart_error
    kind: Mapped[str] = mapped_column(String(20))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    summary: Mapped[str | None] = mapped_column(String(500), default=None)
    # 죽은 자리의 라이브러리·함수. 같은 원인끼리 묶는 기준.
    culprit: Mapped[str | None] = mapped_column(String(200), default=None)
    stack: Mapped[str | None] = mapped_column(Text, default=None)
    dump_path: Mapped[str | None] = mapped_column(String(200), default=None)
    # 당시 러닝 상태, Android 종료 정보(importance·메모리) 등 앱이 아는 문맥.
    context: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ExternalCompletion(Base):
    """러닝 기록(runs) 없이 판정한 코스 완주 시도 한 건 — 가민·순토 링크 인증, 운영자 수동 인정.

    링크 인증은 실패한 시도도 남긴다(운영에서 추출 실패를 보려고). 완주로 치는 건
    status가 matched인 행뿐이다(app/completions.py). 좌표는 저장하지 않는다.
    """

    __tablename__ = "external_completions"
    __table_args__ = (
        # 같은 활동으로 두 번(다른 사람·다른 코스) 인정받지 못한다. 실패한 시도는 여러 번 남는다.
        Index(
            "uq_external_completion_activity",
            "source",
            "activity_id",
            unique=True,
            postgresql_where=text("status = 'matched' AND activity_id IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[str] = mapped_column(String(100), index=True)
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("courses.id"), index=True
    )
    # garmin | suunto | admin
    source: Mapped[str] = mapped_column(String(20))
    # 그 서비스의 활동 id. 운영자 인정은 None.
    activity_id: Mapped[str | None] = mapped_column(String(100), default=None)
    url: Mapped[str | None] = mapped_column(String(500), default=None)
    # verifications.status와 같은 값: matched | mismatched | failed
    status: Mapped[str] = mapped_column(String(20))
    match_rate: Mapped[float | None] = mapped_column(Float, default=None)
    detail: Mapped[str | None] = mapped_column(String(500), default=None)
    # 링크에서 읽은 활동 시작 시각·거리·좌표 수. 못 읽었으면 None.
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    distance_meters: Mapped[float | None] = mapped_column(Float, default=None)
    point_count: Mapped[int | None] = mapped_column(Integer, default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class DeviceToken(Base):
    """푸시를 받을 기기 한 대(FCM 토큰). 토큰은 기기·설치 단위라 한 회원이 여러 개를 가진다.

    로그아웃하거나 FCM이 없는 토큰이라고 답하면 지운다. permission은 앱이 보고한 OS 알림 권한의
    현재 값이다(이력은 남기지 않는다).
    """

    __tablename__ = "device_tokens"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[str] = mapped_column(String(100), index=True)
    token: Mapped[str] = mapped_column(String(500), unique=True)
    # android | ios
    platform: Mapped[str] = mapped_column(String(10))
    # authorized | denied | not_determined
    permission: Mapped[str] = mapped_column(String(20))
    app_version: Mapped[str | None] = mapped_column(String(20), default=None)
    # permission이 authorized로 바뀐 시각. 허용이 아니면 null, 다시 허용하면 그때로 새로 찍는다.
    authorized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # 앱이 마지막으로 등록(갱신)한 시각.
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class NotificationSend(Base):
    """운영자가 만든 발송 한 건. 받는 사람별 행은 notifications에 있다.

    자동 발송은 회원마다 문구가 달라 여기에 묶지 않는다(notifications.send_id가 null).
    """

    __tablename__ = "notification_sends"
    __table_args__ = (
        # 틱이 시각이 된 예약 건을 찾는다.
        Index(
            "ix_notification_sends_due",
            "scheduled_at",
            postgresql_where=text("status = 'scheduled'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    # app/notification_types.py의 키.
    type: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(100))
    body: Mapped[str] = mapped_column(Text)
    # 눌렀을 때 갈 곳. 공지와 같은 형식(`app:...` 또는 http/https).
    link_url: Mapped[str | None] = mapped_column(String(500), default=None)
    # {"kind": "all" | "authorized"} 또는 {"kind": "users", "user_ids": [...]}
    audience: Mapped[dict] = mapped_column(JSONB)
    # scheduled(예약, 아직 명단 없음) | sending | done | canceled
    status: Mapped[str] = mapped_column(String(20))
    # null이면 즉시 발송.
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # 명단을 만든 뒤 채운다. 건수는 done이 될 때 한 번 센다(목록에서 매번 세지 않게).
    target_count: Mapped[int] = mapped_column(Integer, default=0)
    sent_count: Mapped[int] = mapped_column(Integer, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, default=0)
    no_device_count: Mapped[int] = mapped_column(Integer, default=0)
    no_permission_count: Mapped[int] = mapped_column(Integer, default=0)
    admin_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), default=None)
    admin_username: Mapped[str | None] = mapped_column(String(100), default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


class Notification(Base):
    """회원 한 명이 받은 알림 한 건. 발송 명단이자 앱 알림함이고, 푸시 대기열이기도 하다.

    push_status: pending(대기) → sending(발송기가 가져감) → sent | failed | no_permission(기기는
    있는데 알림 권한을 안 켬) | no_device(등록된 기기 없음) | skipped(FCM이 꺼진 로컬).
    일시 오류는 pending으로 되돌려 next_attempt_at에 다시 보낸다(app/notifications.py).
    """

    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_user_created", "user_id", "created_at"),
        Index("ix_notifications_type_created", "type", "created_at"),
        # 발송기가 보낼 차례인 행을 찾는다.
        Index(
            "ix_notifications_pending",
            "next_attempt_at",
            postgresql_where=text("push_status = 'pending'"),
        ),
        # 발송기가 죽어 sending에 남은 행을 틱이 찾는다.
        Index(
            "ix_notifications_sending",
            "claimed_at",
            postgresql_where=text("push_status = 'sending'"),
        ),
        # 앱을 열 때마다 세는 안 읽은 수.
        Index(
            "ix_notifications_unread",
            "user_id",
            postgresql_where=text("read_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    send_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("notification_sends.id", ondelete="CASCADE"),
        index=True,
        default=None,
    )
    user_id: Mapped[str] = mapped_column(String(100))
    type: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(100))
    body: Mapped[str] = mapped_column(Text)
    link_url: Mapped[str | None] = mapped_column(String(500), default=None)

    push_status: Mapped[str] = mapped_column(String(20), server_default="pending")
    push_error: Mapped[str | None] = mapped_column(String(200), default=None)
    attempts: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # sending으로 바꾼 시각. 발송기가 죽어 sending에 남은 행을 되돌리는 기준.
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    pushed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class AppSetting(Base):
    """앱이 받아 가는 원격 설정(GET /app-settings). 재배포 없이 DB에서 값을 바꾼다.

    앱에 내려가는 키는 routers/app_settings.py의 DEFAULTS에 있는 것뿐이다. 행이 없으면
    거기 기본값을 쓴다.
    """

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[object] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
