import 'dart:async';
import 'dart:math';
import 'package:flutter/foundation.dart';

/// In-app mock backend organised as per-domain services behind
/// /public, /protect and /secure route groups.
class ApiException implements Exception {
  final String message;
  ApiException(this.message);
  @override
  String toString() => message;
}

class ApiCall {
  final DateTime at;
  final String method;
  final String path;
  final int status;
  ApiCall(this.method, this.path, this.status) : at = DateTime.now();
}

class Asset {
  final String symbol;
  final String name;
  final String market; // US, TH, FUND, GOLD
  double price;
  final double prevClose;
  Asset(this.symbol, this.name, this.market, this.price) : prevClose = price;
  double get changePct => (price - prevClose) / prevClose * 100;
}

class Holding {
  final String symbol;
  double qty;
  double cost; // total cost in asset currency
  Holding(this.symbol, this.qty, this.cost);
}

class Txn {
  final DateTime at;
  final String title;
  final String account; // SAVE, FCD, CARD, INVEST
  final double amount;
  final String currency;
  Txn(this.title, this.account, this.amount, this.currency) : at = DateTime.now();
}

class Mission {
  final String id;
  final String title;
  final int reward;
  bool done;
  bool claimed = false;
  Mission(this.id, this.title, this.reward, {this.done = false});
}

class GuruPort {
  final String id;
  final String owner;
  final String title;
  final double ytd;
  final List<String> top;
  int followers;
  bool following = false;
  GuruPort(this.id, this.owner, this.title, this.ytd, this.top, this.followers);
}

class DcaPlan {
  final String symbol;
  final double amount;
  final int dayOfMonth;
  DcaPlan(this.symbol, this.amount, this.dayOfMonth);
}

class MockApi extends ChangeNotifier {
  static const demoPhone = '0812345678';
  static const demoOtp = '123456';
  static const demoPin = '123456';

  final Duration latency;
  final bool streaming;
  final _rng = Random(7);
  Timer? _ticker;

  MockApi({this.latency = const Duration(milliseconds: 250), this.streaming = true}) {
    if (streaming) {
      _ticker = Timer.periodic(const Duration(seconds: 2), (_) => _tick());
    }
  }

  // ---- session ----
  bool otpRequested = false;
  bool otpVerified = false;
  bool signedIn = false;
  String customerName = 'Somchai Jaidee';

  // ---- balances ----
  double saveThb = 125430.50;
  double fcdUsd = 1250.00;
  double goldGram = 3.25;
  bool cardFrozen = false;
  double cardDailyLimit = 50000;
  int points = 120;

  final assets = <String, Asset>{
    'AAPL': Asset('AAPL', 'Apple Inc.', 'US', 231.40),
    'NVDA': Asset('NVDA', 'NVIDIA Corp.', 'US', 142.85),
    'TSLA': Asset('TSLA', 'Tesla Inc.', 'US', 352.10),
    'MSFT': Asset('MSFT', 'Microsoft Corp.', 'US', 441.20),
    'VOO': Asset('VOO', 'Vanguard S&P 500 ETF', 'US', 548.30),
    'PTT': Asset('PTT', 'PTT PCL', 'TH', 32.75),
    'CPALL': Asset('CPALL', 'CP ALL PCL', 'TH', 58.50),
    'KKP': Asset('KKP', 'Kiatnakin Phatra Bank PCL', 'TH', 51.50),
    'AOT': Asset('AOT', 'Airports of Thailand', 'TH', 61.25),
    'KKP NDQ100-H-E': Asset('KKP NDQ100-H-E', 'KKP Nasdaq 100 Index Hedged (E-Class)', 'FUND', 18.4521),
    'SCBSEMI(E)': Asset('SCBSEMI(E)', 'SCB Semiconductor Fund (E-Class)', 'FUND', 12.1033),
    'KKP PLUS-E': Asset('KKP PLUS-E', 'KKP Plus Fixed Income (E-Class)', 'FUND', 11.0207),
    'GOLD': Asset('GOLD', '99.99% Gold by YLG', 'GOLD', 2985.00),
  };

