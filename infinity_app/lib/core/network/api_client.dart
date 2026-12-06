import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'dart:typed_data';

import '../auth/auth_state.dart';
import '../config/app_config.dart';

final dioProvider = authenticatedDioProvider;

class ApiClient {
  ApiClient(this._dio);
  final Dio _dio;

  Future<bool> checkHealth() async {
    final response = await _dio.get<Map<String, dynamic>>('/api/v1/health');
    return response.data?['status'] == 'ok';
  }

  Future<ChatReply> sendMessage(String message,
      {String? conversationId}) async {
    final response =
        await _dio.post<Map<String, dynamic>>('/api/v1/chat', data: {
      'message': message,
      if (conversationId != null) 'conversation_id': conversationId,
    });
    return ChatReply.fromJson(response.data ?? const {});
  }

  Future<String> transcribeAudio(Uint8List wavBytes) async {
    final form = FormData.fromMap(
        {'file': MultipartFile.fromBytes(wavBytes, filename: 'recording.wav')});
    final response = await _dio.post<Map<String, dynamic>>(
        '/api/v1/voice/transcribe',
        data: form,
        options: Options(contentType: 'multipart/form-data'));
    return response.data?['text'] as String? ?? '';
  }

  Future<Uint8List> synthesizeSpeech(String text) async {
    final response = await _dio.post<List<int>>('/api/v1/voice/synthesize',
        data: {'text': text},
        options: Options(responseType: ResponseType.bytes));
    return Uint8List.fromList(response.data ?? const <int>[]);
  }

  Future<List<Map<String, dynamic>>> listConversations() async {
    final response =
        await _dio.get<Map<String, dynamic>>('/api/v1/conversations');
    return _maps(response.data?['conversations']);
  }

  Future<Map<String, dynamic>> createConversation(
      {String title = 'Yeni konuşma'}) async {
    final response = await _dio.post<Map<String, dynamic>>(
        '/api/v1/conversations',
        data: {'title': title});
    return response.data ?? const {};
  }

  Future<Map<String, dynamic>> getConversation(String id) async {
    final response =
        await _dio.get<Map<String, dynamic>>('/api/v1/conversations/$id');
    return response.data ?? const {};
  }

  Future<Map<String, dynamic>> archiveConversation(String id) async {
    final response = await _dio.patch<Map<String, dynamic>>(
        '/api/v1/conversations/$id',
        data: const {'archived': true});
    return response.data ?? const {};
  }

  Future<Map<String, dynamic>> renameConversation(
      String id, String title) async {
    final response = await _dio.patch<Map<String, dynamic>>(
        '/api/v1/conversations/$id',
        data: {'title': title});
    return response.data ?? const {};
  }

  Future<List<Map<String, dynamic>>> listCustomers({String? query}) async {
    final response = await _dio.get<Map<String, dynamic>>(
        '/api/v1/crm/customers',
        queryParameters: {if (query != null && query.isNotEmpty) 'q': query});
    return _maps(response.data?['customers']);
  }

  Future<Map<String, dynamic>> getCustomer(String id) async {
    final response =
        await _dio.get<Map<String, dynamic>>('/api/v1/crm/customers/$id');
    return response.data ?? const {};
  }

  Future<List<Map<String, dynamic>>> getCustomerActivities(String id) async {
    final response = await _dio
        .get<Map<String, dynamic>>('/api/v1/crm/customers/$id/activities');
    return _maps(response.data?['activities']);
  }

  Future<List<Map<String, dynamic>>> listPendingActions({
    bool includeCompleted = false,
  }) async {
    final response = await _dio.get<Map<String, dynamic>>('/api/v1/crm/actions',
        queryParameters: {'include_completed': includeCompleted});
    return _maps(response.data?['actions']);
  }

  Future<Map<String, dynamic>> approveAction(String id) async {
    final response = await _dio
        .post<Map<String, dynamic>>('/api/v1/crm/actions/$id/approve');
    return response.data ?? const {};
  }

  Future<Map<String, dynamic>> rejectAction(String id) async {
    final response =
        await _dio.post<Map<String, dynamic>>('/api/v1/crm/actions/$id/reject');
    return response.data ?? const {};
  }

  Future<List<Map<String, dynamic>>> listReminders(
      {bool includeCompleted = false}) async {
    final response = await _dio.get<Map<String, dynamic>>('/api/v1/reminders',
        queryParameters: {'include_completed': includeCompleted});
    return _maps(response.data?['reminders']);
  }

