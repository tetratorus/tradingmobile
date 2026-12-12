import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:dime_replica/api/mock_api.dart';
import '../test/flow.dart';

const _pace = int.fromEnvironment('PACE_MS');

void main() {
  final binding = IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  testWidgets('full journey past login', (t) async {
    var converted = false;
    await runJourney(
      t,
      MockApi(latency: const Duration(milliseconds: 50), streaming: false),
      (t, name) async {
        await t.pumpAndSettle();
        // ignore: avoid_print
        print('STEP $name ${DateTime.now().millisecondsSinceEpoch}');
        if (!converted) {
          try {
            await binding.convertFlutterSurfaceToImage();
          } catch (_) {}
          converted = true;
          await t.pumpAndSettle();
        }
        try {
          await binding.takeScreenshot(name);
        } catch (_) {}
      },
      pace: const Duration(milliseconds: _pace),
    );
  });
}
