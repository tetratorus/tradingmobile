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

  Future<void> _do(Future<void> Function() fn) async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      await fn();
    } on ApiException catch (e) {
      HapticFeedback.heavyImpact();
      setState(() => error = e.message);
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> _requestOtp() => _do(() async {
        ref = await api.requestOtp(phone.text.trim());
        setState(() => step = 1);
      });

  Future<void> _verifyOtp() => _do(() async {
        await api.verifyOtp(otp.text.trim());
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
        await api.requestOtp(MockApi.demoPhone);
        await api.verifyOtp(MockApi.demoOtp);
        await api.verifyPin(MockApi.demoPin);
      });

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: kTealDark,
      body: SafeArea(
        child: Column(
          children: [
            const Padding(
              padding: EdgeInsets.fromLTRB(20, 12, 20, 0),
              child: Row(children: [
                Text('ธนาคารกสิกรไทย · KASIKORNBANK', style: TextStyle(color: Colors.white70, fontSize: 11, fontWeight: FontWeight.w600)),
                Spacer(),
                LangToggle(dark: true),
              ]),
            ),
            const SizedBox(height: 20),
            const KBankEmblem(size: 56),
            const SizedBox(height: 12),
            const KPlusWordmark(dark: true, size: 30),
            const SizedBox(height: 6),
            const Text('ออม · ลงทุน · ใช้จ่าย · Save · Invest · Spend', style: TextStyle(color: Color(0xFFB7DDD7), fontSize: 13)),
            const SizedBox(height: 22),
            Expanded(
              child: Stack(
                children: [
                  Container(
                    width: double.infinity,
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
                  Positioned(
                    left: 14,
                    bottom: 10,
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
                      onTap: () {
                        HapticFeedback.mediumImpact();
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
                        ScaffoldMessenger.of(context).showSnackBar(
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
    );
  }

  Widget _busyLabel(String text) => busy
      ? const SizedBox(height: 20, width: 20, child: CircularProgressIndicator(strokeWidth: 2.2, color: Colors.white))
      : Text(text);

  Widget _body() {
    final children = <Widget>[];
    if (step == 0) {
      children.addAll([
        const Text('เข้าสู่ระบบ · Sign in', style: TextStyle(fontSize: 22, fontWeight: FontWeight.w700)),
        const SizedBox(height: 16),
        TextField(
          key: const Key('phoneField'),
          controller: phone,
          keyboardType: TextInputType.phone,
          decoration: const InputDecoration(labelText: 'Mobile number', border: OutlineInputBorder(), prefixIcon: Icon(Icons.phone)),
        ),
        const SizedBox(height: 16),
        FilledButton(key: const Key('requestOtp'), onPressed: busy ? null : _requestOtp, child: _busyLabel('Request OTP')),
      ]);
    } else if (step == 1) {
      children.addAll([
        const Text('ยืนยันรหัส OTP · Enter OTP', style: TextStyle(fontSize: 22, fontWeight: FontWeight.w700)),
        Text('Sent to ${phone.text} · Ref $ref'),
        const SizedBox(height: 16),
        TextField(
          key: const Key('otpField'),
          controller: otp,
          keyboardType: TextInputType.number,
          maxLength: 6,
          decoration: const InputDecoration(labelText: 'OTP', border: OutlineInputBorder(), helperText: 'Demo OTP: ${MockApi.demoOtp}'),
        ),
        FilledButton(key: const Key('verifyOtp'), onPressed: busy ? null : _verifyOtp, child: _busyLabel('Verify')),
      ]);
    } else {
      children.addAll([
        const Text('ใส่รหัส PIN · Enter your PIN', style: TextStyle(fontSize: 22, fontWeight: FontWeight.w700), textAlign: TextAlign.center),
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
        icon: busy ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2)) : const Icon(Icons.flash_on),
        label: const Text('Use demo account'),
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
