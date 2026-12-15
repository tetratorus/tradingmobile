import 'dart:async';
import 'dart:math';
import 'package:flutter/foundation.dart';
import 'backend_client.dart';
import 'tax_service.dart';

export 'backend_client.dart' show BackendClient, CandlePoint;
export 'tax_service.dart' show TaxCertificate, TaxLineItem;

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
  double prevClose;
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
  final String id;
  final String symbol;
  final double amount;
  final int dayOfMonth;
  String status;
  DcaPlan(this.symbol, this.amount, this.dayOfMonth, {String? id, this.status = 'ACTIVE'})
      : id = id ?? 'dca_${DateTime.now().microsecondsSinceEpoch}';
  bool get isPaused => status == 'PAUSED';
}

class MockApi extends ChangeNotifier {
  static const demoPhone = '0812345678';
  static const demoOtp = '123456';
  static const demoPin = '123456';

  final Duration latency;
  final bool streaming;
  final BackendClient backendClient;
  final bool _ownsClient;
  final _rng = Random(7);
  Timer? _ticker;

  MockApi({
    this.latency = const Duration(milliseconds: 250),
    this.streaming = true,
    BackendClient? client,
    bool? enableBackend,
  })  : backendClient = client ?? BackendClient(),
        _ownsClient = client == null {
    final shouldProbe = enableBackend ?? (client != null || streaming);
    if (shouldProbe) {
      unawaited(_initBackend());
    }
    if (streaming) {
      _ticker = Timer.periodic(const Duration(seconds: 2), (_) => _tick());
    }
  }

  bool get isBackendConnected => backendClient.isConnected;

  Future<void> _initBackend() async {
    final ok = await backendClient.probeHealth();
    if (ok) {
      await syncFromBackend();
    }
  }

  /// Fetches live market prices, balances, and holdings from the API Gateway.
  /// Silently keeps in-app mock state if any endpoint is unreachable.
  Future<void> syncFromBackend() async {
    if (!backendClient.isConnected) return;
    try {
      final results = await Future.wait<dynamic>([
        backendClient.getJson('/public/market/assets').catchError((_) => null),
        backendClient.getJson('/public/funds').catchError((_) => null),
        backendClient.getJson('/public/gold/price').catchError((_) => null),
        backendClient.getJson('/public/fx/rates').catchError((_) => null),
        backendClient.getJson('/secure/save/account').catchError((_) => null),
        backendClient.getJson('/secure/fcd/wallets').catchError((_) => null),
        backendClient.getJson('/secure/gold/holding').catchError((_) => null),
        backendClient.getJson('/secure/card').catchError((_) => null),
      ]);

      final marketAssets = results[0];
      if (marketAssets is List) {
        for (final item in marketAssets.whereType<Map<String, dynamic>>()) {
          final sym = item['symbol']?.toString();
          final p = (item['price'] as num?)?.toDouble();
          final pc = (item['prev_close'] as num?)?.toDouble();
          if (sym != null && p != null && p > 0 && assets.containsKey(sym)) {
            assets[sym]!.price = p;
            if (pc != null && pc > 0) assets[sym]!.prevClose = pc;
          }
        }
      }

      final funds = results[1];
      if (funds is List) {
        for (final item in funds.whereType<Map<String, dynamic>>()) {
          final sym = item['symbol']?.toString();
          final nav = ((item['nav'] ?? item['price']) as num?)?.toDouble();
          if (sym != null && nav != null && nav > 0 && assets.containsKey(sym)) {
            assets[sym]!.price = nav;
            assets[sym]!.prevClose = nav;
          }
        }
      }

      final gold = results[2];
      if (gold is Map<String, dynamic>) {
        final gp = ((gold['price_thb_per_gram'] ?? gold['price']) as num?)?.toDouble();
        final gpc = (gold['prev_close'] as num?)?.toDouble();
        if (gp != null && gp > 0) {
          assets['GOLD']!.price = gp;
          assets['GOLD']!.prevClose = (gpc != null && gpc > 0) ? gpc : gp;
        }
      }

      final fx = results[3];
      if (fx is Map<String, dynamic> && fx['rates'] is List) {
        for (final item in (fx['rates'] as List).whereType<Map<String, dynamic>>()) {
          if (item['currency'] == 'USD') {
            final buy = ((item['buy_rate'] ?? item['buy']) as num?)?.toDouble();
            final sell = ((item['sell_rate'] ?? item['sell']) as num?)?.toDouble();
            if (buy != null && buy > 0) fxBuy = buy;
            if (sell != null && sell > 0) fxSell = sell;
          }
        }
      }

      final save = results[4];
      if (save is Map<String, dynamic>) {
        final bal = (save['balance_thb'] as num?)?.toDouble();
        if (bal != null) saveThb = bal;
      }

      final fcd = results[5];
      if (fcd is Map<String, dynamic> && fcd['wallets'] is List) {
        for (final w in (fcd['wallets'] as List).whereType<Map<String, dynamic>>()) {
          if (w['currency'] == 'USD') {
            final bal = (w['balance'] as num?)?.toDouble();
            if (bal != null) fcdUsd = bal;
          }
        }
      }

      final goldHold = results[6];
      if (goldHold is Map<String, dynamic>) {
        final grams = (goldHold['grams'] as num?)?.toDouble();
        if (grams != null) goldGram = grams;
      }

      final card = results[7];
      if (card is Map<String, dynamic>) {
        if (card['frozen'] is bool) cardFrozen = card['frozen'] as bool;
        final lim = (card['daily_limit_thb'] as num?)?.toDouble();
        if (lim != null) cardDailyLimit = lim;
      }

      notifyListeners();
    } catch (_) {
      // Keep local mock state seamlessly on any failure.
    }
  }

