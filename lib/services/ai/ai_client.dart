import 'dart:async';
import 'dart:convert';

import 'package:firebase_ai/firebase_ai.dart';
import 'package:flutter/foundation.dart';

import '../groq_service.dart';
import 'ai_config.dart';

/// Why an AI request failed, in terms the UI can explain.
enum AiFailure {
  disabled,
  notConfigured,
  quota,
  modelUnavailable,
  network,
  regionBlocked,
  badResponse,
  unknown,
}

class AiException implements Exception {
  const AiException(this.reason, [this.detail]);

  final AiFailure reason;
  final String? detail;

  String get userMessage => switch (reason) {
    AiFailure.disabled => 'AI features are switched off right now.',
    AiFailure.notConfigured =>
      'AI is not set up for this app yet. Enable Firebase AI Logic in the Firebase console.',
    AiFailure.quota =>
      'The AI service is busy or over its free limit. Try again in a few minutes.',
    AiFailure.modelUnavailable =>
      'The AI model is no longer available. Update the model name in Remote Config.',
    AiFailure.network =>
      "Couldn't reach the AI service. Check your connection and try again.",
    AiFailure.regionBlocked => 'AI planning is not available in your region.',
    AiFailure.badResponse =>
      'The AI returned an answer we could not use. Try again.',
    AiFailure.unknown => 'The AI request failed. Try again.',
  };

  @override
  String toString() =>
      'AiException($reason${detail == null ? '' : ': $detail'})';
}

/// Turns a provider error into an [AiFailure].
@visibleForTesting
AiFailure classifyGeminiError(Object e) {
  if (e is QuotaExceeded) return AiFailure.quota;
  if (e is InvalidApiKey || e is ServiceApiNotEnabled) {
    return AiFailure.notConfigured;
  }
  if (e is UnsupportedUserLocation) return AiFailure.regionBlocked;
  if (e is TimeoutException) return AiFailure.network;
  if (e is FormatException) return AiFailure.badResponse;
  final msg = e.toString().toLowerCase();
  if (msg.contains('not found') ||
      msg.contains('404') ||
      msg.contains('is not supported')) {
    return AiFailure.modelUnavailable;
  }
  if (msg.contains('socket') ||
      msg.contains('network') ||
      msg.contains('connection')) {
    return AiFailure.network;
  }
  return AiFailure.unknown;
}

/// Picks the failure to report when both providers failed: the actionable
/// one (quota, setup, model) beats a generic error.
@visibleForTesting
AiFailure pickFailure(AiFailure primary, AiFailure fallback) {
  const rank = [
    AiFailure.disabled,
    AiFailure.regionBlocked,
    AiFailure.quota,
    AiFailure.network,
    AiFailure.modelUnavailable,
    AiFailure.notConfigured,
    AiFailure.badResponse,
    AiFailure.unknown,
  ];
  return rank.indexOf(primary) <= rank.indexOf(fallback) ? primary : fallback;
}

/// Models sometimes wrap JSON in ```json fences despite JSON mode.
String stripJsonFence(String text) {
  var t = text.trim();
  if (t.startsWith('```')) {
    t = t.replaceFirst(RegExp(r'^```[a-zA-Z]*\s*'), '');
    t = t.replaceFirst(RegExp(r'\s*```$'), '');
  }
  return t;
}

/// One structured AI request: Gemini (via Firebase AI Logic, schema-enforced)
/// first, then Groq with the same schema in the prompt. [parse] validates
/// the JSON and throws [FormatException] when it is unusable, which counts as
/// a failure and moves on to the next provider.
abstract final class AiClient {
  static const _timeout = Duration(seconds: 45);

  static Future<T> generate<T>({
    required String prompt,
    required Schema schema,
    required T Function(Map<String, dynamic> json) parse,
    String label = 'ai',
  }) async {
    if (!AiConfig.enabled) throw const AiException(AiFailure.disabled);

    AiFailure primaryFailure;
    try {
      final model = FirebaseAI.googleAI().generativeModel(
        model: AiConfig.geminiModel,
        // Gemini 3 models are tuned for the default temperature; the schema,
        // not a low temperature, is what keeps the output well-formed.
        generationConfig: GenerationConfig(
          responseMimeType: 'application/json',
          responseSchema: schema,
        ),
      );
      final response = await model
          .generateContent([Content.text(prompt)])
          .timeout(_timeout);
      return _decode(response.text, parse);
    } catch (e) {
      primaryFailure = classifyGeminiError(e);
      debugPrint(
        '[$label] Gemini (${AiConfig.geminiModel}) failed: $primaryFailure $e',
      );
    }

    final groq = await GroqService.instance.complete(
      prompt:
          '$prompt\n\nRespond with a single JSON object that matches this JSON '
          'schema exactly:\n${jsonEncode(schema.toJson())}',
      model: AiConfig.groqModel,
    );
    if (groq.text != null) {
      try {
        return _decode(groq.text, parse);
      } on FormatException catch (e) {
        debugPrint('[$label] Groq returned unusable JSON: $e');
        throw AiException(pickFailure(primaryFailure, AiFailure.badResponse));
      }
    }
    throw AiException(
      pickFailure(primaryFailure, groq.failure ?? AiFailure.unknown),
    );
  }

  static T _decode<T>(String? text, T Function(Map<String, dynamic>) parse) {
    if (text == null || text.trim().isEmpty) {
      throw const FormatException('empty response');
    }
    final decoded = jsonDecode(stripJsonFence(text));
    if (decoded is! Map<String, dynamic>) {
      throw const FormatException('response is not a JSON object');
    }
    return parse(decoded);
  }
}

/// Strict readers for model JSON. They throw [FormatException] so a
/// malformed answer is rejected instead of half-saved.
abstract final class AiJson {
  static String string(Map<String, dynamic> m, String key) {
    final v = m[key];
    if (v is String && v.trim().isNotEmpty) return v.trim();
    throw FormatException('missing "$key"');
  }

  static int integer(
    Map<String, dynamic> m,
    String key, {
    required int min,
    required int max,
    required int fallback,
  }) {
    final v = m[key];
    final n = v is num ? v.round() : int.tryParse('$v');
    return (n ?? fallback).clamp(min, max);
  }

  static List<Map<String, dynamic>> objects(
    Map<String, dynamic> m,
    String key,
  ) {
    final v = m[key];
    if (v is! List) throw FormatException('missing list "$key"');
    return v.whereType<Map<String, dynamic>>().toList();
  }
}
