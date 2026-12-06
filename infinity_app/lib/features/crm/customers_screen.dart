import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/network/api_client.dart';

class CustomersScreen extends ConsumerStatefulWidget {
  const CustomersScreen({super.key});
  @override
  ConsumerState<CustomersScreen> createState() => _CustomersScreenState();
}

class _CustomersScreenState extends ConsumerState<CustomersScreen> {
  late Future<List<Map<String, dynamic>>> _customers;
  final _search = TextEditingController();

  @override
  void initState() {
    super.initState();
    _customers = ref.read(apiClientProvider).listCustomers();
  }

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  void _searchCustomers() => setState(() {
        _customers = ref
            .read(apiClientProvider)
            .listCustomers(query: _search.text.trim());
      });

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Müşteriler')),
        body: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 860),
            child: Column(children: [
              Padding(
                  padding: const EdgeInsets.all(16),
                  child: TextField(
                    controller: _search,
                    onSubmitted: (_) => _searchCustomers(),
                    decoration: InputDecoration(
                        labelText: 'Müşteri ara',
                        prefixIcon: const Icon(Icons.search),
                        suffixIcon: IconButton(
                            onPressed: _searchCustomers,
                            icon: const Icon(Icons.arrow_forward))),
                  )),
              Expanded(
                  child: FutureBuilder<List<Map<String, dynamic>>>(
                future: _customers,
                builder: (context, snapshot) {
                  if (snapshot.connectionState != ConnectionState.done) {
                    return const Center(child: CircularProgressIndicator());
                  }
                  if (snapshot.hasError) {
                    return const _EmptyState(
                        text:
                            'Müşteriler yüklenemedi. Yetkinizi ve bağlantıyı kontrol edin.');
                  }
                  final customers = snapshot.data ?? const [];
                  if (customers.isEmpty) {
                    return const _EmptyState(
                        text: 'Bu kapsamda müşteri bulunamadı.');
                  }
                  return ListView.separated(
                    padding: const EdgeInsets.fromLTRB(16, 0, 16, 20),
                    itemCount: customers.length,
                    separatorBuilder: (_, __) => const SizedBox(height: 8),
                    itemBuilder: (context, index) {
                      final customer = customers[index];
                      return Card(
                          child: ListTile(
                        leading: const CircleAvatar(
                            child: Icon(Icons.business_outlined)),
                        title: Text(customer['name'] as String? ?? ''),
                        subtitle: Text(
                            '${customer['customer_id']} · ${customer['sector']} · ${customer['city']}'),
                        trailing: const Icon(Icons.chevron_right),
                        onTap: () =>
                            context.push('/crm/${customer['customer_id']}'),
                      ));
                    },
                  );
                },
              )),
            ]),
          ),
        ),
      );
}

class CustomerDetailScreen extends ConsumerStatefulWidget {
  const CustomerDetailScreen({super.key, required this.customerId});
  final String customerId;

  @override
  ConsumerState<CustomerDetailScreen> createState() =>
      _CustomerDetailScreenState();
}

class _CustomerDetailScreenState extends ConsumerState<CustomerDetailScreen> {
  late Future<Map<String, dynamic>> _customer;
  late Future<List<Map<String, dynamic>>> _activities;

  @override
  void initState() {
    super.initState();
    final api = ref.read(apiClientProvider);
    _customer = api.getCustomer(widget.customerId);
    _activities = api.getCustomerActivities(widget.customerId);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Müşteri bilgisi')),
        body: Center(
            child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 780),
          child: ListView(padding: const EdgeInsets.all(20), children: [
            FutureBuilder<Map<String, dynamic>>(
                future: _customer,
                builder: (context, snapshot) {
                  if (snapshot.connectionState != ConnectionState.done) {
                    return const LinearProgressIndicator();
                  }
                  if (snapshot.hasError) {
                    return const _EmptyState(
                        text: 'Müşteri bilgisi yüklenemedi.');
                  }
                  final customer = snapshot.data ?? const {};
                  return Card(
                      child: Padding(
                          padding: const EdgeInsets.all(22),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(customer['name'] as String? ?? '',
                                  style: Theme.of(context)
                                      .textTheme
                                      .headlineSmall),
                              const SizedBox(height: 8),
                              Text(
                                  '${customer['customer_id']} · ${customer['sector']} · ${customer['city']}'),
                              const SizedBox(height: 14),
                              const Text('SIMULATED CRM — DATABASE BACKED',
                                  style: TextStyle(
                                      color: Color(0xFF62D8C4), fontSize: 11)),
                              if (customer['contact'] is Map) ...[
                                const Divider(height: 26),
                                Text(
                                    '${customer['contact']['name']} · ${customer['contact']['title']}'),
                              ],
                            ],
                          )));
                }),
            const SizedBox(height: 18),
            Text('Son görüşmeler',
                style: Theme.of(context).textTheme.titleLarge),
            const SizedBox(height: 8),
            FutureBuilder<List<Map<String, dynamic>>>(
                future: _activities,
                builder: (context, snapshot) {
                  if (snapshot.connectionState != ConnectionState.done) {
                    return const LinearProgressIndicator();
                  }
                  if (snapshot.hasError) {
                    return const _EmptyState(
                        text: 'Görüşme kayıtları yüklenemedi.');
                  }
                  final rows = snapshot.data ?? const [];
                  if (rows.isEmpty) {
                    return const _EmptyState(
                        text: 'Henüz erişilebilir görüşme kaydı yok.');
                  }
                  return Column(
                      children: rows
                          .map((row) => Card(
                                child: ListTile(
                                  leading: const Icon(Icons.history),
                                  title: Text(row['subject'] as String? ?? ''),
                                  subtitle: Text(
                                      '${row['activity_type']} · ${row['occurred_at']}'),
                                ),
                              ))
                          .toList());
                }),
          ]),
        )),
      );
}

class _EmptyState extends StatelessWidget {
  const _EmptyState({required this.text});
  final String text;
  @override
  Widget build(BuildContext context) => Center(
      child: Padding(
          padding: const EdgeInsets.all(24),
          child: Text(text,
              textAlign: TextAlign.center,
              style: const TextStyle(color: Color(0xFFA6AAC9)))));
}