  /// Loads historical OHLC candles from the live gateway when connected.
  /// Returns null when offline so charts fall back to their local series.
  Future<List<CandlePoint>?> fetchCandles(String symbol, String range) async {
    if (!backendClient.isConnected) return null;
    final market = assets[symbol]?.market ?? (symbol == 'GOLD' ? 'GOLD' : 'US');
    return backendClient.fetchCandles(symbol, market: market, range: range);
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
    'KBANK': Asset('KBANK', 'Kasikornbank PCL', 'TH', 152.00),
    'AOT': Asset('AOT', 'Airports of Thailand', 'TH', 61.25),
    'K-USA-A': Asset('K-USA-A', 'K US Equity Fund', 'FUND', 18.4521),
    'K-GTECH': Asset('K-GTECH', 'K Global Tech Fund', 'FUND', 12.1033),
    'K-FIXED': Asset('K-FIXED', 'K Fixed Income Fund', 'FUND', 11.0207),
    'GOLD': Asset('GOLD', 'Gold 99.99% (per gram)', 'GOLD', 2985.00),
  };

  final holdings = <String, Holding>{
    'AAPL': Holding('AAPL', 2.5, 520.0),
    'NVDA': Holding('NVDA', 4.0, 480.0),
    'PTT': Holding('PTT', 300, 9900),
    'K-USA-A': Holding('K-USA-A', 820.5, 14000),
  };

  final transactions = <Txn>[
    Txn('Salary - ACME Co.', 'SAVE', 45000, 'THB'),
    Txn('Starbucks Siam', 'CARD', -165, 'THB'),
    Txn('Interest', 'SAVE', 82.14, 'THB'),
  ];

