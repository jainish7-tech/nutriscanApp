import React from "react";
import { Image, Text, View } from "react-native";

export const OFFICIAL_LOGO_ASSET = require("../../assets/nutriscan_official_logo.png");
export const OFFICIAL_TAGLINE = "Scan. Track. Eat Smarter.";

/**
 * Renders the unmodified official NutriScan apple-barcode logo inside a crisp
 * white container, preserving exact aspect ratio and tagline without cropping or recolouring.
 */
export default function NutriScanLogo({
  theme,
  size = 40,
  showWordmark = true,
  subtitle = OFFICIAL_TAGLINE
}) {
  const safeSize = Math.max(24, Number(size) || 40);
  const borderRadius = Math.max(8, Math.round(safeSize * 0.22));
  const titleSize = safeSize >= 52 ? 26 : 22;

  return (
    <View
      style={{ flexDirection: "row", alignItems: "center", gap: 10 }}
      accessible
      accessibilityLabel={`NutriScan. ${subtitle || OFFICIAL_TAGLINE}`}
    >
      <View
        style={{
          width: safeSize,
          height: safeSize,
          aspectRatio: 1,
          borderRadius,
          backgroundColor: "#FFFFFF",
          borderWidth: 1,
          borderColor: theme?.border || "#DCE7DF",
          padding: Math.max(2, Math.round(safeSize * 0.06)),
          alignItems: "center",
          justifyContent: "center",
          overflow: "hidden"
        }}
      >
        <Image
          source={OFFICIAL_LOGO_ASSET}
          style={{ width: "100%", height: "100%" }}
          resizeMode="contain"
        />
      </View>

      {showWordmark && (
        <View>
          <Text
            style={{
              fontSize: titleSize,
              fontWeight: "900",
              color: theme?.text || "#122B20",
              letterSpacing: -0.6,
              lineHeight: titleSize + 4
            }}
          >
            Nutri<Text style={{ color: theme?.primary || "#15804E" }}>Scan</Text>
          </Text>
          {subtitle ? (
            <Text
              style={{
                fontSize: 11,
                color: theme?.textSecondary || "#4B6357",
                letterSpacing: 0.2,
                marginTop: 1,
                fontWeight: "600"
              }}
            >
              {subtitle}
            </Text>
          ) : null}
        </View>
      )}
    </View>
  );
}
