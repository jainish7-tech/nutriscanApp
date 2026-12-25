import React, { useEffect, useState } from "react";
import { Alert, ScrollView, StatusBar, Text, TextInput, TouchableOpacity, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { buildInputStyle, RADII, SPACING, TYPOGRAPHY } from "../theme/designSystem.js";
import {
  AppCard,
  DisclaimerNote,
  ErrorBanner,
  PrimaryButton,
  SecondaryButton,
  StatusBadge,
  SuccessBanner,
  TopNavBar
} from "../components/UiPrimitives.js";
import { fetchAccountPrivacy } from "../services/userApi.js";
import { loadTrackingSnapshot } from "../services/nutritionTrackingStore.v1.js";

export default function PrivacyDataScreen({
  theme,
  userSession = null,
  onOpenAuth,
  onExportAccountData,
  onDeleteAccount,
  onBack
}) {
  const [privacyInfo, setPrivacyInfo] = useState(null);
  const [exportPreview, setExportPreview] = useState(null);
  const [localSnapshotStats, setLocalSnapshotStats] = useState(null);
  const [exporting, setExporting] = useState(false);
  const [showDeleteFlow, setShowDeleteFlow] = useState(false);
  const [delPassword, setDelPassword] = useState("");
  const [delConfirmText, setDelConfirmText] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [successMsg, setSuccessMsg] = useState("");

  const inputStyle = buildInputStyle(theme);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const res = await fetchAccountPrivacy();
        if (active && res) setPrivacyInfo(res);
      } catch {
        // Offline fallback notice handled cleanly in UI
      }
      const snap = await loadTrackingSnapshot(userSession?.user?.id || null);
      if (active) {
        setLocalSnapshotStats({
          diary: snap.diaryEntries?.length || 0,
          water: snap.waterEntries?.length || 0,
          weight: snap.weightEntries?.length || 0,
          favorites: snap.favoriteFoods?.length || 0,
          customFoods: snap.customFoods?.length || 0
        });
      }
    })();
    return () => {
      active = false;
    };
  }, [userSession?.user?.id]);

  const handleExport = async () => {
    setErrorMsg("");
    setSuccessMsg("");
    setExporting(true);
    try {
      if (userSession?.access_token && onExportAccountData) {
        const serverData = await onExportAccountData();
        setExportPreview(serverData);
        setSuccessMsg("Loaded complete server account data summary.");
      } else {
        const snap = await loadTrackingSnapshot(null);
        setExportPreview({
          source: "local_device_storage",
          exported_at: new Date().toISOString(),
          food_diary_entries: snap.diaryEntries || [],
          water_entries: snap.waterEntries || [],
          weight_entries: snap.weightEntries || [],
          favorite_foods: snap.favoriteFoods || [],
          custom_foods: snap.customFoods || []
        });
        setSuccessMsg("Prepared local device nutrition data summary.");
      }
    } catch (err) {
      setErrorMsg(err?.message || "Could not export data summary.");
    } finally {
      setExporting(false);
    }
  };

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: theme.bg }}>
      <StatusBar backgroundColor={theme.bg} barStyle={theme.statusBarStyle} />
      <TopNavBar theme={theme} title="Privacy & Data" leftLabel="← Settings" onLeft={onBack} />

      <ScrollView
        showsVerticalScrollIndicator={false}
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={{
          padding: SPACING.lg,
          maxWidth: 620,
          width: "100%",
          alignSelf: "center",
          paddingBottom: 42
        }}
      >
        <ErrorBanner theme={theme} message={errorMsg} />
        <SuccessBanner theme={theme} message={successMsg} />

        {/* DATA STORAGE TRANSPARENCY */}
        <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
          <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
            <Text style={[TYPOGRAPHY.h2, { color: theme.text }]}>How NutriScan Protects Data</Text>
            <StatusBadge theme={theme} label="On-Device First" tone="success" />
          </View>
          <Text style={[TYPOGRAPHY.body, { color: theme.textSecondary, marginBottom: SPACING.sm }]}>
            {privacyInfo?.storage_location ||
              "Food diary, hydration, body weight, goals, and preferences are saved locally in AsyncStorage and, when signed in, scoped privately to your account in SQLite."}
          </Text>
          <Text style={{ color: theme.textSecondary, fontSize: 12.5, lineHeight: 18 }}>
            {privacyInfo?.external_services ||
              "Only scanned barcode numbers are sent to Open Food Facts when fetching packaged nutrition. On-device food recognition and offline Indian food searches never upload personal meals."}
          </Text>
        </AppCard>

        {/* DATA SUMMARY & JSON EXPORT */}
        <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
          <Text style={[TYPOGRAPHY.title, { color: theme.text, marginBottom: 4 }]}>Your Saved Records</Text>
          {localSnapshotStats ? (
            <Text style={{ color: theme.textSecondary, fontSize: 12.5, marginBottom: SPACING.md, lineHeight: 18 }}>
              Cached on device: {localSnapshotStats.diary} diary • {localSnapshotStats.water} water •{" "}
              {localSnapshotStats.weight} weight • {localSnapshotStats.favorites} favorites •{" "}
              {localSnapshotStats.customFoods} custom foods
            </Text>
          ) : null}

          <PrimaryButton
            theme={theme}
            label={
              exporting
                ? "Exporting..."
                : userSession
                ? "View / Export Server & Local Data (JSON)"
                : "View Local Data Summary (JSON)"
            }
            loading={exporting}
            onPress={handleExport}
          />

          {exportPreview ? (
            <View style={{ backgroundColor: theme.surfaceMuted, borderRadius: RADII.md, padding: SPACING.md, marginTop: SPACING.md }}>
              <Text style={{ color: theme.primary, fontSize: 12.5, fontWeight: "800" }}>
                Data Summary Ready ({String(exportPreview.exported_at || "").slice(0, 10) || "Local"})
              </Text>
              <Text style={{ color: theme.textSecondary, fontSize: 12, marginTop: 4, lineHeight: 18 }}>
                Diary entries: {exportPreview.food_diary_entries?.length || 0} • Water logs:{" "}
                {exportPreview.water_entries?.length || 0} • Weight logs:{" "}
                {exportPreview.weight_entries?.length || 0} • Favorites:{" "}
                {exportPreview.favorite_foods?.length || 0} • Custom foods:{" "}
                {exportPreview.custom_foods?.length || 0}
              </Text>
            </View>
          ) : null}
        </AppCard>

        {/* ACCOUNT DELETION */}
        <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
          <Text style={[TYPOGRAPHY.title, { color: theme.text, marginBottom: 4 }]}>Account Deletion</Text>
          {!userSession ? (
            <>
              <Text style={{ color: theme.textSecondary, fontSize: 12.5, lineHeight: 18, marginBottom: SPACING.sm }}>
                You are currently using NutriScan without an account. Sign in to manage or delete a cloud-synced account.
              </Text>
              {onOpenAuth ? <SecondaryButton theme={theme} label="Sign In / Manage Account" onPress={onOpenAuth} /> : null}
            </>
          ) : onDeleteAccount ? (
            <>
              <TouchableOpacity onPress={() => setShowDeleteFlow((v) => !v)}>
                <Text style={{ color: theme.danger, fontSize: 13.5, fontWeight: "800" }}>
                  {showDeleteFlow ? "▾ Cancel Account Deletion" : "▸ Delete My Account & All Server Data..."}
                </Text>
              </TouchableOpacity>
              {showDeleteFlow && (
                <View style={{ marginTop: SPACING.sm, paddingTop: SPACING.sm, borderTopWidth: 1, borderTopColor: theme.border }}>
                  <Text style={{ color: theme.danger, fontSize: 12, lineHeight: 17, marginBottom: SPACING.sm }}>
                    Irreversible action: permanently deletes your account, profile, diary, water, weight, favorites, custom foods, and scan history from the server.
                  </Text>
                  <TextInput
                    style={[inputStyle, { marginBottom: SPACING.sm }]}
                    value={delPassword}
                    onChangeText={setDelPassword}
                    placeholder="Confirm current password"
                    placeholderTextColor={theme.textMuted}
                    secureTextEntry
                  />
                  <TextInput
                    style={[inputStyle, { marginBottom: SPACING.sm }]}
                    value={delConfirmText}
                    onChangeText={setDelConfirmText}
                    placeholder="Type DELETE MY ACCOUNT"
                    placeholderTextColor={theme.textMuted}
                    autoCapitalize="characters"
                  />
                  <SecondaryButton
                    theme={theme}
                    tone="danger"
                    label={deleting ? "Deleting..." : "Permanently Delete Account"}
                    disabled={deleting}
                    onPress={() => {
                      if (!delPassword || delConfirmText.trim() !== "DELETE MY ACCOUNT") {
                        setErrorMsg("Enter your password and type 'DELETE MY ACCOUNT' exactly to proceed.");
                        return;
                      }
                      Alert.alert(
                        "Confirm Permanent Deletion",
                        "All your server account records will be erased permanently. This cannot be undone.",
                        [
                          { text: "Cancel", style: "cancel" },
                          {
                            text: "Delete Forever",
                            style: "destructive",
                            onPress: async () => {
                              setDeleting(true);
                              try {
                                await onDeleteAccount(delPassword, delConfirmText.trim());
                              } catch (err) {
                                setErrorMsg(err?.message || "Account deletion failed.");
                              } finally {
                                setDeleting(false);
                              }
                            }
                          }
                        ]
                      );
                    }}
                  />
                </View>
              )}
            </>
          ) : null}
        </AppCard>

        <DisclaimerNote
          theme={theme}
          text="Account credentials are stored via hardware-backed SecureStore where available."
        />
      </ScrollView>
    </SafeAreaView>
  );
}