  final orders = <Map<String, dynamic>>[];
  final dcaPlans = <DcaPlan>[DcaPlan('K-USA-A', 2000, 25, id: 'dca_0')];
  final missions = <Mission>[
    Mission('m1', 'Complete KYC', 50, done: true),
    Mission('m2', 'Place your first US stock order', 100),
    Mission('m3', 'Set up a DCA plan', 80, done: true),
    Mission('m4', 'Buy gold', 60),
  ];
  final gurus = <GuruPort>[
    GuruPort('g1', 'Dr. Niwes', 'Dividend Kings', 14.2, ['PTT', 'KBANK', 'CPALL'], 18234),
    GuruPort('g2', 'TechMom', 'AI Leaders', 38.7, ['NVDA', 'MSFT', 'AAPL'], 9421),
    GuruPort('g3', 'Lazy Investor', 'Just S&P 500', 22.1, ['VOO'], 30551),
  ];
  final banners = const [
    {'title': 'US stocks from 50 THB', 'body': 'Fractional shares, zero commission promo'},
    {'title': 'Save 1.5% p.a.', 'body': 'K Save account, no minimum'},
    {'title': 'Gold 99.99%', 'body': 'Buy from 100 THB, redeem physical bars'},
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
    if (_ownsClient) {
      backendClient.close();
    }
    super.dispose();
  }

