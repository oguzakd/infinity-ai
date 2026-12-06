import 'package:flutter_test/flutter_test.dart';
import 'package:infinity_ai/features/voice/voice_state.dart';

void main() {
  test('PCM16 input receives a valid little-endian WAV header', () {
    final wav = wrapPcm16AsWav([1, 2, 3, 4]);
    expect(wav.length, 48);
    expect(String.fromCharCodes(wav.sublist(0, 4)), 'RIFF');
    expect(String.fromCharCodes(wav.sublist(8, 12)), 'WAVE');
    expect(wav[40], 4); // data chunk length
    expect(wav[44], 1);
  });

  test('voice states expose Turkish labels', () {
    expect(voiceStateLabel(VoiceState.listening), 'Dinliyor');
    expect(voiceStateLabel(VoiceState.awaitingApproval), 'Onayınız bekleniyor');
    expect(voiceStateLabel(VoiceState.speaking), 'Yanıt seslendiriliyor');
  });
}
