import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../api/mock_api.dart';
import '../main.dart';

/// Phone -> OTP -> PIN, mirroring /public/signin + /secure/user/pin/verify.
/// Demo credentials are shown on screen; "Use demo account" fills everything.
class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});
  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final phone = TextEditingController(text: MockApi.demoPhone);
  final otp = TextEditingController();
  String pin = '';
  int step = 0; // 0 phone, 1 otp, 2 pin
  String? ref;
  String? error;
  bool busy = false;
  int _authGen = 0;

  @override
  void dispose() {
    phone.dispose();
    otp.dispose();
    super.dispose();
  }

  Future<void> _do(Future<void> Function() fn) async {
    final gen = ++_authGen;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      await fn();
    } on ApiException catch (e) {
      HapticFeedback.heavyImpact();
      if (mounted && gen == _authGen) setState(() => error = e.message);
    } finally {
      if (mounted && gen == _authGen) setState(() => busy = false);
    }
  }

  Future<void> _requestOtp() => _do(() async {
        final gen = _authGen;
        final r = await api.requestOtp(phone.text.trim());
        if (!mounted || gen != _authGen) return;
        setState(() {
          ref = r;
          step = 1;
        });
      });

  Future<void> _verifyOtp() => _do(() async {
        final gen = _authGen;
        await api.verifyOtp(otp.text.trim());
        if (!mounted || gen != _authGen) return;
        setState(() => step = 2);
      });

  Future<void> _pinDigit(String d) async {
    if (busy) return;
    HapticFeedback.lightImpact();
    if (d == '<') {
      if (pin.isNotEmpty) setState(() => pin = pin.substring(0, pin.length - 1));
      return;
    }
    if (pin.length >= 6) return;
    setState(() => pin += d);
    if (pin.length == 6) {
      await _do(() => api.verifyPin(pin));
      if (mounted && !api.signedIn) setState(() => pin = '');
    }
  }

  Future<void> _demo() => _do(() async {
        final gen = _authGen;
        await api.requestOtp(MockApi.demoPhone);
        if (!mounted || gen != _authGen) return;
        await api.verifyOtp(MockApi.demoOtp);
        if (!mounted || gen != _authGen) return;
        await api.verifyPin(MockApi.demoPin);
      });

  @override
  Widget build(BuildContext context) {
    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: SystemUiOverlayStyle.light,
      child: ListenableBuilder(
        listenable: kLang,
        builder: (context, _) => Scaffold(
          backgroundColor: kTealDark,
          body: SafeArea(
            bottom: false,
            child: Column(
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 12, 20, 0),
                  child: Row(children: [
                    Expanded(
                      child: Text(
                        kLang.t('ธนาคารกสิกรไทย', 'ธนาคารกสิกรไทย · KASIKORNBANK'),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(color: Colors.white70, fontSize: 11, fontWeight: FontWeight.w600),
                      ),
                    ),
                    const SizedBox(width: 8),
                    const LangToggle(dark: true),
                  ]),
                ),
                const SizedBox(height: 20),
                const KBankEmblem(size: 56),
                const SizedBox(height: 12),
                const KPlusWordmark(dark: true, size: 30),
                const SizedBox(height: 6),
                Text(
                  kLang.t('ออม · ลงทุน · ใช้จ่าย', 'ออม · ลงทุน · ใช้จ่าย · Save · Invest · Spend'),
                  style: const TextStyle(color: Color(0xFFB7DDD7), fontSize: 13),
                ),
                const SizedBox(height: 22),
                Expanded(
                  child: Stack(
                    children: [
                      Positioned.fill(
                        child: Container(
                          decoration: const BoxDecoration(color: Colors.white, borderRadius: BorderRadius.vertical(top: Radius.circular(28))),
                          padding: const EdgeInsets.fromLTRB(24, 24, 24, 48),
                          child: SingleChildScrollView(
                            child: AnimatedSwitcher(
                              duration: const Duration(milliseconds: 260),
                              switchInCurve: Curves.easeOutCubic,
                              switchOutCurve: Curves.easeInCubic,
                              transitionBuilder: (child, anim) => FadeTransition(
                                opacity: anim,
                                child: SlideTransition(
                                  position: Tween<Offset>(begin: const Offset(0.05, 0), end: Offset.zero).animate(anim),
                                  child: child,
                                ),
                              ),
                              child: KeyedSubtree(key: ValueKey('step_$step'), child: _body()),
                            ),
                          ),
                        ),
                      ),
                      Positioned(
                        left: 14,
                        bottom: MediaQuery.paddingOf(context).bottom + 10,
                        child: KPressable(
                          key: const Key('resetStateLogin'),
                          pressedScale: 0.92,
                          borderRadius: BorderRadius.circular(8),
                          decoration: BoxDecoration(
                            color: const Color(0xFFF3F7F6),
                            borderRadius: BorderRadius.circular(8),
                            border: Border.all(color: const Color(0xFFD0DEDB)),
                          ),
                          padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
                          onTap: busy
                              ? null
                              : () {
                                  HapticFeedback.mediumImpact();
                                  _authGen++;
                                  api.resetAll(keepSignedIn: false);
                                  kLang.reset();
                                  setState(() {
                                    step = 0;
                                    pin = '';
                                    otp.clear();
                                    phone.text = MockApi.demoPhone;
                                    ref = null;
                                    error = null;
                                  });
                                  ScaffoldMessenger.of(context)
                                    ..clearSnackBars()
                                    ..showSnackBar(
                                      const SnackBar(content: Text('Demo state reset'), duration: Duration(seconds: 2)),
                                    );
                                },
                          child: const Text(
                            'RESET',
                            style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, letterSpacing: 0.8, color: Color(0xFF56706B)),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _busyLabel(String text) => busy
      ? const SizedBox(height: 20, width: 20, child: CircularProgressIndicator(strokeWidth: 2.2, color: kGreen))
      : Text(text);

  Widget _body() {
    final children = <Widget>[];
    if (step == 0) {
      children.addAll([
        Text(kLang.t('เข้าสู่ระบบ', 'เข้าสู่ระบบ · Sign in'), style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w700)),
        const SizedBox(height: 16),
        TextField(
          key: const Key('phoneField'),
          controller: phone,
          keyboardType: TextInputType.phone,
          decoration: InputDecoration(labelText: kLang.t('เบอร์โทรศัพท์มือถือ', 'Mobile number'), border: const OutlineInputBorder(), prefixIcon: const Icon(Icons.phone)),
        ),
        const SizedBox(height: 16),
        FilledButton(key: const Key('requestOtp'), onPressed: busy ? null : _requestOtp, child: _busyLabel(kLang.t('ขอรหัส OTP', 'Request OTP'))),
      ]);
    } else if (step == 1) {
      children.addAll([
        Row(children: [
          IconButton(
            key: const Key('loginBack'),
            padding: EdgeInsets.zero,
            constraints: const BoxConstraints(),
            icon: const Icon(Icons.arrow_back, color: kTealDark),
            onPressed: busy ? null : () => setState(() { step = 0; error = null; }),
          ),
          const SizedBox(width: 8),
          Expanded(child: Text(kLang.t('ยืนยันรหัส OTP', 'ยืนยันรหัส OTP · Enter OTP'), style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w700))),
        ]),
        const SizedBox(height: 4),
        Text('${kLang.t('ส่งไปที่', 'Sent to')} ${phone.text} · Ref $ref'),
        const SizedBox(height: 16),
        TextField(
          key: const Key('otpField'),
          controller: otp,
          keyboardType: TextInputType.number,
          maxLength: 6,
          decoration: InputDecoration(labelText: 'OTP', border: const OutlineInputBorder(), helperText: 'Demo OTP: ${MockApi.demoOtp}'),
        ),
        FilledButton(key: const Key('verifyOtp'), onPressed: busy ? null : _verifyOtp, child: _busyLabel(kLang.t('ยืนยัน', 'Verify'))),
      ]);
    } else {
      children.addAll([
        Align(
          alignment: Alignment.centerLeft,
          child: TextButton.icon(
            key: const Key('loginBack'),
            onPressed: busy ? null : () => setState(() { step = 0; pin = ''; error = null; }),
            icon: const Icon(Icons.arrow_back, size: 16),
            label: Text(kLang.t('เปลี่ยนเบอร์โทร', 'Change number')),
          ),
        ),
        Text(kLang.t('ใส่รหัส PIN', 'ใส่รหัส PIN · Enter your PIN'), style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w700), textAlign: TextAlign.center),
        const Text('Demo PIN: ${MockApi.demoPin}', textAlign: TextAlign.center),
        const SizedBox(height: 16),
        Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: List.generate(
            6,
            (i) => AnimatedScale(
              scale: i < pin.length ? 1.2 : 1.0,
              duration: const Duration(milliseconds: 160),
              curve: Curves.easeOutBack,
              child: AnimatedContainer(
                duration: const Duration(milliseconds: 160),
                margin: const EdgeInsets.all(6),
                width: 14,
                height: 14,
                decoration: BoxDecoration(shape: BoxShape.circle, color: i < pin.length ? kGreen : Colors.grey.shade300),
              ),
            ),
          ),
        ),
        const SizedBox(height: 12),
        _pinPad(),
      ]);
    }
    if (error != null) {
      children.add(Padding(
        padding: const EdgeInsets.only(top: 12),
        child: Text(error!, key: const Key('loginError'), style: const TextStyle(color: Colors.red)),
      ));
    }
    children.addAll([
      const SizedBox(height: 24),
      const Divider(),
      OutlinedButton.icon(
        key: const Key('demoLogin'),
        onPressed: busy ? null : _demo,
        icon: busy ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2, color: kGreen)) : const Icon(Icons.flash_on),
        label: Text(kLang.t('ใช้บัญชีทดลอง', 'Use demo account')),
      ),
    ]);
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: children);
  }

  Widget _pinPad() {
    const keys = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '', '0', '<'];
    return GridView.count(
      crossAxisCount: 3,
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      childAspectRatio: 2.2,
      children: [
        for (final k in keys)
          k.isEmpty
              ? const SizedBox()
              : Padding(
                  padding: const EdgeInsets.all(4),
                  child: KPressable(
                    key: Key('pin_$k'),
                    pressedScale: 0.9,
                    borderRadius: BorderRadius.circular(28),
                    onTap: () => _pinDigit(k),
                    child: Center(
                      child: k == '<' ? const Icon(Icons.backspace_outlined) : Text(k, style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w600)),
                    ),
                  ),
                ),
      ],
    );
  }
}
