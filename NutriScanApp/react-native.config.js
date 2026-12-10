/**
 * Explicit React Native Android autolinking configuration for `onnxruntime-react-native`.
 *
 * Expo SDK 58 `expo-modules-autolinking` skips `onnxruntime-react-native` during Android
 * `react-native-config` generation because `onnxruntime-react-native` ships `unimodule.json`
 * alongside `android/build.gradle` without a `react-native.config.js` or `expo-module.config.json`.
 * Declaring the Android package explicitly ensures `PackageList.java` registers
 * `new OnnxruntimePackage()` at runtime in both `NutriScan Dev` and preview builds.
 */
module.exports = {
  dependencies: {
    "onnxruntime-react-native": {
      platforms: {
        android: {
          packageImportPath: "import ai.onnxruntime.reactnative.OnnxruntimePackage;",
          packageInstance: "new OnnxruntimePackage()"
        }
      }
    }
  }
};
