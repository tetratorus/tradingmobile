import 'package:flutter/material.dart';
import '../main.dart';

class MeScreen extends StatelessWidget {
  const MeScreen({super.key});
  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: Listenable.merge([api, kLang]),
      builder: (context, _) => ListView(padding: const EdgeInsets.all(12), children: [
        Card(
          child: ListTile(
            leading: const CircleAvatar(backgroundColor: kGreen, child: Icon(Icons.person, color: Colors.white)),
            title: Text(api.customerName, key: const Key('profileName'), style: const TextStyle(fontWeight: FontWeight.w700)),
            subtitle: Text(kLang.t('081-234-5678 · ลูกค้าที่ยืนยันตัวตนแล้ว', '081-234-5678 · Verified customer')),
          ),
        ),
        const SizedBox(height: 10),
        Card(
          child: Column(children: [
            ListTile(key: const Key('openKyc'), leading: const Icon(Icons.verified_user), title: Text(kLang.t('ยืนยันตัวตนและ KYC', 'Identity & KYC')), trailing: const Icon(Icons.chevron_right),
                onTap: () => kPush(context, const KycPage())),
            ListTile(leading: const Icon(Icons.fingerprint), title: Text(kLang.t('เข้าสู่ระบบด้วยไบโอเมตริกซ์', 'Biometric sign-in')), trailing: Text(kLang.t('เปิด', 'On'))),
            ListTile(leading: const Icon(Icons.health_and_safety), title: Text(kLang.t('ประกันภัย (ท่องเที่ยว / สุขภาพ)', 'Insurance (travel / health)')), trailing: Text(kLang.t('1 กรมธรรม์', '1 active'))),
            ListTile(key: const Key('openApiLog'), leading: const Icon(Icons.terminal), title: Text(kLang.t('สำหรับนักพัฒนา: บันทึก API', 'Developer: API call log')), trailing: Text('${api.callLog.length}'),
                onTap: () => kPush(context, const ApiLogPage())),
          ]),
        ),
        const SizedBox(height: 16),
        OutlinedButton.icon(key: const Key('signOut'), onPressed: () => api.signOut(), icon: const Icon(Icons.logout), label: Text(kLang.t('ออกจากระบบ', 'Sign out'))),
      ]),
    );
  }
}

class KycPage extends StatefulWidget {
  const KycPage({super.key});
  @override
  State<KycPage> createState() => _KycPageState();
}

class _KycPageState extends State<KycPage> {
  late Future<Map<String, String>> _future;

  @override
  void initState() {
    super.initState();
    _future = api.getKycStatus();
  }

  void _reload() {
    setState(() {
      _future = api.getKycStatus();
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(kLang.t('ยืนยันตัวตนและ KYC', 'Identity & KYC'))),
      body: FutureBuilder<Map<String, String>>(
        future: _future,
        builder: (context, snap) {
          if (snap.hasError) {
            return Center(
              child: Padding(
                padding: const EdgeInsets.all(24),
                child: Column(mainAxisSize: MainAxisSize.min, children: [
                  const Icon(Icons.error_outline, color: kRed, size: 36),
                  const SizedBox(height: 10),
                  Text(snap.error.toString(), textAlign: TextAlign.center),
                  const SizedBox(height: 14),
                  FilledButton.icon(onPressed: _reload, icon: const Icon(Icons.refresh), label: Text(kLang.t('ลองอีกครั้ง', 'Retry'))),
                ]),
              ),
            );
          }
          if (!snap.hasData) return const Center(child: Text('Loading /secure/kyc/status…'));
          return ListView(padding: const EdgeInsets.all(12), children: [
            for (final e in snap.data!.entries)
              ListTile(tileColor: Colors.white, leading: const Icon(Icons.check_circle, color: kGreen), title: Text(e.key), subtitle: Text(e.value, key: Key('kyc_${e.key}'))),
          ]);
        },
      ),
    );
  }
}

class ApiLogPage extends StatelessWidget {
  const ApiLogPage({super.key});
  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('API call log')),
      body: ListenableBuilder(
        listenable: api,
        builder: (context, _) => ListView(children: [
          for (final c in api.callLog)
            ListTile(
              dense: true,
              title: Text('${c.method} ${c.path}', style: const TextStyle(fontFamily: 'monospace')),
              trailing: Text('${c.status}', style: TextStyle(color: c.status == 200 ? kGreen : Colors.red)),
            ),
        ]),
      ),
    );
  }
}
