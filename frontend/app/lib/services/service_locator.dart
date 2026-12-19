import '../api/app_settings_api.dart';
import '../api/auth_api.dart';
import '../api/coupon_api.dart';
import '../api/course_api.dart';
import '../api/crash_api.dart';
import '../api/event_api.dart';
import '../api/external_cert_api.dart';
import '../api/favorite_api.dart';
import '../api/home_api.dart';
import '../api/notice_api.dart';
import '../api/notification_api.dart';
import '../api/partner_api.dart';
import '../api/run_api.dart';
import '../api/stamp_api.dart';
import '../api/user_log_api.dart';
import '../api/verification_api.dart';
import '../config/app_config.dart';
import '../features/challenge_run/challenge_run_service.dart';
import '../features/event_history/event_history.dart';
import '../features/running_week/running_week_service.dart';
import '../network/api_client.dart';
import '../network/client_context_interceptor.dart';
import 'app_settings_service.dart';
import 'auth_service.dart';
import 'community_banner_service.dart';
import 'coupon_service.dart';
import 'course_service.dart';
import 'crash_reporter.dart';
import 'current_location.dart';
import 'event_service.dart';
import 'external_cert_service.dart';
import 'favorite_service.dart';
import 'heading_service.dart';
import 'home_service.dart';
import 'kakao_map_launcher.dart';
import 'location_service.dart';
import 'motion_service.dart';
import 'notice_service.dart';
import 'notification_service.dart';
import 'partner_service.dart';
import 'program_service.dart';
import 'push_service.dart';
import 'run_flow_presence.dart';
import 'run_live_widget.dart';
import 'run_journal.dart';
import 'startup_permissions.dart';
import 'run_recovery.dart';
import 'run_service.dart';
import 'run_submission.dart';
import 'run_tracker.dart';
import 'share_card_renderer.dart';
import 'stamp_service.dart';
import 'token_storage.dart';
import 'screen_observer.dart';
import 'user_log_service.dart';
import 'verification_service.dart';

/// 앱 전역에서 공유하는 서비스 인스턴스 모음.
///
/// 상태관리 패키지를 도입하기 전까지의 최소 DI. 화면은 여기서 서비스를 꺼내 쓴다.
class Services {
  Services._();

  static final Services instance = Services._();

  late final TokenStorage tokenStorage = TokenStorage();

  /// refresh 요청 전용 클라이언트. 인증 인터셉터가 없어야 /auth/refresh가 401을 내도
  /// 다시 refresh를 시도하는 재귀에 빠지지 않는다.
  late final AuthApi _refreshApi = AuthApi(
    ApiClient(baseUrl: AppConfig.apiBaseUrl),
  );

  late final ApiClient apiClient = ApiClient(
    baseUrl: AppConfig.apiBaseUrl,
    readAccessToken: tokenStorage.readAccessToken,
    readRefreshToken: tokenStorage.readRefreshToken,
    refreshAccessToken: (refreshToken) => _refreshApi.refresh(refreshToken),
    saveAccessToken: tokenStorage.saveAccessToken,
    // refresh도 실패하면(=30일 지났거나 폐기됨) 저장된 토큰을 지워 재로그인을 유도한다.
    onRefreshFailed: tokenStorage.clear,
    // 서버가 직접 남기는 행동 로그(코스 상세 조회 등)에 세션을 채우기 위한 헤더.
    // 전부 클로저다 — 여기서 userLog를 바로 읽으면 apiClient ↔ userLog 초기화가
    // 서로를 기다리는 순환이 된다.
    contextInterceptor: ClientContextInterceptor(
      sessionId: () => userLog.sessionId,
      platform: () => userLog.platform,
      appVersion: () => userLog.appVersion,
    ),
  );

  /// 행동 로그(user_log). 화면은 전역 [writeLog]로 남긴다.
  late final UserLogService userLog = UserLogService(UserLogApi(apiClient));
  late final AppSettingsService appSettings = AppSettingsService(
    AppSettingsApi(apiClient),
  );
  late final ScreenObserver screens = ScreenObserver(userLog);

  late final AuthService auth = AuthService(AuthApi(apiClient), tokenStorage);
  late final CourseService course = CourseService(CourseApi(apiClient));

  /// 코스 찜(서버 저장). 기기를 바꿔도 찜이 유지된다.
  late final FavoriteService favorite = FavoriteService(FavoriteApi(apiClient));
  late final ExternalCertService externalCert = ExternalCertService(
    ExternalCertApi(apiClient),
  );

  /// 러닝 프로그램(커뮤니티/마이페이지). 아직 서버 API가 없어 빈 목록만 준다.
  late final ProgramService program = const ProgramService();
  late final RunService run = RunService(RunApi(apiClient));

  /// 커뮤니티 이벤트(그림 + 게시글).
  late final EventService event = EventService(EventApi(apiClient));

