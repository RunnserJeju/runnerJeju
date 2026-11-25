import 'package:flutter/material.dart';

/// 러닝 앱 전반의 색상/타이포 토큰. 값은 Figma 시안(러닝앱 UI 개선)과 맞춘다.
class AppColors {
  const AppColors._();

  /// 포인트 컬러(그린). 선택된 탭, 배너 아이라벨, 러닝 아이콘처럼 눈에 띄어야
  /// 하는 요소에만 쓴다.
  static const Color accent = Color(0xFFA0C974);
  static const Color ink = Color(0xFF0D0D0D);
  static const Color inkSoft = Color(0xFF1C1E23);

  /// 보조 텍스트·비선택 아이콘.
  static const Color muted = Color(0xFF9A9A9A);

  /// 본문 회색 단계. 진한 순.
  static const Color textBody = Color(0xFF3D4552);
  static const Color iconSubtle = Color(0xFF5B6472);
  static const Color textSubtle = Color(0xFF7A8593);
  static const Color textFaint = Color(0xFFA3ABB6);

  /// 옅은 구분선·비활성 면.
  static const Color lineFaint = Color(0xFFEDEFF2);
  static const Color surfaceMuted = Color(0xFFE8EBEF);

  /// 구분선. [line]은 섹션 사이, [lineSoft]는 리스트 항목 사이.
  static const Color line = Color(0xFFD8D8D8);
  static const Color lineSoft = Color(0xFFF0F0F0);

  /// 흰 배경 위에서 살짝 가라앉히는 회색 면(플레이스홀더, 칩 등).
  static const Color paper = Color(0xFFF6F7F9);
  static const Color danger = Color(0xFFE5484D);
  static const Color success = Color(0xFF2FB170);

  /// 난이도 뱃지. 초급은 포인트 그린, 중급은 앰버, 고급은 레드.
  static const Color levelEasy = accent;
  static const Color levelNormal = Color(0xFFF59E0B);
  static const Color levelHard = danger;

  /// 제휴처 아이콘 틴트.
  static const Color tintAmber = Color(0xFFF59E0B);
  static const Color tintBlue = Color(0xFF3B82F6);
  static const Color tintGreen = accent;
}

/// 모서리 둥글기. 새 화면은 이 단계 안에서 고른다.
///
/// 아직 화면에 14·18·28처럼 단계 밖 값이 남아 있다 — 어느 단계로 합칠지 정해지면 옮긴다.
class AppRadius {
  const AppRadius._();

  /// 썸네일 안 작은 요소, 태그.
  static const BorderRadius sm = BorderRadius.all(Radius.circular(8));

  /// 팝업 버튼, 입력칸.
  static const BorderRadius md = BorderRadius.all(Radius.circular(12));

  /// 버튼, 카드 안 이미지 — 가장 흔한 값.
  static const BorderRadius lg = BorderRadius.all(Radius.circular(16));

  /// 카드, 팝업.
  static const BorderRadius xl = BorderRadius.all(Radius.circular(20));

  /// 알약 모양(칩, 손잡이 막대).
  static const BorderRadius pill = BorderRadius.all(Radius.circular(999));

  /// 아래에서 올라오는 시트의 위쪽 모서리.
  static const BorderRadius sheetTop = BorderRadius.vertical(
    top: Radius.circular(24),
  );
}

/// 여러 화면에서 같은 값으로 되풀이되는 글자 스타일.
///
/// 색까지 포함한 const라 `style: AppText.itemTitle`처럼 그대로 쓴다. 화면 한 곳에서만 쓰는
/// 조합은 여기 올리지 않는다.
class AppText {
  const AppText._();

  /// 화면 제목(앱바).
  static const TextStyle screenTitle = TextStyle(
    color: AppColors.ink,
    fontSize: 20,
    fontWeight: FontWeight.w800,
    letterSpacing: -0.5,
  );

  /// 화면 안 섹션 제목.
  static const TextStyle sectionTitle = TextStyle(
    color: AppColors.ink,
    fontSize: 16,
    fontWeight: FontWeight.w800,
    letterSpacing: -0.4,
  );

