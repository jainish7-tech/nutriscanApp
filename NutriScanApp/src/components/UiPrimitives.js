import React from "react";
import {
  ActivityIndicator,
  Text,
  TouchableOpacity,
  View
} from "react-native";
import { RADII, SPACING, TABULAR_NUMS, TYPOGRAPHY, cardShadowStyle } from "../theme/designSystem.js";
import { computeCalorieRingMetrics } from "../utils/group2UiHelpers.js";
import NutriScanLogo from "./NutriScanLogo.js";

export function AppCard({ theme, children, style }) {
  return (
    <View
      style={[
        {
          backgroundColor: theme.surface,
          borderRadius: RADII.lg,
          borderWidth: 1,
          borderColor: theme.border,
          padding: SPACING.lg,
          ...cardShadowStyle(theme)
        },
        style
      ]}
    >
      {children}
    </View>
  );
}

export function TopNavBar({ theme, title, leftLabel = "← Back", onLeft, rightLabel, rightIcon = null, onRight }) {
  return (
    <View
      style={{
        flexDirection: "row",
        alignItems: "center",
        justifyContent: "space-between",
        paddingHorizontal: SPACING.lg,
        paddingVertical: 10,
        minHeight: 56,
        borderBottomWidth: 1,
        borderBottomColor: theme.border,
        backgroundColor: theme.surface
      }}
    >
      <TouchableOpacity
        onPress={onLeft}
        accessibilityRole="button"
        accessibilityLabel={leftLabel}
        hitSlop={{ top: 10, bottom: 10, left: 10, right: 10 }}
        style={{ minWidth: 68, minHeight: 44, justifyContent: "center" }}
      >
        <Text style={{ color: theme.primary, fontSize: 15, fontWeight: "700" }}>{leftLabel}</Text>
      </TouchableOpacity>
      <Text
        numberOfLines={1}
        accessibilityRole="header"
        style={[TYPOGRAPHY.title, { color: theme.text, flex: 1, textAlign: "center" }]}
      >
        {title}
      </Text>
      {rightLabel ? (
        <TouchableOpacity
          onPress={onRight}
          accessibilityRole="button"
          accessibilityLabel={rightLabel}
          hitSlop={{ top: 10, bottom: 10, left: 10, right: 10 }}
          style={{ minWidth: 68, minHeight: 44, flexDirection: "row", gap: 5, justifyContent: "flex-end", alignItems: "center" }}
        >
          {rightIcon}
          <Text style={{ color: theme.primary, fontSize: 14, fontWeight: "700" }}>{rightLabel}</Text>
        </TouchableOpacity>
      ) : (
        <View style={{ minWidth: 68 }} />
      )}
    </View>
  );
}

export function PrimaryButton({ theme, label, onPress, loading = false, disabled = false, style }) {
  const isDisabled = disabled || loading;
  return (
    <TouchableOpacity
      activeOpacity={0.85}
      onPress={onPress}
      disabled={isDisabled}
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ disabled: isDisabled, busy: Boolean(loading) }}
      style={[
        {
          backgroundColor: theme.primary,
          borderRadius: RADII.md,
          minHeight: 48,
          paddingHorizontal: SPACING.lg,
          paddingVertical: SPACING.md,
          alignItems: "center",
          justifyContent: "center",
          opacity: isDisabled ? 0.55 : 1
        },
        style
      ]}
    >
      {loading ? (
        <ActivityIndicator color={theme.primaryText} size="small" />
      ) : (
        <Text style={{ color: theme.primaryText, fontSize: 15, fontWeight: "800" }}>{label}</Text>
      )}
    </TouchableOpacity>
  );
}

export function SecondaryButton({ theme, label, onPress, loading = false, disabled = false, tone = "default", style }) {
  const isDisabled = disabled || loading;
  const textColor = tone === "danger" ? theme.danger : theme.text;
  const borderColor = tone === "danger" ? theme.danger : theme.borderStrong;
  const bg = tone === "danger" ? theme.dangerBg : theme.surfaceMuted;
  return (
    <TouchableOpacity
      activeOpacity={0.8}
      onPress={onPress}
      disabled={isDisabled}
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ disabled: Boolean(isDisabled), busy: Boolean(loading) }}
      style={[
        {
          backgroundColor: bg,
          borderRadius: RADII.md,
          borderWidth: 1,
          borderColor,
          minHeight: 44,
          paddingHorizontal: SPACING.md,
          paddingVertical: SPACING.sm,
          alignItems: "center",
          justifyContent: "center",
          opacity: isDisabled ? 0.5 : 1
        },
        style
      ]}
    >
      {loading ? (
        <ActivityIndicator color={textColor} size="small" />
      ) : (
        <Text style={{ color: textColor, fontSize: 14, fontWeight: "700" }}>{label}</Text>
      )}
    </TouchableOpacity>
  );
}

