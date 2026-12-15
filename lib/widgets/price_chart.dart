import 'dart:async';
import 'dart:math';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../api/backend_client.dart';
import '../main.dart';

const _ranges = ['1D', '1W', '1M', '3M', '1Y', 'ALL'];
const _kDown = Color(0xFFE5484D);
const _months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

class PriceChart extends StatefulWidget {
  final String symbol;
  final double price;
  final double changePct;
  const PriceChart({super.key, required this.symbol, required this.price, required this.changePct});

  @override
  State<PriceChart> createState() => _PriceChartState();
}

class _PriceChartState extends State<PriceChart> {
  int range = 0;
  int? _scrubIndex;
  List<CandlePoint>? _liveCandles;
  int _loadToken = 0;

  @override
  void initState() {
    super.initState();
    _loadCandles();
  }

  @override
  void didUpdateWidget(covariant PriceChart oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.symbol != widget.symbol) {
      _scrubIndex = null;
      _liveCandles = null;
      _loadCandles();
    }
  }

  Future<void> _loadCandles() async {
    final token = ++_loadToken;
    final selectedRange = _ranges[range];
    final fetched = await api.fetchCandles(widget.symbol, selectedRange);
    if (!mounted || token != _loadToken) return;
    setState(() {
      _liveCandles = (fetched != null && fetched.length >= 2) ? fetched : null;
      if (_scrubIndex != null) {
        final len = _points().length;
        if (_scrubIndex! >= len) _scrubIndex = len - 1;
      }
    });
  }

  List<CandlePoint> _fallbackSeries() {
    final r = Random('${widget.symbol}$range'.hashCode);
    const n = 48;
    final pct = range == 0
        ? (widget.changePct.abs() < 0.2
            ? (widget.changePct < 0 ? -0.4 : (widget.changePct > 0 ? 0.4 : 1.2))
            : widget.changePct)
        : (r.nextDouble() * 30 - 6) * (range + 1) / 4;
    final start = widget.price / (1 + pct / 100);
    final vol = (widget.price - start).abs() * 0.18 + widget.price * 0.002;
    var v = 0.0, m = 0.0;
    final walk = <double>[];
    for (var i = 0; i < n; i++) {
      m = m * 0.7 + (r.nextDouble() - 0.5) * vol;
      v += m;
      walk.add(v);
    }
    const stepDurations = [
      Duration(minutes: 15), // 1D
      Duration(hours: 3), // 1W
      Duration(hours: 15), // 1M
      Duration(days: 2), // 3M
      Duration(days: 7), // 1Y
      Duration(days: 30), // ALL
    ];
    final step = stepDurations[range];
    final now = DateTime.now();
    return [
      for (var i = 0; i < n; i++)
        () {
          final close = max(
            0.01,
            start + (widget.price - start) * i / (n - 1) + walk[i] - walk.last * i / (n - 1),
          );
          final ts = now.subtract(step * (n - 1 - i));
          return CandlePoint(ts: ts, open: close, high: close, low: close, close: close);
        }()
    ];
  }

  List<CandlePoint> _points() => _liveCandles ?? _fallbackSeries();

  void _updateScrub(double localX, double width, int count) {
    if (width <= 0 || count < 2) return;
    final ratio = (localX / width).clamp(0.0, 1.0);
    final idx = (ratio * (count - 1)).round().clamp(0, count - 1);
    if (_scrubIndex != idx) {
      HapticFeedback.selectionClick();
      setState(() => _scrubIndex = idx);
    }
  }

  void _clearScrub() {
    if (_scrubIndex != null) {
      setState(() => _scrubIndex = null);
    }
  }

  String _formatPrice(double value) {
    final isFund = api.assets[widget.symbol]?.market == 'FUND';
    final decimals = (isFund || value < 2) ? 4 : 2;
    return value.toStringAsFixed(decimals);
  }

  String _formatTimestamp(DateTime dt) {
    String two(int v) => v.toString().padLeft(2, '0');
    final hhmm = '${two(dt.hour)}:${two(dt.minute)}';
    final dayMon = '${dt.day} ${_months[dt.month - 1]}';
    if (range == 0) return hhmm;
    if (range == 1) return '$dayMon, $hhmm';
    return '$dayMon ${dt.year}';
  }

  @override
  Widget build(BuildContext context) {
    final pts = _points();
    final closes = pts.map((e) => e.close).toList(growable: false);
    final up = closes.last >= closes.first;
    final color = up ? kGreen : _kDown;
    final activeIdx = _scrubIndex?.clamp(0, pts.length - 1);
    final scrubbed = activeIdx != null ? pts[activeIdx] : null;
    final scrubDeltaPct = scrubbed != null && closes.first > 0
        ? ((scrubbed.close - closes.first) / closes.first) * 100
        : null;

    return Container(
      key: const Key('priceChart'),
      padding: const EdgeInsets.fromLTRB(12, 12, 12, 10),
      decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(16)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          SizedBox(
            height: 28,
            child: Row(
              children: [
                if (scrubbed != null)
                  Flexible(
                    child: FittedBox(
                      fit: BoxFit.scaleDown,
                      alignment: Alignment.centerLeft,
                      child: GestureDetector(
                        onTap: _clearScrub,
                        child: Container(
                          key: const Key('chartScrubBadge'),
                          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                          decoration: BoxDecoration(
                            color: color.withValues(alpha: 0.12),
                            borderRadius: BorderRadius.circular(14),
                          ),
                          child: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Text(
                                _formatPrice(scrubbed.close),
                                style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: color),
                              ),
                              if (scrubDeltaPct != null) ...[
                                const SizedBox(width: 6),
                                Text(
                                  '${scrubDeltaPct >= 0 ? '+' : ''}${scrubDeltaPct.toStringAsFixed(2)}%',
                                  style: TextStyle(
                                    fontSize: 11,
                                    fontWeight: FontWeight.w600,
                                    color: scrubDeltaPct >= 0 ? kGreen : _kDown,
                                  ),
                                ),
                              ],
                              const SizedBox(width: 8),
                              Text(
                                _formatTimestamp(scrubbed.ts),
                                style: const TextStyle(fontSize: 11, color: Color(0xFF5A6560)),
                              ),
                              const SizedBox(width: 4),
                              const Icon(Icons.close, size: 12, color: Color(0xFF5A6560)),
                            ],
                          ),
                        ),
                      ),
                    ),
                  )
                else
                  const Expanded(
                    child: Text(
                      'Drag chart to inspect price',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(fontSize: 11, color: Color(0xFF8A9691)),
                    ),
                  ),
                if (_liveCandles != null) ...[
                  const SizedBox(width: 6),
                  Container(
                    key: const Key('chartLiveBadge'),
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                    decoration: BoxDecoration(
                      color: kGreen.withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: const Text(
                      'LIVE',
                      style: TextStyle(fontSize: 10, fontWeight: FontWeight.w700, color: kGreen),
                    ),
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(height: 6),
          SizedBox(
            height: 170,
            width: double.infinity,
            child: LayoutBuilder(
              builder: (context, constraints) {
                final width = constraints.maxWidth;
                return MouseRegion(
                  onHover: (e) => _updateScrub(e.localPosition.dx, width, pts.length),
                  child: GestureDetector(
                    key: const Key('priceChartCanvas'),
                    behavior: HitTestBehavior.opaque,
                    onTapDown: (d) => _updateScrub(d.localPosition.dx, width, pts.length),
                    onLongPressStart: (d) => _updateScrub(d.localPosition.dx, width, pts.length),
                    onLongPressMoveUpdate: (d) => _updateScrub(d.localPosition.dx, width, pts.length),
                    onHorizontalDragDown: (d) => _updateScrub(d.localPosition.dx, width, pts.length),
                    onHorizontalDragStart: (d) => _updateScrub(d.localPosition.dx, width, pts.length),
                    onHorizontalDragUpdate: (d) => _updateScrub(d.localPosition.dx, width, pts.length),
                    child: CustomPaint(
                      painter: _ChartPainter(closes, color, scrubIndex: activeIdx),
                    ),
                  ),
                );
              },
            ),
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              for (var i = 0; i < _ranges.length; i++)
                Expanded(
                  child: GestureDetector(
                    key: Key('range_${_ranges[i]}'),
                    onTap: () {
                      setState(() {
                        range = i;
                        _scrubIndex = null;
                        _liveCandles = null;
                      });
                      _loadCandles();
                    },
                    child: Container(
                      alignment: Alignment.center,
                      padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 6),
                      decoration: BoxDecoration(
                        color: i == range ? color.withValues(alpha: 0.12) : Colors.transparent,
                        borderRadius: BorderRadius.circular(20),
                      ),
                      child: FittedBox(
                        fit: BoxFit.scaleDown,
                        child: Text(
                          _ranges[i],
                          style: TextStyle(
                            fontSize: 12,
                            fontWeight: i == range ? FontWeight.w700 : FontWeight.w500,
                            color: i == range ? color : const Color(0xFF6B7570),
                          ),
                        ),
                      ),
                    ),
                  ),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

class _ChartPainter extends CustomPainter {
  final List<double> d;
  final Color c;
  final int? scrubIndex;

  _ChartPainter(this.d, this.c, {this.scrubIndex});

  @override
  void paint(Canvas canvas, Size s) {
    if (d.length < 2) return;
    final lo = d.reduce(min), hi = d.reduce(max);
    final span = hi - lo == 0 ? 1.0 : hi - lo;
    Offset p(int i) =>
        Offset(s.width * i / (d.length - 1), s.height * 0.92 - (d[i] - lo) / span * s.height * 0.82);

    final grid = Paint()
      ..color = const Color(0xFFEDF1EE)
      ..strokeWidth = 1;
    for (var g = 1; g < 4; g++) {
      canvas.drawLine(Offset(0, s.height * g / 4), Offset(s.width, s.height * g / 4), grid);
    }

    final base = p(0).dy;
    final dash = Paint()
      ..color = const Color(0xFFB8C2BC)
      ..strokeWidth = 1;
    for (var x = 0.0; x < s.width; x += 8) {
      canvas.drawLine(Offset(x, base), Offset(x + 4, base), dash);
    }

    final line = Path()..moveTo(p(0).dx, p(0).dy);
    for (var i = 1; i < d.length; i++) {
      final a = p(i - 1), b = p(i), mx = (a.dx + b.dx) / 2;
      line.cubicTo(mx, a.dy, mx, b.dy, b.dx, b.dy);
    }

    final area = Path.from(line)
      ..lineTo(s.width, s.height)
      ..lineTo(0, s.height)
      ..close();
    canvas.drawPath(
      area,
      Paint()
        ..shader = LinearGradient(
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
          colors: [c.withValues(alpha: 0.28), c.withValues(alpha: 0.0)],
        ).createShader(Offset.zero & s),
    );
    canvas.drawPath(
      line,
      Paint()
        ..color = c
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2.4
        ..strokeCap = StrokeCap.round,
    );

    if (scrubIndex != null) {
      final pt = p(scrubIndex!);
      final crosshair = Paint()
        ..color = const Color(0xFF6B7570).withValues(alpha: 0.65)
        ..strokeWidth = 1.2;
      for (var y = 0.0; y < s.height; y += 6) {
        canvas.drawLine(Offset(pt.dx, y), Offset(pt.dx, min(y + 3.5, s.height)), crosshair);
      }
      canvas.drawCircle(pt, 9, Paint()..color = c.withValues(alpha: 0.22));
      canvas.drawCircle(pt, 5.5, Paint()..color = Colors.white);
      canvas.drawCircle(pt, 4, Paint()..color = c);
    } else {
      final last = p(d.length - 1);
      canvas.drawCircle(last, 7, Paint()..color = c.withValues(alpha: 0.2));
      canvas.drawCircle(last, 4, Paint()..color = c);
    }
  }

  @override
  bool shouldRepaint(_ChartPainter o) =>
      o.d != d || o.c != c || o.scrubIndex != scrubIndex;
}
