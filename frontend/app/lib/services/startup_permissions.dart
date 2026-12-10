import 'dart:async';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import 'location_service.dart';

/// 앱이 뜬 직후의 권한 요청 순서를 하나로 묶는다.
///
/// 위치 설명 화면 → 위치 OS 팝업 → 알림 OS 팝업 순으로 하나씩 묻고, 실행 시 공지 팝업처럼
/// 시작 직후 뜨는 앱 팝업은 [done]을 기다렸다가 띄운다. OS 권한 요청 두 개가 동시에 나가면
/// 안드로이드는 나중 것을 묻지도 않고 거부로 돌려줄 수 있어서다. 순서는 AppShell이 돌린다.
class StartupPermissions {
  StartupPermissions(this._location, [FlutterSecureStorage? storage])
    : _storage = storage ?? const FlutterSecureStorage();

  final LocationService _location;
  final FlutterSecureStorage _storage;

  static const _introShownKey = 'location_intro_shown';

  Completer<void> _done = Completer();

  /// AppShell이 뜰 때마다 새로 시작한다(재로그인으로 다시 뜨는 경우 포함).
  void begin() {
    if (_done.isCompleted) _done = Completer();
  }

  void finish() {
    if (!_done.isCompleted) _done.complete();
  }

  /// 위치 설명 단계가 끝났는지. 실행 시 앱 팝업은 이걸 기다린다.
  Future<void> get done => _done.future;

  /// 위치 설명 화면을 띄울지. OS가 아직 물어볼 수 있는 상태(denied)이고 이 기기에서
  /// 한 번도 안 보여줬을 때만. 이미 허용했거나, 영구 거부(OS가 더 묻지 않음)거나, 기기 위치
  /// 서비스가 꺼져 있으면 띄우지 않는다 — 그 경우는 러닝 시작 때 설정 안내가 맡는다.
  Future<bool> needsLocationIntro() async {
    final availability = await _location.checkAvailability();
    if (availability != LocationAvailability.denied) return false;
    try {
      return await _storage.read(key: _introShownKey) == null;
    } catch (_) {
      // 저장소를 못 읽으면 띄우지 않는다 — 실행마다 설명 화면이 뜨는 편이 더 나쁘다.
      return false;
    }
  }

  Future<void> markLocationIntroShown() async {
    try {
      await _storage.write(key: _introShownKey, value: '1');
    } catch (_) {}
  }
}
