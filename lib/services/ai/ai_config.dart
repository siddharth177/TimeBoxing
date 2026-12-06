import 'package:firebase_remote_config/firebase_remote_config.dart';
import 'package:flutter/foundation.dart';

/// Model names and the AI kill switch, read from Firebase Remote Config.
///
/// Providers retire model ids every few months (gemini-2.0-flash and Groq's
/// llama-3.3-70b-versatile both shut down in 2026 and silently broke every
/// AI feature). With the ids in Remote Config the next retirement is a
/// console change, not an app release. Defaults apply when Remote Config is
/// unreachable or a key is unset.
abstract final class AiConfig {
  static const keyEnabled = 'ai_enabled';
  static const keyGeminiModel = 'ai_gemini_model';
  static const keyGroqModel = 'ai_groq_model';

  static const defaultGeminiModel = 'gemini-3.8-flash';
  static const defaultGroqModel = 'openai/gpt-oss-120b';

  static FirebaseRemoteConfig? _rc;

  /// Call once after `Firebase.initializeApp`. Never throws: a failed fetch
  /// just leaves the defaults (or the last activated values) in place.
  static Future<void> init() async {
    try {
      final rc = FirebaseRemoteConfig.instance;
      await rc.setDefaults(const {
        keyEnabled: true,
        keyGeminiModel: defaultGeminiModel,
        keyGroqModel: defaultGroqModel,
      });
      await rc.setConfigSettings(
        RemoteConfigSettings(
          fetchTimeout: const Duration(seconds: 5),
          minimumFetchInterval: kDebugMode
              ? const Duration(minutes: 1)
              : const Duration(hours: 1),
        ),
      );
      _rc = rc;
      // Don't block startup on the network; new values apply on the next
      // AI call once activated.
      rc.fetchAndActivate().catchError((Object e) {
        debugPrint('[AiConfig] fetch failed, using defaults: $e');
        return false;
      });
    } catch (e) {
      debugPrint('[AiConfig] Remote Config unavailable, using defaults: $e');
    }
  }

  static bool get enabled => _rc?.getBool(keyEnabled) ?? true;

  static String get geminiModel => _string(keyGeminiModel, defaultGeminiModel);

  static String get groqModel => _string(keyGroqModel, defaultGroqModel);

  static String _string(String key, String fallback) {
    final v = _rc?.getString(key).trim() ?? '';
    return v.isEmpty ? fallback : v;
  }
}
