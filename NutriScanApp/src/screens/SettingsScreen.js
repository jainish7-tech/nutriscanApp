import React, { useState } from "react";
import { ScrollView, StatusBar, Text, TouchableOpacity, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import NutriScanLogo from "../components/NutriScanLogo.js";
import { RADII, SPACING, TYPOGRAPHY } from "../theme/designSystem.js";
import {
  AppCard,
  DisclaimerNote,
  SecondaryButton,
  StatusBadge,
  TopNavBar
} from "../components/UiPrimitives.js";
import {
  ConfirmActionModal,
  SettingsRow,
  SettingsToggleRow
} from "../components/SettingsUi.js";
import { getNotificationCapabilityStatus } from "../services/userPreferencesStore.v1.js";

export default function SettingsScreen({
  theme,
  themeMode = "light",
  onToggleTheme,
  userSession = null,
  savedGoals = null,
  notificationPrefs = null,
  onBack,
  backLabel = "← Back",
  onOpenProfile,
  onOpenAuth,
  onOpenNotifications,
  onOpenNutritionPrefs,
  onOpenPrivacyData,
  onOpenAbout,
  onOpenNovaGuide,
  onOpenHistory,
  onLogout
}) {
  const [logoutModalVisible, setLogoutModalVisible] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);

  const user = userSession?.user;
  const capability = getNotificationCapabilityStatus();
  const masterEnabled = Boolean(notificationPrefs?.masterEnabled);

  const handleConfirmLogout = async () => {
    if (!onLogout) {
      setLogoutModalVisible(false);
      return;
    }
    setLoggingOut(true);
    try {
      await onLogout();
    } finally {
      setLoggingOut(false);
      setLogoutModalVisible(false);
    }
  };

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: theme.bg }}>
      <StatusBar backgroundColor={theme.bg} barStyle={theme.statusBarStyle} />
      <TopNavBar
        theme={theme}
        title="Settings"
        leftLabel={backLabel || "← Back"}
        onLeft={onBack}
      />

      <ScrollView
        showsVerticalScrollIndicator={false}
        contentContainerStyle={{
          padding: SPACING.lg,
          maxWidth: 620,
          width: "100%",
          alignSelf: "center",
          paddingBottom: 40
        }}
      >
        {/* ACCOUNT / DEVICE PROFILE HERO CARD */}
        <AppCard theme={theme} style={{ backgroundColor: theme.heroCard, marginBottom: SPACING.lg }}>
          <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
            <View style={{ flex: 1 }}>
              <Text style={[TYPOGRAPHY.micro, { color: "#A7D7BE" }]}>
                {userSession ? "SIGNED IN ACCOUNT" : "LOCAL OFFLINE MODE"}
              </Text>
              <Text style={{ color: "#FFFFFF", fontSize: 20, fontWeight: "800", marginTop: 4 }} numberOfLines={1}>
                {user?.full_name || "NutriScan Guest"}
              </Text>
              <Text style={{ color: "#C5DDD0", fontSize: 12.5, marginTop: 2 }} numberOfLines={1}>
                {user?.email || "Tracking nutrition, goals & preferences locally"}
              </Text>
            </View>
            <StatusBadge
              theme={theme}
              label={userSession ? "Synced" : "Offline"}
              tone={userSession ? "success" : "info"}
            />
          </View>

          <View style={{ flexDirection: "row", gap: 8, marginTop: SPACING.md }}>
            <TouchableOpacity
              activeOpacity={0.85}
              onPress={onOpenProfile}
              style={{
                flex: 1,
                minHeight: 44,
                borderRadius: RADII.md,
                borderWidth: 1,
                borderColor: "rgba(167,215,190,0.45)",
                backgroundColor: theme.heroCardSubtle,
                alignItems: "center",
                justifyContent: "center",
                paddingHorizontal: SPACING.md
              }}
            >
              <Text style={{ color: "#FFFFFF", fontSize: 13.5, fontWeight: "800" }}>
                {userSession ? "Edit Health Profile" : "Open Health Profile"}
              </Text>
            </TouchableOpacity>
            {!userSession && onOpenAuth ? (
              <SecondaryButton
                theme={theme}
                label="Sign In / Sync"
                onPress={onOpenAuth}
                style={{ flex: 1 }}
              />
            ) : null}
          </View>
        </AppCard>

        {/* APPEARANCE & PREFERENCES GROUP */}
        <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 6, marginLeft: 4 }]}>
          PREFERENCES &amp; GOALS
        </Text>
        <AppCard theme={theme} style={{ marginBottom: SPACING.lg, paddingVertical: SPACING.xs }}>
          <SettingsToggleRow
            theme={theme}
            icon={themeMode === "dark" ? "🌙" : "☀️"}
            title="Dark Appearance"
            subtitle={themeMode === "dark" ? "Dark theme enabled" : "Light clean theme enabled"}
            value={themeMode === "dark"}
            onValueChange={onToggleTheme}
          />
          <SettingsRow
            theme={theme}
            icon="🔔"
            title="Notifications & Reminders"
            subtitle={
              masterEnabled
                ? `Preferences enabled (${capability.badgeLabel})`
                : "Configure meal, water & weight reminder schedules"
            }
            badgeLabel={masterEnabled ? "Saved" : "Off"}
            badgeTone={masterEnabled ? "info" : "neutral"}
            onPress={onOpenNotifications}
          />
          <SettingsRow
            theme={theme}
            icon="🎯"
            title="Nutrition Preferences & Goals"
            subtitle={
              savedGoals
                ? `${Math.round(savedGoals.calories_kcal)} kcal • P ${Math.round(savedGoals.protein_g)}g • Fibre ${Math.round(savedGoals.fiber_g)}g • Water ${Math.round(savedGoals.water_ml)}ml`
                : "Daily calorie, macro, fibre, water & diet targets"
            }
            onPress={onOpenNutritionPrefs}
            isLast
          />
        </AppCard>

        {/* PRIVACY, DATA & APP INFO GROUP */}
        <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 6, marginLeft: 4 }]}>
          PRIVACY &amp; ABOUT
        </Text>
        <AppCard theme={theme} style={{ marginBottom: SPACING.lg, paddingVertical: SPACING.xs }}>
          <SettingsRow
            theme={theme}
            icon="🛡️"
            title="Privacy & Your Data"
            subtitle="Data transparency, JSON export & account controls"
            onPress={onOpenPrivacyData}
          />
          {onOpenHistory ? (
            <SettingsRow
              theme={theme}
              icon="🕘"
              title="History & Scan History"
              subtitle="Search & filter saved scans and past food logs"
              onPress={onOpenHistory}
            />
          ) : null}
          <SettingsRow
            theme={theme}
            icon="🌿"
            title="NOVA Processing Guide"
            subtitle="Understand Groups 1–4 for packaged foods"
            onPress={onOpenNovaGuide}
          />
          <SettingsRow
            theme={theme}
            icon="ℹ️"
            title="About NutriScan"
            subtitle="Version 1.0.0 • Datasets, AI models & safety notes"
            onPress={onOpenAbout}
            isLast
          />
        </AppCard>

        {/* ACCOUNT SESSION ACTIONS */}
        {userSession ? (
          <AppCard theme={theme} style={{ paddingVertical: SPACING.xs, marginBottom: SPACING.md }}>
            <SettingsRow
              theme={theme}
              icon="🚪"
              title="Sign Out"
              subtitle={`Disconnect ${user?.email || "account"} on this device`}
              danger
              onPress={() => setLogoutModalVisible(true)}
              isLast
            />
          </AppCard>
        ) : (
          <AppCard theme={theme} style={{ paddingVertical: SPACING.xs, marginBottom: SPACING.md }}>
            <SettingsRow
              theme={theme}
              icon="🔐"
              title="Sign In or Register"
              subtitle="Back up diary, goals, hydration & weight to your private account"
              onPress={onOpenAuth}
              isLast
            />
          </AppCard>
        )}

        <View style={{ alignItems: "center", marginTop: SPACING.xs }}>
          <NutriScanLogo theme={theme} size={28} showWordmark={false} subtitle="" />
        </View>

        <DisclaimerNote
          theme={theme}
          text="NutriScan settings store preferences locally on your device and sync supported profile targets only when you sign in."
        />
      </ScrollView>

      <ConfirmActionModal
        visible={logoutModalVisible}
        theme={theme}
        title="Sign Out of NutriScan?"
        message="You will be signed out of this account on this device. Your local offline nutrition tracking remains separate from your server account."
        confirmLabel="Sign Out"
        cancelLabel="Stay Signed In"
        danger
        loading={loggingOut}
        onCancel={() => setLogoutModalVisible(false)}
        onConfirm={handleConfirmLogout}
      />
    </SafeAreaView>
  );
}
