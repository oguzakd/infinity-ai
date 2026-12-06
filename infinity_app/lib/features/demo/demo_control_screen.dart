import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/auth/auth_state.dart';
import '../../core/design/components.dart';
import '../../core/design/design_tokens.dart';
import '../../core/network/api_client.dart';

class DemoControlScreen extends ConsumerStatefulWidget {
  const DemoControlScreen({super.key});
  @override
  ConsumerState<DemoControlScreen> createState() => _DemoControlScreenState();
}

class _DemoControlScreenState extends ConsumerState<DemoControlScreen> {
  final Set<String> _busy = {};
  final Map<String, Map<String, dynamic>> _results = {};
  static const _scenarios = [
    (
      'customer_email',
      'Yeni müşteri e-postası',
      Icons.mark_email_unread_outlined
    ),
    ('overdue_task', 'Geciken CRM görevi', Icons.schedule_outlined),
    ('critical_stock', 'Kritik stok', Icons.inventory_2_outlined),
    ('delayed_shipment', 'Geciken sevkiyat', Icons.local_shipping_outlined),
    ('offline_device', 'Çevrimdışı cihaz', Icons.devices_outlined),
  ];

  Future<void> _trigger(String key, String label) async {
    final confirmed = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
              title: Text('$label simüle edilsin mi?'),
              content: const Text(
                  'Bu işlem mevcut kurgusal demo kaydını günceller veya yeni bir demo e-posta oluşturur ve tracker bildirimlerini çalıştırır. Gerçek dış sistem çağrısı yapılmaz.'),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(context, false),
                    child: const Text('Vazgeç')),
                FilledButton(
                    onPressed: () => Navigator.pop(context, true),
                    child: const Text('Demo olayını çalıştır'))
              ],
            ));
    if (confirmed != true) return;
    setState(() => _busy.add(key));
    try {
      final result = await ref.read(apiClientProvider).triggerDemoEvent(key);
      if (mounted) setState(() => _results[key] = result);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text(
                '${result['notifications_created'] ?? 0} bildirim oluşturuldu · '
                '${result['websocket_deliveries'] ?? 0} canlı WebSocket teslimi')));
      }
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
            content: Text(
                'Demo olayı çalıştırılamadı. Yalnızca demo yöneticisi ve geliştirme ortamı kullanabilir.')));
      }
    } finally {
      if (mounted) setState(() => _busy.remove(key));
    }
  }

  @override
  Widget build(BuildContext context) {
    final user = ref.watch(authSessionProvider)?.user;
    if (user?.role != 'EXECUTIVE') {
      return Scaffold(
          appBar: AppBar(title: const Text('Demo Kontrolü')),
          body: const EmptyState(
              title: 'Bu alan demo yöneticilerine açıktır.',
              icon: Icons.lock_outline));
    }
    return Scaffold(
        appBar: AppBar(title: const Text('Demo Kontrol Merkezi')),
        body: ListView(padding: const EdgeInsets.all(20), children: [
          const SectionHeader(
              title: 'Proaktif senaryolar',
              subtitle:
                  'Backend demo event uç noktasını çalıştırır; başarı ve teslim sonucu gerçek yanıttan gösterilir.'),
          const SizedBox(height: 14),
          const Card(
              child: Padding(
                  padding: EdgeInsets.all(14),
                  child: Row(children: [
                    Icon(Icons.science_outlined, color: InfinityColors.warning),
                    SizedBox(width: 10),
                    Expanded(
                        child: Text(
                            'SIMULATED · Senaryolar yalnızca kurgusal demo kayıtlarını etkiler. Veritabanı sıfırlanmaz.',
                            style: TextStyle(
                                fontSize: 12, color: InfinityColors.warning))),
                  ]))),
          const SizedBox(height: 12),
          for (final scenario in _scenarios)
            Card(
                child: ListTile(
              leading: Icon(scenario.$3, color: InfinityColors.primary),
              title: Text(scenario.$2),
              subtitle: _results[scenario.$1] == null
                  ? const Text('Hazır olduğunda tetikleyin.')
                  : Text(
                      'Son yanıt: ${_results[scenario.$1]!['notifications_created'] ?? 0} bildirim · '
                      '${_results[scenario.$1]!['websocket_deliveries'] ?? 0} canlı teslim'),
              trailing: FilledButton.tonal(
                  onPressed: _busy.contains(scenario.$1)
                      ? null
                      : () => _trigger(scenario.$1, scenario.$2),
                  child: _busy.contains(scenario.$1)
                      ? const SizedBox(
                          width: 16,
                          height: 16,
                          child: CircularProgressIndicator(strokeWidth: 2))
                      : const Text('Tetikle')),
            )),
        ]));
  }
}