  Future<Map<String, dynamic>> prepareReminder(
      String title, DateTime dueAt) async {
    final response = await _dio
        .post<Map<String, dynamic>>('/api/v1/reminders/prepare', data: {
      'title': title,
      'due_at': dueAt.toUtc().toIso8601String(),
    });
    return response.data ?? const {};
  }

  Future<void> completeReminder(String id) async {
    await _dio.post<void>('/api/v1/reminders/$id/complete');
  }

  Future<List<Map<String, dynamic>>> listReports() async {
    final response = await _dio.get<Map<String, dynamic>>('/api/v1/reports');
    return _maps(response.data?['reports']);
  }

  Future<Map<String, dynamic>> createReport(
      {required String fileFormat}) async {
    final now = DateTime.now();
    final response = await _dio
        .post<Map<String, dynamic>>('/api/v1/reports', queryParameters: {
      'report_type': 'sales'
    }, data: {
      'file_format': fileFormat,
      'date_from':
          DateTime(now.year, now.month).toIso8601String().substring(0, 10),
      'date_to': DateTime(now.year, now.month + 1, 0)
          .toIso8601String()
          .substring(0, 10),
    });
    return Map<String, dynamic>.from(
        response.data?['report'] as Map? ?? const {});
  }

  Future<Uint8List> downloadReport(String id) async {
    final response = await _dio.get<List<int>>('/api/v1/reports/$id/download',
        options: Options(responseType: ResponseType.bytes));
    return Uint8List.fromList(response.data ?? const <int>[]);
  }

  Future<List<Map<String, dynamic>>> searchKnowledge(String query) async {
    final response = await _dio.get<Map<String, dynamic>>(
        '/api/v1/knowledge/search',
        queryParameters: {'q': query, 'limit': 8});
    return _maps(response.data?['results']);
  }

  Future<List<Map<String, dynamic>>> listKnowledge({String? query}) async {
    final response = await _dio.get<Map<String, dynamic>>('/api/v1/knowledge',
        queryParameters: {if (query?.isNotEmpty == true) 'q': query});
    return _maps(response.data?['documents']);
  }

  Future<Map<String, dynamic>> dashboardSummary() async {
    final response =
        await _dio.get<Map<String, dynamic>>('/api/v1/dashboard/summary');
    return response.data ?? const {};
  }

  Future<Map<String, dynamic>> erpSummary() async {
    final response =
        await _dio.get<Map<String, dynamic>>('/api/v1/erp/summary');
    return response.data ?? const {};
  }

  Future<List<Map<String, dynamic>>> listErpOrders({String? status}) async {
    final response = await _dio.get<Map<String, dynamic>>('/api/v1/erp/orders',
        queryParameters: {if (status != null) 'status': status, 'limit': 50});
    return _maps(response.data?['orders']);
  }

  Future<List<Map<String, dynamic>>> listCriticalStock() async {
    final response =
        await _dio.get<Map<String, dynamic>>('/api/v1/erp/critical-stock');
    return _maps(response.data?['items']);
  }

  Future<List<Map<String, dynamic>>> listReceivables(
      {bool overdueOnly = true}) async {
    final response = await _dio.get<Map<String, dynamic>>(
        '/api/v1/erp/receivables',
        queryParameters: {'overdue_only': overdueOnly, 'limit': 50});
    return _maps(response.data?['invoices']);
  }

  Future<List<Map<String, dynamic>>> listUnansweredMail() async {
    final response =
        await _dio.get<Map<String, dynamic>>('/api/v1/mail/unanswered');
    return _maps(response.data?['threads']);
  }

  Future<Map<String, dynamic>> getMailThread(String id) async {
    final response =
        await _dio.get<Map<String, dynamic>>('/api/v1/mail/threads/$id');
    return Map<String, dynamic>.from(
        response.data?['thread'] as Map? ?? const {});
  }

  Future<Map<String, dynamic>> prepareMailReply(String threadId, String body,
      {String? reportId}) async {
    final response = await _dio
        .post<Map<String, dynamic>>('/api/v1/mail/replies/prepare', data: {
      'thread_id': threadId,
      'body': body,
      if (reportId != null) 'report_id': reportId
    });
    return response.data ?? const {};
  }

