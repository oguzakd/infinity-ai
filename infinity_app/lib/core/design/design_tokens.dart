import 'package:flutter/material.dart';

abstract final class InfinityColors {
  static const background = Color(0xFF0B1020);
  static const surface = Color(0xFF111827);
  static const elevated = Color(0xFF192235);
  static const primary = Color(0xFF9B7BFF);
  static const secondary = Color(0xFF5FD6E8);
  static const text = Color(0xFFF8FAFC);
  static const muted = Color(0xFF9AA8BC);
  static const success = Color(0xFF3DD598);
  static const warning = Color(0xFFF4B860);
  static const error = Color(0xFFFF6B78);
  static const outline = Color(0xFF2A3850);
}

abstract final class InfinitySpace {
  static const xxs = 4.0;
  static const xs = 8.0;
  static const sm = 12.0;
  static const md = 16.0;
  static const lg = 24.0;
  static const xl = 32.0;
  static const xxl = 48.0;
}

abstract final class InfinityBreakpoints {
  static const compact = 640.0;
  static const medium = 900.0;
  static const expanded = 1200.0;
}

@immutable
class InfinityThemeExtension extends ThemeExtension<InfinityThemeExtension> {
  const InfinityThemeExtension({
    this.surface = InfinityColors.surface,
    this.elevatedSurface = InfinityColors.elevated,
    this.outline = InfinityColors.outline,
    this.mutedText = InfinityColors.muted,
    this.success = InfinityColors.success,
    this.warning = InfinityColors.warning,
    this.error = InfinityColors.error,
  });

  final Color surface;
  final Color elevatedSurface;
  final Color outline;
  final Color mutedText;
  final Color success;
  final Color warning;
  final Color error;

  @override
  InfinityThemeExtension copyWith(
          {Color? surface,
          Color? elevatedSurface,
          Color? outline,
          Color? mutedText,
          Color? success,
          Color? warning,
          Color? error}) =>
      InfinityThemeExtension(
        surface: surface ?? this.surface,
        elevatedSurface: elevatedSurface ?? this.elevatedSurface,
        outline: outline ?? this.outline,
        mutedText: mutedText ?? this.mutedText,
        success: success ?? this.success,
        warning: warning ?? this.warning,
        error: error ?? this.error,
      );

  @override
  InfinityThemeExtension lerp(
      ThemeExtension<InfinityThemeExtension>? other, double t) {
    if (other is! InfinityThemeExtension) return this;
    return InfinityThemeExtension(
      surface: Color.lerp(surface, other.surface, t)!,
      elevatedSurface: Color.lerp(elevatedSurface, other.elevatedSurface, t)!,
      outline: Color.lerp(outline, other.outline, t)!,
      mutedText: Color.lerp(mutedText, other.mutedText, t)!,
      success: Color.lerp(success, other.success, t)!,
      warning: Color.lerp(warning, other.warning, t)!,
      error: Color.lerp(error, other.error, t)!,
    );
  }
}

ThemeData buildInfinityTheme() {
  final scheme = ColorScheme.fromSeed(
    seedColor: InfinityColors.primary,
    brightness: Brightness.dark,
    surface: InfinityColors.surface,
    primary: InfinityColors.primary,
    secondary: InfinityColors.secondary,
    error: InfinityColors.error,
  );
  return ThemeData(
    useMaterial3: true,
    brightness: Brightness.dark,
    scaffoldBackgroundColor: InfinityColors.background,
    colorScheme: scheme,
    extensions: const [InfinityThemeExtension()],
    fontFamily: 'Aptos',
    textTheme: const TextTheme(
      headlineLarge: TextStyle(
          fontSize: 32,
          fontWeight: FontWeight.w700,
          letterSpacing: -0.7,
          color: InfinityColors.text),
      headlineMedium: TextStyle(
          fontSize: 25,
          fontWeight: FontWeight.w600,
          letterSpacing: -0.4,
          color: InfinityColors.text),
      titleLarge: TextStyle(
          fontSize: 20,
          fontWeight: FontWeight.w600,
          color: InfinityColors.text),
      titleMedium: TextStyle(
          fontSize: 16,
          fontWeight: FontWeight.w600,
          color: InfinityColors.text),
      bodyLarge:
          TextStyle(fontSize: 15, height: 1.5, color: InfinityColors.text),
      bodyMedium:
          TextStyle(fontSize: 14, height: 1.45, color: InfinityColors.text),
      bodySmall:
          TextStyle(fontSize: 12, height: 1.4, color: InfinityColors.muted),
      labelLarge: TextStyle(fontSize: 14, fontWeight: FontWeight.w600),
    ),
    appBarTheme: const AppBarTheme(
      backgroundColor: InfinityColors.background,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      centerTitle: false,
      titleTextStyle: TextStyle(
          fontSize: 18,
          fontWeight: FontWeight.w600,
          color: InfinityColors.text),
      iconTheme: IconThemeData(color: InfinityColors.text),
    ),
    cardTheme: CardThemeData(
      color: InfinityColors.surface,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(20),
        side: const BorderSide(color: InfinityColors.outline, width: 0.8),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: InfinityColors.elevated,
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
      border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(16),
          borderSide: const BorderSide(color: InfinityColors.outline)),
      enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(16),
          borderSide: const BorderSide(color: InfinityColors.outline)),
      focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(16),
          borderSide:
              const BorderSide(color: InfinityColors.primary, width: 1.5)),
      labelStyle: const TextStyle(color: InfinityColors.muted),
    ),
    filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
      backgroundColor: InfinityColors.primary,
      foregroundColor: Colors.white,
      padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 14),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
    )),
    outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
      foregroundColor: InfinityColors.text,
      side: const BorderSide(color: InfinityColors.outline),
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 13),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
    )),
    snackBarTheme: SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      backgroundColor: InfinityColors.elevated,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
    ),
  );
}
