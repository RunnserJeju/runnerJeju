import '../../exceptions/app_exception.dart';
import '../../network/api_client.dart';

/// 이벤트 종류. 서버가 모르는 종류를 먼저 보내도 앱은 그 줄을 건너뛴다.
enum EventHistoryType { runningWeek, challengeRun }

/// 마이페이지 이벤트 참여 기록 한 줄. 서버 EventHistoryItemOut과 같다.
class EventHistoryItem {
  const EventHistoryItem({
    required this.type,
    required this.id,
    required this.title,
    required this.ended,
    this.imageUrl,
    this.startsAt,
    this.endsAt,
    this.summary,
  });

  final EventHistoryType type;
  final String id;
  final String title;
  final String? imageUrl;
  final DateTime? startsAt;
  final DateTime? endsAt;
  final bool ended;

  /// 카드 한 줄 요약(러닝위크: "3줄 완성 · 18/25칸", 챌린지런: "스탬프 5개").
  final String? summary;

  static const _types = {
    'running_week': EventHistoryType.runningWeek,
    'challenge_run': EventHistoryType.challengeRun,
  };

  /// 모르는 종류면 null.
  static EventHistoryItem? tryParse(Map<String, dynamic> json) {
    final type = _types[json['type']];
    if (type == null) return null;
    return EventHistoryItem(
      type: type,
      id: json['id'].toString(),
      title: json['title'] as String,
      imageUrl: json['image_url'] as String?,
      startsAt: DateTime.tryParse(json['starts_at'] as String? ?? ''),
      endsAt: DateTime.tryParse(json['ends_at'] as String? ?? ''),
      ended: json['status'] == 'ended',
      summary: json['summary'] as String?,
    );
  }
}

class EventHistoryService {
  EventHistoryService(this._client);

  final ApiClient _client;

  Future<List<EventHistoryItem>> load() async {
    try {
      final response = await _client.dio.get('/me/event-history');
      return [
        for (final raw in response.data as List)
          ?EventHistoryItem.tryParse(raw as Map<String, dynamic>),
      ];
    } catch (e) {
      throw AppException('이벤트 참여 기록을 불러오지 못했어요.', e);
    }
  }
}