  Future<List<Map<String, dynamic>>> listVehicles() async {
    final response =
        await _dio.get<Map<String, dynamic>>('/api/v1/fleet/vehicles');
    return _maps(response.data?['vehicles']);
  }

  Future<List<Map<String, dynamic>>> listFleetCustomers() async {
    final response =
        await _dio.get<Map<String, dynamic>>('/api/v1/fleet/customers');
    return _maps(response.data?['customers']);
  }

  Future<List<Map<String, dynamic>>> listOfflineDevices() async {
    final response =
        await _dio.get<Map<String, dynamic>>('/api/v1/fleet/devices/offline');
    return _maps(response.data?['devices']);
  }

  Future<List<Map<String, dynamic>>> listShipments(
      {bool delayedOnly = false}) async {
    final response = await _dio.get<Map<String, dynamic>>(
        '/api/v1/fleet/shipments',
        queryParameters: {'delayed_only': delayedOnly, 'limit': 50});
    return _maps(response.data?['shipments']);
  }

  Future<Map<String, dynamic>> triggerDemoEvent(String eventType) async {
    final response = await _dio.post<Map<String, dynamic>>(
        '/api/v1/demo/events/$eventType',
        data: const {'note': 'Infinity AI Phase 05 demo control'});
    return response.data ?? const {};
  }

  Future<List<Map<String, dynamic>>> listAgents() async {
    final response = await _dio.get<Map<String, dynamic>>('/api/v1/agents');
    return _maps(response.data?['agents']);
  }

  Future<List<Map<String, dynamic>>> listAgentExecutions(
      {int limit = 30}) async {
    final response = await _dio.get<Map<String, dynamic>>(
        '/api/v1/agents/executions',
        queryParameters: {'limit': limit});
    return _maps(response.data?['executions']);
  }

  Future<Map<String, dynamic>> listNotifications(
      {bool unreadOnly = false}) async {
    final response = await _dio.get<Map<String, dynamic>>(
        '/api/v1/notifications',
        queryParameters: {'unread_only': unreadOnly});
    return response.data ?? const {};
  }

  Future<Map<String, dynamic>> markNotificationRead(String id) async {
    final response = await _dio
        .patch<Map<String, dynamic>>('/api/v1/notifications/$id/read');
    return response.data ?? const {};
  }

  Future<Uri> createEventsWebSocketUri() async {
    final response =
        await _dio.post<Map<String, dynamic>>('/api/v1/events/ticket');
    final ticket = response.data?['ticket'] as String?;
    if (ticket == null || ticket.isEmpty) {
      throw StateError('WebSocket bileti alınamadı.');
    }
    final base = Uri.parse(AppConfig.apiBaseUrl);
    return base.replace(
        scheme: base.scheme == 'https' ? 'wss' : 'ws',
        path: '/api/v1/events',
        queryParameters: {'ticket': ticket},
        fragment: '');
  }

  static List<Map<String, dynamic>> _maps(dynamic value) =>
      (value as List<dynamic>? ?? const [])
          .whereType<Map>()
          .map((row) => Map<String, dynamic>.from(row))
          .toList(growable: false);
}

final apiClientProvider =
    Provider<ApiClient>((ref) => ApiClient(ref.watch(dioProvider)));

class ChatReply {
  const ChatReply(
      {required this.message,
      required this.conversationId,
      required this.provider,
      required this.model,
      this.executionId = '',
      this.toolCount = 0,
      this.selectedAgents = const [],
      this.integrationMode = 'LOCAL'});
  final String message;
  final String conversationId;
  final String provider;
  final String model;
  final String executionId;
  final int toolCount;
  final List<String> selectedAgents;
  final String integrationMode;

  factory ChatReply.fromJson(Map<String, dynamic> json) {
    final message =
        Map<String, dynamic>.from(json['message'] as Map? ?? const {});
    return ChatReply(
      message: message['content'] as String? ?? '',
      conversationId: json['conversation_id'] as String? ?? '',
      provider: message['provider'] as String? ?? '',
      model: message['model'] as String? ?? '',
      executionId: json['agent_execution_id'] as String? ?? '',
      toolCount: json['tool_count'] as int? ?? 0,
      selectedAgents: (json['selected_agents'] as List<dynamic>? ?? const [])
          .whereType<String>()
          .toList(),
      integrationMode: json['integration_mode'] as String? ?? 'LOCAL',
    );
  }
}
