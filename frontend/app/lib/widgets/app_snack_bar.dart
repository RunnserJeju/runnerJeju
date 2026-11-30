import 'package:flutter/material.dart';

/// 화면 아래에 잠깐 뜨는 한 줄 안내(스낵바). 앱의 모든 스낵바는 여기를 거친다 —
/// 모양을 바꿀 일이 생기면 [AppSnackBar.showMessage] 한 곳만 고치면 된다.
///
/// 같은 버튼을 연달아 눌러 안내가 줄지어 쌓이는 화면은 `TransientMessenger`를 쓴다.
void showAppSnackBar(BuildContext context, String message) {
  ScaffoldMessenger.of(context).showMessage(message);
}

extension AppSnackBar on ScaffoldMessengerState {
  /// 화면을 떠난 뒤에 띄워야 해서 messenger를 미리 잡아 둔 곳이 쓴다.
  ScaffoldFeatureController<SnackBar, SnackBarClosedReason> showMessage(
    String message,
  ) => showSnackBar(SnackBar(content: Text(message)));
}
