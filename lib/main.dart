import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'api/mock_api.dart';
import 'kbank.dart';
import 'screens/login.dart';
import 'screens/home.dart';
import 'screens/invest.dart';
import 'screens/wallet.dart';
import 'screens/portfolio.dart';
import 'screens/me.dart';

export 'kbank.dart';
export 'widgets/motion.dart';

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
      title: 'K+ Invest',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        fontFamily: 'NotoSansThai',
        colorScheme: ColorScheme.fromSeed(seedColor: kTealDark, primary: kGreen, secondary: kAqua),
        useMaterial3: true,
        scaffoldBackgroundColor: kCanvas,
        cardTheme: CardThemeData(color: Colors.white, elevation: 0, margin: EdgeInsets.zero, shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16))),
        appBarTheme: const AppBarTheme(
          backgroundColor: kTealDark,
          foregroundColor: Colors.white,
          centerTitle: true,
          titleTextStyle: TextStyle(fontFamily: 'NotoSansThai', color: Colors.white, fontSize: 18, fontWeight: FontWeight.w700),
        ),
        navigationBarTheme: NavigationBarThemeData(
          backgroundColor: Colors.white,
          indicatorColor: const Color(0xFFD6F5E8),
          elevation: 8,
          shadowColor: Colors.black26,
          labelTextStyle: WidgetStateProperty.resolveWith((s) => TextStyle(
                fontFamily: 'NotoSansThai',
                fontSize: 11,
                fontWeight: s.contains(WidgetState.selected) ? FontWeight.w700 : FontWeight.w500,
                color: s.contains(WidgetState.selected) ? kTealDark : const Color(0xFF6B7C78),
              )),
          iconTheme: WidgetStateProperty.resolveWith((s) => IconThemeData(color: s.contains(WidgetState.selected) ? kGreen : const Color(0xFF6B7C78))),
        ),
        filledButtonTheme: FilledButtonThemeData(
          style: FilledButton.styleFrom(
            backgroundColor: kGreen,
            minimumSize: const Size(0, 50),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
            splashFactory: InkSparkle.splashFactory,
          ),
        ),
        outlinedButtonTheme: OutlinedButtonThemeData(
          style: OutlinedButton.styleFrom(
            minimumSize: const Size(0, 46),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
            splashFactory: InkSparkle.splashFactory,
          ),
        ),
        textButtonTheme: TextButtonThemeData(
          style: TextButton.styleFrom(splashFactory: InkSparkle.splashFactory),
        ),
        inputDecorationTheme: InputDecorationTheme(
          filled: true,
          fillColor: Colors.white,
          border: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: Color(0xFFCDE2DC))),
          enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: Color(0xFFCDE2DC))),
        ),
        listTileTheme: const ListTileThemeData(tileColor: Colors.white),
        snackBarTheme: SnackBarThemeData(
          backgroundColor: kTealDark,
          behavior: SnackBarBehavior.floating,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        ),
      ),
      home: ListenableBuilder(
        listenable: api,
        builder: (_, _) => AnimatedSwitcher(
          duration: const Duration(milliseconds: 300),
          switchInCurve: Curves.easeOutCubic,
          switchOutCurve: Curves.easeInCubic,
          transitionBuilder: (child, anim) => FadeTransition(
            opacity: anim,
            child: ScaleTransition(scale: Tween<double>(begin: 0.98, end: 1.0).animate(anim), child: child),
          ),
          child: api.signedIn ? const MainShell(key: ValueKey('shell')) : const LoginScreen(key: ValueKey('login')),
        ),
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
  void go(int i) {
    if (i == index) return;
    HapticFeedback.selectionClick();
    setState(() => index = i);
  }

  @override
  Widget build(BuildContext context) {
    final pages = [
      HomeScreen(key: const ValueKey('page_0'), onNavigate: go),
      const InvestScreen(key: ValueKey('page_1')),
      const WalletScreen(key: ValueKey('page_2')),
      const PortfolioScreen(key: ValueKey('page_3')),
      const MeScreen(key: ValueKey('page_4')),
    ];
    return ListenableBuilder(
      listenable: kLang,
      builder: (_, _) => AnnotatedRegion<SystemUiOverlayStyle>(
        value: index == 0 ? SystemUiOverlayStyle.light : SystemUiOverlayStyle.dark,
        child: Scaffold(
          body: SafeArea(
            top: index != 0,
            child: AnimatedSwitcher(
              duration: const Duration(milliseconds: 220),
              switchInCurve: Curves.easeOutCubic,
              switchOutCurve: Curves.easeInCubic,
              transitionBuilder: (child, anim) => FadeTransition(
                opacity: anim,
                child: SlideTransition(
                  position: Tween<Offset>(begin: const Offset(0, 0.02), end: Offset.zero).animate(anim),
                  child: child,
                ),
              ),
              child: pages[index],
            ),
          ),
          bottomNavigationBar: NavigationBar(
            selectedIndex: index,
            onDestinationSelected: go,
            destinations: [
              NavigationDestination(key: const Key('tab_home'), icon: const Icon(Icons.home_outlined), selectedIcon: const Icon(Icons.home), label: kLang.thai ? 'หน้าแรก' : 'Home'),
              NavigationDestination(key: const Key('tab_invest'), icon: const Icon(Icons.show_chart), label: kLang.thai ? 'ลงทุน' : 'Invest'),
              NavigationDestination(key: const Key('tab_wallet'), icon: const Icon(Icons.account_balance_wallet_outlined), selectedIcon: const Icon(Icons.account_balance_wallet), label: kLang.thai ? 'กระเป๋าเงิน' : 'Wallet'),
              NavigationDestination(key: const Key('tab_portfolio'), icon: const Icon(Icons.pie_chart_outline), selectedIcon: const Icon(Icons.pie_chart), label: kLang.thai ? 'พอร์ต' : 'Portfolio'),
              NavigationDestination(key: const Key('tab_me'), icon: const Icon(Icons.person_outline), selectedIcon: const Icon(Icons.person), label: kLang.thai ? 'โปรไฟล์' : 'Me'),
            ],
          ),
        ),
      ),
    );
  }
}

Future<bool> runAction(BuildContext context, Future<void> Function() fn, String success) async {
  final messenger = ScaffoldMessenger.of(context);
  try {
    await fn();
    messenger
      ..clearSnackBars()
      ..showSnackBar(SnackBar(content: Text(success), backgroundColor: kGreen));
    return true;
  } on ApiException catch (e) {
    messenger
      ..clearSnackBars()
      ..showSnackBar(SnackBar(content: Text(e.message), backgroundColor: Colors.red.shade700));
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