  final holdings = <String, Holding>{
    'AAPL': Holding('AAPL', 2.5, 520.0),
    'NVDA': Holding('NVDA', 4.0, 480.0),
    'PTT': Holding('PTT', 300, 9900),
    'KKP NDQ100-H-E': Holding('KKP NDQ100-H-E', 820.5, 14000),
  };

  final transactions = <Txn>[
    Txn('Salary - ACME Co.', 'SAVE', 45000, 'THB'),
    Txn('Starbucks Siam', 'CARD', -165, 'THB'),
    Txn('Interest', 'SAVE', 82.14, 'THB'),
  ];

  final orders = <Map<String, dynamic>>[];
  final dcaPlans = <DcaPlan>[DcaPlan('KKP NDQ100-H-E', 2000, 25)];
  final missions = <Mission>[
    Mission('m1', 'Complete KYC', 50, done: true),
    Mission('m2', 'Place your first US stock order', 100),
    Mission('m3', 'Set up a DCA plan', 80, done: true),
    Mission('m4', 'Buy gold', 60),
  ];
  final gurus = <GuruPort>[
    GuruPort('g1', 'Dr. Niwes', 'Dividend Kings', 14.2, ['PTT', 'KKP', 'CPALL'], 18234),
    GuruPort('g2', 'TechMom', 'AI Leaders', 38.7, ['NVDA', 'MSFT', 'AAPL'], 9421),
    GuruPort('g3', 'Lazy Investor', 'Just S&P 500', 22.1, ['VOO'], 30551),
  ];
  final banners = const [
    {'title': 'คู่มือใช้งานแอป Dime!', 'body': 'อธิบายง่าย เข้าใจไว'},
    {'title': 'Dime! FCD up to 4.5%', 'body': 'Save USD with KKP Bank, no minimum'},
    {'title': 'Gold from 100 THB', 'body': 'Goodbye to all fees. Real-time price'},
  ];

  double fxBuy = 34.25; // THB per USD when user buys USD
  double fxSell = 34.05;

  final callLog = <ApiCall>[];

  // ---- derived ----
  double valueThb(String symbol) {
    final h = holdings[symbol];
    final a = assets[symbol]!;
    if (h == null) return 0;
    final v = h.qty * a.price;
    return a.market == 'US' ? v * fxSell : v;
  }

  double costThb(String symbol) {
    final h = holdings[symbol]!;
    return assets[symbol]!.market == 'US' ? h.cost * fxSell : h.cost;
  }

  double get goldThb => goldGram * assets['GOLD']!.price;
  double get investedThb => holdings.keys.fold(0.0, (s, k) => s + valueThb(k));
  double get totalThb => saveThb + fcdUsd * fxSell + investedThb + goldThb;

  Map<String, double> get allocation {
    final m = <String, double>{'Cash (THB)': saveThb, 'Cash (USD)': fcdUsd * fxSell, 'Gold': goldThb};
    for (final k in holdings.keys) {
      final label = {'US': 'US stocks', 'TH': 'Thai stocks', 'FUND': 'Funds'}[assets[k]!.market]!;
      m[label] = (m[label] ?? 0) + valueThb(k);
    }
    return m;
  }

  void _tick() {
    for (final a in assets.values) {
      final vol = a.market == 'FUND' ? 0.0008 : 0.004;
      a.price = max(0.01, a.price * (1 + (_rng.nextDouble() - 0.5) * vol));
    }
    final drift = (_rng.nextDouble() - 0.5) * 0.02;
    fxBuy = double.parse((fxBuy + drift).toStringAsFixed(2));
    fxSell = double.parse((fxBuy - 0.20).toStringAsFixed(2));
    notifyListeners();
  }

  @override
  void dispose() {
    _ticker?.cancel();
    super.dispose();
  }

  Future<T> _call<T>(String method, String path, T Function() handler) async {
    if (latency > Duration.zero) await Future.delayed(latency);
    try {
      final r = handler();
      callLog.insert(0, ApiCall(method, path, 200));
      notifyListeners();
      return r;
    } on ApiException {
      callLog.insert(0, ApiCall(method, path, 400));
      notifyListeners();
      rethrow;
    }
  }

  void _requireAuth() {
    if (!signedIn) throw ApiException('Not signed in');
  }