export function StatusBadge({ theme, label, tone = "neutral" }) {
  const palette = {
    success: { bg: theme.successBg, fg: theme.success },
    warning: { bg: theme.warningBg, fg: theme.warning },
    danger: { bg: theme.dangerBg, fg: theme.danger },
    info: { bg: theme.infoBg, fg: theme.info },
    neutral: { bg: theme.surfaceMuted, fg: theme.textSecondary },
    nova1: { bg: theme.nova1Bg || theme.successBg, fg: theme.nova1 || theme.success },
    nova2: { bg: theme.nova2Bg || theme.warningBg, fg: theme.nova2 || theme.warning },
    nova3: { bg: theme.nova3Bg || theme.warningBg, fg: theme.nova3 || theme.fatColor },
    nova4: { bg: theme.nova4Bg || theme.dangerBg, fg: theme.nova4 || theme.danger },
    nova_unavailable: {
      bg: theme.novaUnavailableBg || theme.surfaceMuted,
      fg: theme.novaUnavailable || theme.textSecondary
    }
  }[tone] || { bg: theme.surfaceMuted, fg: theme.textSecondary };

  return (
    <View
      style={{
        backgroundColor: palette.bg,
        borderRadius: RADII.pill,
        paddingHorizontal: 10,
        paddingVertical: 4,
        alignSelf: "flex-start"
      }}
    >
      <Text style={{ color: palette.fg, fontSize: 11.5, fontWeight: "800" }}>{label}</Text>
    </View>
  );
}

export function MacroProgressBar({ theme, label, current, goal, unit = "g", color }) {
  const safeGoal = goal > 0 ? goal : 1;
  const pct = Math.min(100, Math.max(0, Math.round((current / safeGoal) * 100)));
  const over = current > safeGoal;
  return (
    <View style={{ marginBottom: SPACING.md }}>
      <View style={{ flexDirection: "row", justifyContent: "space-between", marginBottom: 5 }}>
        <Text style={{ color: theme.text, fontSize: 13, fontWeight: "700" }}>{label}</Text>
        <Text
          style={[
            TABULAR_NUMS,
            { color: over ? theme.warning : theme.textSecondary, fontSize: 12.5, fontWeight: "700" }
          ]}
        >
          {current}{unit} / {Math.round(goal)}{unit} ({pct}%)
        </Text>
      </View>
      <View
        style={{
          height: 8,
          borderRadius: RADII.pill,
          backgroundColor: theme.surfaceMuted,
          overflow: "hidden"
        }}
      >
        <View
          style={{
            height: "100%",
            width: `${pct}%`,
            borderRadius: RADII.pill,
            backgroundColor: over ? theme.warning : (color || theme.primary)
          }}
        />
      </View>
    </View>
  );
}

export function ErrorBanner({ theme, message, onRetry }) {
  if (!message) return null;
  return (
    <View
      accessibilityRole="alert"
      style={{
        backgroundColor: theme.dangerBg,
        borderWidth: 1,
        borderColor: theme.danger,
        borderRadius: RADII.md,
        padding: SPACING.md,
        marginBottom: SPACING.md,
        flexDirection: "row",
        alignItems: "center",
        gap: SPACING.sm
      }}
    >
      <Text style={{ color: theme.danger, fontSize: 13, fontWeight: "600", flex: 1 }}>{message}</Text>
      {onRetry && (
        <TouchableOpacity
          onPress={onRetry}
          accessibilityRole="button"
          accessibilityLabel="Retry"
          style={{ paddingHorizontal: 10, minHeight: 36, justifyContent: "center" }}
        >
          <Text style={{ color: theme.danger, fontSize: 12.5, fontWeight: "800" }}>Retry</Text>
        </TouchableOpacity>
      )}
    </View>
  );
}

