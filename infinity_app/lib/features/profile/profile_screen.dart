import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/auth/auth_state.dart';
import '../../core/design/components.dart';
import '../../core/design/design_tokens.dart';
import '../../core/settings/local_preferences.dart';
import '../chat/chat_screen.dart';
import '../voice/voice_state.dart';

class ProfileScreen extends ConsumerWidget {
  const ProfileScreen({super.key});
  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final user = ref.watch(authSessionProvider)?.user;
    return Scaffold(
        appBar: AppBar(title: const Text('Profil ve Ayarlar')),
        body: Center(
            child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 760),
                child: ListView(padding: const EdgeInsets.all(20), children: [
                  Card(
                      child: ListTile(
                          leading: const CircleAvatar(
                              child: Icon(Icons.person_outline)),
                          title: Text(user?.fullName ?? 'Kullanıcı'),
                          subtitle: Text(
                              '${user?.email ?? ''} · ${user?.roleLabel ?? ''}'))),
                  const SizedBox(height: 18),
                  Text('Ses tercihleri',
                      style: Theme.of(context).textTheme.titleLarge),
                  Card(
                      child: SwitchListTile(
                          title: const Text('Yanıtları Türkçe seslendir'),
                          subtitle: const Text(
                              'Sentez kullanılamadığında yazılı yanıt yine gösterilir.'),
                          value: ref.watch(voicePlaybackEnabledProvider),
                          onChanged: (value) {
                            ref
                                .read(voicePlaybackEnabledProvider.notifier)
                                .state = value;
                            ref.read(voiceMutedProvider.notifier).state =
                                !value;
                            ref
                                .read(localPreferencesProvider)
                                .setPlayback(value);
                          })),
                  Card(
                      child: SwitchListTile(
                          title: const Text('Sesli bildirimleri etkinleştir'),
                          subtitle: const Text(
                              'Kapalıyken bildirimler yalnızca ekranda görünür.'),
                          value: ref.watch(voiceNotificationsEnabledProvider),
                          onChanged: (value) {
                            ref
                                .read(
                                    voiceNotificationsEnabledProvider.notifier)
                                .state = value;
                            ref
                                .read(localPreferencesProvider)
                                .setAnnouncements(value);
                          })),
                  const SizedBox(height: 18),
                  Text('Bağlantılar',
                      style: Theme.of(context).textTheme.titleLarge),
                  const Card(
                      child: ListTile(
                          leading: Icon(Icons.cloud_done_outlined,
                              color: InfinityColors.success),
                          title: Text('Infinity AI API'),
                          subtitle: Text('Oturum açık · yetkili backend'))),
                  const Card(
                      child: ListTile(
                          leading: Icon(Icons.science_outlined,
                              color: InfinityColors.warning),
                          title: Text('Demo bağlantıları'),
                          subtitle: Text(
                              'CRM, ERP, e-posta ve sevkiyat kayıtları simüledir'))),
                  const SizedBox(height: 22),
                  FilledButton.tonalIcon(
                      onPressed: () async {
                        await ref.read(authControllerProvider).logout();
                        ref.read(chatMessagesProvider.notifier).state =
                            const [];
                        if (context.mounted) context.go('/');
                      },
                      icon: const Icon(Icons.logout),
                      label: const Text('Güvenli çıkış')),
                  const SizedBox(height: 14),
                  const Center(
                      child: InfinityLogo(size: 32, showWordmark: true)),
                ]))));
  }
}
