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
  );
}
