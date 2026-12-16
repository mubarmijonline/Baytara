// The app's side of ios/Runner/AppleSignIn.swift. iOS only: nothing else answers the channel.
import 'package:flutter/services.dart';

/// What Apple hands back. [name] is sent on the first ever sign-in and never again.
class AppleCredential {
  const AppleCredential({
    required this.identityToken,
    required this.nonce,
    this.authorizationCode = '',
    this.name = '',
  });

  final String identityToken;
  final String nonce;
  final String authorizationCode;
  final String name;
}

/// Apple did not hand back an account. A cancel is the user's choice and is shown as nothing.
class AppleAuthFailure implements Exception {
  const AppleAuthFailure({required this.cancelled, this.reference});
  final bool cancelled;

  /// Apple's own error number, when it gave one.
  final String? reference;
}

class AppleSignIn {
  const AppleSignIn();
  static const _channel = MethodChannel('app.baytara/apple_sign_in');

  Future<AppleCredential> request() async {
    try {
      final r = await _channel.invokeMapMethod<String, String>('signIn') ?? const {};
      return AppleCredential(
        identityToken: r['identityToken'] ?? '',
        nonce: r['nonce'] ?? '',
        authorizationCode: r['authorizationCode'] ?? '',
        name: r['name'] ?? '',
      );
    } on PlatformException catch (e) {
      throw AppleAuthFailure(cancelled: e.code == 'cancelled', reference: e.message);
    }
  }
}
