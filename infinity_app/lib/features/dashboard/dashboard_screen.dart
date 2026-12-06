import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/design/components.dart';
import '../../core/design/design_tokens.dart';
import '../../core/network/api_client.dart';

String dashboardMetricCount(Map? data, String key) {
  if (data == null) return '—';
  final value = data[key];
  if (value is List) return '${value.length}';
  if (value is num) return '$value';
  final count = data['count'];
  return count is num ? '$count' : '0';
}

class DashboardScreen extends ConsumerStatefulWidget {
  const DashboardScreen({super.key});
  @override
  ConsumerState<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends ConsumerState<DashboardScreen> {
  late Future<Map<String, dynamic>> _summary;
  @override
  void initState() {
    super.initState();
    _summary = ref.read(apiClientProvider).dashboardSummary();
  }

  void _refresh() =>
      setState(() => _summary = ref.read(apiClientProvider).dashboardSummary());

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Genel Bakış'), actions: [
          IconButton(
              tooltip: 'Yenile',
              onPressed: _refresh,
              icon: const Icon(Icons.refresh)),
        ]),
        body: FutureBuilder<Map<String, dynamic>>(
            future: _summary,
            builder: (context, snapshot) {
              if (snapshot.connectionState == ConnectionState.waiting) {
                return const LoadingState(label: 'Yetkili özetler yükleniyor…');
              }
              if (snapshot.hasError) {
                return EmptyState(
                    title: 'Özet yüklenemedi',
                    detail: 'Bağlantıyı kontrol edip tekrar deneyin.',
                    icon: Icons.cloud_off_outlined,
                    action: OutlinedButton.icon(
                        onPressed: _refresh,
                        icon: const Icon(Icons.refresh),
                        label: const Text('Yeniden dene')));
              }
              final data = snapshot.data ?? const {};
              return LayoutBuilder(builder: (context, constraints) {
                final columns = constraints.maxWidth >= 1050
                    ? 4
                    : constraints.maxWidth >= 650
                        ? 2
                        : 1;
                final cards = _cards(data);
                return ListView(padding: const EdgeInsets.all(20), children: [
                  SectionHeader(
                      title: 'Günaydın',
                      subtitle:
                          'İş akışınız ve yetkili kayıtlarınız tek yerde.',
                      trailing: FilledButton.icon(
                          onPressed: () => context.go('/assistant'),
                          icon: const Icon(Icons.auto_awesome),
                          label: const Text('Infinity AI ile konuş'))),
                  const SizedBox(height: 20),
                  GridView.builder(
                      shrinkWrap: true,
                      physics: const NeverScrollableScrollPhysics(),
                      gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
                          crossAxisCount: columns,
                          crossAxisSpacing: 12,
                          mainAxisSpacing: 12,
                          mainAxisExtent: columns == 1 ? 160 : 130),
                      itemCount: cards.length,
                      itemBuilder: (context, index) => cards[index]),
                  const SizedBox(height: 16),
                  Wrap(spacing: 10, runSpacing: 10, children: [
                    _Shortcut(
                        label: 'Onay Merkezi',
                        icon: Icons.pending_actions,
                        count:
                            '${(data['pending_approvals'] as Map?)?['count'] ?? 0} bekliyor',
                        route: '/approvals'),
                    const _Shortcut(
                        label: 'Ajan Merkezi',
                        icon: Icons.hub_outlined,
                        count: 'Gerçek yürütme kayıtları',
                        route: '/agents'),
                    const _Shortcut(
                        label: 'Raporlar',
                        icon: Icons.assessment_outlined,
                        count: 'PDF · Excel',
                        route: '/reports'),
                    const _Shortcut(
                        label: 'Şirket Hafızası',
                        icon: Icons.menu_book_outlined,
                        count: 'Kaynaklı arama',
                        route: '/knowledge'),
                  ]),
                  const SizedBox(height: 16),
                  Card(
                      child: Padding(
                          padding: const EdgeInsets.all(16),
                          child: Row(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                const Icon(Icons.info_outline,
                                    color: InfinityColors.secondary),
                                const SizedBox(width: 12),
                                Expanded(
                                    child: Text(
                                        '${data['metric_note'] ?? 'KPI değerleri yetkili yerel kayıtlardan hesaplanır.'}  '
                                        'CRM, ERP, e-posta, sevkiyat ve cihaz verileri kurgusal simülasyondur.',
                                        style: Theme.of(context)
                                            .textTheme
                                            .bodySmall)),
                              ]))),
                ]);
              });
            }),
      );

  List<Widget> _cards(Map<String, dynamic> data) {
    final order = _data(data, 'order_summary');
    final opps = _data(data, 'open_opportunities');
    final tasks = _data(data, 'overdue_tasks');
    final mails = _data(data, 'unanswered_emails');
    final stock = _data(data, 'critical_stock');
    final shipments = _data(data, 'delayed_shipments');
    final devices = _data(data, 'offline_devices');
    final approvals = (data['pending_approvals'] as Map?)?['count'];
    return [
      KpiCard(
          title: 'Kümülatif sipariş değeri',
          value:
              order == null ? '—' : '\$${_money(order['order_value_total'])}',
          detail: order == null
              ? 'Bu veriye erişim yok'
              : '${order['order_count'] ?? 0} sipariş · gelir/ödeme değildir',
          icon: Icons.trending_up_outlined,
          color: InfinityColors.primary),
      KpiCard(
          title: 'Açık fırsatlar',
          value: _count(opps, 'opportunities'),
          detail: opps == null
              ? 'Bu veriye erişim yok'
              : 'Yetki kapsamındaki kayıtlar',
          icon: Icons.rocket_launch_outlined,
          color: InfinityColors.secondary),
      KpiCard(
          title: 'Geciken görevler',
          value: _count(tasks, 'tasks'),
          detail:
              tasks == null ? 'Bu veriye erişim yok' : 'Size atanmış görevler',
          icon: Icons.schedule_outlined,
          color: InfinityColors.warning),
      KpiCard(
          title: 'Yanıtsız e-posta',
          value: _count(mails, 'threads'),
          detail: mails == null
              ? 'Bu veriye erişim yok'
              : 'Simüle e-posta kayıtları',
          icon: Icons.mark_email_unread_outlined,
          color: InfinityColors.secondary),
      KpiCard(
          title: 'Kritik stok',
          value: _count(stock, 'items'),
          detail:
              stock == null ? 'Bu veriye erişim yok' : 'Simüle ERP stokları',
          icon: Icons.inventory_2_outlined,
          color: InfinityColors.error),
      KpiCard(
          title: 'Geciken sevkiyat',
          value: _count(shipments, 'shipments'),
          detail: shipments == null
              ? 'Bu veriye erişim yok'
              : 'Kayıtlı tahmini tarihe göre',
          icon: Icons.local_shipping_outlined,
          color: InfinityColors.warning),
      KpiCard(
          title: 'Çevrimdışı cihaz',
          value: _count(devices, 'devices'),
          detail:
              devices == null ? 'Bu veriye erişim yok' : 'Simüle MDM kayıtları',
          icon: Icons.devices_outlined,
          color: InfinityColors.error),
      KpiCard(
          title: 'Bekleyen onayınız',
          value: '$approvals',
          detail: 'Yalnızca size ait işlem istekleri',
          icon: Icons.pending_actions_outlined,
          color: InfinityColors.primary),
    ];
  }

  Map? _data(Map<String, dynamic> root, String key) {
    final card = root[key];
    if (card is! Map || card['available'] != true || card['data'] is! Map) {
      return null;
    }
    return card['data'] as Map;
  }

  String _count(Map? data, String key) => dashboardMetricCount(data, key);
  String _money(Object? value) {
    final parsed = double.tryParse('$value') ?? 0;
    return parsed
        .toStringAsFixed(0)
        .replaceAllMapped(RegExp(r'\B(?=(\d{3})+(?!\d))'), (match) => ',');
  }
}

class _Shortcut extends StatelessWidget {
  const _Shortcut(
      {required this.label,
      required this.icon,
      required this.count,
      required this.route});
  final String label;
  final IconData icon;
  final String count;
  final String route;
  @override
  Widget build(BuildContext context) => SizedBox(
      width: 230,
      child: Card(
          child: ListTile(
              onTap: () => context.go(route),
              leading: Icon(icon, color: InfinityColors.primary),
              title: Text(label,
                  style: const TextStyle(
                      fontSize: 13, fontWeight: FontWeight.w600)),
              subtitle:
                  Text(count, style: Theme.of(context).textTheme.bodySmall),
              trailing: const Icon(Icons.arrow_forward_ios, size: 14))));
}
