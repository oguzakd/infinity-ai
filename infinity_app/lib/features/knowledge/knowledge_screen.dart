import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/network/api_client.dart';

class KnowledgeScreen extends ConsumerStatefulWidget {
  const KnowledgeScreen({super.key});
  @override
  ConsumerState<KnowledgeScreen> createState() => _KnowledgeScreenState();
}

class _KnowledgeScreenState extends ConsumerState<KnowledgeScreen> {
  final _query = TextEditingController();
  List<Map<String, dynamic>> _results = const [];
  bool _loading = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _loadDocuments();
  }

  @override
  void dispose() {
    _query.dispose();
    super.dispose();
  }

  Future<void> _loadDocuments() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final rows = await ref.read(apiClientProvider).listKnowledge();
      if (mounted) setState(() => _results = rows);
    } catch (_) {
      if (mounted) setState(() => _error = 'Bilgi kaynakları yüklenemedi.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _search() async {
    final query = _query.text.trim();
    if (query.length < 2) {
      await _loadDocuments();
      return;
    }
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final rows = await ref.read(apiClientProvider).searchKnowledge(query);
      if (mounted) setState(() => _results = rows);
    } catch (_) {
      if (mounted) setState(() => _error = 'Bilgi araması yapılamadı.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Şirket Bilgisi')),
        body: Center(
            child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 900),
          child: Column(children: [
            Padding(
                padding: const EdgeInsets.all(16),
                child: TextField(
                    controller: _query,
                    textInputAction: TextInputAction.search,
                    onSubmitted: (_) => _search(),
                    decoration: InputDecoration(
                        labelText: 'Politika, ürün veya prosedür ara',
                        prefixIcon: const Icon(Icons.search),
                        suffixIcon: IconButton(
                            onPressed: _search,
                            tooltip: 'Ara',
                            icon: const Icon(Icons.arrow_forward))))),
            if (_loading) const LinearProgressIndicator(minHeight: 2),
            if (_error != null)
              Padding(padding: const EdgeInsets.all(12), child: Text(_error!)),
            Expanded(
                child: _results.isEmpty
                    ? Center(
                        child: Text(_error == null
                            ? 'Erişilebilir kaynak bulunamadı.'
                            : 'Aramayı tekrar deneyin.'))
                    : ListView.builder(
                        padding: const EdgeInsets.fromLTRB(16, 0, 16, 20),
                        itemCount: _results.length,
                        itemBuilder: (context, index) {
                          final row = _results[index];
                          final title =
                              row['title'] as String? ?? 'Bilgi kaynağı';
                          final snippet = row['snippet'] as String? ??
                              row['summary'] as String? ??
                              '';
                          return Card(
                              child: ListTile(
                            leading: const Icon(Icons.menu_book_outlined),
                            title: Text(title),
                            subtitle: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  if (snippet.isNotEmpty) ...[
                                    const SizedBox(height: 6),
                                    Text(snippet,
                                        maxLines: 5,
                                        overflow: TextOverflow.ellipsis)
                                  ],
                                  const SizedBox(height: 7),
                                  Text(
                                      'Kaynak: ${row['source_reference'] ?? row['document_id'] ?? row['source'] ?? 'yerel demo bilgi tabanı'}',
                                      style: const TextStyle(
                                          fontSize: 11,
                                          color: Color(0xFFAAAED0))),
                                ]),
                          ));
                        },
                      )),
          ]),
        )),
      );
}
