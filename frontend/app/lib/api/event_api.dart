import '../models/community_event.dart';
import '../network/api_client.dart';
import '../network/conditional.dart';
import '../network/json.dart';

/// API 계층: 커뮤니티 이벤트.
class EventApi {
  EventApi(this._client);

  final ApiClient _client;

  Future<Conditional<List<CommunityEvent>>> fetchEvents({String? etag}) =>
      _client.getConditional(
        // 종료된 이벤트도 회색으로 보이려고 함께 받는다(#148).
        '/events?include_ended=true',
        etag: etag,
        parse: (data) => parseList(data, CommunityEvent.fromJson),
      );
}