export function EmptyStateCard({ theme, emoji = "🥗", title, subtitle, actionLabel, onAction }) {
  return (
    <AppCard theme={theme} style={{ alignItems: "center", paddingVertical: SPACING.xxl }}>
      <Text style={{ fontSize: 38, marginBottom: SPACING.sm }}>{emoji}</Text>
      <Text style={[TYPOGRAPHY.title, { color: theme.text, textAlign: "center" }]}>{title}</Text>
      <Text style={[TYPOGRAPHY.body, { color: theme.textSecondary, textAlign: "center", marginTop: 6 }]}>
        {subtitle}
      </Text>
      {actionLabel && onAction && (
        <PrimaryButton
          theme={theme}
          label={actionLabel}
          onPress={onAction}
          style={{ marginTop: SPACING.lg, minWidth: 180 }}
        />
      )}
    </AppCard>
  );
}

export function DisclaimerNote({ theme, text }) {
  return (
    <View
      style={{
        backgroundColor: theme.surfaceContainerLow || theme.surfaceMuted,
        borderWidth: 1,
        borderColor: theme.border,
        borderRadius: RADII.md,
        padding: SPACING.md,
        marginTop: SPACING.md
      }}
    >
      <Text style={{ color: theme.textSecondary, fontSize: 11.5, lineHeight: 17 }}>{text}</Text>
    </View>
  );
}

export function SuccessBanner({ theme, message }) {
  if (!message) return null;
  return (
    <View
      accessibilityRole="alert"
      style={{
        backgroundColor: theme.successBg,
        borderWidth: 1,
        borderColor: theme.border,
        borderRadius: RADII.md,
        padding: SPACING.md,
        marginBottom: SPACING.md
      }}
    >
      <Text style={{ color: theme.success, fontSize: 13, fontWeight: "700" }}>{message}</Text>
    </View>
  );
}

export function LoadingStateCard({ theme, label = "Loading..." }) {
  return (
    <AppCard theme={theme} style={{ alignItems: "center", paddingVertical: SPACING.xl, marginBottom: SPACING.md }}>
      <ActivityIndicator color={theme.primary} size="small" />
      <Text style={{ color: theme.textSecondary, fontSize: 13, fontWeight: "600", marginTop: SPACING.sm }}>
        {label}
      </Text>
    </AppCard>
  );
}

export function SectionHeader({ theme, title, actionLabel, onAction, subtitle }) {
  return (
    <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: SPACING.sm, marginTop: SPACING.sm }}>
      <View style={{ flex: 1 }}>
        <Text style={[TYPOGRAPHY.h2, { color: theme.text }]}>{title}</Text>
        {subtitle ? (
          <Text style={{ color: theme.textMuted, fontSize: 11.5, fontWeight: "600", marginTop: 1 }}>{subtitle}</Text>
        ) : null}
      </View>
      {actionLabel && onAction ? (
        <TouchableOpacity onPress={onAction} hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }} style={{ minHeight: 36, justifyContent: "center" }}>
          <Text style={{ color: theme.primary, fontSize: 13, fontWeight: "800" }}>{actionLabel}</Text>
        </TouchableOpacity>
      ) : null}
    </View>
  );
}

export function FilterChip({ theme, label, active, onPress }) {
  return (
    <TouchableOpacity
      onPress={onPress}
      accessibilityRole="button"
      accessibilityState={{ selected: Boolean(active) }}
      style={{
        minHeight: 36,
        justifyContent: "center",
        paddingHorizontal: 14,
        paddingVertical: 7,
        borderRadius: RADII.pill,
        borderWidth: 1,
        borderColor: active ? theme.primary : theme.border,
        backgroundColor: active ? theme.primary : (theme.surfaceMuted || theme.surface)
      }}
    >
      <Text style={{ color: active ? theme.primaryText : theme.textSecondary, fontSize: 12.5, fontWeight: "700" }}>
        {label}
      </Text>
    </TouchableOpacity>
  );
}

