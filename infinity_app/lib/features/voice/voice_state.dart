import 'package:flutter_riverpod/flutter_riverpod.dart';

enum VoiceState {
  idle,
  listening,
  transcribing,
  thinking,
  awaitingApproval,
  speaking,
  alert,
  error
}

final voiceStateProvider = StateProvider<VoiceState>((ref) => VoiceState.idle);
final voicePlaybackEnabledProvider = StateProvider<bool>((ref) => false);
final voiceMutedProvider = StateProvider<bool>((ref) => false);
final voiceNotificationsEnabledProvider = StateProvider<bool>((ref) => false);

String voiceStateLabel(VoiceState state) => switch (state) {
      VoiceState.idle => 'Hazır',
      VoiceState.listening => 'Dinliyor',
      VoiceState.transcribing => 'Ses yazıya çevriliyor',
      VoiceState.thinking => 'Yanıt hazırlanıyor',
      VoiceState.awaitingApproval => 'Onayınız bekleniyor',
      VoiceState.speaking => 'Yanıt seslendiriliyor',
      VoiceState.alert => 'Yeni bildiriminiz var',
      VoiceState.error => 'Ses işlemi başarısız',
    };

List<int> wrapPcm16AsWav(List<int> pcm,
    {int sampleRate = 16000, int channels = 1}) {
  final bytes = List<int>.filled(44 + pcm.length, 0);
  void writeAscii(int offset, String value) {
    for (var i = 0; i < value.length; i++) {
      bytes[offset + i] = value.codeUnitAt(i);
    }
  }

  void write16(int offset, int value) {
    bytes[offset] = value & 0xff;
    bytes[offset + 1] = (value >> 8) & 0xff;
  }

  void write32(int offset, int value) {
    for (var i = 0; i < 4; i++) {
      bytes[offset + i] = (value >> (8 * i)) & 0xff;
    }
  }

  writeAscii(0, 'RIFF');
  write32(4, 36 + pcm.length);
  writeAscii(8, 'WAVE');
  writeAscii(12, 'fmt ');
  write32(16, 16);
  write16(20, 1);
  write16(22, channels);
  write32(24, sampleRate);
  write32(28, sampleRate * channels * 2);
  write16(32, channels * 2);
  write16(34, 16);
  writeAscii(36, 'data');
  write32(40, pcm.length);
  bytes.setRange(44, bytes.length, pcm);
  return bytes;
}
