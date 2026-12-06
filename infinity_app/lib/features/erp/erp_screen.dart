import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/design/components.dart';
import '../../core/design/design_tokens.dart';
import '../../core/network/api_client.dart';

class ErpScreen extends ConsumerStatefulWidget {
  const ErpScreen({super.key});
  @override
  ConsumerState<ErpScreen> createState() => _ErpScreenState();
}

class _ErpScreenState extends ConsumerState<ErpScreen> {
  late Future<List<dynamic>> _data;
  int _tab = 0;
  @override
  void initState() {
    super.initState();
    _load();
  }

  void _load() => _data = Future.wait([
        ref.read(apiClientProvider).erpSummary(),
        ref.read(apiClientProvider).listErpOrders(),
        ref.read(apiClientProvider).listCriticalStock(),
        ref.read(apiClientProvider).listReceivables(overdueOnly: false),
      ]);

  @override
  Widget build(BuildContext context) => Scaffold(
      appBar: AppBar(title: const Text('ERP ve Satışlar'), actions: [
        IconButton(
            tooltip: 'Yenile',
            onPressed: () => setState(_load),
            icon: const Icon(Icons.refresh))
      ]),
      body: FutureBuilder<List<dynamic>>(
          future: _data,
          builder: (context, snapshot) {
            if (snapshot.connectionState == ConnectionState.waiting) {
              return const LoadingState();
            }
            if (snapshot.hasError) {
              return const EmptyState(
                  title: 'ERP verileri yüklenemedi',
                  icon: Icons.cloud_off_outlined);
            }
            final rows = snapshot.data!;
            final summary = rows[0] as Map<String, dynamic>;
            final orders = rows[1] as List<Map<String, dynamic>>;
            final stock = rows[2] as List<Map<String, dynamic>>;
            final invoices = rows[3] as List<Map<String, dynamic>>;
            return ListView(padding: const EdgeInsets.all(20), children: [
              const SectionHeader(
                  title: 'Satış ve operasyon verileri',
                  subtitle: 'Kurgusal ERP kayıtları · simüle bağlantı'),
              const SizedBox(height: 16),
              Wrap(spacing: 12, runSpacing: 12, children: [
                SizedBox(
                    width: 245,
                    height: 130,
                    child: KpiCard(
                        title: 'Sipariş değeri',
                        value: summary['order_value_total'] == null
                            ? '—'
                            : '\$${_number(summary['order_value_total'])}',
                        detail:
                            '${summary['order_count'] ?? 0} sipariş · sipariş tutarı',
                        icon: Icons.shopping_bag_outlined)),
                SizedBox(
                    width: 245,
                    height: 130,
                    child: KpiCard(
                        title: 'Kritik stok ürünü',
                        value: '${stock.length}',
                        detail: 'Kayıtlı kritik eşiğe göre',
                        icon: Icons.inventory_2_outlined,
                        color: InfinityColors.error)),
                SizedBox(
                    width: 245,
                    height: 130,
                    child: KpiCard(
                        title: 'Açık faturalar',
                        value: '${invoices.length}',
                        detail: 'Ödenmemiş veya kısmi',
                        icon: Icons.receipt_long_outlined,
                        color: InfinityColors.warning)),
              ]),
              const SizedBox(height: 14),
              Card(
                  child: Padding(
                      padding: const EdgeInsets.all(13),
                      child: Text(
                          summary['definition'] as String? ??
                              'Sipariş değeri tahsilat veya gelir değildir.',
                          style: Theme.of(context).textTheme.bodySmall))),
              const SizedBox(height: 14),
              SegmentedButton<int>(
                  segments: const [
                    ButtonSegment(
                        value: 0,
                        label: Text('Siparişler'),
                        icon: Icon(Icons.shopping_bag_outlined)),
                    ButtonSegment(
                        value: 1,
                        label: Text('Kritik stok'),
                        icon: Icon(Icons.inventory_outlined)),
                    ButtonSegment(
                        value: 2,
                        label: Text('Alacaklar'),
                        icon: Icon(Icons.receipt_long_outlined)),
                  ],
                  selected: {
                    _tab
                  },
                  onSelectionChanged: (value) =>
                      setState(() => _tab = value.first)),
              const SizedBox(height: 12),
              if (_tab == 0 && orders.isEmpty)
                const EmptyState(title: 'Görüntülenecek sipariş yok'),
              if (_tab == 0)
                for (final item in orders)
                  Card(
                      child: ListTile(
                          leading: const Icon(Icons.shopping_bag_outlined,
                              color: InfinityColors.primary),
                          title: Text(
                              '${item['order_number']} · ${item['customer_name'] ?? ''}'),
                          subtitle: Text(
                              '${item['status']} · ${item['ordered_at'] ?? ''} · ${item['customer_id'] ?? ''}'),
                          trailing: Text('\$${_number(item['order_total'])}',
                              style: const TextStyle(
                                  fontWeight: FontWeight.w700)))),
              if (_tab == 1 && stock.isEmpty)
                const EmptyState(title: 'Kritik seviyede stok bulunmuyor'),
              if (_tab == 1)
                for (final item in stock)
                  Card(
                      child: ListTile(
                          leading: const Icon(Icons.warning_amber_rounded,
                              color: InfinityColors.error),
                          title: Text(
                              '${item['product'] ?? 'Ürün'} · ${item['sku'] ?? ''}'),
                          subtitle: Text(
                              '${item['warehouse'] ?? ''} deposu · kritik eşik ${item['critical_quantity']}'),
                          trailing: Text('${item['quantity']}',
                              style: const TextStyle(
                                  fontSize: 18, fontWeight: FontWeight.w700)))),
              if (_tab == 2 && invoices.isEmpty)
                const EmptyState(title: 'Açık fatura görünmüyor'),
              if (_tab == 2)
                for (final item in invoices)
                  Card(
                      child: ListTile(
                          leading: const Icon(Icons.receipt_long_outlined,
                              color: InfinityColors.warning),
                          title: Text(
                              '${item['invoice_number']} · ${item['customer_name'] ?? ''}'),
                          subtitle: Text(
                              '${item['payment_status']} · vade ${item['due_at'] ?? ''}'),
                          trailing: Text('\$${_number(item['amount'])}',
                              style: const TextStyle(
                                  fontWeight: FontWeight.w700)))),
            ]);
          }));

  String _number(Object? value) => (double.tryParse('$value') ?? 0)
      .toStringAsFixed(0)
      .replaceAllMapped(RegExp(r'\B(?=(\d{3})+(?!\d))'), (_) => ',');
}
