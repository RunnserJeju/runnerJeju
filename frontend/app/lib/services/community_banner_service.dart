import '../exceptions/app_exception.dart';
import '../models/community_banner.dart';
import '../network/api_client.dart';
import '../network/json.dart';

/// 커뮤니티 탭 상단 배너 조회.
class CommunityBannerService {
  CommunityBannerService(this._client);

  final ApiClient _client;

  Future<List<CommunityBanner>> loadBanners() async {
    try {
      final response = await _client.dio.get('/community-banners');
      return parseList(response.data, CommunityBanner.fromJson);
    } catch (e) {
      throw AppException('배너를 불러오지 못했어요.', e);
    }
  }
}
