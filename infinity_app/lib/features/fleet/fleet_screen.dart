import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/design/components.dart';
import '../../core/design/design_tokens.dart';
import '../../core/network/api_client.dart';

class FleetScreen extends ConsumerStatefulWidget {
  const FleetScreen({super.key});
  @override
  ConsumerState<FleetScreen> createState() => _FleetScreenState();
}

class _FleetScreenState extends ConsumerState<FleetScreen> {
  late Future<List<dynamic>> _data;
  @override
  void initState() {
    super.initState();
    _load();
  }

  void _load() => _data = Future.wait([
        ref.read(apiClientProvider).listVehicles(),
        ref.read(apiClientProvider).listFleetCustomers(),
        ref.read(apiClientProvider).listShipments(delayedOnly: true),
        ref.read(apiClientProvider).listOfflineDevices(),
      ]);

  @override
  Widget build(BuildContext context) => Scaffold(
      appBar: AppBar(title: const Text('Araç ve Konum Takibi'), actions: [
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
                  title: 'Filo verisi yüklenemedi',
                  icon: Icons.cloud_off_outlined);
            }
            final data = snapshot.data!;
            final vehicles = data[0] as List<Map<String, dynamic>>;
            final customers = data[1] as List<Map<String, dynamic>>;
            final shipments = data[2] as List<Map<String, dynamic>>;
            final devices = data[3] as List<Map<String, dynamic>>;
            return LayoutBuilder(builder: (context, constraints) {
              final wide = constraints.maxWidth >= 950;
              final chart =
                  _FictionalMap(vehicles: vehicles, customers: customers);
              final detail = Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    _section('Araçlar',
                        vehicles.map((v) => _VehicleRow(row: v)).toList(),
                        empty: 'Bu rolde araç konumları yetkili değil.'),
                    const SizedBox(height: 12),
                    _section(
                        'Geciken sevkiyatlar',
                        shipments
                            .map((s) => ListTile(
                                dense: true,
                                leading: const Icon(
                                    Icons.local_shipping_outlined,
                                    color: InfinityColors.warning),
                                title: Text(
                                    '${s['shipment_number']} · ${s['customer_name']}'),
                                subtitle: Text(
                                    'Kayıtlı tahmine göre gecikme · ${s['expected_at'] ?? ''}')))
                            .toList(),
                        empty: 'Kayıtlı ETA’ya göre geciken sevkiyat yok.'),
                    const SizedBox(height: 12),
                    _section(
                        'Çevrimdışı cihazlar',
                        devices
                            .map((d) => ListTile(
                                dense: true,
                                leading: const Icon(Icons.devices_outlined,
                                    color: InfinityColors.error),
                                title: Text(
                                    '${d['device_code']} · ${d['platform']}'),
                                subtitle: Text(
                                    'Son bağlantı: ${d['last_contact_at'] ?? '—'}')))
                            .toList(),
                        empty: 'Erişilebilir çevrimdışı cihaz yok.'),
                  ]);
              return ListView(padding: const EdgeInsets.all(18), children: [
                const SectionHeader(
                    title: 'Filo ve saha',
                    subtitle:
                        'Konumlar kurgusal demo verisidir; gerçek GPS veya yol rotası yoktur.'),
                const SizedBox(height: 14),
                if (wide)
                  Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Expanded(flex: 7, child: chart),
                    const SizedBox(width: 14),
                    Expanded(flex: 5, child: detail),
                  ])
                else ...[chart, const SizedBox(height: 14), detail],
                const SizedBox(height: 12),
                const Card(
                    child: Padding(
                        padding: EdgeInsets.all(13),
                        child: Text(
                            'Koordinat görünümü yaklaşık şehir merkezi dağılımıdır. Mesafe listeleri varsa kuş uçuşu Haversine ölçüsüdür; yol mesafesi ve trafik hesabı yapılmaz.',
                            style: TextStyle(
                                color: InfinityColors.muted, fontSize: 12)))),
              ]);
            });
          }));

  Widget _section(String title, List<Widget> rows, {required String empty}) =>
      Card(
          child: Padding(
              padding: const EdgeInsets.all(12),
              child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, style: Theme.of(context).textTheme.titleMedium),
                    const SizedBox(height: 7),
                    if (rows.isEmpty)
                      Padding(
                          padding: const EdgeInsets.all(10),
                          child: Text(empty,
                              style: Theme.of(context).textTheme.bodySmall))
                    else
                      ...rows
                  ])));
}

class _VehicleRow extends StatelessWidget {
  const _VehicleRow({required this.row});
  final Map<String, dynamic> row;
  @override
  Widget build(BuildContext context) => ListTile(
      dense: true,
      leading: const Icon(Icons.directions_car_outlined,
          color: InfinityColors.secondary),
      title: Text('${row['vehicle_code']} · ${row['plate']}'),
      subtitle: Text(
          '${row['status']} · ${row['city'] ?? 'konum yok'} · güncelleme ${row['last_updated_at'] ?? 'yok'}'));
}