export function CalorieProgressRing({
  consumed,
  goal,
  size = 94,
  strokeWidth = 9,
  trackColor = "rgba(255,255,255,0.18)",
  progressColor = "#34D399",
  exceededColor = "#F87171",
  textColor = "#FFFFFF",
  subtextColor = "rgba(255,255,255,0.82)"
}) {
  const metrics = computeCalorieRingMetrics(consumed, goal);
  const half = size / 2;
  const ringColor = metrics.isExceeded ? exceededColor : progressColor;

  return (
    <View
      accessibilityLabel={`Calorie progress ${metrics.percent} percent`}
      style={{
        width: size,
        height: size,
        alignItems: "center",
        justifyContent: "center",
        position: "relative"
      }}
    >
      {/* Background track circle */}
      <View
        style={{
          position: "absolute",
          width: size,
          height: size,
          borderRadius: half,
          borderWidth: strokeWidth,
          borderColor: trackColor
        }}
      />

      {/* Right half clockwise fill (0% to 50%) */}
      <View
        style={{
          position: "absolute",
          top: 0,
          right: 0,
          width: half,
          height: size,
          overflow: "hidden"
        }}
      >
        <View
          style={{
            position: "absolute",
            top: 0,
            left: -half,
            width: size,
            height: size,
            borderRadius: half,
            borderWidth: strokeWidth,
            borderTopColor: ringColor,
            borderRightColor: ringColor,
            borderBottomColor: "transparent",
            borderLeftColor: "transparent",
            transform: [{ rotate: `${metrics.rightHalfDeg}deg` }]
          }}
        />
      </View>

      {/* Left half clockwise fill (50% to 100%) */}
      <View
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          width: half,
          height: size,
          overflow: "hidden"
        }}
      >
        <View
          style={{
            position: "absolute",
            top: 0,
            left: 0,
            width: size,
            height: size,
            borderRadius: half,
            borderWidth: strokeWidth,
            borderBottomColor: ringColor,
            borderLeftColor: ringColor,
            borderTopColor: "transparent",
            borderRightColor: "transparent",
            transform: [{ rotate: `${metrics.leftHalfDeg}deg` }]
          }}
        />
      </View>

      <View style={{ alignItems: "center", justifyContent: "center", paddingHorizontal: 4 }}>
        <Text
          style={[
            TABULAR_NUMS,
            {
              color: textColor,
              fontSize: size >= 90 ? 18 : 15,
              fontWeight: "900",
              lineHeight: 21
            }
          ]}
        >
          {metrics.percent}%
        </Text>
        <Text
          style={{
            color: subtextColor,
            fontSize: 10,
            fontWeight: "700",
            letterSpacing: 0.2
          }}
        >
          {metrics.isExceeded ? "over goal" : "of goal"}
        </Text>
      </View>
    </View>
  );
}

export function ScannerModeTabs({ theme, activeMode, onSelectAiScan, onSelectBarcodeScan }) {
  const aiActive = activeMode === "ai";
  const barcodeActive = activeMode === "barcode";
  const trackBg = theme?.heroCardSubtle || "#1D4D39";
  const activeBg = theme?.primary || "#15804E";

  return (
    <View
      accessibilityRole="tablist"
      style={{
        flexDirection: "row",
        backgroundColor: trackBg,
        borderRadius: RADII.md,
        padding: 4,
        gap: 6,
        borderWidth: 1,
        borderColor: "rgba(255,255,255,0.10)"
      }}
    >
      <TouchableOpacity
        accessibilityRole="tab"
        accessibilityState={{ selected: aiActive }}
        activeOpacity={0.85}
        onPress={onSelectAiScan}
        style={{
          flex: 1,
          minHeight: 44,
          borderRadius: RADII.sm,
          alignItems: "center",
          justifyContent: "center",
          paddingHorizontal: 10,
          backgroundColor: aiActive ? activeBg : "transparent"
        }}
      >
        <Text
          style={{
            color: aiActive ? "#FFFFFF" : "#CBE7D6",
            fontSize: 13,
            fontWeight: "800"
          }}
        >
          AI Food Scan
        </Text>
      </TouchableOpacity>

      <TouchableOpacity
        accessibilityRole="tab"
        accessibilityState={{ selected: barcodeActive }}
        activeOpacity={0.85}
        onPress={onSelectBarcodeScan}
        style={{
          flex: 1,
          minHeight: 44,
          borderRadius: RADII.sm,
          alignItems: "center",
          justifyContent: "center",
          paddingHorizontal: 10,
          backgroundColor: barcodeActive ? activeBg : "transparent"
        }}
      >
        <Text
          style={{
            color: barcodeActive ? "#FFFFFF" : "#CBE7D6",
            fontSize: 13,
            fontWeight: "800"
          }}
        >
          Barcode Scan
        </Text>
      </TouchableOpacity>
    </View>
  );
}

