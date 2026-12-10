import React, { useEffect, useState } from "react";
import { ScrollView, StatusBar, Text, TouchableOpacity, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { RADII, SPACING, TYPOGRAPHY } from "../theme/designSystem.js";
import {
  AppCard,
  DisclaimerNote,
  ErrorBanner,
  SecondaryButton,
  StatusBadge,
  SuccessBanner,
  TopNavBar
} from "../components/UiPrimitives.js";
import { SettingsToggleRow, TimePickerModal } from "../components/SettingsUi.js";
import {
  SUMMARY_DAY_OPTIONS,
  WATER_INTERVAL_OPTIONS,
  WEIGHT_FREQ_OPTIONS,
  createDefaultUserPreferences,
  formatTime12h,
  getNotificationCapabilityStatus
} from "../services/userPreferencesStore.v1.js";

export default function NotificationSettingsScreen({
  theme,
  notificationPrefs,
  onSaveNotificationPrefs,
  onResetNotificationPrefs,
  onBack
}) {
  const [draft, setDraft] = useState(
    notificationPrefs || createDefaultUserPreferences().notifications
  );
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [successMsg, setSuccessMsg] = useState("");
  const [pickerTarget, setPickerTarget] = useState(null);

  useEffect(() => {
    if (notificationPrefs) {
      setDraft(notificationPrefs);
    }
  }, [notificationPrefs]);

  const capability = getNotificationCapabilityStatus();
  const masterDisabled = !draft.masterEnabled;

  const commitPrefs = async (nextDraft, customNotice = "") => {
    setErrorMsg("");
    setSuccessMsg("");
    setDraft(nextDraft);
    if (!onSaveNotificationPrefs) return;
    setSaving(true);
    try {
      const saved = await onSaveNotificationPrefs(nextDraft);
      if (saved) setDraft(saved);
      setSuccessMsg(
        customNotice ||
          (capability.nativeSupported
            ? "Notification preferences saved."
            : "Preferences saved locally (device alerts require a future native APK build).")
      );
    } catch (err) {
      setErrorMsg(err?.message || "Could not update notification preferences.");
    } finally {
      setSaving(false);
    }
  };

  const handleToggleMaster = (val) => {
    commitPrefs(
      { ...draft, masterEnabled: val },
      val
        ? "Master reminder preferences enabled locally. Note: background alerts remain inactive until a native APK update."
        : "All reminder preferences paused."
    );
  };

  const handleToggleMeal = (mealKey, val) => {
    commitPrefs({
      ...draft,
      mealReminders: {
        ...draft.mealReminders,
        [mealKey]: { ...draft.mealReminders[mealKey], enabled: val }
      }
    });
  };

  const handleApplyPickedTime = (hm) => {
    if (!pickerTarget) return;
    const { group, field, subKey } = pickerTarget;
    setPickerTarget(null);
    if (group === "meal") {
      commitPrefs({
        ...draft,
        mealReminders: {
          ...draft.mealReminders,
          [subKey]: { ...draft.mealReminders[subKey], time: hm }
        }
      });
    } else if (group === "water") {
      commitPrefs({
        ...draft,
        waterReminders: { ...draft.waterReminders, [field]: hm }
      });
    } else if (group === "weight") {
      commitPrefs({
        ...draft,
        weightReminders: { ...draft.weightReminders, time: hm }
      });
    } else if (group === "weekly") {
      commitPrefs({
        ...draft,
        weeklySummary: { ...draft.weeklySummary, time: hm }
      });
    }
  };

  const handleReset = async () => {
    setErrorMsg("");
    setSuccessMsg("");
    const def = createDefaultUserPreferences().notifications;
    if (onResetNotificationPrefs) {
      await onResetNotificationPrefs();
    } else {
      await commitPrefs(def, "Reminder preferences reset to defaults.");
      return;
    }
    setDraft(def);
    setSuccessMsg("Reminder preferences reset to defaults.");
  };

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: theme.bg }}>
      <StatusBar backgroundColor={theme.bg} barStyle={theme.statusBarStyle} />
      <TopNavBar
        theme={theme}
        title="Notification Settings"
        leftLabel="← Settings"
        onLeft={onBack}
        rightLabel={saving ? "Saving..." : "Reset"}
        onRight={handleReset}
      />

      <ScrollView
        showsVerticalScrollIndicator={false}
        contentContainerStyle={{
          padding: SPACING.lg,
          maxWidth: 620,
          width: "100%",
          alignSelf: "center",
          paddingBottom: 42
        }}
      >
        {/* EXPLICIT CAPABILITY STATUS BANNER (HONEST JS-ONLY REPORTING) */}
        <AppCard
          theme={theme}
          style={{
            backgroundColor: capability.nativeSupported ? theme.successBg : theme.warningBg,
            borderColor: theme.borderStrong,
            marginBottom: SPACING.md
          }}
        >
          <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 4, gap: 8 }}>
            <Text style={{ color: capability.nativeSupported ? theme.success : theme.warning, fontSize: 13.5, fontWeight: "800", flex: 1 }}>
              {capability.bannerTitle}
            </Text>
            <StatusBadge
              theme={theme}
              label={capability.badgeLabel}
              tone={capability.nativeSupported ? "success" : "warning"}
            />
          </View>
          <Text style={{ color: theme.textSecondary, fontSize: 12.5, lineHeight: 18 }}>
            {capability.bannerMessage}
          </Text>
        </AppCard>

        <ErrorBanner theme={theme} message={errorMsg} />
        <SuccessBanner theme={theme} message={successMsg} />

        {/* MASTER NOTIFICATION CONTROL */}
        <AppCard theme={theme} style={{ marginBottom: SPACING.md, paddingVertical: SPACING.xs }}>
          <SettingsToggleRow
            theme={theme}
            icon="🔔"
            title="Allow Reminder Preferences"
            subtitle={
              draft.masterEnabled
                ? "Individual reminder schedules below are active in your saved profile"
                : "Master switch is off — individual schedules stay saved"
            }
            value={draft.masterEnabled}
            onValueChange={handleToggleMaster}
            isLast
          />
        </AppCard>

        {/* MEAL REMINDERS */}
        <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 6, marginLeft: 4 }]}>
          MEAL LOGGING REMINDERS
        </Text>
        <AppCard theme={theme} style={{ marginBottom: SPACING.md, paddingVertical: SPACING.xs }}>
          {[
            { key: "breakfast", icon: "🥣", title: "Breakfast Reminder", desc: "Morning meal logging cue" },
            { key: "lunch", icon: "🍛", title: "Lunch Reminder", desc: "Midday meal logging cue" },
            { key: "dinner", icon: "🥗", title: "Dinner Reminder", desc: "Evening meal logging cue" }
          ].map((m, idx, arr) => {
            const cfg = draft.mealReminders?.[m.key] || { enabled: false, time: "08:30" };
            return (
              <SettingsToggleRow
                key={m.key}
                theme={theme}
                icon={m.icon}
                title={m.title}
                subtitle={`${m.desc} • ${formatTime12h(cfg.time)}`}
                value={cfg.enabled}
                disabled={masterDisabled}
                timeLabel={cfg.time}
                onPressTime={() =>
                  setPickerTarget({
                    group: "meal",
                    subKey: m.key,
                    title: `${m.title} Time`,
                    time: cfg.time
                  })
                }
                onValueChange={(v) => handleToggleMeal(m.key, v)}
                isLast={idx === arr.length - 1}
              />
            );
          })}
        </AppCard>

        {/* HYDRATION REMINDERS */}
        <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 6, marginLeft: 4 }]}>
          HYDRATION &amp; BODY WEIGHT
        </Text>
        <AppCard theme={theme} style={{ marginBottom: SPACING.md, paddingVertical: SPACING.xs }}>
          <SettingsToggleRow
            theme={theme}
            icon="💧"
            title="Water Intake Reminders"
            subtitle={`Every ${draft.waterReminders.intervalHours}h from ${formatTime12h(draft.waterReminders.startTime)} to ${formatTime12h(draft.waterReminders.endTime)}`}
            value={draft.waterReminders.enabled}
            disabled={masterDisabled}
            onValueChange={(v) =>
              commitPrefs({
                ...draft,
                waterReminders: { ...draft.waterReminders, enabled: v }
              })
            }
          />

          <View style={{ paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: theme.border, opacity: masterDisabled ? 0.5 : 1 }}>
            <Text style={{ color: theme.textSecondary, fontSize: 12, fontWeight: "700", marginBottom: 8 }}>
              Hydration Window &amp; Interval
            </Text>
            <View style={{ flexDirection: "row", gap: 8, marginBottom: 10 }}>
              <SecondaryButton
                theme={theme}
                disabled={masterDisabled}
                label={`Start: ${formatTime12h(draft.waterReminders.startTime)}`}
                onPress={() =>
                  setPickerTarget({
                    group: "water",
                    field: "startTime",
                    title: "Hydration Start Time",
                    time: draft.waterReminders.startTime
                  })
                }
                style={{ flex: 1 }}
              />
              <SecondaryButton
                theme={theme}
                disabled={masterDisabled}
                label={`End: ${formatTime12h(draft.waterReminders.endTime)}`}
                onPress={() =>
                  setPickerTarget({
                    group: "water",
                    field: "endTime",
                    title: "Hydration End Time",
                    time: draft.waterReminders.endTime
                  })
                }
                style={{ flex: 1 }}
              />
            </View>
            <View style={{ flexDirection: "row", gap: 8 }}>
              {WATER_INTERVAL_OPTIONS.map((hrs) => {
                const active = draft.waterReminders.intervalHours === hrs;
                return (
                  <TouchableOpacity
                    key={hrs}
                    disabled={masterDisabled}
                    onPress={() =>
                      commitPrefs({
                        ...draft,
                        waterReminders: { ...draft.waterReminders, intervalHours: hrs }
                      })
                    }
                    style={{
                      flex: 1,
                      paddingVertical: 7,
                      borderRadius: RADII.pill,
                      alignItems: "center",
                      backgroundColor: active ? theme.waterColor : theme.surfaceMuted
                    }}
                  >
                    <Text style={{ color: active ? "#FFFFFF" : theme.textSecondary, fontSize: 12, fontWeight: "700" }}>
                      Every {hrs}h
                    </Text>
                  </TouchableOpacity>
                );
              })}
            </View>
          </View>

          <SettingsToggleRow
            theme={theme}
            icon="⚖️"
            title="Weight Check-in Reminder"
            subtitle={`${draft.weightReminders.frequency === "weekly" ? "Weekly" : "Daily"} at ${formatTime12h(draft.weightReminders.time)}`}
            value={draft.weightReminders.enabled}
            disabled={masterDisabled}
            timeLabel={draft.weightReminders.time}
            onPressTime={() =>
              setPickerTarget({
                group: "weight",
                title: "Weight Check-in Time",
                time: draft.weightReminders.time
              })
            }
            onValueChange={(v) =>
              commitPrefs({
                ...draft,
                weightReminders: { ...draft.weightReminders, enabled: v }
              })
            }
          />
          <View style={{ flexDirection: "row", gap: 8, paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: theme.border, opacity: masterDisabled ? 0.5 : 1 }}>
            {WEIGHT_FREQ_OPTIONS.map((opt) => {
              const active = draft.weightReminders.frequency === opt.key;
              return (
                <TouchableOpacity
                  key={opt.key}
                  disabled={masterDisabled}
                  onPress={() =>
                    commitPrefs({
                      ...draft,
                      weightReminders: { ...draft.weightReminders, frequency: opt.key }
                    })
                  }
                  style={{
                    flex: 1,
                    paddingVertical: 7,
                    borderRadius: RADII.pill,
                    alignItems: "center",
                    backgroundColor: active ? theme.primary : theme.surfaceMuted
                  }}
                >
                  <Text style={{ color: active ? theme.primaryText : theme.textSecondary, fontSize: 12, fontWeight: "700" }}>
                    {opt.label}
                  </Text>
                </TouchableOpacity>
              );
            })}
          </View>

          <SettingsToggleRow
            theme={theme}
            icon="📊"
            title="Weekly Progress Summary"
            subtitle={`Every ${SUMMARY_DAY_OPTIONS.find((d) => d.key === draft.weeklySummary.day)?.label || "Sun"} at ${formatTime12h(draft.weeklySummary.time)}`}
            value={draft.weeklySummary.enabled}
            disabled={masterDisabled}
            timeLabel={draft.weeklySummary.time}
            onPressTime={() =>
              setPickerTarget({
                group: "weekly",
                title: "Weekly Summary Time",
                time: draft.weeklySummary.time
              })
            }
            onValueChange={(v) =>
              commitPrefs({
                ...draft,
                weeklySummary: { ...draft.weeklySummary, enabled: v }
              })
            }
            isLast
          />
        </AppCard>

        <DisclaimerNote
          theme={theme}
          text="Saved notification preferences never trigger fake alerts inside the app. Real background scheduling requires a native notification build with Android POST_NOTIFICATIONS permission."
        />
      </ScrollView>

      <TimePickerModal
        visible={Boolean(pickerTarget)}
        theme={theme}
        title={pickerTarget?.title || "Select Time"}
        initialTime={pickerTarget?.time || "08:30"}
        onCancel={() => setPickerTarget(null)}
        onSave={handleApplyPickedTime}
      />
    </SafeAreaView>
  );
}