  /// 목록 항목·카드의 제목.
  static const TextStyle itemTitle = TextStyle(
    color: AppColors.ink,
    fontSize: 15,
    fontWeight: FontWeight.w700,
  );

  /// 굵은 짧은 라벨.
  static const TextStyle label = TextStyle(
    color: AppColors.ink,
    fontSize: 14,
    fontWeight: FontWeight.w700,
  );

  /// 흐린 본문.
  static const TextStyle bodySubtle = TextStyle(
    color: AppColors.textSubtle,
    fontSize: 14,
  );

  /// 흐린 보조 설명.
  static const TextStyle captionSubtle = TextStyle(
    color: AppColors.textSubtle,
    fontSize: 13,
  );

  /// 흐린 작은 글자(날짜, 부가 정보).
  static const TextStyle smallSubtle = TextStyle(
    color: AppColors.textSubtle,
    fontSize: 12,
  );

  /// 더 옅은 보조 설명(빈 화면 안내 등).
  static const TextStyle captionMuted = TextStyle(
    color: AppColors.muted,
    fontSize: 13,
  );
}

class AppTheme {
  const AppTheme._();

  static ThemeData get light {
    final scheme = ColorScheme.fromSeed(
      seedColor: AppColors.ink,
      primary: AppColors.ink,
      secondary: AppColors.accent,
      surface: Colors.white,
    );

    return ThemeData(
      useMaterial3: true,
      colorScheme: scheme,
      scaffoldBackgroundColor: Colors.white,
      dividerTheme: const DividerThemeData(
        color: AppColors.lineSoft,
        thickness: 1,
        space: 1,
      ),
      appBarTheme: const AppBarTheme(
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.transparent,
        foregroundColor: AppColors.ink,
        centerTitle: false,
        titleTextStyle: AppText.screenTitle,
      ),
      cardTheme: CardThemeData(
        color: Colors.white,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: const RoundedRectangleBorder(
          borderRadius: AppRadius.xl,
          side: BorderSide(color: AppColors.lineSoft),
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: AppColors.ink,
          foregroundColor: Colors.white,
          minimumSize: const Size.fromHeight(54),
          shape: const RoundedRectangleBorder(borderRadius: AppRadius.lg),
          textStyle: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: AppColors.ink,
          minimumSize: const Size.fromHeight(54),
          side: const BorderSide(color: AppColors.line),
          shape: const RoundedRectangleBorder(borderRadius: AppRadius.lg),
          textStyle: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
        ),
      ),
      // 가운데 팝업: 흰 카드, 모서리 20. 머티리얼 기본의 옅은 색 틴트는 끈다.
      dialogTheme: DialogThemeData(
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.transparent,
        shape: const RoundedRectangleBorder(borderRadius: AppRadius.xl),
        titleTextStyle: const TextStyle(
          color: AppColors.ink,
          fontSize: 17,
          fontWeight: FontWeight.w800,
        ),
        contentTextStyle: const TextStyle(
          color: AppColors.textSubtle,
          fontSize: 14,
          height: 1.5,
        ),
      ),
      // 아래에서 올라오는 시트: 흰 바탕, 위쪽 모서리 24.
      bottomSheetTheme: const BottomSheetThemeData(
        backgroundColor: Colors.white,
        modalBackgroundColor: Colors.white,
        surfaceTintColor: Colors.transparent,
        shape: RoundedRectangleBorder(borderRadius: AppRadius.sheetTop),
        clipBehavior: Clip.antiAlias,
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: Colors.white,
        indicatorColor: AppColors.accent.withValues(alpha: 0.45),
        elevation: 0,
        height: 68,
        labelBehavior: NavigationDestinationLabelBehavior.alwaysShow,
      ),
      chipTheme: const ChipThemeData(
        side: BorderSide(color: AppColors.lineSoft),
        backgroundColor: Colors.white,
      ),
    );
  }
}
