# K Invest

K Bank's save, invest, spend and insure app, built in Flutter for iOS and Android. It runs against an in-app mock backend, so no account or network is needed.

## Demo login

- Phone `0812345678`, OTP `123456`, PIN `123456`
- Or tap **Use demo account** on the login screen

## Features

Savings and transfers, FX/USD wallet, US fractional stocks, Thai stocks (board lots of 100), mutual funds with monthly DCA, gold, debit card freeze, consolidated portfolio, guru portfolios, missions and points, KYC status and an API call log.

## Run and test

```sh
flutter pub get
flutter run                      # any iOS Simulator or Android emulator
flutter test                     # full journey as a widget test
SHOT_DIR=screenshots/ios flutter drive \
  --driver=test_driver/integration_test.dart \
  --target=integration_test/app_test.dart -d <device-id>
```

`flutter drive` runs the whole journey past login on a device and writes one screenshot per screen to `$SHOT_DIR`.