class _FictionalMap extends StatelessWidget {
  const _FictionalMap({required this.vehicles, required this.customers});
  final List<Map<String, dynamic>> vehicles;
  final List<Map<String, dynamic>> customers;
  @override
  Widget build(BuildContext context) => Card(
      child: Padding(
          padding: const EdgeInsets.all(12),
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              const Icon(Icons.map_outlined, color: InfinityColors.secondary),
              const SizedBox(width: 8),
              Expanded(
                  child: Text('Kurgusal konum dağılımı',
                      style: Theme.of(context).textTheme.titleMedium)),
              const StatePill(label: 'SIMULATED', color: InfinityColors.warning)
            ]),
            const SizedBox(height: 10),
            SizedBox(
                height: 350,
                width: double.infinity,
                child: CustomPaint(
                    painter: _TurkeyPlotPainter(
                        vehicles: vehicles, customers: customers))),
            const SizedBox(height: 8),
            const Wrap(spacing: 14, children: [
              _Legend(color: InfinityColors.secondary, label: 'Araç GPS kaydı'),
              _Legend(
                  color: InfinityColors.primary,
                  label: 'Müşteri şehir merkezi'),
            ]),
          ])));
}

class _Legend extends StatelessWidget {
  const _Legend({required this.color, required this.label});
  final Color color;
  final String label;
  @override
  Widget build(BuildContext context) =>
      Row(mainAxisSize: MainAxisSize.min, children: [
        Icon(Icons.circle, color: color, size: 9),
        const SizedBox(width: 5),
        Text(label, style: Theme.of(context).textTheme.bodySmall)
      ]);
}

class _TurkeyPlotPainter extends CustomPainter {
  const _TurkeyPlotPainter({required this.vehicles, required this.customers});
  final List<Map<String, dynamic>> vehicles;
  final List<Map<String, dynamic>> customers;
  @override
  void paint(Canvas canvas, Size size) {
    final bounds = Rect.fromLTWH(18, 18, size.width - 36, size.height - 36);
    final bg = Paint()..color = InfinityColors.background;
    canvas.drawRRect(
        RRect.fromRectAndRadius(bounds, const Radius.circular(16)), bg);
    final grid = Paint()
      ..color = InfinityColors.outline.withValues(alpha: .55)
      ..strokeWidth = 1;
    for (var i = 1; i < 6; i++) {
      final x = bounds.left + bounds.width * i / 6;
      final y = bounds.top + bounds.height * i / 6;
      canvas.drawLine(Offset(x, bounds.top), Offset(x, bounds.bottom), grid);
      canvas.drawLine(Offset(bounds.left, y), Offset(bounds.right, y), grid);
    }
    final title = TextPainter(
        text: const TextSpan(
            text: 'TÜRKİYE · TEMSİLİ KOORDİNATLAR',
            style: TextStyle(
                color: InfinityColors.muted, fontSize: 10, letterSpacing: .7)),
        textDirection: TextDirection.ltr)
      ..layout();
    title.paint(canvas, Offset(bounds.left + 12, bounds.top + 10));

    Offset project(double lat, double lon) => Offset(
        bounds.left + (lon - 25.5) / (45.0 - 25.5) * bounds.width,
        bounds.bottom - (lat - 35.5) / (42.5 - 35.5) * bounds.height);
    void point(double lat, double lon, Color color, double radius) {
      final xy = project(lat, lon);
      if (!bounds.contains(xy)) return;
      canvas.drawCircle(
          xy, radius + 5, Paint()..color = color.withValues(alpha: .14));
      canvas.drawCircle(xy, radius, Paint()..color = color);
    }

    for (final item in customers) {
      final coords = item['coordinates'];
      if (coords is Map &&
          coords['latitude'] != null &&
          coords['longitude'] != null) {
        point((coords['latitude'] as num).toDouble(),
            (coords['longitude'] as num).toDouble(), InfinityColors.primary, 4);
      }
    }
    for (final item in vehicles) {
      final lat = item['latitude'];
      final lon = item['longitude'];
      if (lat is num && lon is num) {
        point(lat.toDouble(), lon.toDouble(), InfinityColors.secondary, 6);
      }
    }
    final note = TextPainter(
        text: const TextSpan(
            text: 'Yol çizgisi veya trafik verisi içermez',
            style: TextStyle(color: InfinityColors.muted, fontSize: 10)),
        textDirection: TextDirection.ltr)
      ..layout();
    note.paint(
        canvas, Offset(bounds.left + 12, bounds.bottom - note.height - 9));
  }

  @override
  bool shouldRepaint(covariant _TurkeyPlotPainter oldDelegate) =>
      oldDelegate.vehicles != vehicles || oldDelegate.customers != customers;
}