/**
 * Shared dark Forest scanner header used identically by both AI Food Scan
 * and Barcode Scan for consistent spacing, logo contrast and mode switching.
 */
export function UnifiedScannerHeader({
  theme,
  activeMode,
  onBack,
  leftLabel = "← Back",
  rightLabel = "Tips",
  onRight,
  onSelectAiScan,
  onSelectBarcodeScan,
  showModeTabs = true
}) {
  const pillBg = theme?.surface || "#FFFFFF";
  const pillBorder = theme?.border || "#DCE7DF";

  return (
    <View style={{ paddingHorizontal: 16, paddingTop: 8, paddingBottom: 10, gap: 8 }}>
      <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
        <TouchableOpacity
          onPress={onBack}
          hitSlop={{ top: 10, bottom: 10, left: 10, right: 10 }}
          style={{ minHeight: 40, minWidth: 62, justifyContent: "center", paddingRight: 8 }}
        >
          <Text style={{ color: "#D4F2DF", fontSize: 15, fontWeight: "700" }}>{leftLabel}</Text>
        </TouchableOpacity>

        <View
          style={{
            backgroundColor: pillBg,
            borderWidth: 1,
            borderColor: pillBorder,
            borderRadius: 10,
            paddingHorizontal: 10,
            paddingVertical: 4
          }}
        >
          <NutriScanLogo theme={theme} size={22} showWordmark subtitle="" />
        </View>

        <TouchableOpacity
          onPress={onRight}
          hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }}
          style={{
            minHeight: 36,
            minWidth: 62,
            paddingHorizontal: 10,
            borderRadius: 999,
            backgroundColor: theme?.heroCardSubtle || "#1D4D39",
            justifyContent: "center",
            alignItems: "center"
          }}
        >
          <Text style={{ color: "#D4F2DF", fontSize: 12, fontWeight: "800" }}>
            {rightLabel}
          </Text>
        </TouchableOpacity>
      </View>

      <View style={{ alignItems: "center" }}>
        <Text style={{ color: "#FFFFFF", fontSize: 20, fontWeight: "900", letterSpacing: -0.2 }}>
          Food Scanner
        </Text>
        <Text style={{ color: "#B9DBC7", fontSize: 12.5, marginTop: 2 }}>
          Scan food to understand your nutrition.
        </Text>
      </View>

      {showModeTabs ? (
        <ScannerModeTabs
          theme={theme}
          activeMode={activeMode}
          onSelectAiScan={onSelectAiScan}
          onSelectBarcodeScan={onSelectBarcodeScan}
        />
      ) : null}
    </View>
  );
}

/**
 * Standard mechanical 8-tooth Settings Gear / Cog icon built purely with RN views
 * so it renders identically across Android fonts, Light/Dark themes, and pixel densities.
 */
export function SettingsGearIcon({
  color = "#173B2D",
  size = 20,
  strokeWidth = 2.4
}) {
  const s = Math.max(12, Number(size) || 20);
  const scale = s / 24;
  const sw = Math.max(1.5, (Number(strokeWidth) || 2.4) * scale);
  const ringDia = 14.0 * scale;
  const ringOffset = (s - ringDia) / 2;
  const toothSpan = 19.6 * scale;
  const toothOffset = (s - toothSpan) / 2;
  const toothWidth = 3.6 * scale;
  const toothDepth = 3.3 * scale;
  const toothLeft = (s - toothWidth) / 2;
  const toothRadius = Math.max(1, 0.9 * scale);

  return (
    <View
      accessible={false}
      style={{
        width: s,
        height: s,
        position: "relative",
        alignItems: "center",
        justifyContent: "center"
      }}
    >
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
      {["0deg", "45deg", "90deg", "135deg"].map((deg) => (
        <View
          key={deg}
          style={{
            position: "absolute",
            left: toothLeft,
            top: toothOffset,
            width: toothWidth,
            height: toothSpan,
            justifyContent: "space-between",
            transform: [{ rotate: deg }]
          }}
        >
          <View
            style={{
              width: toothWidth,
              height: toothDepth,
              borderRadius: toothRadius,
              backgroundColor: color
            }}
          />
          <View
            style={{
              width: toothWidth,
              height: toothDepth,
              borderRadius: toothRadius,
              backgroundColor: color
            }}
          />
        </View>
      ))}
    </View>
  );
}