  // ---- /public/signin ----
  Future<String> requestOtp(String phone) => _call('POST', '/public/signin/request-otp', () {
        if (!RegExp(r'^0\d{9}$').hasMatch(phone)) throw ApiException('Enter a 10-digit Thai mobile number');
        otpRequested = true;
        return 'REF-${_rng.nextInt(9000) + 1000}';
      });

  Future<void> verifyOtp(String otp) => _call('POST', '/public/signin/verify-otp', () {
        if (!otpRequested) throw ApiException('Request an OTP first');
        if (otp != demoOtp) throw ApiException('Incorrect OTP (demo OTP is $demoOtp)');
        otpVerified = true;
      });

  Future<void> verifyPin(String pin) => _call('POST', '/secure/user/pin/verify', () {
        if (!otpVerified) throw ApiException('Verify OTP first');
        if (pin != demoPin) throw ApiException('Incorrect PIN (demo PIN is $demoPin)');
        signedIn = true;
      });

  Future<void> signOut() => _call('POST', '/secure/signin/signout', () {
        signedIn = false;
        otpRequested = false;
        otpVerified = false;
      });

  // ---- /secure/kyc ----
  Map<String, String> kycStatus = {
    'NDID identity': 'Verified',
    'DOPA ID-card check': 'Verified',
    'Face liveness': 'Verified',
    'Suitability test': 'Level 4 - Moderately high',
    'FX risk acceptance': 'Accepted',
    'US account (Alpaca W-8BEN)': 'Active',
  };
  Future<Map<String, String>> getKycStatus() => _call('GET', '/secure/kyc/status', () {
        _requireAuth();
        return kycStatus;
      });

  // ---- /secure/saving-account ----
  Future<void> transfer({required String bank, required String account, required double amount}) =>
      _call('POST', '/secure/saving-account/accounts/transfer-confirm', () {
        _requireAuth();
        if (account.replaceAll('-', '').length < 10) throw ApiException('Invalid account number');
        if (amount <= 0) throw ApiException('Enter an amount');
        if (amount > saveThb) throw ApiException('Insufficient balance');
        saveThb -= amount;
        transactions.insert(0, Txn('Transfer to $bank $account', 'SAVE', -amount, 'THB'));
      });

  // ---- /secure/fx-bff ----
  Future<void> exchange({required bool buyUsd, required double amount}) =>
      _call('POST', '/secure/fx-bff/order-confirm', () {
        _requireAuth();
        if (amount <= 0) throw ApiException('Enter an amount');
        if (buyUsd) {
          final thb = amount * fxBuy;
          if (thb > saveThb) throw ApiException('Insufficient THB balance');
          saveThb -= thb;
          fcdUsd += amount;
          transactions.insert(0, Txn('Buy USD @ ${fxBuy.toStringAsFixed(2)}', 'FCD', amount, 'USD'));
        } else {
          if (amount > fcdUsd) throw ApiException('Insufficient USD balance');
          fcdUsd -= amount;
          saveThb += amount * fxSell;
          transactions.insert(0, Txn('Sell USD @ ${fxSell.toStringAsFixed(2)}', 'FCD', -amount, 'USD'));
        }
      });

  // ---- /secure/stock-order (US, fractional, USD) ----
  Future<void> orderUs({required String symbol, required bool buy, required double usd}) =>
      _call('POST', '/secure/stock-order/orders', () {
        _requireAuth();
        final a = assets[symbol]!;
        if (usd < 1.5) throw ApiException('Minimum order is 1.50 USD (~50 THB)');
        final qty = usd / a.price;
        if (buy) {
          if (usd > fcdUsd) throw ApiException('Insufficient USD. Exchange THB to USD first.');
          fcdUsd -= usd;
          final h = holdings.putIfAbsent(symbol, () => Holding(symbol, 0, 0));
          h.qty += qty;
          h.cost += usd;
          _completeMission('m2');
        } else {
          final h = holdings[symbol];
          if (h == null || h.qty + 1e-9 < qty) throw ApiException('Not enough shares to sell');
          h.cost -= h.cost * (qty / h.qty);
          h.qty -= qty;
          if (h.qty < 1e-6) holdings.remove(symbol);
          fcdUsd += usd;
        }
        orders.insert(0, {'symbol': symbol, 'side': buy ? 'BUY' : 'SELL', 'qty': qty, 'price': a.price, 'ccy': 'USD'});
        transactions.insert(0, Txn('${buy ? 'Buy' : 'Sell'} $symbol ${qty.toStringAsFixed(4)} sh', 'INVEST', buy ? -usd : usd, 'USD'));
      });

