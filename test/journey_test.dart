import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:dime_replica/api/mock_api.dart';
import 'flow.dart';

Future<void> _loadFonts() async {
  const fonts = {
    'Poppins': ['Regular', 'Medium', 'SemiBold', 'Bold'],
    'NotoSansThai': ['Regular', 'Medium', 'SemiBold', 'Bold'],
  };
  for (final f in fonts.entries) {
    final loader = FontLoader(f.key);
    for (final w in f.value) {
      loader.addFont(rootBundle.load('assets/fonts/${f.key}-$w.ttf'));
    }
    await loader.load();
  }
  await (FontLoader('DimeIcons')..addFont(rootBundle.load('assets/fonts/DimeIcons.otf'))).load();
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUpAll(_loadFonts);
  testWidgets('full journey past login', (t) async {
    t.view.physicalSize = const Size(1179, 2556);
    t.view.devicePixelRatio = 3;
    addTearDown(t.view.reset);
    await runJourney(t, MockApi(latency: Duration.zero, streaming: false), (_, _) async {});
  });
}
