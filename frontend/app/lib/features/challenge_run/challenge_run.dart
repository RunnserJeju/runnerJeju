import '../../models/application_form.dart';

/// 챌린지런 화면을 가리키는 앱 링크 접두사. 뒤에 챌린지 id가 붙는다(서버 schemas와 같다).
const challengeRunLinkPrefix = 'app:challenge-run/';

/// 챌린지런 한 건. 신청 시작부터 챌린지 종료까지 서버가 내려준다. 신청은 [canApply]일 때만 받는다.
class ChallengeRun {
  const ChallengeRun({
    required this.id,
    required this.title,
    required this.applyStartsAt,
    required this.startsAt,
    required this.endsAt,
    required this.applied,
    required this.canApply,
    required this.form,
    this.description,
    this.purchaseUrl,
    this.board,
  });

  final String id;
  final String title;
  final String? description;
  final DateTime applyStartsAt;

  /// 챌린지 시작. 그 전에는 "○월 ○일 오픈 예정"으로 보여준다.
  final DateTime startsAt;
  final DateTime endsAt;
  final bool applied;

  /// 지금 신청을 받는 중인가(신청 기간 안). 서버가 정한다.
  final bool canApply;

  /// 신청을 마친 사람에게만 서버가 채워 준다.
  final String? purchaseUrl;

  final ApplicationFormSpec form;

  /// 러닝 인증 진행판. 서버가 보여줄 때만 온다(오픈 뒤, 그 전에는 운영자만). 없으면 오픈 예정 안내.
  final ChallengeBoard? board;

  bool get isOpen => !DateTime.now().isBefore(startsAt);

  factory ChallengeRun.fromJson(Map<String, dynamic> json) => ChallengeRun(
    id: json['id'].toString(),
    title: json['title'] as String,
    description: json['description'] as String?,
    applyStartsAt: DateTime.parse(json['apply_starts_at'] as String).toLocal(),
    startsAt: DateTime.parse(json['starts_at'] as String).toLocal(),
    endsAt: DateTime.parse(json['ends_at'] as String).toLocal(),
    applied: json['applied'] as bool? ?? false,
    canApply: json['can_apply'] as bool? ?? true,
    purchaseUrl: json['purchase_url'] as String?,
    form: ApplicationFormSpec.fromJson(json['form'] as Map<String, dynamic>),
    board: switch (json['board']) {
      final Map<String, dynamic> board => ChallengeBoard.fromJson(board),
      _ => null,
    },
  );
}

/// 진행판. 판정은 서버가 하고 앱은 그리기만 한다 — 회차 수·칸 수·거리 기준이 바뀌어도 그대로 그린다.
class ChallengeBoard {
  const ChallengeBoard({
    required this.preview,
    required this.minDistanceMeters,
    required this.perWeek,
    required this.weeks,
    required this.canCertify,
    this.kind = ChallengeBoardKind.periods,
    this.manualCertify = true,
    this.slotCount,
    this.courses = const [],
    this.stampImageUrl,
    this.boardImageUrl,
    this.layout,
  });

  /// 운영자의 오픈 전 미리보기. 여기서 받은 스탬프는 실제 집계에 안 잡힌다.
  final bool preview;

  /// 진행판 모양. 모르는 값은 회차 × 칸으로 그린다.
  final ChallengeBoardKind kind;

  /// 거리형: 사용자가 '러닝 인증하기'로 올린다. 코스형은 완주 때 자동이라 false.
  final bool manualCertify;

  /// [ChallengeBoardKind.slots]의 전체 칸 수. 없으면 받은 만큼만 그린다.
  final int? slotCount;

  /// [ChallengeBoardKind.courses]의 지정 코스.
  final List<ChallengeCourse> courses;
  final int minDistanceMeters;
  final int perWeek;
  final String? stampImageUrl;

  /// 진행판 배경 그림. 있으면 그 위 [layout] 자리에 도장만 찍고, 없으면 앱이 진행판을 그린다.
  final String? boardImageUrl;
  final ChallengeBoardLayout? layout;
  final List<ChallengeWeek> weeks;
  final bool canCertify;

  ChallengeWeek? get currentWeek =>
      weeks.where((w) => w.state == ChallengeWeekState.current).firstOrNull;

  factory ChallengeBoard.fromJson(Map<String, dynamic> json) => ChallengeBoard(
    preview: json['preview'] as bool? ?? false,
    minDistanceMeters: (json['min_distance_m'] as num).toInt(),
    perWeek: (json['per_week'] as num).toInt(),
    kind: switch (json['kind']) {
      'slots' => ChallengeBoardKind.slots,
      'courses' => ChallengeBoardKind.courses,
      _ => ChallengeBoardKind.periods,
    },
    manualCertify: json['certify'] != 'auto',
    slotCount: (json['slot_count'] as num?)?.toInt(),
    courses: [
      for (final course in json['courses'] as List? ?? const [])
        ChallengeCourse.fromJson(course as Map<String, dynamic>),
    ],
    stampImageUrl: json['stamp_image_url'] as String?,
    boardImageUrl: json['board_image_url'] as String?,
    layout: switch (json['board_layout']) {
      final Map<String, dynamic> layout => ChallengeBoardLayout.fromJson(
        layout,
      ),
      _ => null,
    },
    weeks: [
      for (final week in json['weeks'] as List)
        ChallengeWeek.fromJson(week as Map<String, dynamic>),
    ],
    canCertify: json['can_certify'] as bool? ?? false,
  );
}

