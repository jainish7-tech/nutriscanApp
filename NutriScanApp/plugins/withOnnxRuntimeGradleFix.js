const fs = require("fs");
const path = require("path");
const { withDangerousMod } = require("@expo/config-plugins");

const LEGACY_VERSION_CHECK =
  'VersionNumber.parse(REACT_NATIVE_VERSION) < VersionNumber.parse("0.71")';
const GRADLE9_SAFE_VERSION_CHECK =
  "(REACT_NATIVE_VERSION.tokenize('.')[0].replaceAll('[^0-9].*', '').toInteger() == 0 && " +
  "REACT_NATIVE_VERSION.tokenize('.')[1].replaceAll('[^0-9].*', '').toInteger() < 71)";

const LEGACY_INSTALL_BLOCK = `  @ReactMethod(isBlockingSynchronousMethod = true)
  public boolean install() {
    try {
      System.loadLibrary("onnxruntimejsi");
      JavaScriptContextHolder jsContext = getReactApplicationContext().getJavaScriptContextHolder();
      CallInvokerHolderImpl jsCallInvokerHolder =
        (CallInvokerHolderImpl) getReactApplicationContext().getCatalystInstance().getJSCallInvokerHolder();
      nativeInstall(jsContext.get(), jsCallInvokerHolder);
      return true;
    } catch (Exception e) {
      return false;
    }
  }`;

const SAFE_BRIDGELESS_INSTALL_BLOCK = `  private String lastInstallError = "";

  @ReactMethod(isBlockingSynchronousMethod = true)
  public String getLastInstallError() {
    return lastInstallError;
  }

  @ReactMethod(isBlockingSynchronousMethod = true)
  public boolean install() {
    try {
      lastInstallError = "";
      System.loadLibrary("onnxruntimejsi");
      ReactApplicationContext ctx = getReactApplicationContext();
      JavaScriptContextHolder jsContext = ctx.getJavaScriptContextHolder();
      if (jsContext == null || jsContext.get() == 0) {
        lastInstallError = "JavaScriptContextHolder is null or 0.";
        return false;
      }
      com.facebook.react.turbomodule.core.interfaces.CallInvokerHolder holder = ctx.getJSCallInvokerHolder();
      if (holder == null && ctx.hasCatalystInstance()) {
        holder = ctx.getCatalystInstance().getJSCallInvokerHolder();
      }
      if (!(holder instanceof CallInvokerHolderImpl)) {
        lastInstallError = "JSCallInvokerHolder unavailable in ReactContext.";
        return false;
      }
      synchronized (jsContext) {
        nativeInstall(jsContext.get(), (CallInvokerHolderImpl) holder);
      }
      return true;
    } catch (Throwable t) {
      lastInstallError = String.valueOf(t.getMessage());
      return false;
    }
  }`;

/**
 * Replaces Gradle's removed `VersionNumber.parse(...)` check (dropped in Gradle 9)
 * in `onnxruntime-react-native/android/build.gradle` with a plain Groovy version check.
 */
function patchOnnxRuntimeBuildGradle(gradleSource) {
  if (typeof gradleSource !== "string" || !gradleSource) {
    return gradleSource;
  }
  if (!gradleSource.includes(LEGACY_VERSION_CHECK)) {
    return gradleSource;
  }
  return gradleSource.replace(LEGACY_VERSION_CHECK, GRADLE9_SAFE_VERSION_CHECK);
}

/**
 * Patches `OnnxruntimeModule.java` so Bridgeless React Native (0.88+) resolves
 * `getJSCallInvokerHolder()` directly without invoking deprecated `CatalystInstance`
 * and guards native library loading with `catch (Throwable)` instead of hard-crashing.
 */
function patchOnnxRuntimeModuleJava(javaSource) {
  if (typeof javaSource !== "string" || !javaSource) {
    return javaSource;
  }
  const normalized = javaSource.replace(/\r\n/g, "\n");
  if (!normalized.includes(LEGACY_INSTALL_BLOCK)) {
    return javaSource;
  }
  return normalized.replace(LEGACY_INSTALL_BLOCK, SAFE_BRIDGELESS_INSTALL_BLOCK);
}

function resolveOrtRoot(projectRoot) {
  const candidates = [path.join(projectRoot, "node_modules", "onnxruntime-react-native")];
  try {
    const resolvedPkg = require.resolve("onnxruntime-react-native/package.json", {
      paths: [projectRoot]
    });
    const resolvedDir = path.dirname(resolvedPkg);
    if (!candidates.includes(resolvedDir)) {
      candidates.push(resolvedDir);
    }
  } catch {
    // Ignore resolution fallback if module is absent in partial checkouts.
  }
  return candidates.find((dir) => fs.existsSync(dir)) || null;
}

function applyOnnxRuntimeGradleFix(projectRoot) {
  const ortRoot = resolveOrtRoot(projectRoot);
  if (!ortRoot) {
    return { updated: false, gradlePath: null, javaPath: null };
  }

  let updated = false;
  const gradlePath = path.join(ortRoot, "android", "build.gradle");
  if (fs.existsSync(gradlePath)) {
    const before = fs.readFileSync(gradlePath, "utf8");
    const after = patchOnnxRuntimeBuildGradle(before);
    if (after !== before) {
      fs.writeFileSync(gradlePath, after, "utf8");
      updated = true;
    }
  }

  const javaPath = path.join(
    ortRoot,
    "android",
    "src",
    "main",
    "java",
    "ai",
    "onnxruntime",
    "reactnative",
    "OnnxruntimeModule.java"
  );
  if (fs.existsSync(javaPath)) {
    const beforeJ = fs.readFileSync(javaPath, "utf8");
    const afterJ = patchOnnxRuntimeModuleJava(beforeJ);
    if (afterJ !== beforeJ) {
      fs.writeFileSync(javaPath, afterJ, "utf8");
      updated = true;
    }
  }

  return { updated, gradlePath, javaPath };
}

const withOnnxRuntimeGradleFix = (config) =>
  withDangerousMod(config, [
    "android",
    async (modConfig) => {
      applyOnnxRuntimeGradleFix(modConfig.modRequest.projectRoot);
      return modConfig;
    }
  ]);

module.exports = withOnnxRuntimeGradleFix;
module.exports.patchOnnxRuntimeBuildGradle = patchOnnxRuntimeBuildGradle;
module.exports.patchOnnxRuntimeModuleJava = patchOnnxRuntimeModuleJava;
module.exports.applyOnnxRuntimeGradleFix = applyOnnxRuntimeGradleFix;
