/// 커뮤니티 탭 상단 배너 한 장. 서버 CommunityBannerOut과 같다.
///
/// 노출 중이고 이미지가 있는 배너만 내려온다. [link]는 외부 주소(https://…)거나 앱 화면
/// (`app:challenge-run/{id}`, `app:running-week` 등)이다.
class CommunityBanner {
  const CommunityBanner({required this.id, required this.imageUrl, this.link});

  final String id;
  final String imageUrl;
  final String? link;

  factory CommunityBanner.fromJson(Map<String, dynamic> json) => CommunityBanner(
    id: json['id'].toString(),
    imageUrl: json['image_url'] as String,
    link: json['link_url'] as String?,
  );
}