  Future<T> _call<T>(
    String method,
    String path,
    T Function() handler, {
    Future<void> Function()? remote,
  }) async {
    if (remote != null && backendClient.isConnected) {
      try {
        await remote();
      } on BackendHttpException catch (e) {
        if (e.statusCode >= 400 && e.statusCode < 500) {
          callLog.insert(0, ApiCall(method, path, e.statusCode));
          notifyListeners();
          throw ApiException(e.detail);
        }
        // 5xx -> fall through to local mock state seamlessly.
      } catch (_) {
        // Network error -> fall through to local mock state seamlessly.
      }
    }
    if (latency > Duration.zero && !backendClient.isConnected) {
      await Future.delayed(latency);
    }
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

  String _pendingPhone = demoPhone;
  int _dcaSeq = 0;

  // ---- /public/signin ----
  Future<String> requestOtp(String phone) => _call(
        'POST',
        '/public/signin/request-otp',
        () {
          if (!RegExp(r'^0\d{9}$').hasMatch(phone)) throw ApiException('Enter a 10-digit Thai mobile number');
          _pendingPhone = phone;
          otpRequested = true;
          return 'REF-${_rng.nextInt(9000) + 1000}';
        },
        remote: () async {
          await backendClient.postJson('/public/auth/otp/request', {'phone': phone});
        },
      );

  Future<void> verifyOtp(String otp) => _call(
        'POST',
        '/public/signin/verify-otp',
        () {
          if (!otpRequested) throw ApiException('Request an OTP first');
          if (otp != demoOtp) throw ApiException('Incorrect OTP (demo OTP is $demoOtp)');
          otpVerified = true;
        },
        remote: () async {
          await backendClient.postJson('/public/auth/otp/verify', {'phone': _pendingPhone, 'otp': otp});
        },
      );

  Future<void> verifyPin(String pin) => _call(
        'POST',
        '/secure/user/pin/verify',
        () {
          if (!otpVerified) throw ApiException('Verify OTP first');
          if (pin != demoPin) throw ApiException('Incorrect PIN (demo PIN is $demoPin)');
          signedIn = true;
        },
        remote: () async {
          final res = await backendClient.postJson('/protect/auth/pin/verify', {'pin': pin});
          if (res is Map<String, dynamic> && res['access_token'] is String) {
            backendClient.setToken(res['access_token'] as String);
          }
          unawaited(syncFromBackend());
        },
      );

  Future<void> signOut() => _call(
        'POST',
        '/secure/signin/signout',
        () {
          signedIn = false;
          otpRequested = false;
          otpVerified = false;
        },
        remote: () async {
          await backendClient.postJson('/protect/auth/signout', {});
        },
      );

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
  Future<void> transfer({required String bank, required String account, required double amount}) => _call(
        'POST',
        '/secure/saving-account/accounts/transfer-confirm',
        () {
          _requireAuth();
          final digits = account.replaceAll(RegExp(r'[-\s]'), '');
          if (!RegExp(r'^\d{10,13}$').hasMatch(digits)) {
            throw ApiException('Enter a valid 10–13 digit account or PromptPay ID');
          }
          if (!amount.isFinite || amount <= 0) throw ApiException('Enter a valid amount');
          if (amount > saveThb) throw ApiException('Insufficient balance');
          saveThb -= amount;
          transactions.insert(0, Txn('Transfer to $bank ${account.trim()}', 'SAVE', -amount, 'THB'));
        },
        remote: () async {
          await backendClient.postJson('/secure/transfer/confirm', {
            'bank_code': bank,
            'to_account': account.trim(),
            'amount_thb': amount,
          });
        },
      );

  // ---- /secure/fx-bff ----
  Future<void> exchange({required bool buyUsd, required double amount}) => _call(
        'POST',
        '/secure/fx-bff/order-confirm',
        () {
          _requireAuth();
          if (!amount.isFinite || amount <= 0) throw ApiException('Enter a valid amount');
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
        },
        remote: () async {
          await backendClient.postJson('/secure/fx/order', {
            'currency': 'USD',
            'side': buyUsd ? 'BUY' : 'SELL',
            'amount_foreign': amount,
          });
        },
      );

  // ---- /secure/stock-order (US, fractional, USD) ----
  Future<void> orderUs({required String symbol, required bool buy, required double usd}) => _call(
        'POST',
        '/secure/stock-order/orders',
        () {
          _requireAuth();
          final a = assets[symbol]!;
          if (!usd.isFinite || usd <= 0) throw ApiException('Enter a valid USD amount');
          double actualUsd = usd;
          double qty = usd / a.price;
          if (buy) {
            if (usd < 1.5) throw ApiException('Minimum order is 1.50 USD (~50 THB)');
            if (usd > fcdUsd) throw ApiException('Insufficient USD. Exchange THB to USD first.');
            fcdUsd -= usd;
            final h = holdings.putIfAbsent(symbol, () => Holding(symbol, 0, 0));
            h.qty += qty;
            h.cost += usd;
            _completeMission('m2');
          } else {
            final h = holdings[symbol];
            if (h == null || h.qty <= 0) throw ApiException('Not enough shares to sell');
            final fullVal = h.qty * a.price;
            final isFullSell = (usd - fullVal).abs() <= 0.02 || (fullVal < 1.5 && usd >= fullVal - 0.02);
            if (!isFullSell && usd < 1.5) {
              throw ApiException('Minimum order is 1.50 USD (~50 THB)');
            }
            if (isFullSell) {
              qty = h.qty;
              actualUsd = fullVal;
              holdings.remove(symbol);
            } else {
              if (h.qty + 1e-9 < qty) throw ApiException('Not enough shares to sell');
              h.cost -= h.cost * (qty / h.qty);
              h.qty -= qty;
              if (h.qty < 1e-6) holdings.remove(symbol);
            }
            fcdUsd += actualUsd;
          }
          orders.insert(0, {'symbol': symbol, 'side': buy ? 'BUY' : 'SELL', 'qty': qty, 'price': a.price, 'ccy': 'USD'});
          transactions.insert(0, Txn('${buy ? 'Buy' : 'Sell'} $symbol ${qty.toStringAsFixed(4)} sh', 'INVEST', buy ? -actualUsd : actualUsd, 'USD'));
        },
        remote: () async {
          await backendClient.postJson('/secure/stock-order/us', {
            'symbol': symbol,
            'side': buy ? 'BUY' : 'SELL',
            'amount_usd': usd,
            'order_type': 'MARKET',
          });
        },
      );

  // ---- /secure/th-stock-order (SET, board lots of 100) ----
  Future<void> orderTh({required String symbol, required bool buy, required int qty}) => _call(
        'POST',
        '/secure/th-stock-order/order',
        () {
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
          transactions.insert(0, Txn('${buy ? 'Buy' : 'Sell'} $symbol $qty sh', 'INVEST', buy ? -thb : thb, 'THB'));
        },
        remote: () async {
          await backendClient.postJson('/secure/stock-order/th', {
            'symbol': symbol,
            'side': buy ? 'BUY' : 'SELL',
            'qty': qty,
            'order_type': 'MARKET',
          });
        },
      );

  // ---- /secure/fund-transaction + /secure/dca-schedule ----
  Future<void> buyFund({required String symbol, required double thb}) => _call(
        'POST',
        '/secure/fund-transaction/buy',
        () {
          _requireAuth();
          if (!thb.isFinite || thb < 100) throw ApiException('Minimum fund purchase is 100 THB');
          if (thb > saveThb) throw ApiException('Insufficient THB balance');
          final a = assets[symbol]!;
          final units = thb / a.price;
          saveThb -= thb;
          final h = holdings.putIfAbsent(symbol, () => Holding(symbol, 0, 0));
          h.qty += units;
          h.cost += thb;
          orders.insert(0, {'symbol': symbol, 'side': 'BUY', 'qty': units, 'price': a.price, 'ccy': 'THB'});
          transactions.insert(0, Txn('Buy fund $symbol ${units.toStringAsFixed(2)} u', 'INVEST', -thb, 'THB'));
        },
        remote: () async {
          await backendClient.postJson('/secure/funds/buy', {'symbol': symbol, 'amount_thb': thb});
        },
      );

  Future<void> redeemFund({required String symbol, required double thb}) => _call(
        'POST',
        '/secure/fund-transaction/redeem',
        () {
          _requireAuth();
          if (!thb.isFinite || thb <= 0) throw ApiException('Enter a valid THB amount');
          final a = assets[symbol]!;
          final h = holdings[symbol];
          if (h == null || h.qty <= 0) throw ApiException('No $symbol units to redeem');
          final fullVal = h.qty * a.price;
          final isFullRedeem = (thb - fullVal).abs() <= 0.5 || (fullVal < 100 && thb >= fullVal - 0.5);
          if (!isFullRedeem && thb < 100) throw ApiException('Minimum fund redeem is 100 THB');
          double actualThb = thb;
          double units = thb / a.price;
          if (isFullRedeem) {
            units = h.qty;
            actualThb = fullVal;
            holdings.remove(symbol);
          } else {
            if (units > h.qty + 1e-9) throw ApiException('Not enough $symbol units to redeem');
            h.cost -= h.cost * (units / h.qty);
            h.qty -= units;
            if (h.qty < 1e-6) holdings.remove(symbol);
          }
          saveThb += actualThb;
          orders.insert(0, {'symbol': symbol, 'side': 'SELL', 'qty': units, 'price': a.price, 'ccy': 'THB'});
          transactions.insert(0, Txn('Redeem fund $symbol ${units.toStringAsFixed(2)} u', 'INVEST', actualThb, 'THB'));
        },
        remote: () async {
          await backendClient.postJson('/secure/funds/redeem', {'symbol': symbol, 'amount_thb': thb});
        },
      );

  Future<void> createDca({required String symbol, required double amount, required int day}) => _call(
        'POST',
        '/secure/dca-schedule/schedules',
        () {
          _requireAuth();
          if (!amount.isFinite || amount < 100) throw ApiException('Minimum DCA is 100 THB');
          final dup = dcaPlans.any((p) => p.symbol == symbol && (p.amount - amount).abs() < 0.01 && p.dayOfMonth == day);
          if (dup) throw ApiException('DCA plan already exists for $symbol on day $day');
          dcaPlans.add(DcaPlan(symbol, amount, day, id: 'dca_${++_dcaSeq}'));
          _completeMission('m3');
        },
        remote: () async {
          await backendClient.postJson('/secure/dca/plans', {
            'symbol': symbol,
            'amount_thb': amount,
            'day_of_month': day,
          });
        },
      );

  Future<void> toggleDcaStatus(String planId) => _call(
        'PATCH',
        '/secure/dca/plans/$planId',
        () {
          _requireAuth();
          final p = dcaPlans.firstWhere((e) => e.id == planId, orElse: () => throw ApiException('DCA plan not found'));
          p.status = p.isPaused ? 'ACTIVE' : 'PAUSED';
        },
        remote: () async {
          final p = dcaPlans.firstWhere((e) => e.id == planId);
          await backendClient.patchJson('/secure/dca/plans/$planId', {'status': p.status});
        },
      );

  Future<void> deleteDca(String planId) => _call(
        'DELETE',
        '/secure/dca/plans/$planId',
        () {
          _requireAuth();
          final before = dcaPlans.length;
          dcaPlans.removeWhere((e) => e.id == planId);
          if (dcaPlans.length == before) throw ApiException('DCA plan not found');
        },
        remote: () async {
          await backendClient.deleteJson('/secure/dca/plans/$planId');
        },
      );

  // ---- /secure/gold-market ----
  Future<void> tradeGold({required bool buy, required double thb}) => _call(
        'POST',
        '/secure/gold-market/trade/confirm',
        () {
          _requireAuth();
          if (!thb.isFinite || thb <= 0) throw ApiException('Enter a valid THB amount');
          final price = assets['GOLD']!.price;
          double actualThb = thb;
          double g = thb / price;
          if (buy) {
            if (thb < 100) throw ApiException('Minimum gold order is 100 THB');
            if (thb > saveThb) throw ApiException('Insufficient THB balance');
            saveThb -= thb;
            goldGram += g;
            _completeMission('m4');
          } else {
            final fullVal = goldGram * price;
            final isFullSell = goldGram > 0 && ((thb - fullVal).abs() <= 0.5 || (fullVal < 100 && thb >= fullVal - 0.5));
            if (!isFullSell && thb < 100) throw ApiException('Minimum gold order is 100 THB');
            if (isFullSell) {
              g = goldGram;
              actualThb = fullVal;
              goldGram = 0;
            } else {
              if (g > goldGram + 1e-9) throw ApiException('Not enough gold');
              goldGram -= g;
              if (goldGram < 1e-9) goldGram = 0;
            }
            saveThb += actualThb;
          }
          orders.insert(0, {'symbol': 'GOLD', 'side': buy ? 'BUY' : 'SELL', 'qty': g, 'price': price, 'ccy': 'THB'});
          transactions.insert(0, Txn('${buy ? 'Buy' : 'Sell'} gold ${g.toStringAsFixed(4)} g', 'INVEST', buy ? -actualThb : actualThb, 'THB'));
        },
        remote: () async {
          await backendClient.postJson('/secure/gold/trade', {
            'side': buy ? 'BUY' : 'SELL',
            'amount_thb': thb,
          });
        },
      );

  // ---- /secure/travelcard-management ----
  Future<void> setCardFrozen(bool v) => _call(
        'POST',
        '/secure/travelcard-management/cards/freeze',
        () {
          _requireAuth();
          cardFrozen = v;
        },
        remote: () async {
          await backendClient.postJson('/secure/card/freeze', {'frozen': v});
        },
      );

  Future<void> setCardDailyLimit(double limit) => _call(
        'POST',
        '/secure/travelcard-management/cards/limit',
        () {
          _requireAuth();
          if (!limit.isFinite || limit < 1000 || limit > 500000) {
            throw ApiException('Daily limit must be between 1,000 and 500,000 THB');
          }
          cardDailyLimit = limit;
        },
        remote: () async {
          await backendClient.postJson('/secure/card/limit', {'daily_limit_thb': limit});
        },
      );

  // ---- /secure/mission-bff + /secure/social ----
  void _completeMission(String id) {
    for (final m in missions) {
      if (m.id == id) m.done = true;
    }
  }

  Future<void> claimMission(String id) => _call(
        'POST',
        '/secure/mission-bff/claims/',
        () {
          _requireAuth();
          final m = missions.firstWhere((m) => m.id == id);
          if (!m.done) throw ApiException('Mission not completed yet');
          if (m.claimed) throw ApiException('Already claimed');
          m.claimed = true;
          points += m.reward;
        },
        remote: () async {
          await backendClient.postJson('/secure/missions/$id/claim', {});
        },
      );

  Future<void> toggleFollow(String id) => _call(
        'POST',
        '/secure/social/portfolios/follow',
        () {
          _requireAuth();
          final g = gurus.firstWhere((g) => g.id == id);
          g.following = !g.following;
          g.followers += g.following ? 1 : -1;
        },
        remote: () async {
          await backendClient.postJson('/secure/social/gurus/$id/follow', {});
        },
      );

  // ---- /secure/tax ----
  Future<TaxCertificate> generateTaxCertificate(int taxYear) async {
    _requireAuth();
    final path = '/secure/tax/certificate?year=$taxYear';
    if (latency > Duration.zero && !backendClient.isConnected) {
      await Future.delayed(latency);
    }
    try {
      final cert = TaxService.generate(
        taxYear: taxYear,
        taxpayerName: customerName,
        holdings: holdings,
        assets: assets,
        usdToThbRate: fxSell,
      );
      callLog.insert(0, ApiCall('GET', path, 200));
      notifyListeners();
      return cert;
    } catch (_) {
      callLog.insert(0, ApiCall('GET', path, 500));
      notifyListeners();
      rethrow;
    }
  }

  /// Resets all in-app balances, holdings, orders, transactions, card controls,
  /// missions, gurus, DCA plans, and call log back to the clean initial state.
  void resetAll({bool keepSignedIn = true}) {
    if (!keepSignedIn) {
      otpRequested = false;
      otpVerified = false;
      signedIn = false;
    }
    saveThb = 125430.50;
    fcdUsd = 1250.00;
    goldGram = 3.25;
    cardFrozen = false;
    cardDailyLimit = 50000;
    points = 120;
    fxBuy = 34.25;
    fxSell = 34.05;

    final initialPrices = <String, double>{
      'AAPL': 231.40,
      'NVDA': 142.85,
      'TSLA': 352.10,
      'MSFT': 441.20,
      'VOO': 548.30,
      'PTT': 32.75,
      'CPALL': 58.50,
      'KBANK': 152.00,
      'AOT': 61.25,
      'K-USA-A': 18.4521,
      'K-GTECH': 12.1033,
      'K-FIXED': 11.0207,
      'GOLD': 2985.00,
    };
    for (final entry in initialPrices.entries) {
      final a = assets[entry.key];
      if (a != null) {
        a.price = entry.value;
        a.prevClose = entry.value;
      }
    }

    holdings
      ..clear()
      ..addAll({
        'AAPL': Holding('AAPL', 2.5, 520.0),
        'NVDA': Holding('NVDA', 4.0, 480.0),
        'PTT': Holding('PTT', 300, 9900),
        'K-USA-A': Holding('K-USA-A', 820.5, 14000),
      });

    transactions
      ..clear()
      ..addAll([
        Txn('Salary - ACME Co.', 'SAVE', 45000, 'THB'),
        Txn('Starbucks Siam', 'CARD', -165, 'THB'),
        Txn('Interest', 'SAVE', 82.14, 'THB'),
      ]);

    _pendingPhone = demoPhone;
    _dcaSeq = 0;
    orders.clear();
    dcaPlans
      ..clear()
      ..add(DcaPlan('K-USA-A', 2000, 25, id: 'dca_0'));

    missions
      ..clear()
      ..addAll([
        Mission('m1', 'Complete KYC', 50, done: true),
        Mission('m2', 'Place your first US stock order', 100),
        Mission('m3', 'Set up a DCA plan', 80, done: true),
        Mission('m4', 'Buy gold', 60),
      ]);

    gurus
      ..clear()
      ..addAll([
        GuruPort('g1', 'Dr. Niwes', 'Dividend Kings', 14.2, ['PTT', 'KBANK', 'CPALL'], 18234),
        GuruPort('g2', 'TechMom', 'AI Leaders', 38.7, ['NVDA', 'MSFT', 'AAPL'], 9421),
        GuruPort('g3', 'Lazy Investor', 'Just S&P 500', 22.1, ['VOO'], 30551),
      ]);

    callLog.clear();
    notifyListeners();
  }
}
