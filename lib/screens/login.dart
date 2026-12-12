import 'package:flutter/material.dart';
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
              child: Container(
                width: double.infinity,
                decoration: const BoxDecoration(color: Colors.white, borderRadius: BorderRadius.vertical(top: Radius.circular(28))),
                padding: const EdgeInsets.all(24),
                child: SingleChildScrollView(child: _body()),
              ),
            ),
          ],
        ),
      ),
    );
  }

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
        FilledButton(key: const Key('requestOtp'), onPressed: busy ? null : _requestOtp, child: const Text('Request OTP')),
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
        FilledButton(key: const Key('verifyOtp'), onPressed: busy ? null : _verifyOtp, child: const Text('Verify')),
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
            (i) => Container(
              margin: const EdgeInsets.all(6),
              width: 14,
              height: 14,
              decoration: BoxDecoration(shape: BoxShape.circle, color: i < pin.length ? kGreen : Colors.grey.shade300),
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
        icon: const Icon(Icons.flash_on),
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
              : TextButton(
                  key: Key('pin_$k'),
                  onPressed: () => _pinDigit(k),
                  child: k == '<' ? const Icon(Icons.backspace_outlined) : Text(k, style: const TextStyle(fontSize: 24)),
                ),
      ],
    );
  }
}