  /// 러닝위크(커뮤니티 상단 배너, 빙고).
  late final RunningWeekService runningWeek = RunningWeekService(apiClient);

  /// 커뮤니티 상단 배너(러닝위크 배너와 함께 캐러셀로 보인다).
  late final CommunityBannerService communityBanner = CommunityBannerService(
    apiClient,
  );

  /// 챌린지런(참가 신청, 신청 뒤 구매 링크).
  late final ChallengeRunService challengeRun = ChallengeRunService(apiClient);

  /// 마이페이지 이벤트 참여 기록(러닝위크 등).
  late final EventHistoryService eventHistory = EventHistoryService(apiClient);
  late final StampService stamp = StampService(StampApi(apiClient));

  /// 내 쿠폰(마이페이지, 완주 직후 획득 연출).
  late final CouponService coupon = CouponService(CouponApi(apiClient));
  late final VerificationService verification = VerificationService(
    VerificationApi(apiClient),
  );
  late final NoticeService notice = NoticeService(NoticeApi(apiClient));

  /// 알림함(목록·읽음·안 읽은 수)과 푸시 연결(권한·토큰·수신).
  late final NotificationApi _notificationApi = NotificationApi(apiClient);
  late final NotificationService notification = NotificationService(
    _notificationApi,
  );
  late final PushService push = PushService(
    _notificationApi,
    notification,
    userLog,
  );

  /// 완료된 러닝의 업로드·검증·보상 조회. 화면이 닫혀도 끝까지 돈다(#104).
  late final RunSubmission runSubmission = RunSubmission(
    run,
    verification,
    stamp,
    coupon,
    runJournal,
  );

  /// 러닝 중 기록의 기기 일지. 앱이 죽어도 복구할 수 있게 [runTracker]가 쓴다.
  late final RunJournal runJournal = RunJournal();

  /// 러닝·결과 화면이 떠 있는지. 러닝 탭이 그동안 자기 지도를 내린다.
  late final RunFlowPresence runFlow = RunFlowPresence();

  /// 앱 시작 시 복구 흐름이 화면을 차지하는지. 시작 팝업들이 이걸 보고 양보한다.
  late final RunRecovery runRecovery = RunRecovery();

  /// 협력업체(러닝 탭 협력업체 모드, 홈 추천 협력 업체).
  late final PartnerService partner = PartnerService(PartnerApi(apiClient));

  /// 홈 구성(러닝 코스 큐레이션·추천 협력 업체에 무엇을 띄울지).
  late final HomeService home = HomeService(HomeApi(apiClient));

  /// 실제 GPS. 시뮬레이션 러닝은 이걸 바꾸지 않고 [RunTracker.start]에
  /// 위치원을 따로 넘긴다 — 그래야 앱 전역이 아니라 그 한 번의 러닝만 가짜가 된다.
  late final LocationService location = LocationService();

  /// 앱이 아는 최신 현위치. 앱 시작 시 스트림을 열고([CurrentLocation.start],
  /// main.dart), 러닝 중에는 [runTracker]가 스트림을 가져갔다 돌려준다.
  late final CurrentLocation currentLocation = CurrentLocation(location);

  /// 앱 시작 직후 권한 요청 순서(위치 설명 → 위치 → 알림).
  late final StartupPermissions startupPermissions = StartupPermissions(
    location,
  );

  /// 코스 시작점까지의 길안내. 카카오맵 앱/웹을 띄우기만 하는 얇은 계층이다.
  late final KakaoMapLauncher kakaoMapLauncher = const KakaoMapLauncher();

  /// 공유 카드를 PNG로 굽는 계층. 상태가 없어 하나만 둔다.
  late final ShareCardRenderer shareCardRenderer = const ShareCardRenderer();

  /// 기기 정지 감지(가속도계). 러닝 중 정지 상태의 GPS 지터를 거르는 데 쓴다.
  late final MotionService motion = MotionService();

  /// 폰이 향한 방향(나침반). 러닝 화면에 있는 동안만 켠다.
  late final HeadingService heading = HeadingService(currentLocation);

  /// 진행 중인 러닝은 화면 전환과 무관하게 유지되어야 하므로 전역에 하나만 둔다.
  late final RunTracker runTracker = RunTracker(
    location,
    motion,
    currentLocation,
    runJournal,
  );

  /// 러닝 상태를 잠금화면에 미러링하는 표시 계층(Android 상시 알림 / iOS Live
  /// Activity). 데이터는 [runTracker]가 굴리고, 이건 화면 밖 표시만 맡는다.
  late final RunLiveWidget runLiveWidget = RunLiveWidget();

  /// 크래시 콜스택을 서버로 올린다. 수집은 네이티브(CrashCollector.kt / CrashDiagnostics)가 한다.
  late final CrashReporter crashReporter = CrashReporter(
    CrashApi(apiClient),
    userLog,
    runTracker,
  );
}
