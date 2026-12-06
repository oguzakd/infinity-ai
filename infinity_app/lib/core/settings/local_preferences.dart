import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

final localPreferencesProvider = Provider<LocalPreferences>(
  (ref) => LocalPreferences(),
);

class VoicePreferencesSnapshot {
  const VoicePreferencesSnapshot({
    required this.announcements,
    required this.playback,
    required this.muted,
  });

  final bool announcements;
  final bool playback;
  final bool muted;
}

class LocalPreferences {
  LocalPreferences() : _store = SharedPreferencesAsync();
  final SharedPreferencesAsync _store;

  Future<VoicePreferencesSnapshot> readVoice() async {
    final values = await Future.wait<bool?>([
      _store.getBool('voice_announcements_enabled'),
      _store.getBool('voice_playback_enabled'),
      _store.getBool('voice_muted'),
    ]);
    return VoicePreferencesSnapshot(
      announcements: values[0] ?? false,
      playback: values[1] ?? false,
      muted: values[2] ?? false,
    );
  }

  Future<void> setAnnouncements(bool value) async {
    try {
      await _store.setBool('voice_announcements_enabled', value);
    } catch (_) {}
  }

  Future<void> setPlayback(bool value) async {
    try {
      await _store.setBool('voice_playback_enabled', value);
      await _store.setBool('voice_muted', !value);
    } catch (_) {}
  }

  Future<void> setMuted(bool value) async {
    try {
      await _store.setBool('voice_muted', value);
    } catch (_) {}
  }
}
