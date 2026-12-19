/// 사용자 행동 로그 한 건. 서버 user_log 테이블(POST /user-logs)과 1:1이다.
///
/// 화면은 이 클래스를 직접 만들지 않는다 — [writeLog]에 이름과 detail만 넘기면
/// 세션·플랫폼·앱 버전은 UserLogService가 채운다.
class UserLog {
  const UserLog({
    required this.name,
    required this.detail,
    required this.sessionId,
    required this.platform,
    required this.appVersion,
    required this.userTime,
  });

  final LogName name;
  final Map<String, dynamic> detail;
  final String sessionId;
  final String platform;
  final String appVersion;

  /// 발생 시각(기기 시계). 서버 수신 시각은 한 묶음이 같아서 따로 싣는다.
  final DateTime userTime;

  Map<String, dynamic> toJson() => {
    'log_name': name.wire,
    'detail': detail,
    'session_id': sessionId,
    'platform': platform,
    'app_version': appVersion,
    'user_time': userTime.toUtc().toIso8601String(),
  };
}

/// 로그 이름. 서버 app/user_log.py의 LOG_NAMES와 같아야 한다 — 목록 밖 이름은
/// 서버가 422로 거절한다. 새 로그는 서버 목록에 먼저 넣고 여기 한 줄 추가한다.
enum LogName {
  // 세션
  appOpen('app_open'),
  appBackground('app_background'),
  screenView('screen_view'),
  // 홈
  homeCourseClick('home_course_click'),
  bannerClick('banner_click'),
  notificationOpen('notification_open'),
  // 코스 탐색
  coursePreviewOpen('course_preview_open'),
  courseSearch('course_search'),
  courseListSort('course_list_sort'),
  courseReverse('course_reverse'),
  favoriteAdd('favorite_add'),
  favoriteRemove('favorite_remove'),
  navigateClick('navigate_click'),
  // 협력업체
  partnerListOpen('partner_list_open'),
  partnerPreviewOpen('partner_preview_open'),
  // 러닝
  runStart('run_start'),
  runPause('run_pause'),
  runResume('run_resume'),
  runFinish('run_finish'),
  runAbandon('run_abandon'),
  runRecover('run_recover'),
  runUploadFailed('run_upload_failed'),
  runVerifyFailed('run_verify_failed'),
  runDetailOpen('run_detail_open'),
  runShare('run_share'),
  runShareFailed('run_share_failed'),
  // 스탬프·쿠폰
  stampDetailOpen('stamp_detail_open'),
  couponView('coupon_view'),
  couponUseClick('coupon_use_click'),
  // 커뮤니티
  eventDetailOpen('event_detail_open'),
  externalLinkOpen('external_link_open'),
  // 챌린지런
  challengeCertify('challenge_certify'),
  challengeCertifyFailed('challenge_certify_failed'),
  // 계정
  login('login'),
  loginFailed('login_failed'),
  logout('logout'),
  withdraw('withdraw');

  const LogName(this.wire);

  /// 서버에 보내는 문자열.
  final String wire;
}

/// detail에 쓰는 키. 화면마다 표기가 갈리지 않게 여기 것만 쓴다(snake_case).
abstract final class LogKeys {
  static const courseId = 'course_id';
  static const runId = 'run_id';
  static const noticeId = 'notice_id';
  static const partnerId = 'partner_id';
  static const eventId = 'event_id';
  static const challengeId = 'challenge_id';
  static const url = 'url';
  static const source = 'source';
  static const section = 'section';
  static const position = 'position';
  static const reason = 'reason';
  static const elapsedSec = 'elapsed_sec';
  static const distanceM = 'distance_m';
  static const error = 'error';
  static const device = 'device';

  /// 보고 있는 화면. 탭 이름 또는 라우트 이름(RouteSettings.name).
  static const screen = 'screen';

  /// 앱이 죽었다 복구될 때 직전 종료 사유(reason·importance·at 등, Android만).
  static const exit = 'exit';

  /// 코스 방향 바꾸기를 누른 뒤 역방향인지(true) 원래 방향인지(false).
  static const reversed = 'reversed';

  /// 공유 카드 배색(dark/light)과 공유 시트 결과(success/dismissed/unavailable).
  static const cardTheme = 'card_theme';
  static const shareStatus = 'share_status';
}

/// 어디서 눌렀는지(detail[LogKeys.source]).
enum LogSource {
  home,
  map,
  list,
  search,
  favorite,
  stamp,
  profile,
  detail,
  runningWeek,
}
