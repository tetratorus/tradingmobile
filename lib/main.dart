import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'api/mock_api.dart';
import 'ui/dime.dart';
import 'screens/login.dart';
import 'screens/home.dart';
import 'screens/invest.dart';
import 'screens/cash.dart';
import 'screens/assets.dart';
import 'screens/activity.dart';
import 'screens/me.dart';

late MockApi api;

void main() => runApp(KApp(backend: MockApi()));

class KApp extends StatelessWidget {
  final MockApi backend;
  KApp({super.key, required this.backend}) {
    api = backend;
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Dime!',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        fontFamily: 'Poppins',
        fontFamilyFallback: const ['NotoSansThai'],
        colorScheme: ColorScheme.fromSeed(seedColor: DC.green, primary: DC.ink, secondary: DC.green, surface: Colors.white),
        scaffoldBackgroundColor: Colors.white,
        appBarTheme: const AppBarTheme(systemOverlayStyle: SystemUiOverlayStyle.dark),
        inputDecorationTheme: InputDecorationTheme(
          filled: true,
          fillColor: DC.bg,
          border: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: BorderSide.none),
          focusedBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: DC.ink)),
          contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 16),
        ),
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

  static const _tabs = [
    ('tab_home', 'Home', DI.homeOutlined, DI.homeFilled),
    ('tab_invest', 'Invest', DI.graphBox, DI.stockGraph),
    ('tab_cash', 'Cash', DI.walletOutlined, DI.walletFilled),
    ('tab_assets', 'Assets', DI.pieOutlined, DI.pieFilled),
    ('tab_activity', 'Activity', DI.activityOutlined, DI.activityFilled),
    ('tab_me', 'Me', DI.userOutlined, DI.userFilled),
  ];

  @override
  Widget build(BuildContext context) {
    final pages = [HomeScreen(onNavigate: go), const InvestScreen(), const CashScreen(), const AssetsScreen(), const ActivityScreen(), const MeScreen()];
    return Scaffold(
      backgroundColor: index == 2 ? DC.ink : Colors.white,
      body: pages[index],
      bottomNavigationBar: Container(
        decoration: const BoxDecoration(color: Colors.white, border: Border(top: BorderSide(color: DC.line))),
        child: SafeArea(
          top: false,
          child: SizedBox(
            height: 60,
            child: Row(children: [
              for (var i = 0; i < _tabs.length; i++)
                Expanded(
                  child: InkWell(
                    key: Key(_tabs[i].$1),
                    onTap: () => go(i),
                    child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
                      Icon(i == index ? _tabs[i].$4 : _tabs[i].$3, size: 24, color: i == index ? DC.ink : DC.grey2),
                      const SizedBox(height: 3),
                      Text(_tabs[i].$2, style: ts(10.5, w: i == index ? FontWeight.w600 : FontWeight.w400, c: i == index ? DC.ink : DC.grey2)),
                    ]),
                  ),
                ),
            ]),
          ),
        ),
      ),
    );
  }
}
