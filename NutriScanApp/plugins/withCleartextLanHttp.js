const { AndroidConfig, withAndroidManifest } = require("@expo/config-plugins");

/**
 * Enables `android:usesCleartextTraffic="true"` on the Android <application> tag
 * so `preview-lan` demo APKs targeting Android SDK 36 can reach the local LAN FastAPI
 * server (`http://<LAN_IP>:8000`) when HTTPS is not terminated in local demos.
 */
function applyCleartextTrafficToManifest(androidManifest) {
  const mainApp = AndroidConfig.Manifest.getMainApplicationOrThrow(androidManifest);
  mainApp.$ = mainApp.$ || {};
  mainApp.$["android:usesCleartextTraffic"] = "true";
  return androidManifest;
}

const withCleartextLanHttp = (config) =>
  withAndroidManifest(config, (modConfig) => {
    modConfig.modResults = applyCleartextTrafficToManifest(modConfig.modResults);
    return modConfig;
  });

module.exports = withCleartextLanHttp;
module.exports.applyCleartextTrafficToManifest = applyCleartextTrafficToManifest;
