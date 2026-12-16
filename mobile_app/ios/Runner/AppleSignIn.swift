import AuthenticationServices
import CryptoKit
import Flutter
import UIKit

/// Sign in with Apple, over one method channel.
///
/// Written here rather than taken from a package because it is one system call, and a
/// package would add native code to the Android build for a button Android never shows.
///
/// `signIn` answers with the identity token, the authorization code, the raw nonce and, the
/// first time only, the name. Apple sees the nonce's hash and signs it into the token; the
/// server hashes the raw value and compares, so a token caught elsewhere is useless.
final class AppleSignIn: NSObject {

    private var pending: FlutterResult?
    private var nonce = ""
    /// Held while the sheet is up; the system does not keep it alive.
    private var controller: ASAuthorizationController?

    init(messenger: FlutterBinaryMessenger) {
        super.init()
        FlutterMethodChannel(name: "app.baytara/apple_sign_in", binaryMessenger: messenger)
            .setMethodCallHandler { [weak self] call, result in
                guard call.method == "signIn", let self else {
                    return result(FlutterMethodNotImplemented)
                }
                self.start(result)
            }
    }

    private func start(_ result: @escaping FlutterResult) {
        guard pending == nil else {
            return result(FlutterError(code: "busy", message: nil, details: nil))
        }
        var bytes = [UInt8](repeating: 0, count: 32)
        guard SecRandomCopyBytes(kSecRandomDefault, bytes.count, &bytes) == errSecSuccess else {
            return result(FlutterError(code: "failed", message: "random", details: nil))
        }
        nonce = bytes.map { String(format: "%02x", $0) }.joined()
        pending = result

        let request = ASAuthorizationAppleIDProvider().createRequest()
        request.requestedScopes = [.fullName, .email]
        request.nonce = SHA256.hash(data: Data(nonce.utf8))
            .map { String(format: "%02x", $0) }.joined()

        let controller = ASAuthorizationController(authorizationRequests: [request])
        controller.delegate = self
        controller.presentationContextProvider = self
        self.controller = controller
        controller.performRequests()
    }

    private func finish(_ value: Any?) {
        pending?(value)
        pending = nil
        controller = nil
    }
}

extension AppleSignIn: ASAuthorizationControllerDelegate {

    func authorizationController(
        controller: ASAuthorizationController,
        didCompleteWithAuthorization authorization: ASAuthorization
    ) {
        guard let credential = authorization.credential as? ASAuthorizationAppleIDCredential,
              let token = credential.identityToken.flatMap({ String(data: $0, encoding: .utf8) })
        else {
            return finish(FlutterError(code: "failed", message: "no token", details: nil))
        }
        let name = credential.fullName.map {
            PersonNameComponentsFormatter().string(from: $0)
        }
        finish([
            "identityToken": token,
            "authorizationCode": credential.authorizationCode
                .flatMap { String(data: $0, encoding: .utf8) } ?? "",
            "nonce": nonce,
            "name": name ?? "",
        ])
    }

    func authorizationController(
        controller: ASAuthorizationController, didCompleteWithError error: Error
    ) {
        let cancelled = (error as? ASAuthorizationError)?.code == .canceled
        finish(FlutterError(
            code: cancelled ? "cancelled" : "failed",
            // Apple's own number, shown small so a screenshot is enough to diagnose from.
            message: String((error as NSError).code), details: nil))
    }
}

extension AppleSignIn: ASAuthorizationControllerPresentationContextProviding {

    func presentationAnchor(for controller: ASAuthorizationController) -> ASPresentationAnchor {
        let windows = UIApplication.shared.connectedScenes
            .compactMap { $0 as? UIWindowScene }
            .flatMap { $0.windows }
        return windows.first { $0.isKeyWindow } ?? windows.first ?? ASPresentationAnchor()
    }
}