/// 진행판 모양: 회차 × 칸, 기간 전체 N칸, 지정 코스 목록.
enum ChallengeBoardKind { periods, slots, courses }

/// 코스형 진행판의 코스 한 줄.
class ChallengeCourse {
  const ChallengeCourse({
    required this.id,
    required this.name,
    required this.completed,
    this.runDate,
  });

  final String id;
  final String name;
  final bool completed;
  final DateTime? runDate;

  factory ChallengeCourse.fromJson(Map<String, dynamic> json) =>
      ChallengeCourse(
        id: json['id'].toString(),
        name: json['name'] as String,
        completed: json['completed'] as bool? ?? false,
        runDate: DateTime.tryParse(json['run_date'] as String? ?? ''),
      );
}

/// 진행판 그림 위 도장 자리. 좌표는 그림 가로·세로 비율(0~1)의 칸 중심이다.
class ChallengeBoardLayout {
  const ChallengeBoardLayout({
    required this.aspect,
    required this.columns,
    required this.rows,
    required this.stampSize,
  });

  /// 가로 ÷ 세로.
  final double aspect;
  final List<double> columns;

  /// 회차 순.
  final List<double> rows;

  /// 도장 지름(그림 가로 대비).
  final double stampSize;

  factory ChallengeBoardLayout.fromJson(Map<String, dynamic> json) {
    List<double> list(String key) => [
      for (final v in json[key] as List) (v as num).toDouble(),
    ];
    return ChallengeBoardLayout(
      aspect: (json['aspect'] as num).toDouble(),
      columns: list('columns'),
      rows: list('rows'),
      stampSize: (json['stamp_size'] as num).toDouble(),
    );
  }
}

enum ChallengeWeekState { past, current, upcoming }

class ChallengeWeek {
  const ChallengeWeek({
    required this.index,
    required this.startsAt,
    required this.endsAt,
    required this.state,
    required this.stamps,
    required this.completed,
  });

  final int index;
  final DateTime startsAt;

  /// 다음 회차 시작(배타). 마지막 날은 [lastDay].
  final DateTime endsAt;
  final ChallengeWeekState state;
  final List<ChallengeStamp> stamps;

  /// 이 회차 스탬프를 다 모았다(응모 완료).
  final bool completed;

  DateTime get lastDay => endsAt.subtract(const Duration(seconds: 1));

  factory ChallengeWeek.fromJson(Map<String, dynamic> json) => ChallengeWeek(
    index: (json['index'] as num).toInt(),
    startsAt: DateTime.parse(json['starts_at'] as String).toLocal(),
    endsAt: DateTime.parse(json['ends_at'] as String).toLocal(),
    state: switch (json['state']) {
      'past' => ChallengeWeekState.past,
      'current' => ChallengeWeekState.current,
      _ => ChallengeWeekState.upcoming,
    },
    stamps: [
      for (final stamp in json['stamps'] as List)
        ChallengeStamp.fromJson(stamp as Map<String, dynamic>),
    ],
    completed: json['completed'] as bool? ?? false,
  );
}

class ChallengeStamp {
  const ChallengeStamp({required this.id, required this.runDate});

  final String id;

  /// 러닝을 시작한 날(KST). 날짜만 쓴다.
  final DateTime runDate;

  factory ChallengeStamp.fromJson(Map<String, dynamic> json) => ChallengeStamp(
    id: json['id'].toString(),
    runDate: DateTime.parse(json['run_date'] as String),
  );
}

/// 인증할 수 있는 앱 기록 후보. 못 하면 [reason].
class CertifiableRun {
  const CertifiableRun({
    required this.id,
    required this.startedAt,
    required this.distanceMeters,
    required this.duration,
    required this.certifiable,
    this.courseName,
    this.reason,
  });

  final String id;
  final String? courseName;
  final DateTime startedAt;
  final double distanceMeters;
  final Duration duration;
  final bool certifiable;
  final String? reason;

  factory CertifiableRun.fromJson(Map<String, dynamic> json) => CertifiableRun(
    id: json['id'].toString(),
    courseName: json['course_name'] as String?,
    startedAt: DateTime.parse(json['started_at'] as String).toLocal(),
    distanceMeters: (json['distance_meters'] as num).toDouble(),
    duration: Duration(seconds: (json['duration_sec'] as num).toInt()),
    certifiable: json['certifiable'] as bool? ?? false,
    reason: json['reason'] as String?,
  );
}
