// Sign in / create account, matching the web's /auth page: Google first, then email and
// password under it, tabbed between signing in and creating an account.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/store/store_rules.dart';
import '../../../core/i18n/app_localizations.dart';
import '../../../core/i18n/error_copy.dart';
import '../../../core/i18n/language_button.dart';
import '../../../core/network/api_error.dart';
import '../../../core/providers.dart';
import '../../../core/theme/tokens.dart';
import '../../../core/validation/phone.dart';
import '../application/auth_controller.dart';
import '../data/auth_repository.dart';
import '../data/apple_sign_in.dart';
import 'apple_sign_in_button.dart';
import 'google_sign_in_button.dart';
import 'phone_field.dart';
import '../../../core/design/brand_loader.dart';

class SignInScreen extends ConsumerStatefulWidget {
  const SignInScreen({super.key, this.next, this.signUp = false});

  /// Where the user was going before the guard sent them here.
  final String? next;

  /// Open on the "create account" tab (the onboarding's "إنشاء حساب").
  final bool signUp;

  @override
  ConsumerState<SignInScreen> createState() => _SignInScreenState();
}

class _SignInScreenState extends ConsumerState<SignInScreen>
    with SingleTickerProviderStateMixin {
  late final TabController _tabs =
      TabController(length: 2, vsync: this, initialIndex: widget.signUp ? 1 : 0);

  final _email = TextEditingController();
  final _password = TextEditingController();
  final _name = TextEditingController();

  String _dial = defaultDial;
  String _national = '';

  bool _busy = false;

  /// Which way in is running, so the spinner shows on the button that was tapped.
  bool _googleBusy = false;
  bool _appleBusy = false;

  /// Under the Apple and Google buttons rather than under the form, where it would be read
  /// as being about the password.
  String? _providerError;
  String? _error;

  /// Revealed by the eye toggle. Off by default: a password field is obscured because
  /// someone may be over your shoulder, and defaulting to visible would defeat that.
  bool _showPassword = false;

  @override
  void dispose() {
    _tabs.dispose();
    _email.dispose();
    _password.dispose();
    _name.dispose();
    super.dispose();
  }

  L10n get _l => L10n.of(context);

  /// Runs [action], turning every failure into one line of copy under the form.
  ///
  /// A device-limit refusal is not an error message -- it is a screen with the offending
  /// devices on it, so it navigates instead.
  Future<void> _run(Future<void> Function() action) async {
    setState(() {
      _busy = true;
      _error = null;
      _providerError = null;
    });
    try {
      await action();
      ref.read(sessionEndedProvider.notifier).clear();
      if (mounted) context.go(widget.next ?? '/');
    } on DeviceLimitException catch (e) {
      if (mounted) {
        context.push('/auth/devices', extra: e.devices);
      }
    } on ApiException catch (e) {
      _fail(_copyFor(e));
    } on GoogleAuthFailure catch (e) {
      final message = switch (e.reason) {
        GoogleFailure.cancelled => null,
        GoogleFailure.noAccount => _l.errGoogleNoAccount,
        GoogleFailure.failed => e.reference == null
            ? _l.errGoogleFailed
            : '${_l.errGoogleFailed} (${e.reference})',
      };
      if (message != null) _fail(message);
    } on AppleAuthFailure catch (e) {
      if (!e.cancelled) {
        _fail(e.reference == null
            ? _l.errAppleFailed
            : '${_l.errAppleFailed} (${e.reference})');
      }
    } catch (_) {
      _fail(_l.errUnknown);
    } finally {
      if (mounted) {
        setState(() {
          _busy = false;
          _googleBusy = false;
          _appleBusy = false;
        });
      }
    }
  }

  void _fail(String message) {
    if (!mounted) return;
    setState(() => _googleBusy || _appleBusy
        ? _providerError = message
        : _error = message);
  }

  /// An account made through Google has no password, so signing in with one, or registering
  /// the same address again, can only be refused. Say where that account is.
  String _copyFor(ApiException e) {
    final message = e.code.message(_l);
    final offersGoogle = ref.read(googleClientIdProvider).value?.isNotEmpty ?? false;
    final hint = offersGoogle &&
        (e.code == ApiErrorCode.invalidCredentials || e.code == ApiErrorCode.emailTaken);
    return hint ? '$message\n${_l.authGoogleHint}' : message;
  }

  void _submitSignIn() {
    if (!isEmail(_email.text)) {
      setState(() => _error = _l.authEmailInvalid);
      return;
    }
    _run(() => ref.read(authControllerProvider).login(
          email: _email.text.trim(),
          password: _password.text,
        ));
  }

  void _submitSignUp() {
    if (_name.text.trim().isEmpty) {
      setState(() => _error = _l.authNameRequired);
      return;
    }
    if (!isEmail(_email.text)) {
      setState(() => _error = _l.authEmailInvalid);
      return;
    }
    if (_password.text.length < minPasswordLength) {
      setState(() => _error = _l.authPasswordTooShort);
      return;
    }
    final phone = composeMobile(_dial, _national);
    // Left blank is fine where the number is optional; typed wrong is not.
    if (phone.isEmpty && (StoreRules.phoneRequired || _national.trim().isNotEmpty)) {
      setState(() => _error = _l.phoneInvalid);
      return;
    }
    _run(() => ref.read(authControllerProvider).register(
          name: _name.text.trim(),
          email: _email.text.trim(),
          phone: phone,
          password: _password.text,
        ));
  }

  void _submitApple() {
    setState(() => _appleBusy = true);
    _run(() => ref.read(authControllerProvider).signInWithApple());
  }

  void _submitGoogle(String clientId) {
    setState(() => _googleBusy = true);
    _run(() => ref.read(authControllerProvider).signInWithGoogle(serverClientId: clientId));
  }

  @override
  Widget build(BuildContext context) {
    final l = _l;
    final googleClientId = ref.watch(googleClientIdProvider).value ?? '';
    final offersApple = ref.watch(appleSignInEnabledProvider).value ?? false;

    // Why the user is looking at this screen, when they did not choose to be. The common
    // case is `device_not_registered`: the device was removed from another session, and
    // saying so is the difference between "sign in again" and an unexplained ejection.
    final endedReason = ref.watch(sessionEndedProvider);
    final endedMessage = switch (endedReason) {
      ApiErrorCode.deviceNotRegistered => l.sessionEndedDeviceRemoved,
      null => null,
      _ => null,
    };

    return Scaffold(
      appBar: AppBar(
        title: Text(l.authSignIn),
        // A guard redirect leaves no route to pop, so go_router shows no back arrow and the
        // user is stuck on sign-in. Browsing is open to anonymous visitors, so there is
        // always somewhere to go back to.
        leading: IconButton(
          icon: const Icon(Icons.arrow_back),
          tooltip: l.commonCancel,
          onPressed: () =>
              context.canPop() ? context.pop() : context.go('/'),
        ),
        actions: const [LanguageButton(), SizedBox(width: 4)],
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 24, 20, 24),
          keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
          children: [
            if (endedMessage != null)
              Container(
                margin: const EdgeInsets.only(bottom: 20),
                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                decoration: BoxDecoration(
                  color: BrandColors.accentSoft,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: BrandColors.line),
                ),
                child: Text(
                  endedMessage,
                  style: const TextStyle(
                      fontSize: 13.5, height: 1.7, color: BrandColors.ink),
                ),
              ),
            // Each hidden entirely until the server is set up for it -- a button that
            // cannot work is worse than no button.
            if (offersApple || googleClientId.isNotEmpty)
              _providers(apple: offersApple, googleClientId: googleClientId),
            TabBar(
              controller: _tabs,
              onTap: (_) => setState(() => _error = null),
              tabs: [Tab(text: l.authSignIn), Tab(text: l.authSignUp)],
            ),
            const SizedBox(height: 20),
            AnimatedBuilder(
              animation: _tabs,
              builder: (context, _) => _form(isSignUp: _tabs.index == 1),
            ),
          ],
        ),
      ),
    );
  }

  Widget _providers({required bool apple, required String googleClientId}) {
    final l = _l;
    return Column(
      children: [
        if (apple) ...[
          AppleSignInButton(
            label: l.authContinueWithApple,
            busy: _appleBusy,
            onPressed: _busy ? null : _submitApple,
          ),
          const SizedBox(height: 8),
          // Hiding the address makes a new, empty account, and a buyer would think their
          // courses were gone.
          Text(l.authAppleShareEmail,
              textAlign: TextAlign.center,
              style: const TextStyle(
                  fontSize: 12.5, height: 1.6, color: BrandColors.muted2)),
        ],
        if (googleClientId.isNotEmpty) ...[
          if (apple) const SizedBox(height: 12),
          GoogleSignInButton(
            label: l.authContinueWithGoogle,
            busy: _googleBusy,
            onPressed: _busy ? null : () => _submitGoogle(googleClientId),
          ),
        ],
        if (_providerError != null) ...[
          const SizedBox(height: 10),
          Text(_providerError!, textAlign: TextAlign.center, style: _errorStyle),
        ],
        const SizedBox(height: 22),
        Row(children: [
          const Expanded(child: Divider()),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12),
            child: Text(l.authOrEmail,
                style: const TextStyle(fontSize: 13, color: BrandColors.muted2)),
          ),
          const Expanded(child: Divider()),
        ]),
        const SizedBox(height: 8),
      ],
    );
  }

  static const _errorStyle =
      TextStyle(color: Color(0xFFB3261E), fontSize: 13.5, height: 1.6);

  Widget _form({required bool isSignUp}) {
    final l = _l;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (isSignUp) ...[
          TextField(
            controller: _name,
            textInputAction: TextInputAction.next,
            decoration: InputDecoration(labelText: l.authName),
          ),
          const SizedBox(height: 12),
        ],
        TextField(
          controller: _email,
          keyboardType: TextInputType.emailAddress,
          autocorrect: false,
          textInputAction: TextInputAction.next,
          // The address is Latin whichever way the page is laid out.
          textDirection: TextDirection.ltr,
          decoration: InputDecoration(labelText: l.authEmail),
        ),
        const SizedBox(height: 12),
        TextField(
          controller: _password,
          obscureText: !_showPassword,
          textInputAction: isSignUp ? TextInputAction.next : TextInputAction.done,
          onSubmitted: (_) => isSignUp ? null : _submitSignIn(),
          decoration: InputDecoration(
            labelText: l.authPassword,
            // Typing a password blind on a phone keyboard is where most sign-in failures
            // come from, so it can be revealed deliberately.
            suffixIcon: IconButton(
              icon: Icon(_showPassword
                  ? Icons.visibility_off_outlined
                  : Icons.visibility_outlined),
              tooltip: _showPassword ? l.passwordHide : l.passwordShow,
              onPressed: () => setState(() => _showPassword = !_showPassword),
            ),
          ),
        ),
        if (isSignUp) ...[
          const SizedBox(height: 12),
          PhoneField(
            dial: _dial,
            national: _national,
            label: StoreRules.phoneRequired ? null : l.authPhoneOptional,
            onChanged: (dial, national) => setState(() {
              _dial = dial;
              _national = national;
            }),
          ),
        ],
        if (_error != null) ...[
          const SizedBox(height: 14),
          Text(
            _error!,
            style: _errorStyle,
          ),
        ],
        const SizedBox(height: 20),
        FilledButton(
          onPressed: _busy ? null : (isSignUp ? _submitSignUp : _submitSignIn),
          child: _busy && !_googleBusy && !_appleBusy
              ? const SizedBox(
                  height: 18,
                  width: 18,
                  child: BrandLoader(color: Colors.white),
                )
              : Text(isSignUp ? l.authCreateAccount : l.authSignIn),
        ),
      ],
    );
  }
}
