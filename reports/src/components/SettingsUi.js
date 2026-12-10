import React, { useEffect, useState } from "react";
import {
  Modal,
  Switch,
  Text,
  TouchableOpacity,
  View
} from "react-native";
import { RADII, SPACING, TYPOGRAPHY } from "../theme/designSystem.js";
import { PrimaryButton, SecondaryButton, StatusBadge } from "./UiPrimitives.js";
import { formatTime12h, validateTimeHm } from "../services/userPreferencesStore.v1.js";

/**
 * Clean Stitch-style navigation row inside a grouped settings card.
 */
export function SettingsRow({
  theme,
  icon = "•",
  title,
  subtitle = "",
  rightText = "",
  badgeLabel = "",
  badgeTone = "neutral",
  danger = false,
  disabled = false,
  isLast = false,
  onPress
}) {
  return (
    <TouchableOpacity
      activeOpacity={0.75}
      disabled={disabled || !onPress}
      onPress={onPress}
      style={{
        flexDirection: "row",
        alignItems: "center",
        paddingVertical: 13,
        borderBottomWidth: isLast ? 0 : 1,
        borderBottomColor: theme.border,
        opacity: disabled ? 0.5 : 1,
        gap: 12
      }}
    >
      <View
        style={{
          width: 36,
          height: 36,
          borderRadius: RADII.md,
          backgroundColor: danger ? theme.dangerBg : theme.primarySoft,
          alignItems: "center",
          justifyContent: "center"
        }}
      >
        <Text style={{ fontSize: 17 }}>{icon}</Text>
      </View>

      <View style={{ flex: 1 }}>
        <Text style={{ color: danger ? theme.danger : theme.text, fontSize: 15, fontWeight: "700" }}>
          {title}
        </Text>
        {subtitle ? (
          <Text style={{ color: theme.textSecondary, fontSize: 12, marginTop: 2 }} numberOfLines={2}>
            {subtitle}
          </Text>
        ) : null}
      </View>

      <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
        {badgeLabel ? <StatusBadge theme={theme} label={badgeLabel} tone={badgeTone} /> : null}
        {rightText ? (
          <Text style={{ color: theme.textMuted, fontSize: 12.5, fontWeight: "700" }}>{rightText}</Text>
        ) : null}
        {onPress ? <Text style={{ color: theme.textMuted, fontSize: 16, fontWeight: "700" }}>›</Text> : null}
      </View>
    </TouchableOpacity>
  );
}

/**
 * Toggle switch row for Settings and Notification controls.
 */
export function SettingsToggleRow({
  theme,
  icon = "🔔",
  title,
  subtitle = "",
  value = false,
  onValueChange,
  disabled = false,
  isLast = false,
  timeLabel = "",
  onPressTime = null
}) {
  return (
    <View
      style={{
        flexDirection: "row",
        alignItems: "center",
        paddingVertical: 12,
        borderBottomWidth: isLast ? 0 : 1,
        borderBottomColor: theme.border,
        opacity: disabled ? 0.55 : 1,
        gap: 12
      }}
    >
      <View
        style={{
          width: 36,
          height: 36,
          borderRadius: RADII.md,
          backgroundColor: value && !disabled ? theme.primarySoft : theme.surfaceMuted,
          alignItems: "center",
          justifyContent: "center"
        }}
      >
        <Text style={{ fontSize: 16 }}>{icon}</Text>
      </View>

      <View style={{ flex: 1 }}>
        <Text style={{ color: theme.text, fontSize: 14.5, fontWeight: "700" }}>{title}</Text>
        {subtitle ? (
          <Text style={{ color: theme.textSecondary, fontSize: 12, marginTop: 2 }}>{subtitle}</Text>
        ) : null}
      </View>

      {timeLabel && onPressTime ? (
        <TouchableOpacity
          disabled={disabled}
          onPress={onPressTime}
          style={{
            paddingHorizontal: 10,
            paddingVertical: 6,
            borderRadius: RADII.sm,
            borderWidth: 1,
            borderColor: theme.borderStrong,
            backgroundColor: theme.surfaceMuted
          }}
        >
          <Text style={{ color: theme.primary, fontSize: 12, fontWeight: "800" }}>
            {formatTime12h(timeLabel, timeLabel)}
          </Text>
        </TouchableOpacity>
      ) : null}

      <Switch
        value={Boolean(value)}
        onValueChange={onValueChange}
        disabled={disabled}
        trackColor={{ false: theme.borderStrong, true: theme.primary }}
        thumbColor="#FFFFFF"
      />
    </View>
  );
}

/**
 * Reusable confirmation modal (e.g. Logout Confirmation).
 */
