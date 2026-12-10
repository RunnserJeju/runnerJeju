import 'package:flutter/material.dart';

import '../../services/service_locator.dart';
import '../../theme/app_theme.dart';

/// 위치 권한을 묻기 전에 왜 필요한지 알려주는 화면. 로그인 직후 한 번 뜬다
/// (StartupPermissions.needsLocationIntro).
///
/// 버튼은 [계속] 하나다 — 애플 심사 가이드라인상 권한 사전 안내 화면은 '허용/거부'를 두지
/// 않고, 거부는 이어서 뜨는 OS 팝업에서 한다. 거부해도 앱은 그대로 쓰고, 러닝을 시작할 때
/// 설정 안내가 뜬다. 뒤로 가기로 닫지 않는다 — OS 팝업까지 한 흐름으로 끝낸다.
class LocationIntroScreen extends StatefulWidget {
  const LocationIntroScreen({super.key});

  @override
  State<LocationIntroScreen> createState() => _LocationIntroScreenState();
}

class _LocationIntroScreenState extends State<LocationIntroScreen> {
  bool _asking = false;

  Future<void> _continue() async {
    setState(() => _asking = true);
    try {
      // 허용하면 평상시 위치 스트림도 여기서 열린다.
      await Services.instance.currentLocation.ensureStarted();
    } catch (_) {
      // 권한을 못 물어도 앱은 쓴다. 러닝 시작 때 다시 안내한다.
    }
    if (mounted) Navigator.of(context).pop();
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      canPop: false,
      child: Scaffold(
        body: SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(24, 48, 24, 24),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Icon(
                  Icons.location_on_rounded,
                  size: 48,
                  color: AppColors.accent,
                ),
                const SizedBox(height: 20),
                const Text(
                  '러닝을 기록하려면\n위치 권한이 필요해요',
                  style: TextStyle(
                    fontSize: 24,
                    fontWeight: FontWeight.w800,
                    height: 1.35,
                  ),
                ),
                const SizedBox(height: 28),
                const _Reason(
                  icon: Icons.route_rounded,
                  text: '달린 경로와 거리를 기록해요',
                ),
                const _Reason(
                  icon: Icons.verified_rounded,
                  text: '코스를 완주했는지 확인하고 스탬프를 드려요',
                ),
                const _Reason(
                  icon: Icons.map_rounded,
                  text: '지도에서 내 위치와 가까운 코스를 보여줘요',
                ),
                const Spacer(),
                SizedBox(
                  width: double.infinity,
                  child: FilledButton(
                    onPressed: _asking ? null : _continue,
                    child: const Text('계속'),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _Reason extends StatelessWidget {
  const _Reason({required this.icon, required this.text});

  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 16),
      child: Row(
        children: [
          Icon(icon, size: 22, color: AppColors.iconSubtle),
          const SizedBox(width: 12),
          Expanded(
            child: Text(
              text,
              style: const TextStyle(fontSize: 15, color: AppColors.textBody),
            ),
          ),
        ],
      ),
    );
  }
}
