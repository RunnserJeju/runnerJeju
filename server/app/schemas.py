import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

# 필드 이름은 Flutter 클라이언트의 fromJson/toJson과 1:1로 맞춘다.
# 이름을 바꾸면 앱이 조용히 깨지므로 양쪽을 같이 수정해야 한다.

# 1=★, 2=★★, 3=★★★ — 클라이언트 CourseDifficulty.value와 값이 같아야 한다.
Difficulty = Annotated[int, Field(ge=1, le=3)]

# 'public'=모두, 'admin'=role='admin'인 앱 사용자만(테스트 코스).
# 공개 범위. admin은 role='admin'인 앱 사용자에게만 내려간다(코스·러닝위크·이벤트 공통).
Visibility = Literal["public", "admin"]
CourseVisibility = Visibility
# 협력업체만 셋. none=숨김(관리자 앱 계정에도 안 보임, 운영 웹에서만 다룬다).
PartnerVisibility = Literal["public", "admin", "none"]
# 아트런·로드런·트레일런·챌린지런. models.COURSE_CATEGORIES와 같아야 한다.
CourseCategory = Literal["art", "road", "trail", "challenge"]
VerificationStatusName = Literal[
    "pending", "inProgress", "matched", "mismatched", "failed"
]


# 좌표 한 점을 코스와 러닝이 따로 쓴다. 두 경로는 만들어지는 방식도, 실리는
# 값도 겹치지 않아서 한 스키마로 묶으면 양쪽 다 남의 필드를 달고 다니게 된다.
# (코스: 서버가 GPX로 만들어 내려주기만 함 / 러닝: 앱이 GPS로 모아 올림)


class CoursePointSchema(BaseModel):
    """코스 경로의 점."""

    lat: float
    lng: float

    # GPX <ele>에서 온 고도(m). 코스 상세의 고도 그래프가 유일한 소비처다.
    # 원본 GPX의 고도가 온전하지 않으면 서버가 통째로 버리므로 없을 수 있다(app/gpx.py).
    altitude: float | None = None


class RunPointSchema(BaseModel):
    """러닝 기록 경로의 점.

    고도는 담지 않는다. 화면에 보여주지도, 거리·페이스·검증에 쓰지도 않아서
    앱이 아예 수집하지 않는다(Flutter LocationService._toGeoPoint 참고).
    """

    lat: float
    lng: float
    recorded_at: datetime | None = None

    # 이 점 앞에서 기록이 끊겼는지(일시정지 동안 이동한 구간). 검증이 그 구간을
    # 빼고 재는 근거가 된다 — verification.to_segments 참고.
    segment_break: bool = False


# --- 인증 ----------------------------------------------------------------


class KakaoLoginRequest(BaseModel):
    """카카오 SDK 로그인으로 받은 accessToken을 그대로 전달받는다."""

    access_token: str


class AppleLoginRequest(BaseModel):
    """Sign in with Apple로 받은 identityToken(애플 서명 JWT)을 전달받는다.

    email은 애플이 최초 인가 시에만 내려주므로 없을 수 있다.
    """

    identity_token: str
    email: str | None = None
    # 탈퇴 시 Apple 연결 해제용 refresh 토큰을 얻기 위한 1회용 코드. 앱이 함께 보낸다.
    authorization_code: str | None = None


class GoogleLoginRequest(BaseModel):
    """Google Sign-In으로 받은 idToken(구글 서명 JWT)을 전달받는다.

    email/sub 등은 idToken 클레임에 항상 포함돼 있어 애플과 달리 별도 필드로
    받을 필요가 없다.
    """

    id_token: str


class RefreshRequest(BaseModel):
    refresh_token: str


class NicknameUpdate(BaseModel):
    nickname: str = Field(min_length=1, max_length=20)


class UserOut(BaseModel):
    """현재 로그인한 사용자. 앱이 admin 전용 UI를 보일지 정하는 데 쓴다.

    권한 판정 자체는 서버가 `require_admin`으로 하고, 여기서 내려주는 role은
    "보여줄지 말지"를 정하는 용도다. 이 값을 위조해도 서버가 403으로 막는다.
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nickname: str | None
    email: str | None
    profile_image_url: str | None
    role: str
    created_at: datetime


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    # 닉네임이 아직 없으면(=최초 로그인) 클라이언트가 닉네임 설정 화면으로 보낸다.
    needs_nickname: bool


class AccessTokenOut(BaseModel):
    access_token: str


# --- 운영자 인증 --------------------------------------------------------
# 앱 로그인(위)과 완전히 별개. 운영 웹에서만 쓰며, 세션 쿠키로 인증한다.


class AdminLoginRequest(BaseModel):
    username: str
    password: str


class AdminIdentityOut(BaseModel):
    """로그인·세션 확인(GET /admin/auth/me) 응답. 비밀번호/해시는 절대 담지 않는다."""

    username: str
    display_name: str | None


# --- 코스 ---------------------------------------------------------------


class Facility(BaseModel):
    """주차장/화장실 한 곳. courses.parkings/restrooms JSONB의 원소 하나와 1:1이고,
    Flutter CourseFacility.fromJson/toJson과도 1:1이다.

    lat/lng는 필수다 — 등록 화면의 "확인"(GET /geo/geocode)으로 좌표를 채운 뒤
    보내야 한다는 뜻이다. 좌표 없이 주소만 오면 422로 거른다.
    """

    model_config = ConfigDict(from_attributes=True)

    # 표시용 이름(예: "송악산 공영주차장"). 없으면 주소만 보여준다.
    name: str | None = None
    address: str = Field(min_length=1)
    lat: float
    lng: float


class PartnerPayload(BaseModel):
    """협력업체 등록/수정(전체 교체) 요청. POST/PATCH /admin/partners.

    이름과 좌표가 필수, 나머지는 선택이다. 좌표는 지도 마커에 쓰므로 반드시 있어야
    하고, 운영 웹은 주소 "좌표 확인"으로 채우거나 직접 입력한다. 범위 검사는 위도와
    경도를 뒤바꿔 넣는 실수를 거른다.
    """

    name: str = Field(min_length=1, max_length=200)
    address: str | None = Field(default=None, max_length=300)
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    comment: str | None = None
    instagram: str | None = Field(default=None, max_length=200)
    benefit: str | None = Field(default=None, max_length=500)
    # 쿠폰 사용 번호. 숫자 4자리, 업체끼리 겹치면 409. 비우면 이 업체에서 쿠폰을 못 쓴다.
    coupon_pin: str | None = Field(default=None, pattern=r"^\d{4}$")
    # public=전체, admin=관리자 앱 계정만, none=숨김.
    visibility: PartnerVisibility = "public"
    # 형태 미정인 부가 정보. 서버는 내용을 해석하지 않는다.
    detail: dict = Field(default_factory=dict)


class PartnerSummary(BaseModel):
    """코스 응답에 실리는 협력업체 한 곳. Flutter CoursePartner.fromJson과 1:1이다."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    address: str | None
    lat: float
    lng: float
    comment: str | None
    instagram: str | None
    benefit: str | None
    detail: dict
    # 목록 카드 썸네일. 없으면 앱이 업종 아이콘을 그린다.
    thumbnail_url: str | None = None
    # 상세 갤러리 이미지(순서대로).
    image_urls: list[str] = []

    @field_validator("image_urls", mode="before")
    @classmethod
    def _none_to_empty(cls, value):
        # 아직 flush 안 된 모델이나 옛 행은 None일 수 있다.
        return value or []


