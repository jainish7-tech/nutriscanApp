import React, { useEffect, useRef, useState } from "react";
import {
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StatusBar,
  Text,
  TextInput,
  TouchableOpacity,
  View
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import NutriScanLogo from "../components/NutriScanLogo.js";
import { RADII, SPACING, TYPOGRAPHY } from "../theme/designSystem.js";
import {
  AppCard,
  DisclaimerNote,
  ErrorBanner,
  PrimaryButton,
  SecondaryButton,
  StatusBadge,
  TopNavBar
} from "../components/UiPrimitives.js";
import { AI_API_BASE_URL } from "../services/foodApi.js";
import { checkBackendHealth, validateAuthForm } from "../services/userApi.js";

export default function AuthScreen({
  theme,
  initialMode = "login",
  onBack,
  onLogin,
  onRegister,
  bannerNote = ""
}) {
  const [mode, setMode] = useState(initialMode);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPw, setConfirmPw] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [serverStatus, setServerStatus] = useState({ state: "checking", url: AI_API_BASE_URL, error: "" });
  const submitLockRef = useRef(false);

  const probeServer = async () => {
    setServerStatus({ state: "checking", url: AI_API_BASE_URL, error: "" });
    const res = await checkBackendHealth();
    setServerStatus({
      state: res.reachable ? "online" : "offline",
      url: res.baseUrl,
      error: res.error || ""
    });
  };

  useEffect(() => {
    probeServer();
  }, []);

  const handleSubmit = async () => {
    if (submitLockRef.current) return;
    setErrorMsg("");
    const check = validateAuthForm({ mode, email, password, fullName, confirmPw });
    if (!check.valid) {
      setErrorMsg(check.error);
      return;
    }

    submitLockRef.current = true;
    setSubmitting(true);
    try {
      if (mode === "register") {
        await onRegister({ email: check.cleanEmail, fullName: check.cleanName, password });
      } else {
        await onLogin({ email: check.cleanEmail, password });
      }
    } catch (err) {
      setErrorMsg(err?.message || "Authentication failed. Please verify your details.");
    } finally {
      submitLockRef.current = false;
      setSubmitting(false);
    }
  };

  const inputStyle = {
    backgroundColor: theme.inputBg,
    borderWidth: 1,
    borderColor: theme.borderStrong,
    borderRadius: RADII.md,
    paddingHorizontal: SPACING.md,
    paddingVertical: 12,
    color: theme.text,
    fontSize: 15,
    marginBottom: SPACING.md
  };

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: theme.bg }}>
      <StatusBar backgroundColor={theme.bg} barStyle={theme.statusBarStyle} />
      <TopNavBar
        theme={theme}
        title={mode === "register" ? "Create Account" : "Sign In"}
        onLeft={onBack}
      />
      <KeyboardAvoidingView
        behavior={Platform.OS === "ios" ? "padding" : undefined}
        style={{ flex: 1 }}
      >
        <ScrollView
          keyboardShouldPersistTaps="handled"
          contentContainerStyle={{
            padding: SPACING.lg,
            maxWidth: 520,
            width: "100%",
            alignSelf: "center",
            paddingBottom: 40
          }}
        >
          <View style={{ marginBottom: SPACING.lg }}>
            <View style={{ marginBottom: SPACING.md }}>
              <NutriScanLogo theme={theme} size={36} subtitle="" />
            </View>
            <Text style={[TYPOGRAPHY.h1, { color: theme.text }]}>
              {mode === "register" ? "Join NutriScan" : "Welcome back"}
            </Text>
            <Text style={[TYPOGRAPHY.body, { color: theme.textSecondary, marginTop: 4 }]}>
              {mode === "register"
                ? "Create a private account to save your food diary, scan history, health profile, and dashboard progress."
                : "Sign in to access your private food diary, scan history, and daily nutrition insights."}
            </Text>
          </View>

          {bannerNote ? (
            <View
              style={{
                backgroundColor: theme.infoBg,
                borderRadius: RADII.md,
                padding: SPACING.md,
                marginBottom: SPACING.md
              }}
            >
              <Text style={{ color: theme.info, fontSize: 13, fontWeight: "700" }}>{bannerNote}</Text>
            </View>
          ) : null}

          <View
            style={{
              flexDirection: "row",
              backgroundColor: theme.surfaceMuted,
              borderRadius: RADII.md,
              padding: 4,
              marginBottom: SPACING.lg
            }}
          >
            {[
              { key: "login", label: "Sign In" },
              { key: "register", label: "Register" }
            ].map((tab) => {
              const active = mode === tab.key;
              return (
                <TouchableOpacity
                  key={tab.key}
                  onPress={() => {
                    setMode(tab.key);
                    setErrorMsg("");
                  }}
                  style={{
                    flex: 1,
                    paddingVertical: 10,
                    borderRadius: RADII.sm,
                    backgroundColor: active ? theme.surface : "transparent",
                    alignItems: "center"
                  }}
                >
                  <Text
                    style={{
                      color: active ? theme.primary : theme.textSecondary,
                      fontWeight: "800",
                      fontSize: 14
                    }}
                  >
                    {tab.label}
                  </Text>
                </TouchableOpacity>
              );
            })}
          </View>

          <AppCard theme={theme}>
            <View
              style={{
                flexDirection: "row",
                justifyContent: "space-between",
                alignItems: "center",
                marginBottom: SPACING.sm,
                gap: 8
              }}
            >
              <StatusBadge
                theme={theme}
                label={
                  serverStatus.state === "online"
                    ? "Server Online"
                    : serverStatus.state === "checking"
                    ? "Checking Server..."
                    : "Server Unreachable"
                }
                tone={
                  serverStatus.state === "online"
                    ? "success"
                    : serverStatus.state === "checking"
                    ? "info"
                    : "warning"
                }
              />
              {serverStatus.state !== "online" && (
                <TouchableOpacity onPress={probeServer} disabled={submitting}>
                  <Text style={{ color: theme.primary, fontSize: 12.5, fontWeight: "700" }}>Retry Server</Text>
                </TouchableOpacity>
              )}
            </View>
            {serverStatus.state === "offline" && (
              <Text style={{ color: theme.warning, fontSize: 12, marginBottom: SPACING.sm }}>
                Configured API: {serverStatus.url}. Start the NutriScan backend on port 8000 (LAN) or switch to Register after connecting.
              </Text>
            )}

            <ErrorBanner theme={theme} message={errorMsg} />

            {mode === "register" && (
              <>
                <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary, marginBottom: 6 }]}>
                  FULL NAME
                </Text>
                <TextInput
                  style={inputStyle}
                  value={fullName}
                  onChangeText={setFullName}
                  placeholder="e.g. Aarav Patel"
                  placeholderTextColor={theme.textMuted}
                  autoCapitalize="words"
                  editable={!submitting}
                />
              </>
            )}

            <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary, marginBottom: 6 }]}>
              EMAIL ADDRESS
            </Text>
            <TextInput
              style={inputStyle}
              value={email}
              onChangeText={setEmail}
              placeholder="you@example.com"
              placeholderTextColor={theme.textMuted}
              autoCapitalize="none"
              keyboardType="email-address"
              editable={!submitting}
            />

            <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary, marginBottom: 6 }]}>
              PASSWORD
            </Text>
            <TextInput
              style={inputStyle}
              value={password}
              onChangeText={setPassword}
              placeholder={mode === "register" ? "Min 8 chars (letter + number)" : "Enter password"}
              placeholderTextColor={theme.textMuted}
              secureTextEntry
              editable={!submitting}
            />

            {mode === "register" && (
              <>
                <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary, marginBottom: 6 }]}>
                  CONFIRM PASSWORD
                </Text>
                <TextInput
                  style={inputStyle}
                  value={confirmPw}
                  onChangeText={setConfirmPw}
                  placeholder="Re-enter password"
                  placeholderTextColor={theme.textMuted}
                  secureTextEntry
                  editable={!submitting}
                />
              </>
            )}

            <PrimaryButton
              theme={theme}
              label={mode === "register" ? "Create Private Account" : "Sign In"}
              loading={submitting}
              disabled={submitting}
              onPress={handleSubmit}
              style={{ marginTop: 4 }}
            />

            <SecondaryButton
              theme={theme}
              label="Continue Without Account (Basic Scanning Only)"
              onPress={onBack}
              style={{ marginTop: SPACING.md }}
            />
          </AppCard>

          <DisclaimerNote
            theme={theme}
            text="Security notice: Passwords are salted and hashed (scrypt) on the server and never stored locally. Authenticated password changes are available in Profile Settings; email password recovery is omitted cleanly until verified SMTP delivery is configured."
          />
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}
