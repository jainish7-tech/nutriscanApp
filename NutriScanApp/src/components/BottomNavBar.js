import React from "react";
import { Text, TouchableOpacity, View } from "react-native";

export const BOTTOM_NAV_ITEMS = Object.freeze([
  { key: "home", label: "Home" },
  { key: "scan", label: "Scan" },
  { key: "daily_nutrition", label: "Daily Nutrition" },
  { key: "profile", label: "Profile" }
]);

/**
 * Exact pure-RN geometric reproduction of the approved Stitch Daily Nutrition SVG icon:
 * `<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3.2 2.2" /></svg>`
 * Requires zero native SVG packages and renders crisply across any theme or scale.
 */
export function DailyNutritionClockIcon({
  color = "#748B7F",
  size = 24,
  strokeWidth = 1.65
}) {
  const s = Math.max(16, Number(size) || 24);
  const scale = s / 24;
  const sw = Math.max(1.4, (Number(strokeWidth) || 1.65) * scale);
  const ringDia = 18 * scale;
  const ringOffset = 3 * scale;

  // Vertical segment: (12, 7) -> (12, 12) => length 5 * scale
  const vLen = 5 * scale + sw * 0.45;
  const vLeft = 12 * scale - sw / 2;
  const vTop = 7 * scale - sw * 0.2;

  // Angled hand: (12, 12) -> (15.2, 14.2), length sqrt(3.2^2 + 2.2^2) = 3.8833 * scale, angle 34.51 deg
  const armLen = 3.8833 * scale + sw * 0.35;
  const midX = 13.6 * scale;
  const midY = 13.1 * scale;

  return (
    <View
      accessible={false}
      style={{
        width: s,
        height: s,
        position: "relative"
      }}
    >
      {/* Outer circle cx=12 cy=12 r=9 */}
      <View
        style={{
          position: "absolute",
          left: ringOffset,
          top: ringOffset,
          width: ringDia,
          height: ringDia,
          borderRadius: ringDia / 2,
          borderWidth: sw,
          borderColor: color
        }}
      />
      {/* Clock vertical hand M12 7v5 */}
      <View
        style={{
          position: "absolute",
          left: vLeft,
          top: vTop,
          width: sw,
          height: vLen,
          borderRadius: sw / 2,
          backgroundColor: color
        }}
      />
      {/* Clock minute hand l3.2 2.2 */}
      <View
        style={{
          position: "absolute",
          left: midX - armLen / 2,
          top: midY - sw / 2,
          width: armLen,
          height: sw,
          borderRadius: sw / 2,
          backgroundColor: color,
          transform: [{ rotate: "34.5deg" }]
        }}
      />
    </View>
  );
}

export function ProfilePersonIcon({
  color = "#748B7F",
  size = 24,
  strokeWidth = 1.65
}) {
  const s = Math.max(16, Number(size) || 24);
  const scale = s / 24;
  const sw = Math.max(1.4, (Number(strokeWidth) || 1.65) * scale);
  const headSize = 7.6 * scale;
  const headLeft = 12 * scale - headSize / 2;
  const headTop = 4 * scale;
  const shoulderWidth = 16 * scale;
  const shoulderHeight = 14 * scale;

  return (
    <View
      accessible={false}
      style={{
        width: s,
        height: s,
        position: "relative"
      }}
    >
      {/* Head circle */}
      <View
        style={{
          position: "absolute",
          left: headLeft,
          top: headTop,
          width: headSize,
          height: headSize,
          borderRadius: headSize / 2,
          borderWidth: sw,
          borderColor: color
        }}
      />
      {/* Rounded shoulders arch clipped symmetrically for crisp Android rendering */}
      <View
        style={{
          position: "absolute",
          left: 4 * scale,
          top: 13.4 * scale,
          width: shoulderWidth,
          height: 6.8 * scale,
          overflow: "hidden"
        }}
      >
        <View
          style={{
            width: shoulderWidth,
            height: shoulderHeight,
            borderRadius: shoulderWidth / 2,
            borderWidth: sw,
            borderColor: color
          }}
        />
      </View>
    </View>
  );
}

export function BottomNavTab({
  theme,
  active = false,
  onPress,
  icon = "",
  renderIcon = null,
  children
}) {
  const color = active ? (theme?.primary || "#15804E") : (theme?.textMuted || "#748B7F");
  const labelText = typeof children === "string" ? children : "";

  return (
    <TouchableOpacity
      activeOpacity={0.8}
      onPress={onPress}
      accessibilityRole="tab"
      accessibilityLabel={labelText}
      accessibilityState={{ selected: Boolean(active) }}
      style={{
        flex: 1,
        alignItems: "center",
        justifyContent: "center",
        minHeight: 52,
        paddingVertical: 4
      }}
    >
      <View style={{ height: 24, alignItems: "center", justifyContent: "center" }}>
        {typeof renderIcon === "function" ? (
          renderIcon({
            active: Boolean(active),
            color,
            strokeWidth: active ? 2.1 : 1.65
          })
        ) : labelText === "Profile" ? (
          <ProfilePersonIcon
            color={color}
            size={22}
            strokeWidth={active ? 2.1 : 1.65}
          />
        ) : (
          <Text
            style={{
              fontSize: active ? 22 : 20,
              color,
              fontWeight: active ? "800" : "600",
              lineHeight: 24
            }}
          >
            {icon}
          </Text>
        )}
      </View>
      <Text
        numberOfLines={1}
        style={{
          fontSize: 11.5,
          color,
          fontWeight: active ? "700" : "600",
          marginTop: 2
        }}
      >
        {children}
      </Text>
    </TouchableOpacity>
  );
}

/**
 * Reusable 4-tab Android Bottom Navigation bar matching Stitch `06_navigation_components`.
 */
export default function BottomNavBar({ theme, children }) {
  return (
    <View
      accessibilityRole="tablist"
      style={{
        flexDirection: "row",
        backgroundColor: theme?.tabBar || "#FFFFFF",
        borderTopWidth: 1,
        borderTopColor: theme?.border || "#DCE7DF",
        paddingHorizontal: 8,
        paddingVertical: 6,
        minHeight: 64
      }}
    >
      {children}
    </View>
  );
}
