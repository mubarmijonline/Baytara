import Flutter
import UIKit

/// Screen-capture guard for iOS, on for as long as a lesson is open.
///
/// Three layers, and they cover both kinds of video, VdoCipher's and our own:
///
///  - **The shield** keeps the screen out of captures: a screenshot or a recording of the
///    player comes out black. It is what FLAG_SECURE is on Android. See `raiseShield`.
///  - **Detection**: when a recording or mirroring starts, playback pauses, the screen is
///    covered and the server is told. This is also what keeps the *sound* out of a
///    recording, which iOS gives an app no way to silence.
///  - **The watermark**, drawn elsewhere, for a camera pointed at the phone.
///
/// FairPlay would be a fourth, for VdoCipher videos only, once the account has Apple's
/// certificate. Nothing here depends on it.
final class CaptureGuard: NSObject {

    private let channel: FlutterMethodChannel
    private weak var explicitWindow: UIWindow?
    private var cover: UIView?

    /// See `raiseShield`.
    private let shield = UITextField()
    private var shieldReady = false

    /// The window to cover. Under the UIScene lifecycle the app delegate's `window` is nil,
    /// so the key window of the connected scenes is used instead, looked up when needed.
    private var window: UIWindow? {
        if let explicitWindow { return explicitWindow }
        let windows = UIApplication.shared.connectedScenes
            .compactMap { $0 as? UIWindowScene }
            .flatMap { $0.windows }
        return windows.first { $0.isKeyWindow } ?? windows.first
    }

    init(messenger: FlutterBinaryMessenger, window: UIWindow?) {
        self.channel = FlutterMethodChannel(
            name: "app.baytara/capture_guard",
            binaryMessenger: messenger
        )
        self.explicitWindow = window
        super.init()

        channel.setMethodCallHandler { [weak self] call, result in
            guard let self else { return }
            switch call.method {
            case "enableCaptureProtection":
                self.start()
                // Awake for as long as the lesson is open, as on Android.
                UIApplication.shared.isIdleTimerDisabled = true
                result(nil)
            case "disableCaptureProtection":
                self.stop()
                UIApplication.shared.isIdleTimerDisabled = false
                result(nil)
            case "isScreenCaptured":
                result(UIScreen.main.isCaptured)
            case "widevineSecurityLevel":
                // Android-only concept. iOS protection is FairPlay, not Widevine.
                result(nil)
            default:
                result(FlutterMethodNotImplemented)
            }
        }
    }

    private func start() {
        raiseShield()
        let centre = NotificationCenter.default
        centre.addObserver(
            self, selector: #selector(captureChanged),
            name: UIScreen.capturedDidChangeNotification, object: nil
        )
        // The shield leaves a screenshot black; the attempt is still worth a record.
        centre.addObserver(
            self, selector: #selector(screenshotTaken),
            name: UIApplication.userDidTakeScreenshotNotification, object: nil
        )
        // The app-switcher snapshot is a capture the user did not ask for.
        centre.addObserver(
            self, selector: #selector(willResign),
            name: UIApplication.willResignActiveNotification, object: nil
        )
        centre.addObserver(
            self, selector: #selector(didBecomeActive),
            name: UIApplication.didBecomeActiveNotification, object: nil
        )
        // A recording may already be running when the player opens.
        apply(captured: UIScreen.main.isCaptured, reason: "screen_recording")
    }

    private func stop() {
        NotificationCenter.default.removeObserver(self)
        shield.isSecureTextEntry = false
        hideCover()
    }

    /// iOS draws a password field on screen but leaves it out of every screenshot,
    /// recording and mirror. Whatever is drawn *inside* that field's own layer is left out
    /// with it, so the app's window is moved in there once, and the field is switched
    /// between secure and not as a lesson opens and closes.
    ///
    /// Apple documents the password field, not this use of it. If a future iOS arranges the
    /// field differently the window is left where it was: the lesson plays, and detection
    /// and the watermark still apply. Check a screenshot on every new iOS version.
    private func raiseShield() {
        if !shieldReady, let window, let screen = window.layer.superlayer {
            shield.isUserInteractionEnabled = false
            shield.isSecureTextEntry = true
            window.addSubview(shield)
            shield.layoutIfNeeded()
            let canvas: CALayer?
            if #available(iOS 17.0, *) {
                canvas = shield.layer.sublayers?.last
            } else {
                canvas = shield.layer.sublayers?.first
            }
            guard let canvas else {
                shield.removeFromSuperview()
                return
            }
            screen.addSublayer(shield.layer)
            canvas.addSublayer(window.layer)
            shieldReady = true
        }
        shield.isSecureTextEntry = true
    }

    @objc private func captureChanged() {
        // Mirroring to an external display reports the same flag on iOS, so the reason is
        // chosen by whether another screen is attached.
        let reason = UIScreen.screens.count > 1 ? "mirroring" : "screen_recording"
        apply(captured: UIScreen.main.isCaptured, reason: reason)
    }

    @objc private func screenshotTaken() {
        // Already taken, and black. Reported so there is evidence of the attempt.
        channel.invokeMethod("suspicious", arguments: ["reason": "screenshot"])
    }

    @objc private func willResign() {
        // Only hides the content from the app-switcher snapshot. Not reported as a capture:
        // Control Center, a call or Face ID all resign active, and treating them as
        // recordings filed false `suspicious` evidence and left playback blocked for good,
        // because nothing ever reported the matching "not captured".
        showCover()
    }

    @objc private func didBecomeActive() {
        if !UIScreen.main.isCaptured { hideCover() }
    }

    private func apply(captured: Bool, reason: String) {
        channel.invokeMethod("captureStateChanged",
                             arguments: ["captured": captured, "reason": reason])
        captured ? showCover() : hideCover()
    }

    private func showCover() {
        guard let window, cover == nil else { return }
        let view = UIView(frame: window.bounds)
        view.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        view.backgroundColor = UIColor(red: 0.078, green: 0.118, blue: 0.259, alpha: 1)

        let label = UILabel()
        label.text = "أوقف تسجيل الشاشة لمتابعة المشاهدة"
        label.textColor = .white
        label.font = .systemFont(ofSize: 17, weight: .semibold)
        label.textAlignment = .center
        label.numberOfLines = 0
        label.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(label)
        NSLayoutConstraint.activate([
            label.centerXAnchor.constraint(equalTo: view.centerXAnchor),
            label.centerYAnchor.constraint(equalTo: view.centerYAnchor),
            label.leadingAnchor.constraint(greaterThanOrEqualTo: view.leadingAnchor, constant: 24),
            label.trailingAnchor.constraint(lessThanOrEqualTo: view.trailingAnchor, constant: -24),
        ])

        window.addSubview(view)
        cover = view
    }

    private func hideCover() {
        cover?.removeFromSuperview()
        cover = nil
    }
}
