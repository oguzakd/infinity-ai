import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/network/api_client.dart';

final healthProvider =
    FutureProvider<bool>((ref) => ref.watch(apiClientProvider).checkHealth());

class HealthScreen extends ConsumerWidget {
  const HealthScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final status = ref.watch(healthProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('Sistem durumu')),
      body: Center(
        child: status.when(
          data: (healthy) => _StatusCard(
            icon: healthy ? Icons.check_circle : Icons.error,
            title: healthy ? 'Infinity AI hazır' : 'Backend yanıt vermedi',
            subtitle: healthy
                ? 'API bağlantısı başarılı'
                : 'Backend adresini ve bağlantıyı kontrol edin.',
            color: healthy ? const Color(0xFF5DE2C5) : Colors.orangeAccent,
          ),
          error: (_, __) => const _StatusCard(
            icon: Icons.cloud_off,
            title: 'Bağlantı kurulamadı',
            subtitle: 'Backend çalışıyor mu? API adresini kontrol edin.',
            color: Colors.orangeAccent,
          ),
          loading: () => const CircularProgressIndicator(),
        ),
      ),
    );
  }
}

class _StatusCard extends StatelessWidget {
  const _StatusCard(
      {required this.icon,
      required this.title,
      required this.subtitle,
      required this.color});
  final IconData icon;
  final String title;
  final String subtitle;
  final Color color;

  @override
  Widget build(BuildContext context) => Card(
        child: Padding(
          padding: const EdgeInsets.all(28),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Icon(icon, size: 42, color: color),
            const SizedBox(height: 14),
            Text(title, style: Theme.of(context).textTheme.titleLarge),
            const SizedBox(height: 8),
            Text(subtitle, textAlign: TextAlign.center),
          ]),
        ),
      );
}
