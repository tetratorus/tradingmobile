import 'package:flutter/material.dart';
import '../main.dart';

class MeScreen extends StatelessWidget {
  const MeScreen({super.key});
  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: api,
      builder: (context, _) => ListView(padding: const EdgeInsets.all(12), children: [
        Card(
          child: ListTile(
            leading: const CircleAvatar(backgroundColor: kGreen, child: Icon(Icons.person, color: Colors.white)),
            title: Text(api.customerName, key: const Key('profileName'), style: const TextStyle(fontWeight: FontWeight.w700)),
            subtitle: const Text('081-234-5678 · Verified customer'),
          ),
        ),
        const SizedBox(height: 10),
        Card(
          child: Column(children: [
            ListTile(key: const Key('openKyc'), leading: const Icon(Icons.verified_user), title: const Text('Identity & KYC'), trailing: const Icon(Icons.chevron_right),
                onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const KycPage()))),
            const ListTile(leading: Icon(Icons.fingerprint), title: Text('Biometric sign-in'), trailing: Text('On')),
            const ListTile(leading: Icon(Icons.health_and_safety), title: Text('Insurance (travel / health)'), trailing: Text('1 active')),
            ListTile(key: const Key('openApiLog'), leading: const Icon(Icons.terminal), title: const Text('Developer: API call log'), trailing: Text('${api.callLog.length}'),
                onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const ApiLogPage()))),
          ]),
        ),
        const SizedBox(height: 16),
        OutlinedButton.icon(key: const Key('signOut'), onPressed: () => api.signOut(), icon: const Icon(Icons.logout), label: const Text('Sign out')),
      ]),
    );
  }
}

class KycPage extends StatelessWidget {
  const KycPage({super.key});
  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Identity & KYC')),
      body: FutureBuilder<Map<String, String>>(
        future: api.getKycStatus(),
        builder: (context, snap) {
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
