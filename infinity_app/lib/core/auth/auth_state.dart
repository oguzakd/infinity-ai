import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../config/app_config.dart';

class AuthUser {
  const AuthUser(
      {required this.id,
      required this.email,
      required this.fullName,
      required this.role,
      required this.organizationId,
      this.departmentId});

  final String id;
  final String email;
  final String fullName;
  final String role;
  final String organizationId;
  final String? departmentId;

  factory AuthUser.fromJson(Map<String, dynamic> json) => AuthUser(
        id: json['id'] as String? ?? '',
        email: json['email'] as String? ?? '',
        fullName: json['full_name'] as String? ?? '',
        role: json['role'] as String? ?? '',
        organizationId: json['organization_id'] as String? ?? '',
        departmentId: json['department_id'] as String?,
      );

  String get roleLabel => switch (role) {
        'EXECUTIVE' => 'Yönetici',
        'EXECUTIVE_ASSISTANT' => 'Yönetici Asistanı',
        'SALES_DIRECTOR' => 'Satış Direktörü',
        'SALES_REPRESENTATIVE' => 'Satış Temsilcisi',
        _ => 'Kullanıcı',
      };
}

class AuthSession {
  const AuthSession(
      {required this.accessToken,
      required this.refreshToken,
      required this.user});
  final String accessToken;
  final String refreshToken;
  final AuthUser user;

  factory AuthSession.fromJson(Map<String, dynamic> json) => AuthSession(
        accessToken: json['access_token'] as String? ?? '',
        refreshToken: json['refresh_token'] as String? ?? '',
        user: AuthUser.fromJson(
            Map<String, dynamic>.from(json['user'] as Map? ?? const {})),
      );
}

final authSessionProvider = StateProvider<AuthSession?>((ref) => null);

final rawDioProvider = Provider<Dio>((ref) => Dio(BaseOptions(
      baseUrl: AppConfig.apiBaseUrl,
      connectTimeout: const Duration(seconds: 8),
      receiveTimeout: const Duration(seconds: 45),
      headers: {'Content-Type': 'application/json'},
    )));

final authenticatedDioProvider = Provider<Dio>((ref) {
  final raw = ref.watch(rawDioProvider);
  late final Dio dio;
  Future<AuthSession?>? refreshing;

  Future<AuthSession?> refreshSession() {
    if (refreshing != null) return refreshing!;
    final completer = Completer<AuthSession?>();
    refreshing = completer.future;
    () async {
      try {
        final current = ref.read(authSessionProvider);
        if (current == null) {
          completer.complete(null);
        } else {
          final response = await raw.post<Map<String, dynamic>>(
              '/api/v1/auth/refresh',
              data: {'refresh_token': current.refreshToken});
          final next = AuthSession.fromJson(response.data ?? const {});
          ref.read(authSessionProvider.notifier).state = next;
          completer.complete(next);
        }
      } catch (_) {
        ref.read(authSessionProvider.notifier).state = null;
        completer.complete(null);
      } finally {
        refreshing = null;
      }
    }();
    return refreshing!;
  }

  dio = Dio(BaseOptions(
    baseUrl: AppConfig.apiBaseUrl,
    connectTimeout: const Duration(seconds: 8),
    receiveTimeout: const Duration(seconds: 45),
    headers: {'Content-Type': 'application/json'},
  ));
  dio.interceptors.add(InterceptorsWrapper(
    onRequest: (options, handler) {
      final session = ref.read(authSessionProvider);
      if (session != null) {
        options.headers['Authorization'] = 'Bearer ${session.accessToken}';
      }
      handler.next(options);
    },
    onError: (error, handler) async {
      if (error.response?.statusCode != 401 ||
          error.requestOptions.path.endsWith('/auth/refresh') ||
          error.requestOptions.path.endsWith('/auth/login')) {
        handler.next(error);
        return;
      }
      final session = await refreshSession();
      if (session == null) {
        handler.next(error);
        return;
      }
      try {
        final options = error.requestOptions;
        options.headers['Authorization'] = 'Bearer ${session.accessToken}';
        handler.resolve(await dio.fetch<dynamic>(options));
      } on DioException catch (retryError) {
        handler.next(retryError);
      }
    },
  ));
  return dio;
});

class AuthRepository {
  AuthRepository(this._rawDio, this._authenticatedDio);
  final Dio _rawDio;
  final Dio _authenticatedDio;

  Future<AuthSession> login(String email, String password) async {
    final response = await _rawDio.post<Map<String, dynamic>>(
        '/api/v1/auth/login',
        data: {'email': email.trim(), 'password': password});
    return AuthSession.fromJson(response.data ?? const {});
  }

  Future<void> logout(AuthSession session) async {
    try {
      await _authenticatedDio.post<void>('/api/v1/auth/logout');
    } finally {
      // Tokens intentionally remain in memory only; a reload starts signed out.
    }
  }
}

final authRepositoryProvider = Provider<AuthRepository>((ref) => AuthRepository(
    ref.watch(rawDioProvider), ref.watch(authenticatedDioProvider)));

class AuthController {
  AuthController(this._ref);
  final Ref _ref;

  Future<void> login(String email, String password) async {
    final session =
        await _ref.read(authRepositoryProvider).login(email, password);
    _ref.read(authSessionProvider.notifier).state = session;
  }

  Future<void> logout() async {
    final session = _ref.read(authSessionProvider);
    if (session != null) {
      try {
        await _ref.read(authRepositoryProvider).logout(session);
      } finally {
        _ref.read(authSessionProvider.notifier).state = null;
      }
    }
  }
}

final authControllerProvider =
    Provider<AuthController>((ref) => AuthController(ref));