  // ---- /secure/th-stock-order (SET, board lots of 100) ----
  Future<void> orderTh({required String symbol, required bool buy, required int qty}) =>
      _call('POST', '/secure/th-stock-order/order', () {
        _requireAuth();
        final a = assets[symbol]!;
        if (qty <= 0 || qty % 100 != 0) throw ApiException('Thai stocks trade in board lots of 100');
        final thb = qty * a.price;
        if (buy) {
          if (thb > saveThb) throw ApiException('Insufficient THB balance');
          saveThb -= thb;
          final h = holdings.putIfAbsent(symbol, () => Holding(symbol, 0, 0));
          h.qty += qty;
          h.cost += thb;
        } else {
          final h = holdings[symbol];
          if (h == null || h.qty < qty) throw ApiException('Not enough shares to sell');
          h.cost -= h.cost * (qty / h.qty);
          h.qty -= qty;
          if (h.qty == 0) holdings.remove(symbol);
          saveThb += thb;
        }
        orders.insert(0, {'symbol': symbol, 'side': buy ? 'BUY' : 'SELL', 'qty': qty.toDouble(), 'price': a.price, 'ccy': 'THB'});
      });

  // ---- /secure/fund-transaction + /secure/dca-schedule ----
  Future<void> buyFund({required String symbol, required double thb}) =>
      _call('POST', '/secure/fund-transaction/buy', () {
        _requireAuth();
        if (thb < 100) throw ApiException('Minimum fund purchase is 100 THB');
        if (thb > saveThb) throw ApiException('Insufficient THB balance');
        saveThb -= thb;
        final h = holdings.putIfAbsent(symbol, () => Holding(symbol, 0, 0));
        h.qty += thb / assets[symbol]!.price;
        h.cost += thb;
      });

  Future<void> createDca({required String symbol, required double amount, required int day}) =>
      _call('POST', '/secure/dca-schedule/schedules', () {
        _requireAuth();
        if (amount < 100) throw ApiException('Minimum DCA is 100 THB');
        dcaPlans.add(DcaPlan(symbol, amount, day));
        _completeMission('m3');
      });

  // ---- /secure/gold-market ----
  Future<void> tradeGold({required bool buy, required double thb}) =>
      _call('POST', '/secure/gold-market/trade/confirm', () {
        _requireAuth();
        if (thb < 100) throw ApiException('Minimum gold order is 100 THB');
        final g = thb / assets['GOLD']!.price;
        if (buy) {
          if (thb > saveThb) throw ApiException('Insufficient THB balance');
          saveThb -= thb;
          goldGram += g;
          _completeMission('m4');
        } else {
          if (g > goldGram + 1e-9) throw ApiException('Not enough gold');
          goldGram -= g;
          saveThb += thb;
        }
        transactions.insert(0, Txn('${buy ? 'Buy' : 'Sell'} gold ${g.toStringAsFixed(4)} g', 'INVEST', buy ? -thb : thb, 'THB'));
      });

  // ---- /secure/travelcard-management ----
  Future<void> setCardFrozen(bool v) => _call('POST', '/secure/travelcard-management/cards/freeze', () {
        _requireAuth();
        cardFrozen = v;
      });

  // ---- /secure/mission-bff + /secure/social ----
  void _completeMission(String id) {
    for (final m in missions) {
      if (m.id == id) m.done = true;
    }
  }

  Future<void> claimMission(String id) => _call('POST', '/secure/mission-bff/claims/', () {
        _requireAuth();
        final m = missions.firstWhere((m) => m.id == id);
        if (!m.done) throw ApiException('Mission not completed yet');
        if (m.claimed) throw ApiException('Already claimed');
        m.claimed = true;
        points += m.reward;
      });

  Future<void> toggleFollow(String id) => _call('POST', '/secure/social/portfolios/follow', () {
        _requireAuth();
        final g = gurus.firstWhere((g) => g.id == id);
        g.following = !g.following;
        g.followers += g.following ? 1 : -1;
      });
}
