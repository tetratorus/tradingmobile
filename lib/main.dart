import 'package:flutter/material.dart';
import 'api/mock_api.dart';
import 'screens/login.dart';
import 'screens/home.dart';
import 'screens/invest.dart';
import 'screens/wallet.dart';
import 'screens/portfolio.dart';
import 'screens/me.dart';

late MockApi api;

const kGreen = Color(0xFF00A950);

void main() => runApp(KApp(backend: MockApi()));

class KApp extends StatelessWidget {
  final MockApi backend;
  KApp({super.key, required this.backend}) {
    api = backend;
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'K Invest',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: kGreen, primary: kGreen),
        useMaterial3: true,
        scaffoldBackgroundColor: const Color(0xFFF5F7F6),
        cardTheme: const CardThemeData(color: Colors.white, elevation: 0, margin: EdgeInsets.zero),
      ),
      home: ListenableBuilder(
        listenable: api,
        builder: (_, _) => api.signedIn ? const MainShell() : const LoginScreen(),
      ),
    );
  }
}

class MainShell extends StatefulWidget {
  const MainShell({super.key});
  @override
  State<MainShell> createState() => _MainShellState();
}

class _MainShellState extends State<MainShell> {
  int index = 0;
  void go(int i) => setState(() => index = i);

  @override
  Widget build(BuildContext context) {
    final pages = [HomeScreen(onNavigate: go), const InvestScreen(), const WalletScreen(), const PortfolioScreen(), const MeScreen()];
    return Scaffold(
      body: SafeArea(child: pages[index]),
      bottomNavigationBar: NavigationBar(
        selectedIndex: index,
        onDestinationSelected: go,
        destinations: const [
          NavigationDestination(key: Key('tab_home'), icon: Icon(Icons.home_outlined), selectedIcon: Icon(Icons.home), label: 'Home'),
          NavigationDestination(key: Key('tab_invest'), icon: Icon(Icons.show_chart), label: 'Invest'),
          NavigationDestination(key: Key('tab_wallet'), icon: Icon(Icons.account_balance_wallet_outlined), selectedIcon: Icon(Icons.account_balance_wallet), label: 'Wallet'),
          NavigationDestination(key: Key('tab_portfolio'), icon: Icon(Icons.pie_chart_outline), selectedIcon: Icon(Icons.pie_chart), label: 'Portfolio'),
          NavigationDestination(key: Key('tab_me'), icon: Icon(Icons.person_outline), selectedIcon: Icon(Icons.person), label: 'Me'),
        ],
      ),
    );
  }
}

/// Shared helpers
Future<bool> runAction(BuildContext context, Future<void> Function() fn, String success) async {
  final messenger = ScaffoldMessenger.of(context);
  try {
    await fn();
    messenger.showSnackBar(SnackBar(content: Text(success), backgroundColor: kGreen));
    return true;
  } on ApiException catch (e) {
    messenger.showSnackBar(SnackBar(content: Text(e.message), backgroundColor: Colors.red.shade700));
    return false;
  }
}

class SectionTitle extends StatelessWidget {
  final String text;
  const SectionTitle(this.text, {super.key});
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(16, 20, 16, 8),
        child: Text(text, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
      );
}

class ChangeText extends StatelessWidget {
  final double pctValue;
  const ChangeText(this.pctValue, {super.key});
  @override
  Widget build(BuildContext context) => Text(
        '${pctValue >= 0 ? '+' : ''}${pctValue.toStringAsFixed(2)}%',
        style: TextStyle(color: pctValue >= 0 ? kGreen : Colors.red, fontWeight: FontWeight.w600),
      );
}
