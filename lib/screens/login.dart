import 'package:flutter/material.dart';
import '../api/mock_api.dart';
import '../main.dart';
import '../ui/dime.dart';

/// Landing -> mobile number -> OTP -> PIN (mock /public/signin, /secure/user/pin/verify).
class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});
  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final phone = TextEditingController(text: MockApi.demoPhone);
  final otp = TextEditingController();
  String pin = '';
  int step = -1; // -1 landing, 0 phone, 1 otp, 2 pin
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

  String get _masked {
    final p = phone.text.trim();
    return p.length < 10 ? p : '${p.substring(0, 3)}-XXX-${p.substring(6)}';
  }

  @override
  Widget build(BuildContext context) {
    if (step == -1) return _landing();
    return Scaffold(
      backgroundColor: Colors.white,
      appBar: AppBar(
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.white,
        leading: IconButton(icon: const Icon(DI.arrowLeft, color: DC.ink), onPressed: () => setState(() => step = step == 0 ? -1 : step - 1)),
        actions: [IconButton(onPressed: () {}, icon: const Icon(DI.support, color: DC.ink))],
      ),
      body: SafeArea(child: step == 2 ? _pinStep() : _formStep()),
    );
  }

  Widget _landing() {
    return Scaffold(
      backgroundColor: Colors.white,
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(24, 16, 24, 16),
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            const Align(alignment: Alignment.centerLeft, child: DimeLogo(height: 30)),
            const Spacer(),
            Center(
              child: Container(
                width: 230,
                height: 230,
                decoration: const BoxDecoration(color: DC.mintSoft, shape: BoxShape.circle),
                alignment: Alignment.center,
                child: Image.asset('assets/img/character_default.png', width: 170),
              ),
            ),
            const SizedBox(height: 32),
            Text('Start Your Journey\nwith Dime!', textAlign: TextAlign.center, style: ts(26, w: FontWeight.w700, h: 1.25)),
            const SizedBox(height: 10),
            Text('Save. Invest. Spend.\nMoney made easy, from start to end.', textAlign: TextAlign.center, style: ts(14, c: DC.grey, h: 1.5)),
            const Spacer(),
            DimeButton('I’m New to Dime!', key: const Key('newToDime'), onPressed: () => setState(() => step = 0)),
            const SizedBox(height: 12),
            DimeButton('I Already Have an Account', key: const Key('haveAccount'), outlined: true, onPressed: () => setState(() => step = 0)),
            const SizedBox(height: 8),
            TextButton(
              key: const Key('demoLogin'),
              onPressed: busy ? null : _demo,
              child: Text('Use demo account', style: ts(13, w: FontWeight.w500, c: DC.grey)),
            ),
            if (error != null) Text(error!, key: const Key('loginError'), textAlign: TextAlign.center, style: ts(13, c: DC.down)),
          ]),
        ),
      ),
    );
  }

  Widget _formStep() {
    final isOtp = step == 1;
    return Padding(
      padding: const EdgeInsets.fromLTRB(24, 8, 24, 16),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text(isOtp ? 'Enter OTP' : 'Enter Your Mobile Number', style: ts(24, w: FontWeight.w700)),
        const SizedBox(height: 8),
        Text(
          isOtp ? 'Enter the code sent to $_masked\nThe code is valid for 5 minutes.' : 'We will send a one-time password (OTP) to this number to verify it’s you.',
          style: ts(14, c: DC.grey, h: 1.5),
        ),
        const SizedBox(height: 24),
        if (!isOtp)
          TextField(
            key: const Key('phoneField'),
            controller: phone,
            keyboardType: TextInputType.phone,
            style: ts(18, w: FontWeight.w500),
            decoration: InputDecoration(
              hintText: '08X-XXX-XXXX',
              prefixIcon: Padding(padding: const EdgeInsets.fromLTRB(16, 16, 8, 16), child: Text('🇹🇭  +66', style: ts(16, w: FontWeight.w500))),
            ),
          )
        else ...[
          TextField(
            key: const Key('otpField'),
            controller: otp,
            keyboardType: TextInputType.number,
            maxLength: 6,
            textAlign: TextAlign.center,
            style: ts(26, w: FontWeight.w600).copyWith(letterSpacing: 12),
            decoration: const InputDecoration(counterText: '', hintText: '------'),
          ),
          const SizedBox(height: 12),
          Row(children: [
            Text('Ref: $ref', style: ts(13, c: DC.grey)),
            const Spacer(),
            Text('Demo OTP: ${MockApi.demoOtp}', style: ts(13, w: FontWeight.w500, c: DC.purple)),
          ]),
        ],
        if (error != null)
          Padding(padding: const EdgeInsets.only(top: 12), child: Text(error!, key: const Key('loginError'), style: ts(13, c: DC.down))),
        const Spacer(),
        if (isOtp) Center(child: TextButton(onPressed: _requestOtp, child: Text('Resend code', style: ts(14, w: FontWeight.w600, c: DC.ink)))),
        DimeButton('Continue', key: Key(isOtp ? 'verifyOtp' : 'requestOtp'), onPressed: busy ? null : (isOtp ? _verifyOtp : _requestOtp)),
      ]),
    );
  }

  Widget _pinStep() {
    const keys = ['1', '2', '3', '4', '5', '6', '7', '8', '9', 'bio', '0', '<'];
    return Column(children: [
      const SizedBox(height: 12),
      Container(
        width: 64,
        height: 64,
        decoration: const BoxDecoration(color: DC.mintSoft, shape: BoxShape.circle),
        child: ClipOval(child: Image.asset('assets/img/character_default.png', fit: BoxFit.cover)),
      ),
      const SizedBox(height: 16),
      Text('Enter Your PIN', style: ts(22, w: FontWeight.w700)),
      const SizedBox(height: 6),
      Text('Demo PIN: ${MockApi.demoPin}', style: ts(13, c: DC.grey)),
      const SizedBox(height: 28),
      Row(
        mainAxisAlignment: MainAxisAlignment.center,
        children: List.generate(
          6,
          (i) => AnimatedContainer(
            duration: const Duration(milliseconds: 120),
            margin: const EdgeInsets.symmetric(horizontal: 9),
            width: 16,
            height: 16,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              color: i < pin.length ? DC.ink : Colors.white,
              border: Border.all(color: i < pin.length ? DC.ink : DC.grey2, width: 1.5),
            ),
          ),
        ),
      ),
      if (error != null) Padding(padding: const EdgeInsets.only(top: 16), child: Text(error!, key: const Key('loginError'), style: ts(13, c: DC.down))),
      const Spacer(),
      Padding(
        padding: const EdgeInsets.symmetric(horizontal: 32),
        child: GridView.count(
          crossAxisCount: 3,
          shrinkWrap: true,
          physics: const NeverScrollableScrollPhysics(),
          childAspectRatio: 1.6,
          children: [
            for (final k in keys)
              k == 'bio'
                  ? const Icon(DI.faceID, size: 30, color: DC.ink)
                  : InkWell(
                      key: Key('pin_$k'),
                      customBorder: const CircleBorder(),
                      onTap: () => _pinDigit(k),
                      child: Center(child: k == '<' ? const Icon(Icons.backspace_outlined, color: DC.ink) : Text(k, style: ts(28, w: FontWeight.w500))),
                    ),
          ],
        ),
      ),
      TextButton(onPressed: () {}, child: Text('Forgot PIN?', style: ts(14, w: FontWeight.w600, c: DC.ink))),
      const SizedBox(height: 8),
    ]);
  }
}