class PartnerImagesUpdate(BaseModel):
    """추가 이미지 순서 바꾸기·빼기(PUT /admin/partners/{id}/images). 코스와 같은 규칙."""

    image_urls: list[str]

    @field_validator("image_urls")
    @classmethod
    def _unique(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("같은 이미지가 두 번 들어 있어요.")
        return value


class PartnerCourseRef(BaseModel):
    """협력업체에 연결된 코스 하나(앱 협력업체 시트에서 그 코스로 넘어가는 데 쓴다)."""

    id: uuid.UUID
    name: str


class PartnerWithCourses(PartnerSummary):
    """앱 GET /partners 응답 한 건. 협력업체 모드의 지도·목록 시트가 쓴다."""

    # 이 업체가 연결된 코스(이름순). 사용자에게 보이지 않는 코스는 빠진다.
    courses: list[PartnerCourseRef]


class PartnerOut(PartnerSummary):
    """운영 웹 협력업체 목록/상세 응답."""

    # 이 업체가 연결된 코스 수. 삭제하면 그 코스들에서 빠진다는 경고에 쓴다.
    course_count: int
    # 이 업체에서 사용된 쿠폰 수(업체 이용률).
    coupon_used_count: int = 0
    # 쿠폰 사용 번호. 운영 웹에만 실린다(PartnerSummary에는 없음).
    coupon_pin: str | None = None
    visibility: PartnerVisibility = "public"
    created_at: datetime
    updated_at: datetime


class HomeCurationItem(BaseModel):
    """홈 섹션의 한 칸. id는 섹션에 따라 코스 id 또는 협력업체 id다."""

    id: uuid.UUID
    # 운영자가 쓰는 큐레이션 설명. 앱 노출 방식은 아직 정하지 않았다.
    describe: str | None = None
    # 형태 미정 부가 정보. 서버는 내용을 해석하지 않는다.
    detail: dict = Field(default_factory=dict)


class HomeCurationOut(BaseModel):
    """앱 홈 구성. GET /home/curation(앱), GET /admin/home(운영 웹).

    앞에 있을수록 홈에서 먼저 나온다. 비어 있으면 그 섹션은 앱 홈에서 접힌다.
    """

    # '러닝 코스 큐레이션'에 띄울 코스.
    courses: list[HomeCurationItem]
    # '추천 협력 업체'에 띄울 업체.
    partners: list[HomeCurationItem]


class HomeCurationPayload(BaseModel):
    """홈 섹션 하나의 구성(전체 교체). PUT /admin/home/courses, /admin/home/partners."""

    items: list[HomeCurationItem]


class CourseListItem(BaseModel):
    """목록용. 카드에 필요한 것만 담고 경로 좌표는 뺀다.

    좌표는 코스 하나에 수백 개라 목록 응답을 가장 크게 만드는데, 목록 화면은
    지도를 그리지 않고 카드를 눌러도 상세를 다시 받아온다. 목록에서 미리보기를
    그리게 되면 전체 좌표 대신 줄인 좌표를 따로 내리는 편이 낫다.
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    distance_km: float
    difficulty: Difficulty
    category: CourseCategory

    # "해안도로,제주시,동쪽" — 칩으로 쪼개는 건 클라이언트가 한다.
    tags: str | None

    address: str

    # 코스당 여러 개. 각 원소는 좌표까지 포함(app/geocoding.py로 변환해 저장).
    parkings: list[Facility]
    restrooms: list[Facility]

    # 연결된 협력업체(운영 웹에서 고른 순서). 시설처럼 좌표를 포함해 지도 마커로 찍는다.
    partners: list[PartnerSummary]

    description: str | None

    # 예상 소요시간(분). 명단에 없으면 None.
    estimated_time_min: int | None

    # 대표 썸네일 public URL. 전용 엔드포인트로만 설정/삭제된다(등록·수정 폼과 별개).
    thumbnail_url: str | None
    # 썸네일 말고 더 보여 줄 이미지(순서대로). 전용 엔드포인트로만 바뀐다.
    image_urls: list[str] = []

    # 이 코스 완주 스탬프의 도안(스탬프 종류에서 가져옴). 옛 앱 스탬프 탭 호환용 —
    # 새 앱은 GET /stamp-definitions를 쓴다(#71).
    stamp_image_url: str | None = None

    completed_count: int
    is_completed_by_me: bool

    # None은 미설정(시드 스크립트로 올린 코스). 일반 사용자에겐 public만 내려가므로
    # 앱 응답에서는 admin 계정이 아니면 늘 'public'이다.
    visibility: CourseVisibility | None

    # 지도에 코스 라벨을 찍을 좌표. 경로 전체는 위 이유로 빼지만, 점 하나는
    # 목록 크기에 영향이 없으면서 지도 화면이 코스마다 상세를 부르지 않아도
    # 되게 해준다. 경로가 비어 있는 코스면 None이라 지도에서 빠진다.
    start_point: CoursePointSchema | None


class CourseSummary(CourseListItem):
    """상세/등록 응답. 지도에 그릴 경로 좌표까지 포함한다."""

    path: list[CoursePointSchema]


class CourseUpdate(BaseModel):
    """코스 수정(PATCH /courses/{id}) 요청. **메타데이터만** 바꾼다.

    경로(path)는 여기 없다 — GPX로 정해지고, 이미 그 코스를 달린 사람의 검증·진행률
    기준이라 수정 대상에서 뺐다. 등록 화면과 같은 필드를 쓰므로 값 규칙도 같다.

    썸네일(thumbnail_url)도 여기 없다 — 파일 업로드가 필요해 전용 엔드포인트
    (PUT/DELETE /courses/{id}/thumbnail)가 따로 맡는다.
    """

    name: str = Field(min_length=1)
    # 소수 첫째 자리까지(DB Numeric(5,1)). 0.1 미만·9999.9 초과는 거절.
    distance_km: float = Field(ge=0.1, le=9999.9)
    difficulty: Difficulty
    category: CourseCategory
    visibility: CourseVisibility
    address: str = Field(min_length=1)
    tags: str | None = None
    description: str | None = None
    # 예상 소요시간(분). 지우려면 명시적으로 null을 보낸다.
    estimated_time_min: int | None = Field(default=None, ge=1)
    parkings: list[Facility] = Field(default_factory=list)
    restrooms: list[Facility] = Field(default_factory=list)
    # 연결할 협력업체 id(보여줄 순서대로). 통째로 교체한다 — 빈 목록이면 전부 해제.
    partner_ids: list[uuid.UUID] = Field(default_factory=list)

    @field_validator("distance_km")
    @classmethod
    def _round_distance(cls, value: float) -> float:
        # DB가 Numeric(5,1)로 반올림하기 전에 여기서 맞춰 응답과 저장값이 같게 한다.
        return round(value, 1)


class CourseImagesUpdate(BaseModel):
    """추가 이미지 순서 바꾸기·빼기(PUT /admin/courses/{id}/images). 지금 있는 URL로만."""

    image_urls: list[str]

    @field_validator("image_urls")
    @classmethod
    def _unique(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("같은 이미지가 두 번 들어 있어요.")
        return value


# --- 지오코딩 ------------------------------------------------------------


class GeocodeResult(BaseModel):
    """주소 후보 하나. 필드는 geocoding.GeocodeResult(dataclass)와 1:1이다."""

    model_config = ConfigDict(from_attributes=True)

    # 지번 주소(항상 있음), 도로명 주소(카카오가 매칭했을 때만).
    address: str
    road_address: str | None
    lat: float
    lng: float


class GeocodeResponse(BaseModel):
    """빈 results는 '주소를 못 찾음'이다 — 호출 실패(502)와 구분된다."""

    results: list[GeocodeResult]


# --- 러닝 기록 ------------------------------------------------------------


class RunCreate(BaseModel):
    course_id: uuid.UUID | None = None
    started_at: datetime
    ended_at: datetime
    distance_meters: float
    duration_sec: int
    path: list[RunPointSchema]


class RunContinue(BaseModel):
    """이어달리기로 붙일 구간 하나. 코스는 원래 기록의 것을 그대로 쓴다."""

    # 앱이 구간마다 만드는 id. 업로드를 재시도해도 같은 구간이 두 번 붙지 않는다.
    segment_id: uuid.UUID
    started_at: datetime
    ended_at: datetime
    distance_meters: float
    duration_sec: int
    path: list[RunPointSchema]


class RunOut(BaseModel):
    id: uuid.UUID
    course_id: uuid.UUID | None
    course_name: str | None
    started_at: datetime
    ended_at: datetime
    distance_meters: float
    duration_sec: int
    path: list[RunPointSchema]
    # 이 러닝으로 코스 완주 인증이 통과했는지.
    completed: bool = False
    # 코스 경로 일치율 0~1. 이어달리기 목록(GET /runs/continuable)에서만 채운다.
    match_rate: float | None = None


class RunUploadResult(BaseModel):
    record: RunOut

    # 업로드 때 검증까지 끝나므로(#104) 완주면 이 러닝으로 받은 코스 스탬프가 실린다.
    earned_stamp_id: uuid.UUID | None = None


# --- 검증 ----------------------------------------------------------------


class VerificationCreate(BaseModel):
    course_id: uuid.UUID


class VerificationCouponDraw(BaseModel):
    """러닝 검증 응답에 실리는 추첨 한 건. 낙첨이면 user_coupon_id가 None."""

    coupon_id: uuid.UUID
    # 지급 조건(coupon_rules.TRIGGER_TYPES). 앱이 코스완주 팝업과 러닝위크 팝업을 나눠 띄운다.
    trigger_type: str
    name: str
    benefit: str
    result: Literal["won", "lost", "sold_out"]
    user_coupon_id: uuid.UUID | None = None


class VerificationOut(BaseModel):
    id: uuid.UUID
    run_id: uuid.UUID
    course_id: uuid.UUID
    status: VerificationStatusName
    match_rate: float | None
    detail: str | None
    completed_at: datetime | None

    # 이 러닝으로 새로 받은 코스 스탬프 id. 재완주라 새로 받은 게 없으면 None.
    earned_stamp_id: uuid.UUID | None = None
    # 이 러닝으로 새로 받은 코스완료 쿠폰(user_coupon id). 없으면 None.
    earned_coupon_id: uuid.UUID | None = None
    # 이 러닝으로 받은 러닝위크 스탬프(코스 전용 → 빙고 줄 수 순).
    earned_running_week_stamp_ids: list[uuid.UUID] = []
    # 이 러닝으로 받은 러닝위크 쿠폰(줄 리워드 줄 수 순 → 스페셜). 구 앱용 단일 필드는 첫 장.
    earned_running_week_coupon_ids: list[uuid.UUID] = []
    earned_bingo_coupon_id: uuid.UUID | None = None
    # 이 러닝에서 한 쿠폰 추첨 전부(낙첨·소진 포함). 코스완주 → 줄 리워드 줄 수 순 → 스페셜.
    # 앱은 이 목록으로 당첨/꽝 팝업을 띄운다. 위 id 필드들은 구 앱용으로 남긴다.
    coupon_draws: list[VerificationCouponDraw] = []


class ExternalCompletionCreate(BaseModel):
    """가민·순토 공개 활동 링크."""

    url: str = Field(min_length=1, max_length=500)


class ExternalCompletionOut(BaseModel):
    """링크 인증 결과. 보상 필드는 VerificationOut과 같은 이름·뜻이다(앱이 같은 팝업을 쓴다)."""

    id: uuid.UUID
    course_id: uuid.UUID
    source: str  # garmin | suunto
    status: VerificationStatusName  # matched | mismatched | failed
    match_rate: float | None
    # 실패 사유(사용자에게 그대로 보여준다). matched면 None.
    detail: str | None
    # 링크에서 읽은 활동 시작 시각·거리. 못 읽었으면 None.
    started_at: datetime | None
    distance_meters: float | None

    earned_stamp_id: uuid.UUID | None = None
    earned_coupon_id: uuid.UUID | None = None
    earned_running_week_stamp_ids: list[uuid.UUID] = []
    earned_running_week_coupon_ids: list[uuid.UUID] = []
    earned_bingo_coupon_id: uuid.UUID | None = None
    coupon_draws: list[VerificationCouponDraw] = []


# --- 스탬프 --------------------------------------------------------------


class StampDefinitionOut(BaseModel):
    """스탬프 종류. 앱 스탬프 탭이 잠긴 칸까지 그리는 데 쓴다."""

    id: uuid.UUID
    name: str
    description: str | None
    image_url: str | None
    condition_type: str
    # condition_type이 course_complete일 때 그 코스. 앱이 칸을 누르면 코스 안내로 보낸다.
    course_id: uuid.UUID | None
    sort_order: int


class StampOut(BaseModel):
    id: uuid.UUID
    stamp_definition_id: uuid.UUID
    name: str
    description: str | None
    image_url: str | None
    condition_type: str
    course_id: uuid.UUID | None
    acquired_at: datetime
    record_id: uuid.UUID | None
    # 옛 앱 호환. course_name은 스탬프 이름과 같다.
    course_name: str


class StampDefinitionUpdate(BaseModel):
    """스탬프 종류 수정(PATCH /admin/stamps/{id}). 표시 정보만 — 지급 조건은 운영툴에서 안 바꾼다.
    도안은 전용 엔드포인트로 올린다."""

    name: str = Field(min_length=1, max_length=100)
    description: str | None = None
    is_active: bool = True
    sort_order: int = 0


class AdminStampDefinitionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    # 직접 올린 도안. 등록/교체/삭제는 이걸 기준으로 한다.
    image_url: str | None
    # 앱이 실제로 그리는 도안 — 직접 올린 것이 없으면 코스 카테고리 기본 도안.
    display_image_url: str | None = None
    condition_type: str
    condition_params: dict
    is_active: bool
    sort_order: int
    # 이 스탬프를 받은 사람 수.
    issued_count: int = 0
    created_at: datetime
    updated_at: datetime


# --- 러닝위크 -------------------------------------------------------------

BINGO_SIZE = 5
BINGO_CELLS = BINGO_SIZE * BINGO_SIZE

# 참가 폼 버전. 항목을 바꾸면 올린다 — 신청 행마다 어떤 폼으로 받았는지 남는다.
PARTICIPATION_FORM_VERSION = 1


class BingoCellOut(BaseModel):
    position: int
    # 칸에 놓인 스탬프. 운영자가 숨긴 스탬프면 None(빈 칸).
    stamp: StampDefinitionOut | None
    acquired: bool


class BingoOut(BaseModel):
    cells: list[BingoCellOut]
    # 다 채운 가로·세로·대각선 줄 수(0~12).
    completed_lines: int


class RunningWeekOut(BaseModel):
    """앱용. 빙고판은 참가 신청을 한 사람에게만 내린다."""

    id: uuid.UUID
    title: str
    description: str | None
    image_url: str | None
    starts_at: datetime | None
    ends_at: datetime | None
    participated: bool
    bingo: BingoOut | None


class EventHistoryItemOut(BaseModel):
    """마이페이지 이벤트 참여 기록 한 줄. 이벤트 종류(type)마다 테이블이 달라 모양만 맞춘다.
    앱은 모르는 type을 건너뛴다 — 종류를 서버에 먼저 더해도 옛 앱이 깨지지 않는다."""

    type: Literal["running_week", "challenge_run"]
    id: uuid.UUID
    title: str
    image_url: str | None
    starts_at: datetime | None
    ends_at: datetime | None
    status: Literal["ongoing", "ended"]
    # 카드 한 줄 요약. 종류마다 서버가 만든다(러닝위크: "3줄 완성 · 18/25칸").
    summary: str | None


class RunningWeekParticipationCreate(BaseModel):
    """참가 신청. 개인정보 수집·이용 동의(agreed)가 있어야 받는다."""

    name: str = Field(min_length=1, max_length=50)
    phone: str
    gender: Literal["male", "female"]
    age: int = Field(ge=1, le=120)
    residence: Literal["jeju", "non_jeju"]
    agreed: bool

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("이름을 입력해 주세요.")
        return value

    @field_validator("phone")
    @classmethod
    def _normalize_phone(cls, value: str) -> str:
        # 숫자만 남겨 저장한다. 국내 휴대폰·일반 전화 길이(9~11자리)만 받는다.
        digits = "".join(ch for ch in value if ch.isdigit())
        if not 9 <= len(digits) <= 11:
            raise ValueError("연락처를 확인해 주세요.")
        return digits

    @field_validator("agreed")
    @classmethod
    def _must_agree(cls, value: bool) -> bool:
        if not value:
            raise ValueError("개인정보 수집·이용에 동의해야 참가할 수 있어요.")
        return value


class RunningWeekCreate(BaseModel):
    """운영툴 등록·수정. 배너 이미지와 빙고 배치는 전용 엔드포인트로 따로 바꾼다."""

    # 회차. 등록 때 비우면 지금까지 가장 큰 회차 + 1, 수정 때 비우면 그대로.
    round: int | None = Field(default=None, ge=1, le=999)
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_active: bool = True
    # 기본 admin — 운영자가 확인한 뒤 공개로 바꾼다.
    visibility: Visibility = "admin"

    @model_validator(mode="after")
    def _check_period(self):
        if self.starts_at and self.ends_at and self.ends_at < self.starts_at:
            raise ValueError("공개 종료가 시작보다 빠를 수 없어요.")
        return self


class RunningWeekUpdate(RunningWeekCreate):
    """수정(PATCH /admin/running-weeks/{id}). 작성과 같은 필드로 전체를 교체한다."""


class BingoUpdate(BaseModel):
    """빙고 배치. 칸 순서대로 스탬프 종류 id 25개, 중복 없이."""

    stamp_ids: list[uuid.UUID] = Field(min_length=BINGO_CELLS, max_length=BINGO_CELLS)

    @field_validator("stamp_ids")
    @classmethod
    def _unique(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        if len(set(value)) != len(value):
            raise ValueError("같은 스탬프를 두 칸에 놓을 수 없어요.")
        return value


class AdminRunningWeekOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    round: int
    title: str
    description: str | None
    image_url: str | None
    starts_at: datetime | None
    ends_at: datetime | None
    is_active: bool
    visibility: Visibility
    bingo_stamp_ids: list[str]
    participant_count: int = 0
    created_at: datetime
    updated_at: datetime


class AdminParticipantSearchOut(BaseModel):
    """완주 수동 처리 화면의 참가자 검색 결과 한 줄."""

    user_id: str
    nickname: str | None
    email: str | None
    name: str


class AdminBingoOut(BingoOut):
    """운영자가 보는 참가자 빙고판. 칸마다 코스 이름을 같이 준다."""

    participated: bool


class AdminCompletionRequest(BaseModel):
    """운영자 수동 완주 인정. 실제 완주 인증 통과와 같은 보상 흐름을 탄다."""

    user_id: str = Field(min_length=1, max_length=100)
    course_id: uuid.UUID


class AdminCompletionResult(BaseModel):
    """이번 처리로 새로 생긴 것들. 이미 받은 건 다시 주지 않으므로 비어 있을 수 있다."""

    granted_stamps: list[str]
    granted_coupons: list[str]
    bingo: AdminBingoOut


class AdminParticipationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: str
    # 앱 계정의 닉네임·이메일. 탈퇴했거나 미설정이면 None.
    nickname: str | None = None
    email: str | None = None
    name: str
    phone: str
    gender: str
    age: int
    residence: str
    form_version: int
    agreed_at: datetime
    expires_at: datetime
    created_at: datetime


# --- 공지사항 -------------------------------------------------------------


# 공지 버튼의 앱 화면 연결 접두사. 값(app:running-week 등)은 개발자가 DB에 직접 넣는다.
NOTICE_APP_LINK_PREFIX = "app:"


class NoticeCreate(BaseModel):
    """공지 작성. 노출 기간은 생략 가능하며 null은 '제한 없음'이다."""

    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    # 상세 아래 버튼. 외부 주소(http/https)거나, 개발자가 넣어 둔 앱 화면(app:…)을 그대로
    # 돌려보낸 값. 앱 화면 값을 새로 만들거나 바꾸는 건 라우터가 막는다(admin/notices).
    link_url: str | None = Field(default=None, max_length=500)
    link_label: str | None = Field(default=None, max_length=40)
    # 앱 실행 시 팝업으로 노출
    show_on_launch: bool = False

    @field_validator("link_url", "link_label", mode="before")
    @classmethod
    def _blank_to_none(cls, value):
        if isinstance(value, str):
            value = value.strip()
        return value or None

    @field_validator("link_url")
    @classmethod
    def _check_link(cls, value: str | None) -> str | None:
        if value is None or value.startswith(("http://", "https://", NOTICE_APP_LINK_PREFIX)):
            return value
        raise ValueError("링크는 http:// 또는 https://로 시작해야 해요.")

    @model_validator(mode="after")
    def _check_period(self):
        # 종료가 시작보다 빠르면 아무 때도 노출되지 않는 죽은 공지가 된다 — 미리 막는다.
        if self.starts_at and self.ends_at and self.ends_at < self.starts_at:
            raise ValueError("노출 종료가 시작보다 빠를 수 없어요.")
        return self


class NoticeUpdate(NoticeCreate):
    """공지 수정(PATCH /admin/notices/{id}). 작성과 같은 필드로 전체를 교체한다."""


class NoticeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    body: str
    # 있으면 앱이 홈 상단 배너로도 그린다. 이미지는 전용 엔드포인트로 올린다.
    image_url: str | None
    link_url: str | None = None
    link_label: str | None = None
    show_on_launch: bool = False
    sort_order: int = 0
    starts_at: datetime | None
    ends_at: datetime | None
    created_at: datetime


class NoticeOrder(BaseModel):
    """공지 순서 저장(PUT /admin/notices/order). 공지 전부의 id를 보여줄 순서대로."""

    ids: list[uuid.UUID]


# --- 이벤트 ----------------------------------------------------------------


class EventCreate(BaseModel):
    """이벤트 작성. 이미지는 전용 엔드포인트로 올린다. 기간 null은 '제한 없음'이다."""

    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_active: bool = True
    visibility: Visibility = "admin"
    # 순서는 여기서 받지 않는다 — PUT /admin/events/order로만 바꾼다. 옛 운영툴이
    # sort_order를 같이 보내도 무시된다(정의되지 않은 필드).

    @model_validator(mode="after")
    def _check_period(self):
        if self.starts_at and self.ends_at and self.ends_at < self.starts_at:
            raise ValueError("노출 종료가 시작보다 빠를 수 없어요.")
        return self


class EventUpdate(EventCreate):
    """이벤트 수정(PATCH /admin/events/{id}). 작성과 같은 필드로 전체를 교체한다."""


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    body: str
    image_url: str | None
    starts_at: datetime | None
    ends_at: datetime | None
    created_at: datetime


class EventListItemOut(EventOut):
    """앱 이벤트 목록 한 줄. ended면 앱은 회색으로 그리고 상세를 열지 않는다(#148)."""

    ended: bool = False


class AdminEventOut(EventOut):
    is_active: bool
    visibility: Visibility
    sort_order: int
    updated_at: datetime


class EventOrder(BaseModel):
    """이벤트 순서 저장(PUT /admin/events/order). 이벤트 전부의 id를 보여줄 순서대로."""

    ids: list[uuid.UUID]


class EventViewCount(BaseModel):
    """이벤트 하나의 상세 조회 수(GET /admin/events/views). 앱의 event_detail_open 로그를 센다."""

    event_id: uuid.UUID
    # 상세를 연 횟수(같은 사람이 여러 번 열면 그만큼).
    views: int
    # 상세를 연 사람 수(로그인 사용자 기준, 중복 제외).
    viewers: int


# --- 커뮤니티 배너 ----------------------------------------------------------

# 커뮤니티 배너 링크로 고를 수 있는 앱 화면. 앱(app_shell.dart)이 아는 값만 받는다.
# 챌린지런은 id가 붙는다: app:challenge-run/{uuid}.
COMMUNITY_BANNER_APP_LINKS = (
    "app:community",
    "app:running-week",
    "app:running",
    "app:stamps",
    "app:coupons",
    "app:notifications",
    "app:profile",
)
CHALLENGE_RUN_APP_LINK_PREFIX = "app:challenge-run/"


def _check_banner_link(value: str | None) -> str | None:
    if value is None or value.startswith(("http://", "https://")):
        return value
    if value in COMMUNITY_BANNER_APP_LINKS:
        return value
    if value.startswith(CHALLENGE_RUN_APP_LINK_PREFIX):
        try:
            uuid.UUID(value.removeprefix(CHALLENGE_RUN_APP_LINK_PREFIX))
        except ValueError:
            raise ValueError("챌린지런 링크가 올바르지 않아요.") from None
        return value
    raise ValueError("링크는 https:// 주소나 앱 화면이어야 해요.")


class CommunityBannerCreate(BaseModel):
    """커뮤니티 배너 작성. 이미지는 전용 엔드포인트로 올린다. 기간 null은 '제한 없음'이다."""

    title: str = Field(min_length=1, max_length=200)
    link_url: str | None = Field(default=None, max_length=500)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_active: bool = True
    visibility: Visibility = "admin"

    @field_validator("link_url", mode="before")
    @classmethod
    def _blank_to_none(cls, value):
        if isinstance(value, str):
            value = value.strip()
        return value or None

    @field_validator("link_url")
    @classmethod
    def _check_link(cls, value: str | None) -> str | None:
        return _check_banner_link(value)

    @model_validator(mode="after")
    def _check_period(self):
        if self.starts_at and self.ends_at and self.ends_at < self.starts_at:
            raise ValueError("노출 종료가 시작보다 빠를 수 없어요.")
        return self


class CommunityBannerUpdate(CommunityBannerCreate):
    """수정(PATCH /admin/community-banners/{id}). 작성과 같은 필드로 전체를 교체한다."""


class CommunityBannerOut(BaseModel):
    """앱용. 노출 중이고 이미지가 있는 배너만 내려간다."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    image_url: str
    link_url: str | None


class AdminCommunityBannerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    image_url: str | None
    link_url: str | None
    starts_at: datetime | None
    ends_at: datetime | None
    is_active: bool
    visibility: Visibility
    sort_order: int
    created_at: datetime
    updated_at: datetime


class CommunityBannerOrder(BaseModel):
    """배너 순서 저장(PUT /admin/community-banners/order). 배너 전부의 id를 보여줄 순서대로."""

    ids: list[uuid.UUID]


# --- 챌린지런 ---------------------------------------------------------------


class FormConsentOut(BaseModel):
    key: str
    version: int
    title: str
    text: str
    required: bool


class FormOut(BaseModel):
    """공용 신청 폼 정보(app.forms.FormSpec.to_out). 앱은 fields 순서대로 입력 칸을 그린다."""

    fields: list[str]
    # 직접 만든 질문 키 → 라벨. 기본 항목 라벨은 앱에 있다.
    labels: dict[str, str] = {}
    # 선택지를 서버가 정하는 항목만(region: [{name: 시·도, children: [시·군…]}]).
    options: dict[str, object] = {}
    consents: list[FormConsentOut]


class ChallengeFormCustomField(BaseModel):
    """운영자가 직접 만든 질문(자유 입력, 필수)."""

    key: str = Field(pattern=r"^custom_[0-9]{1,3}$")
    label: str = Field(min_length=1, max_length=40)


class ChallengeFormConfig(BaseModel):
    """챌린지 신청 폼 항목(challenge_runs.form). fields는 그릴 순서이고 기본 항목 키와
    custom의 키를 섞어 쓴다. 동의 문구는 공용이라 여기 없다."""

    fields: list[str] = Field(min_length=1, max_length=20)
    custom: list[ChallengeFormCustomField] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def _known_keys(self):
        from app.forms import CHALLENGE_RUN_CHOICES

        custom_keys = {c.key for c in self.custom}
        unknown = [
            k for k in self.fields if k not in CHALLENGE_RUN_CHOICES and k not in custom_keys
        ]
        if unknown:
            raise ValueError(f"알 수 없는 신청 폼 항목: {unknown}")
        if len(set(self.fields)) != len(self.fields):
            raise ValueError("신청 폼 항목이 겹쳐요.")
        return self


class ChallengeGoal(BaseModel):
    """달성 목표 하나. 범위 안에서 스탬프 count개를 모으면 달성(사람·회차당 한 번)하고 보상을 준다.

    reward_type none은 응모처럼 보상 없이 기록만 남긴다(추첨은 운영툴 CSV로).
    """

    # 운영툴·CSV에서 부르는 이름(예: "주간 응모").
    label: str = Field(min_length=1, max_length=50)
    # period: 회차마다(회차가 없으면 기간 전체), total: 챌린지 전체.
    scope: Literal["period", "total"]
    count: int = Field(ge=1, le=100)
    reward_type: Literal["none", "stamp", "coupon"] = "none"
    stamp_definition_id: uuid.UUID | None = None
    coupon_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _reward_target(self):
        if self.reward_type == "stamp" and self.stamp_definition_id is None:
            raise ValueError("보상 스탬프를 골라 주세요.")
        if self.reward_type == "coupon" and self.coupon_id is None:
            raise ValueError("보상 쿠폰을 골라 주세요.")
        return self


class ChallengeRules(BaseModel):
    """챌린지런 규칙(challenge_runs.rules). 운영툴에서 값만 바꿔 다른 포맷의 챌린지를 연다.

    - distance: 1회 min_distance_m 이상 달린 기록을 사용자가 직접 인증(앱 기록·가민·순토 링크)
    - course: course_ids 코스를 완주하면 자동 발급, 코스마다 1개
    제한(per_day·per_week)과 회차(period_days)는 비우면 없다. 옛 행(type 없음)은 거리형이다.
    """

    type: Literal["distance", "course"] = "distance"
    # 거리형: 한 번에 달린 거리(이어달리기로 합친 기록은 합친 거리).
    min_distance_m: int | None = Field(default=5000, ge=1, le=100_000)
    # 코스형: 지정 코스.
    course_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)
    # 하루(KST, 러닝 시작일 기준) 최대 개수. None이면 제한 없음.
    per_day: int | None = Field(default=1, ge=1, le=10)
    # 회차 최대 개수(회차가 없으면 기간 전체). None이면 제한 없음. 이름은 옛 행 호환으로 둔다.
    per_week: int | None = Field(default=3, ge=1, le=100)
    # 회차 길이. starts_at부터 이 날수씩 자른다. None이면 회차 없이 기간 전체가 하나.
    period_days: int | None = Field(default=7, ge=1, le=31)
    goals: list[ChallengeGoal] = Field(default_factory=list, max_length=10)
    # 진행판 칸에 찍을 도장 그림. 비면 앱 기본 도장.
    stamp_image_url: str | None = Field(default=None, max_length=500)
    # 진행판 배경 그림(회차 줄·빈 칸이 그려진 디자인). 비면 앱이 진행판을 직접 그린다.
    board_image_url: str | None = Field(default=None, max_length=500)
    # 배경 그림 위 칸 자리. 그림이 있을 때만 쓴다.
    board_layout: "ChallengeBoardLayout | None" = None

    @model_validator(mode="after")
    def _type_fields(self):
        if self.type == "distance" and self.min_distance_m is None:
            raise ValueError("거리형은 인증 거리를 정해야 해요.")
        if self.type == "course" and not self.course_ids:
            raise ValueError("코스형은 코스를 하나 이상 골라야 해요.")
        return self


class ChallengeBoardLayout(BaseModel):
    """진행판 그림 위 도장 자리. 좌표는 그림 가로·세로에 대한 비율(0~1), 칸 중심이다.
    rows는 회차 순, columns는 칸 순이다. 기본값은 NESCL 진행판 그림(1349x1354)을 잰 값."""

    # 가로 ÷ 세로.
    aspect: float = Field(default=1349 / 1354, gt=0, le=5)
    columns: list[float] = Field(default=[0.447, 0.6316, 0.8169], min_length=1, max_length=10)
    rows: list[float] = Field(
        default=[0.1514, 0.3778, 0.6082, 0.8372], min_length=1, max_length=12
    )
    # 도장 지름(그림 가로 대비).
    stamp_size: float = Field(default=0.135, gt=0, le=1)

    @field_validator("columns", "rows")
    @classmethod
    def _in_unit(cls, values: list[float]) -> list[float]:
        if any(not 0 <= v <= 1 for v in values):
            raise ValueError("칸 좌표는 0~1 사이 비율이어야 해요.")
        return values


ChallengeRules.model_rebuild()


class ChallengeStampOut(BaseModel):
    id: uuid.UUID
    run_date: date
    distance_meters: float
    # 'app' | 'garmin' | 'suunto'
    source: str


class ChallengeWeekOut(BaseModel):
    index: int
    starts_at: datetime
    # 다음 회차 시작(배타). 앱은 하루 빼서 마지막 날로 보여준다.
    ends_at: datetime
    # 'past' | 'current' | 'upcoming'
    state: str
    stamps: list[ChallengeStampOut]
    # 이 회차 스탬프를 다 모았는지(= 응모).
    completed: bool


class ChallengeBoardOut(BaseModel):
    """진행판. 앱은 판정하지 않고 이걸 그대로 그린다(app.challenge_stamps)."""

    # 운영자의 오픈 전 미리보기(회차가 지금부터로 당겨져 있다). 여기서 받은 스탬프는 집계에 안 잡힌다.
    preview: bool
    # periods: 회차 × 칸, slots: 기간 전체 N칸, courses: 지정 코스 목록.
    kind: Literal["periods", "slots", "courses"] = "periods"
    # manual: 사용자가 '러닝 인증하기'로 올린다(거리형), auto: 코스 완주 때 자동(코스형).
    certify: Literal["manual", "auto"] = "manual"
    # 코스형이면 0.
    min_distance_m: int
    # 회차마다 그릴 칸 수.
    per_week: int
    # slots일 때 전체 칸 수. 없으면 받은 만큼만 그린다.
    slot_count: int | None = None
    courses: list["ChallengeCourseOut"] = Field(default_factory=list)
    stamp_image_url: str | None
    # 있으면 앱은 이 그림을 깔고 board_layout 자리에 도장만 찍는다.
    board_image_url: str | None = None
    board_layout: ChallengeBoardLayout | None = None
    weeks: list[ChallengeWeekOut]
    # '러닝 인증하기'를 눌러도 되는가(신청했고, 지금 회차가 있고, 아직 다 안 모았다).
    can_certify: bool


class ChallengeCourseOut(BaseModel):
    """코스형 진행판의 코스 한 줄."""

    id: uuid.UUID
    name: str
    completed: bool
    run_date: date | None = None


ChallengeBoardOut.model_rebuild()


class CertifiableRunOut(BaseModel):
    """이번 회차에 인증할 수 있는 앱 기록 후보. 못 하면 reason에 이유."""

    id: uuid.UUID
    course_name: str | None
    started_at: datetime
    distance_meters: float
    duration_sec: int
    certifiable: bool
    reason: str | None


class ChallengeCertificationCreate(BaseModel):
    """러닝 인증. 앱 기록(run_id)이나 가민·순토 공개 활동 링크(url) 중 하나."""

    run_id: uuid.UUID | None = None
    url: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _one_of(self):
        if (self.run_id is None) == (not (self.url or "").strip()):
            raise ValueError("앱 기록이나 활동 링크 중 하나를 골라 주세요.")
        return self


class ChallengeRunOut(BaseModel):
    """앱용. purchase_url은 신청한 사람에게만 채워진다."""

    id: uuid.UUID
    title: str
    description: str | None
    apply_starts_at: datetime
    # 신청 마감. 비면 ends_at까지 받는다.
    apply_ends_at: datetime | None
    starts_at: datetime
    ends_at: datetime
    applied: bool
    # 지금 신청을 받는 중인가(신청 기간 안). 앱은 아니면 신청 버튼 대신 마감 안내를 그린다.
    can_apply: bool
    purchase_url: str | None
    form: FormOut
    # 러닝 인증 진행판. 신청만 받는 챌린지거나 오픈 전(운영자 제외)이면 None.
    board: ChallengeBoardOut | None = None


class ApplicationCreate(BaseModel):
    """공용 신청 폼 제출. answers는 폼 항목 키 → 값, agreements는 동의 키 → 앱이 보여준 버전.

    값 검증은 기능의 폼 정의(app.forms)로 라우터가 한다 — 폼마다 항목이 달라서다.
    """

    answers: dict[str, object]
    agreements: dict[str, int]


class ChallengeRunCreate(BaseModel):
    """운영툴 등록·수정. 신청 기간은 apply_starts_at부터 apply_ends_at(비면 ends_at)까지,
    진행 기간은 starts_at부터 ends_at까지다."""

    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    purchase_url: str | None = Field(default=None, max_length=500)
    apply_starts_at: AwareDatetime
    apply_ends_at: AwareDatetime | None = None
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    is_active: bool = True
    visibility: Visibility = "admin"
    # 비면 신청만 받는 챌린지(러닝 인증 없음).
    rules: ChallengeRules | None = None
    # 신청 폼 항목. 비면 기본 항목(이름·연락처·성별·나이·지역).
    form: ChallengeFormConfig | None = None

    @field_validator("description", "purchase_url", mode="before")
    @classmethod
    def _blank_to_none(cls, value):
        if isinstance(value, str):
            value = value.strip()
        return value or None

    @field_validator("purchase_url")
    @classmethod
    def _check_url(cls, value: str | None) -> str | None:
        if value is None or value.startswith(("http://", "https://")):
            return value
        raise ValueError("구매 링크는 http:// 또는 https://로 시작해야 해요.")

    @model_validator(mode="after")
    def _check_period(self):
        if self.starts_at < self.apply_starts_at:
            raise ValueError("챌린지 시작이 신청 시작보다 빠를 수 없어요.")
        if self.ends_at <= self.starts_at:
            raise ValueError("챌린지 종료는 시작보다 늦어야 해요.")
        if self.apply_ends_at is not None:
            if self.apply_ends_at <= self.apply_starts_at:
                raise ValueError("신청 마감은 신청 시작보다 늦어야 해요.")
            if self.apply_ends_at > self.ends_at:
                raise ValueError("신청 마감이 챌린지 종료보다 늦을 수 없어요.")
        return self


class ChallengeRunUpdate(ChallengeRunCreate):
    """수정(PATCH /admin/challenge-runs/{id}). 작성과 같은 필드로 전체를 교체한다."""


class AdminChallengeRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str | None
    purchase_url: str | None
    apply_starts_at: datetime
    apply_ends_at: datetime | None
    starts_at: datetime
    ends_at: datetime
    is_active: bool
    visibility: Visibility
    rules: ChallengeRules | None = None
    form: ChallengeFormConfig | None = None
    application_count: int = 0
    created_at: datetime
    updated_at: datetime


class AdminChallengeStampOut(BaseModel):
    """운영툴 스탬프 목록 한 줄."""

    id: uuid.UUID
    user_id: str
    nickname: str | None
    email: str | None
    source: str
    run_id: uuid.UUID | None
    url: str | None
    run_started_at: datetime
    run_date: date
    period_starts_at: datetime
    # 실제 회차 번호(1부터). 운영자의 오픈 전 미리보기 스탬프면 None.
    week: int | None
    distance_meters: float
    # 코스형이면 완주한 코스 이름.
    course_name: str | None = None
    created_at: datetime


class AdminChallengeParticipantOut(BaseModel):
    """참가자 한 명의 진행 현황. 순위는 스탬프 수 → 인증 거리 합 순(운영툴 전용)."""

    rank: int
    user_id: str
    nickname: str | None
    email: str | None
    applied_at: datetime
    stamp_count: int
    distance_meters: float
    # 회차별 스탬프 수(회차 순). 회차가 없으면 한 칸.
    period_counts: list[int]
    # 달성한 목표 이름들(회차 목표는 "주간 응모 1회차"처럼).
    goals: list[str]
    last_stamp_at: datetime | None


class AdminApplicationOut(BaseModel):
    """신청자 한 명. 앱 계정의 닉네임·이메일을 같이 준다(탈퇴했으면 None)."""

    id: uuid.UUID
    user_id: str
    nickname: str | None
    email: str | None
    answers: dict
    agreements: dict
    expires_at: datetime
    created_at: datetime


class AdminApplicationListOut(BaseModel):
    """신청자 목록. form으로 answers의 항목 순서를 알 수 있다(CSV 열 순서)."""

    form: FormOut
    applications: list[AdminApplicationOut]


# --- 회원 (운영자 조회) ---------------------------------------------------
# 운영 웹이 가입 회원을 조회한다. 조회 전용 — 상태/제재/러닝은 범위 밖.
# "완주 코스 = 획득 스탬프"다(스탬프는 코스 완주로만, 유저·코스당 1개 발급).


class CompletedCourseOut(BaseModel):
    """상세에서 보여줄 완주 코스 하나(=획득 스탬프 하나)."""

    course_id: uuid.UUID
    name: str
    acquired_at: datetime


class UserSummaryOut(BaseModel):
    """회원 목록의 한 행. 내부 식별자(kakao_id 등) 원본은 담지 않고 가입 provider
    종류만 파생해 준다."""

    id: uuid.UUID
    nickname: str | None
    # 가입에 쓰인 소셜 provider. 보통 하나: ["kakao"] / ["apple"] / ["google"].
    providers: list[str]
    email: str | None
    # 최근 행동 로그에 찍힌 기기 종류('ios'/'android'). 로그가 없으면 None.
    platform: str | None
    # 최근 app_open·login 로그의 기기 모델. 없으면 None.
    device: str | None
    created_at: datetime
    last_login_at: datetime | None
    # 완주 코스 수 = 획득 스탬프 수.
    completed_count: int
    # 알림 수신 상태: authorized | denied | not_determined | none(등록된 기기 없음).
    notification: str = "none"


class UserDetailOut(BaseModel):
    """회원 상세 — 기본정보 + 완주(스탬프) 코스 목록."""

    id: uuid.UUID
    nickname: str | None
    providers: list[str]
    email: str | None
    platform: str | None
    device: str | None
    profile_image_url: str | None
    created_at: datetime
    last_login_at: datetime | None
    completed_count: int
    completed_courses: list[CompletedCourseOut]


class UserListOut(BaseModel):
    """회원 목록 응답. total은 필터 적용된 전체 개수(offset 페이지네이션 UI용)."""

    total: int
    items: list[UserSummaryOut]


# --- 러닝 기록 (운영자 조회) ---------------------------------------------


class AdminRunOut(BaseModel):
    """러닝 기록 한 행 — 누가 어느 코스를 얼마나 뛰었나. 경로(path)는 무거워 싣지 않는다."""

    id: uuid.UUID
    user_id: str
    nickname: str | None  # 탈퇴/미설정이면 None
    email: str | None
    course_id: uuid.UUID | None  # 코스 없이 뛴 러닝(자유 러닝)이면 None
    course_name: str | None
    distance_km: float
    duration_sec: int
    started_at: datetime
    ended_at: datetime
    # completed 완주 / pending 검증 중 / incomplete 미완주 / none 코스 없이 뛴 러닝
    completion: str
    match_rate: float | None  # 코스 경로 일치율 0~1. 검증 전이거나 코스 없이 뛰었으면 None
    # 달리던 중 앱이 죽어 다음 실행 때 복구됐는지(run_recover 로그로 판정). 이어달리기는
    # 한 구간이라도 그랬으면 True. 정지를 누른 뒤 죽은 것은 뺀다.
    app_killed: bool = False
    # 그 러닝을 하던 앱(행동 로그에서 읽음). 행동 로그가 없던 옛 기록은 None
    platform: str | None = None
    app_version: str | None = None
    # 이어달리기로 나눠 뛴 구간(처음 뛴 것부터). 한 번에 뛴 기록이면 빈 리스트.
    segments: list["AdminRunSegmentOut"] = []


class AdminRunSegmentOut(BaseModel):
    started_at: datetime
    distance_km: float
    duration_sec: int
    app_killed: bool = False  # 이 구간을 달리던 중 앱이 죽었는지


class AdminRunListOut(BaseModel):
    """total은 기간 필터 전체 건수(페이지 UI용)."""

    total: int
    items: list[AdminRunOut]


# --- 이용 통계 (운영자) ---------------------------------------------------
# 완주·찜·이용자·회원·조회수를 집계한다. registered/active는 탈퇴자 제외(현재),
# 누적 활동·코스 지표는 탈퇴자 포함(역사적 누적).


# --- 쿠폰 (운영자 + 앱) ----------------------------------------------------
# 템플릿(coupons) + 발급 인스턴스(user_coupons). 템플릿 행은 코드가 심고 운영툴은 수정만
# 한다. 발급분은 템플릿을 라이브 참조(수정 즉시 반영). 상태는 used_at(사용) ·
# expired_at(만료, 서버가 알아챈 시점에 저장) · valid_until(아직 저장 전인 만료)로 계산한다.

CouponStatus = Literal["available", "used", "expired", "revoked"]
CouponTriggerType = Literal["manual", "course_complete", "bingo_complete", "bingo_lines"]
# partner_pin: 앱에서 업체 번호 입력. kakao_channel: 카카오톡 채널 문의 후 운영자가 지급완료 처리.
CouponRedeemType = Literal["partner_pin", "kakao_channel"]
CouponDrawResult = Literal["won", "lost", "sold_out"]


class CouponUpdate(BaseModel):
    """쿠폰 수정(PATCH). 지급 조건·사용 방식은 못 바꾼다 — 이름·혜택·설명·유효기간·확률·수량·
    사용 업체·켜고 끄기."""

    name: str = Field(min_length=1, max_length=200)
    benefit: str = Field(min_length=1, max_length=500)
    description: str | None = None
    valid_until: datetime | None = None
    is_active: bool = False
    # 조건을 채웠을 때 지급될 확률(%). 100이면 확정.
    win_rate_percent: int = Field(default=100, ge=0, le=100)
    # 총 발급 수량. None이면 무제한. 이미 발급된 수보다 작게 줄여도 기존 발급은 그대로다.
    stock: int | None = Field(default=None, ge=0)
    # 쓸 수 있는 업체. 비우면 모든 업체.
    partner_ids: list[uuid.UUID] = Field(default_factory=list)


class CouponOut(BaseModel):
    """운영자 쿠폰 목록/상세. 발급/사용 수를 함께 준다."""

    id: uuid.UUID
    name: str
    description: str | None
    benefit: str
    valid_until: datetime | None
    trigger_type: CouponTriggerType
    # bingo_lines의 기준 줄 수. 다른 조건은 None.
    lines: int | None = None
    redeem_type: CouponRedeemType = "partner_pin"
    win_rate_percent: int = 100
    stock: int | None = None
    is_active: bool
    partner_ids: list[uuid.UUID]
    created_at: datetime
    issued_count: int
    used_count: int


class IssueRequest(BaseModel):
    """대량 지급. 존재하는(비탈퇴) 회원에게만 발급된다."""

    user_ids: list[uuid.UUID] = Field(min_length=1)


class IssueResult(BaseModel):
    issued: int


class StampIssueResult(BaseModel):
    """스탬프 수동 지급 결과. skipped는 이미 갖고 있어 건너뛴 회원 수."""

    issued: int
    skipped: int


class UserStampOut(BaseModel):
    """회원이 보유한 스탬프 한 개."""

    id: uuid.UUID
    stamp_definition_id: uuid.UUID
    name: str
    display_image_url: str | None
    acquired_at: datetime
    # 달린 기록으로 받았으면 True, 운영자 지급 등 러닝 없이 받았으면 False
    from_run: bool


class AdminRevokeRequest(BaseModel):
    """스탬프·쿠폰 회수. 사유는 운영 처리 이력에 남는다."""

    reason: str = Field(min_length=1, max_length=200)

    @field_validator("reason")
    @classmethod
    def _strip_reason(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("사유를 입력해 주세요.")
        return value


class AdminActionOut(BaseModel):
    """운영 처리 이력 한 줄."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    admin_username: str
    action: str
    target_type: str
    target_id: str | None
    detail: dict


class IssuedCouponOut(BaseModel):
    """발급 현황 한 행 — 누구에게 발급됐고 어디서 썼는지."""

    id: uuid.UUID  # user_coupon id
    code: str
    user_id: uuid.UUID
    nickname: str | None  # 탈퇴/미설정이면 null
    issued_at: datetime
    used_at: datetime | None
    used_partner_name: str | None  # 업체가 지워졌거나 미사용이면 null
    status: CouponStatus


class IssuedListOut(BaseModel):
    total: int
    items: list[IssuedCouponOut]


class RewardFulfillmentOut(BaseModel):
    """운영툴 경품 지급 처리 한 행 — kakao_channel 쿠폰의 발급분."""

    id: uuid.UUID  # user_coupon id
    code: str
    user_id: uuid.UUID
    nickname: str | None
    coupon_id: uuid.UUID
    coupon_name: str
    benefit: str
    lines: int | None
    issued_at: datetime
    used_at: datetime | None
    valid_until: datetime | None
    status: CouponStatus


class RewardFulfillmentListOut(BaseModel):
    total: int
    items: list[RewardFulfillmentOut]


class CouponDrawOut(BaseModel):
    """추첨 기록 한 행. 문의 대응용(왜 안 받았나)."""

    id: uuid.UUID
    coupon_id: uuid.UUID
    coupon_name: str
    user_id: uuid.UUID
    nickname: str | None
    grant_key: str
    result: CouponDrawResult
    code: str | None  # 당첨이면 발급된 쿠폰 코드
    drawn_at: datetime


class CouponDrawListOut(BaseModel):
    total: int
    items: list[CouponDrawOut]


class UserCouponRowOut(BaseModel):
    """회원 상세 쿠폰 섹션의 한 장. 템플릿 이름·혜택은 라이브 참조."""

    id: uuid.UUID  # user_coupon id
    code: str
    coupon_id: uuid.UUID
    coupon_name: str
    benefit: str
    redeem_type: CouponRedeemType
    # 자동 발급 출처("course:…", "bingo:…", "bingo_lines:…"). 운영자 수동 지급은 None.
    grant_key: str | None
    issued_at: datetime
    used_at: datetime | None
    valid_until: datetime | None
    used_partner_name: str | None
    status: CouponStatus
    revoked_at: datetime | None = None
    revoked_reason: str | None = None


class UserCouponDrawOut(BaseModel):
    """회원 상세 추첨 이력 한 행."""

    id: uuid.UUID
    coupon_id: uuid.UUID
    coupon_name: str
    grant_key: str
    result: CouponDrawResult
    code: str | None
    drawn_at: datetime


class UserCouponsOut(BaseModel):
    """회원 상세 쿠폰 섹션 — 보유(사용가능·만료) / 사용 이력 / 추첨 이력."""

    held: list[UserCouponRowOut]
    used: list[UserCouponRowOut]
    draws: list[UserCouponDrawOut]


class MyCouponOut(BaseModel):
    """앱: 내 쿠폰 한 장. 혜택·유효기간은 템플릿을 라이브 참조."""

    id: uuid.UUID  # user_coupon id
    # 운영자에게 알려 주는 식별 코드. kakao_channel 수령 화면에 보인다.
    code: str
    name: str
    description: str | None
    benefit: str
    issued_at: datetime
    used_at: datetime | None
    valid_until: datetime | None
    status: CouponStatus
    redeem_type: CouponRedeemType = "partner_pin"
    # 쓸 수 있는 업체 id. None이면 모든 업체.
    partner_ids: list[uuid.UUID] | None
    used_partner_name: str | None


class CouponUseRequest(BaseModel):
    """쿠폰 사용. 업체 직원이 입력한 업체 고유 번호(Partner.coupon_pin)를 보낸다."""

    pin: str = Field(pattern=r"^\d{4}$")


class UserLogIn(BaseModel):
    """앱이 보내는 행동 로그 한 건. log_name은 app/user_log.LOG_NAMES 안이어야 한다."""

    log_name: Annotated[str, Field(max_length=50)]
    detail: dict = Field(default_factory=dict)
    session_id: Annotated[str, Field(max_length=36)] | None = None
    platform: Literal["android", "ios"] | None = None
    app_version: Annotated[str, Field(max_length=20)] | None = None
    # 발생 시각(기기 시계, UTC 오프셋 포함). 옛 앱은 보내지 않는다.
    user_time: AwareDatetime | None = None


class UserLogBatchIn(BaseModel):
    """앱이 몇 초 모았다가 한 번에 보내는 묶음. 빈 묶음은 받지 않는다."""

    logs: Annotated[list[UserLogIn], Field(min_length=1, max_length=100)]


class MetricInfoOut(BaseModel):
    """지표 목록의 한 항목. group은 드롭다운 묶음, group_bys는 지원하는 쪼개기 차원."""

    name: str
    label: str
    group: str
    group_bys: list[str]


class MetricPointOut(BaseModel):
    """지표 값 한 점. key는 group_by에 따라 null(합계)/날짜/코스 id, name은 코스명."""

    key: str | None
    name: str | None
    count: int


class RetentionCohortOut(BaseModel):
    """가입 주 하나의 재방문. returned는 {"1": n, "7": n, "30": n}, 아직 못 재는 칸은 None."""

    week_start: date
    signups: int
    returned: dict[str, int | None]


class ScreenStatOut(BaseModel):
    """화면 하나의 조회·체류. 체류시간을 잴 수 있는 조회가 없으면 avg/median은 None."""

    screen: str
    views: int
    users: int  # 로그인한 고유 사용자
    avg_sec: float | None
    median_sec: float | None
    total_sec: int


class UserLogOut(BaseModel):
    id: uuid.UUID
    log_name: str
    user_id: str | None
    nickname: str | None
    session_id: str | None
    detail: dict
    platform: str | None
    app_version: str | None
    created_at: datetime
    user_time: datetime | None


class LogNameOut(BaseModel):
    name: str
    label: str
    group: str


class UserLogListOut(BaseModel):
    """원본 로그 페이지. next_cursor가 null이면 마지막 페이지."""

    items: list[UserLogOut]
    next_cursor: str | None


# --- 크래시 리포트 -----------------------------------------------------------

CrashKind = Literal[
    "android_crash", "android_native", "android_anr", "ios_crash", "ios_hang", "dart_error"
]


class CrashReportIn(BaseModel):
    """POST /crash-reports의 meta(JSON 문자열). 덤프 파일은 따로 온다(multipart)."""

    # 앱이 만든 id. 재시도해도 같은 값이라 한 건만 남는다.
    id: uuid.UUID
    kind: CrashKind
    occurred_at: datetime
    # 크래시 난 프로세스의 버전. 다음 실행(업데이트 후일 수 있음)에 올리므로 헤더 대신 이 값을 쓴다.
    # 키가 있는데 null이면 '모름'. 키가 없으면 이 필드 이전 앱이라 헤더로 채운다.
    app_version: str | None = None
    # 앱이 아는 한 줄 요약·스택(Kotlin 크래시, Dart 오류). 덤프에서 뽑은 값이 있으면 그쪽이 우선.
    summary: str | None = None
    stack: str | None = None
    device: str | None = None
    os_version: str | None = None
    context: dict = Field(default_factory=dict)


# --- 알림 ----------------------------------------------------------------


class DeviceRegister(BaseModel):
    """앱이 로그인 뒤·토큰 갱신·권한 변경 때마다 보낸다."""

    token: str = Field(min_length=1, max_length=500)
    platform: Literal["android", "ios"]
    # OS 알림 권한. iOS provisional은 앱이 authorized로 보낸다.
    permission: Literal["authorized", "denied", "not_determined"]
    app_version: str | None = Field(default=None, max_length=20)


class DeviceUnregister(BaseModel):
    token: str = Field(min_length=1, max_length=500)


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    type: str
    title: str
    body: str
    link_url: str | None
    read_at: datetime | None
    created_at: datetime


class UnreadCountOut(BaseModel):
    count: int


class NotificationAudience(BaseModel):
    """발송 대상. all=탈퇴 안 한 전체, authorized=알림 권한을 허용한 기기가 있는 회원, users=고른 회원."""

    kind: Literal["all", "authorized", "users"]
    user_ids: list[uuid.UUID] = Field(default_factory=list, max_length=1000)

    @model_validator(mode="after")
    def _users_need_ids(self):
        if self.kind == "users" and not self.user_ids:
            raise ValueError("받을 회원을 한 명 이상 골라 주세요.")
        if self.kind != "users":
            self.user_ids = []
        return self

    def stored(self) -> dict:
        if self.kind == "users":
            return {"kind": "users", "user_ids": [str(u) for u in self.user_ids]}
        return {"kind": self.kind}


class AdminNotificationSendCreate(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    body: str = Field(min_length=1, max_length=1000)
    # `app:<화면 키>`(app/notification_types.py SCREENS). 없으면 홈.
    link_url: str | None = Field(default=None, max_length=500, validate_default=True)
    audience: NotificationAudience
    # null이면 즉시. 틱이 30분마다라 예약은 그 간격으로 나간다.
    scheduled_at: datetime | None = None

    @field_validator("title", "body")
    @classmethod
    def _strip(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("내용을 입력해 주세요.")
        return value

    @field_validator("link_url", mode="before")
    @classmethod
    def _blank_link(cls, value):
        return (value or "").strip() or None

    @field_validator("link_url")
    @classmethod
    def _known_screen(cls, value: str | None) -> str:
        """운영툴은 앱 화면만 고른다. 비우면 홈."""
        from app.notification_types import APP_LINK_PREFIX, HOME_SCREEN, SCREENS

        if value is None:
            return APP_LINK_PREFIX + HOME_SCREEN
        if value.removeprefix(APP_LINK_PREFIX) in SCREENS and value.startswith(APP_LINK_PREFIX):
            return value
        raise ValueError("이동할 화면을 목록에서 골라 주세요.")


class AdminNotificationSendOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    type: str
    title: str
    body: str
    link_url: str | None
    audience: dict
    # scheduled | sending | done | canceled
    status: str
    scheduled_at: datetime | None
    target_count: int
    sent_count: int
    failed_count: int
    no_device_count: int
    # 기기는 있는데 알림 권한을 안 켠 회원 수.
    no_permission_count: int
    # 아직 안 보낸 수(대기+발송 중). done이면 0.
    pending_count: int = 0
    # 상세 조회에서만 센다. 목록에서는 None.
    read_count: int | None = None
    admin_username: str | None
    created_at: datetime
    finished_at: datetime | None


class AdminNotificationSendListOut(BaseModel):
    total: int
    items: list[AdminNotificationSendOut]


class AdminNotificationDispatchOut(BaseModel):
    """한 묶음을 보낸 결과. processed가 0이면 지금 보낼 게 없다(재시도 대기 중이거나 끝)."""

    processed: int
    send: AdminNotificationSendOut


class AdminNotificationOut(BaseModel):
    """회원 한 명이 받은 알림 — 발송 명단의 한 행이자 전체 기록의 한 행."""

    id: uuid.UUID
    send_id: uuid.UUID | None
    user_id: str
    nickname: str | None
    email: str | None
    type: str
    title: str
    body: str
    # pending | sending | sent | failed | no_permission | no_device | skipped
    push_status: str
    push_error: str | None
    pushed_at: datetime | None
    read_at: datetime | None
    created_at: datetime


class AdminNotificationListOut(BaseModel):
    total: int
    items: list[AdminNotificationOut]


class AdminNotificationDeviceOut(BaseModel):
    """회원 한 명의 수신 상태. 기기가 여러 대면 한 대라도 허용이면 authorized."""

    user_id: uuid.UUID
    nickname: str | None
    email: str | None
    # authorized | denied | not_determined | none(등록된 기기 없음)
    permission: str
    platforms: list[str]
    app_version: str | None
    device_count: int
    # 지금 허용 상태인 기기 중 가장 먼저 허용한 시각. 허용이 아니면 None.
    authorized_at: datetime | None
    updated_at: datetime | None


class AdminNotificationDeviceListOut(BaseModel):
    total: int
    # 탈퇴 안 한 전체 회원을 상태별로 센 수.
    summary: dict[str, int]
    items: list[AdminNotificationDeviceOut]


class AdminNotificationTypeOut(BaseModel):
    key: str
    label: str
    automatic: bool
    # 지금까지 만든 알림 수.
    count: int


class AdminNotificationScreenOut(BaseModel):
    """알림을 눌렀을 때 열 화면. link가 발송 요청의 link_url 값이다."""

    link: str
    label: str
