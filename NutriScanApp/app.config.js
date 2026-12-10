module.exports = ({ config }) => {
  const isDevVariant =
    process.env.APP_VARIANT === "development" ||
    process.env.EAS_BUILD_PROFILE === "development";

  return {
    ...config,
    name: isDevVariant ? "NutriScan Dev" : config.name,
    android: {
      ...config.android,
      package: isDevVariant ? "com.nutriscan.app.dev" : config.android.package
    }
  };
};