export function ConfirmActionModal({
  visible,
  theme,
  title,
  message,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  danger = true,
  loading = false,
  onCancel,
  onConfirm
}) {
  return (
    <Modal visible={Boolean(visible)} transparent animationType="fade" onRequestClose={onCancel}>
      <View
        style={{
          flex: 1,
          backgroundColor: "rgba(9, 22, 16, 0.55)",
          justifyContent: "center",
          alignItems: "center",
          padding: SPACING.xl
        }}
      >
        <View
          style={{
            width: "100%",
            maxWidth: 380,
            backgroundColor: theme.surface,
            borderRadius: RADII.lg,
            borderWidth: 1,
            borderColor: theme.border,
            padding: SPACING.xl
          }}
        >
          <Text style={[TYPOGRAPHY.h2, { color: theme.text }]}>{title}</Text>
          <Text style={[TYPOGRAPHY.body, { color: theme.textSecondary, marginTop: SPACING.sm, marginBottom: SPACING.lg }]}>
            {message}
          </Text>
          <View style={{ flexDirection: "row", gap: 10 }}>
            <SecondaryButton theme={theme} label={cancelLabel} onPress={onCancel} disabled={loading} style={{ flex: 1 }} />
            <TouchableOpacity
              activeOpacity={0.85}
              disabled={loading}
              onPress={onConfirm}
              style={{
                flex: 1,
                backgroundColor: danger ? theme.danger : theme.primary,
                borderRadius: RADII.md,
                minHeight: 44,
                alignItems: "center",
                justifyContent: "center",
                paddingHorizontal: SPACING.md
              }}
            >
              <Text style={{ color: "#FFFFFF", fontSize: 14, fontWeight: "800" }}>
                {loading ? "Please wait..." : confirmLabel}
              </Text>
            </TouchableOpacity>
          </View>
        </View>
      </View>
    </Modal>
  );
}

const PRESET_MINUTES = ["00", "15", "30", "45"];

/**
 * Pure-JS 24h/12h reminder time selector modal requiring zero native modules.
 */
export function TimePickerModal({
  visible,
  theme,
  title = "Select Reminder Time",
  initialTime = "08:30",
  onCancel,
  onSave
}) {
  const [hour, setHour] = useState(8);
  const [minute, setMinute] = useState(30);

  useEffect(() => {
    const check = validateTimeHm(initialTime);
    const clean = check.valid ? check.time : "08:30";
    const [h, m] = clean.split(":").map(Number);
    setHour(h);
    setMinute(m);
  }, [initialTime, visible]);

  const currentHm = `${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}`;
  const shiftHour = (delta) => setHour((prev) => (prev + delta + 24) % 24);
  const shiftMinute = (delta) => setMinute((prev) => (prev + delta + 60) % 60);

  return (
    <Modal visible={Boolean(visible)} transparent animationType="fade" onRequestClose={onCancel}>
      <View
        style={{
          flex: 1,
          backgroundColor: "rgba(9, 22, 16, 0.55)",
          justifyContent: "center",
          alignItems: "center",
          padding: SPACING.xl
        }}
      >
        <View
          style={{
            width: "100%",
            maxWidth: 380,
            backgroundColor: theme.surface,
            borderRadius: RADII.lg,
            borderWidth: 1,
            borderColor: theme.border,
            padding: SPACING.xl
          }}
        >
          <Text style={[TYPOGRAPHY.h2, { color: theme.text, textAlign: "center" }]}>{title}</Text>
          <Text style={{ color: theme.primary, fontSize: 28, fontWeight: "800", textAlign: "center", marginTop: 6 }}>
            {formatTime12h(currentHm)}
          </Text>
          <Text style={{ color: theme.textMuted, fontSize: 12, textAlign: "center", marginBottom: SPACING.md }}>
            24-hour format: {currentHm}
          </Text>

          <View style={{ flexDirection: "row", justifyContent: "center", gap: 18, marginBottom: SPACING.md }}>
            <View style={{ alignItems: "center", gap: 8 }}>
              <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted }]}>HOUR</Text>
              <SecondaryButton theme={theme} label="▲" onPress={() => shiftHour(1)} style={{ minWidth: 64 }} />
              <Text style={{ color: theme.text, fontSize: 22, fontWeight: "800" }}>{String(hour).padStart(2, "0")}</Text>
              <SecondaryButton theme={theme} label="▼" onPress={() => shiftHour(-1)} style={{ minWidth: 64 }} />
            </View>

            <Text style={{ color: theme.text, fontSize: 24, fontWeight: "800", alignSelf: "center", marginTop: 18 }}>:</Text>

            <View style={{ alignItems: "center", gap: 8 }}>
              <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted }]}>MINUTE</Text>
              <SecondaryButton theme={theme} label="▲" onPress={() => shiftMinute(5)} style={{ minWidth: 64 }} />
              <Text style={{ color: theme.text, fontSize: 22, fontWeight: "800" }}>{String(minute).padStart(2, "0")}</Text>
              <SecondaryButton theme={theme} label="▼" onPress={() => shiftMinute(-5)} style={{ minWidth: 64 }} />
            </View>
          </View>

          <View style={{ flexDirection: "row", justifyContent: "center", gap: 8, marginBottom: SPACING.lg }}>
            {PRESET_MINUTES.map((mStr) => {
              const active = minute === Number(mStr);
              return (
                <TouchableOpacity
                  key={mStr}
                  onPress={() => setMinute(Number(mStr))}
                  style={{
                    paddingHorizontal: 12,
                    paddingVertical: 6,
                    borderRadius: RADII.pill,
                    backgroundColor: active ? theme.primary : theme.surfaceMuted
                  }}
                >
                  <Text style={{ color: active ? theme.primaryText : theme.textSecondary, fontSize: 12, fontWeight: "700" }}>
                    :{mStr}
                  </Text>
                </TouchableOpacity>
              );
            })}
          </View>

          <View style={{ flexDirection: "row", gap: 10 }}>
            <SecondaryButton theme={theme} label="Cancel" onPress={onCancel} style={{ flex: 1 }} />
            <PrimaryButton theme={theme} label="Set Time" onPress={() => onSave(currentHm)} style={{ flex: 1 }} />
          </View>
        </View>
      </View>
    </Modal>
  );
}
