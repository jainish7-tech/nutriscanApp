import React, { useEffect, useRef, useState } from "react";
import {
  Alert,
  ScrollView,
  StatusBar,
  Text,
  TextInput,
  TouchableOpacity,
  View
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { calculateProfileMetrics, resolveEffectiveGoals } from "../utils/nutritionCalculator.js";
import {
  buildProfileDisplaySummary,
  mergeProfileUpdatePayload,
  validateHealthProfileInput
} from "../utils/group4UiHelpers.js";
import { buildInputStyle, RADII, SPACING, TABULAR_NUMS, TYPOGRAPHY } from "../theme/designSystem.js";
import BottomNavBar, { BottomNavTab, DailyNutritionClockIcon } from "../components/BottomNavBar.js";
import NutriScanLogo from "../components/NutriScanLogo.js";
import {
  AppCard,
  DisclaimerNote,
  ErrorBanner,
  PrimaryButton,
  SecondaryButton,
  SettingsGearIcon,
  StatusBadge,
  SuccessBanner,
  TopNavBar
} from "../components/UiPrimitives.js";
import { ConfirmActionModal } from "../components/SettingsUi.js";

const ACTIVITIES = [
  { key: "sedentary", label: "Sedentary", desc: "Desk routine with minimal planned exercise" },
  { key: "light", label: "Lightly Active", desc: "Light walking or exercise 1–3 days/week" },
  { key: "moderate", label: "Moderately Active", desc: "Moderate activity or sport 3–5 days/week" },
  { key: "active", label: "Active", desc: "Hard training or physical work 6–7 days/week" },
  { key: "very_active", label: "Very Active", desc: "Twice-daily training or heavy physical job" }
];

const PREFS = [
  { key: "none", label: "No Restriction" },
  { key: "vegetarian", label: "Vegetarian" },
  { key: "eggetarian", label: "Eggetarian" },
  { key: "non_vegetarian", label: "Non-Veg" },
  { key: "vegan", label: "Vegan" }
];

const GOALS = [
  { key: "lose", label: "Weight Loss" },
  { key: "maintain", label: "Maintain" },
  { key: "gain", label: "Gain Weight" },
  { key: "general_health", label: "General Health" }
];

const SEXES = [
  { key: "unspecified", label: "Prefer not to say" },
  { key: "female", label: "Female" },
  { key: "male", label: "Male" },
  { key: "other", label: "Other" }
];

export default function HealthProfileScreen({
  theme,
  themeMode,
  onToggleTheme,
  userSession,
  savedNutritionGoals = null,
  latestWeightEntry = null,
  backLabel = "",
  sectionViewState = null,
  onChangeSectionView = null,
  draftState = null,
  onDraftChange = null,
  onBack,
  onOpenAuth,
  onOpenSettings,
  onOpenNutritionGoals,
  onOpenReports,
  onOpenWaterWeight,
  onOpenDiary,
  onOpenMyFoods,
  onNavigateTab,
  onSaveProfile,
  onChangePassword,
  onLogout,
  onExportAccountData,
  onDeleteAccount
}) {
  const user = userSession?.user;
  const prof = user?.profile || {};
  const isSignedIn = Boolean(userSession?.access_token && user);
  const accountKey = `${user?.id || "guest"}:${userSession?.access_token ? "auth" : "anon"}`;
  const activeDraft = draftState && draftState.accountKey === accountKey ? draftState : null;

  const [localSectionView, setLocalSectionView] = useState("overview"); // "overview" | "personal" | "health"
  const sectionView = sectionViewState || localSectionView;
  const setSectionView = (next) => {
    setLocalSectionView(next);
    if (typeof onChangeSectionView === "function") {
      onChangeSectionView(next);
    }
  };

  const [fullName, setFullName] = useState(activeDraft ? activeDraft.fullName : user?.full_name || "");
  const [age, setAge] = useState(activeDraft ? activeDraft.age : prof.age_years ? String(prof.age_years) : "");
  const [dob, setDob] = useState(activeDraft ? activeDraft.dob : prof.date_of_birth || "");
  const [sex, setSex] = useState(activeDraft ? activeDraft.sex : prof.sex || "unspecified");
  const [heightCm, setHeightCm] = useState(activeDraft ? activeDraft.heightCm : prof.height_cm ? String(prof.height_cm) : "");
  const [weightKg, setWeightKg] = useState(activeDraft ? activeDraft.weightKg : prof.weight_kg ? String(prof.weight_kg) : "");
  const [activityLevel, setActivityLevel] = useState(activeDraft ? activeDraft.activityLevel : prof.activity_level || "moderate");
  const [dietPref, setDietPref] = useState(activeDraft ? activeDraft.dietPref : prof.dietary_preference || "none");
  const [fitnessGoal, setFitnessGoal] = useState(activeDraft ? activeDraft.fitnessGoal : prof.fitness_goal || "maintain");
  const [restrictions, setRestrictions] = useState(activeDraft ? activeDraft.restrictions : prof.dietary_restrictions || "");
  const [allergies, setAllergies] = useState(activeDraft ? activeDraft.allergies : prof.allergies || "");

  const [curPw, setCurPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [pwMsg, setPwMsg] = useState("");

  const [exportPreview, setExportPreview] = useState(null);
  const [exporting, setExporting] = useState(false);
  const [showLogoutModal, setShowLogoutModal] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const [showSecurityTools, setShowSecurityTools] = useState(false);
  const [showDeleteFlow, setShowDeleteFlow] = useState(false);
  const [delPassword, setDelPassword] = useState("");
  const [delConfirmText, setDelConfirmText] = useState("");
  const [deletingAcc, setDeletingAcc] = useState(false);

  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [savedBanner, setSavedBanner] = useState("");

  const hydratedAccountRef = useRef(accountKey);

  // Keep form fields synced cleanly when signed-in account switches without discarding active drafts
  useEffect(() => {
    const nextUser = userSession?.user;
    const nextProf = nextUser?.profile || {};
    const nextKey = `${nextUser?.id || "guest"}:${userSession?.access_token ? "auth" : "anon"}`;
    const matchingDraft = draftState && draftState.accountKey === nextKey ? draftState : null;
    if (matchingDraft) {
      setFullName(matchingDraft.fullName ?? "");
      setAge(matchingDraft.age ?? "");
      setDob(matchingDraft.dob ?? "");
      setSex(matchingDraft.sex || "unspecified");
      setHeightCm(matchingDraft.heightCm ?? "");
      setWeightKg(matchingDraft.weightKg ?? "");
      setActivityLevel(matchingDraft.activityLevel || "moderate");
      setDietPref(matchingDraft.dietPref || "none");
      setFitnessGoal(matchingDraft.fitnessGoal || "maintain");
      setRestrictions(matchingDraft.restrictions ?? "");
      setAllergies(matchingDraft.allergies ?? "");
    } else {
      setFullName(nextUser?.full_name || "");
      setAge(nextProf.age_years ? String(nextProf.age_years) : "");
      setDob(nextProf.date_of_birth || "");
      setSex(nextProf.sex || "unspecified");
      setHeightCm(nextProf.height_cm ? String(nextProf.height_cm) : "");
      setWeightKg(nextProf.weight_kg ? String(nextProf.weight_kg) : "");
      setActivityLevel(nextProf.activity_level || "moderate");
      setDietPref(nextProf.dietary_preference || "none");
      setFitnessGoal(nextProf.fitness_goal || "maintain");
      setRestrictions(nextProf.dietary_restrictions || "");
      setAllergies(nextProf.allergies || "");
    }
    hydratedAccountRef.current = nextKey;
  }, [user?.id, userSession?.access_token]);

  useEffect(() => {
    if (hydratedAccountRef.current !== accountKey || typeof onDraftChange !== "function") return;
    const baseFullName = user?.full_name || "";
    const baseAge = prof.age_years ? String(prof.age_years) : "";
    const baseDob = prof.date_of_birth || "";
    const baseSex = prof.sex || "unspecified";
    const baseHeightCm = prof.height_cm ? String(prof.height_cm) : "";
    const baseWeightKg = prof.weight_kg ? String(prof.weight_kg) : "";
    const baseActivity = prof.activity_level || "moderate";
    const baseDiet = prof.dietary_preference || "none";
    const baseGoal = prof.fitness_goal || "maintain";
    const baseRestr = prof.dietary_restrictions || "";
    const baseAllergies = prof.allergies || "";

    const dirty =
      fullName !== baseFullName ||
      age !== baseAge ||
      dob !== baseDob ||
      sex !== baseSex ||
      heightCm !== baseHeightCm ||
      weightKg !== baseWeightKg ||
      activityLevel !== baseActivity ||
      dietPref !== baseDiet ||
      fitnessGoal !== baseGoal ||
      restrictions !== baseRestr ||
      allergies !== baseAllergies;

    if (!dirty) {
      if (draftState) onDraftChange(null);
      return;
    }

    onDraftChange({
      accountKey,
      fullName,
      age,
      dob,
      sex,
      heightCm,
      weightKg,
      activityLevel,
      dietPref,
      fitnessGoal,
      restrictions,
      allergies
    });
  }, [accountKey, fullName, age, dob, sex, heightCm, weightKg, activityLevel, dietPref, fitnessGoal, restrictions, allergies]);

  const effectiveGoals = resolveEffectiveGoals(savedNutritionGoals, prof);
  const summary = buildProfileDisplaySummary(userSession, savedNutritionGoals, latestWeightEntry);

  const liveMetrics = calculateProfileMetrics({
    age_years: age ? Number(age) : null,
    sex,
    height_cm: heightCm ? Number(heightCm) : null,
    weight_kg: weightKg ? Number(weightKg) : summary.effectiveWeightKg,
    activity_level: activityLevel,
    fitness_goal: fitnessGoal,
    daily_calorie_goal: effectiveGoals.calories_kcal,
    protein_goal_g: effectiveGoals.protein_g,
    carbs_goal_g: effectiveGoals.carbs_g,
    fat_goal_g: effectiveGoals.fat_g
  });

  const inputStyle = buildInputStyle(theme);

  const handleSavePersonal = async () => {
    setErrorMsg("");
    setSavedBanner("");
    if (!isSignedIn) {
      setErrorMsg("Sign in to save personal details to your account profile.");
      return;
    }

    const check = validateHealthProfileInput({
      fullName,
      requireName: true,
      age,
      dob
    });
    if (!check.valid) {
      setErrorMsg(check.error);
      return;
    }

    const payload = mergeProfileUpdatePayload(user, {
      full_name: fullName.trim(),
      age_years: age.trim() ? Number(age.trim()) : null,
      date_of_birth: dob.trim() || null,
      sex,
      daily_calorie_goal: effectiveGoals.calories_kcal,
      protein_goal_g: effectiveGoals.protein_g,
      carbs_goal_g: effectiveGoals.carbs_g,
      fat_goal_g: effectiveGoals.fat_g,
      fiber_goal_g: effectiveGoals.fiber_g,
      daily_water_goal_ml: effectiveGoals.water_ml
    });

    setSaving(true);
    try {
      await onSaveProfile(payload);
      setSavedBanner("Personal information saved while preserving your health & nutrition targets.");
    } catch (err) {
      setErrorMsg(err?.message || "Failed to update personal information.");
    } finally {
      setSaving(false);
    }
  };

  const handleSaveHealthInfo = async (goalOverrides = null) => {
    setErrorMsg("");
    setSavedBanner("");
    if (!isSignedIn) {
      setErrorMsg("Sign in to save personal body measurements and health preferences.");
      return;
    }

    const check = validateHealthProfileInput({
      heightCm,
      weightKg
    });
    if (!check.valid) {
      setErrorMsg(check.error);
      return;
    }

    const payload = mergeProfileUpdatePayload(user, {
      full_name: fullName.trim() || user?.full_name || undefined,
      age_years: age.trim() ? Number(age.trim()) : prof.age_years ?? null,
      date_of_birth: dob.trim() || prof.date_of_birth || null,
      sex,
      height_cm: heightCm.trim() ? Number(heightCm.trim()) : null,
      weight_kg: weightKg.trim() ? Number(weightKg.trim()) : null,
      activity_level: activityLevel,
      dietary_preference: dietPref,
      fitness_goal: fitnessGoal,
      dietary_restrictions: restrictions.trim(),
      allergies: allergies.trim(),
      daily_calorie_goal: goalOverrides?.calories_kcal ?? effectiveGoals.calories_kcal,
      protein_goal_g: goalOverrides?.protein_g ?? effectiveGoals.protein_g,
      carbs_goal_g: goalOverrides?.carbs_g ?? effectiveGoals.carbs_g,
      fat_goal_g: goalOverrides?.fat_g ?? effectiveGoals.fat_g,
      fiber_goal_g: goalOverrides?.fiber_g ?? effectiveGoals.fiber_g,
      daily_water_goal_ml: goalOverrides?.water_ml ?? effectiveGoals.water_ml
    });

    setSaving(true);
    try {
      await onSaveProfile(payload);
      setSavedBanner(
        goalOverrides
          ? `Health information saved & daily targets updated (${goalOverrides.calories_kcal} kcal).`
          : "Health information & preferences saved."
      );
    } catch (err) {
      setErrorMsg(err?.message || "Failed to update health information.");
    } finally {
      setSaving(false);
    }
  };

  const handleApplyCalculatedSuggestions = async () => {
    setErrorMsg("");
    setSavedBanner("");
    if (!liveMetrics.estimated_daily_calories) {
      setErrorMsg("Enter Age/DOB, Height, and Weight first so a profile estimate can be calculated.");
      return;
    }
    const estCal = liveMetrics.estimated_daily_calories;
    const nextGoals = {
      calories_kcal: estCal,
      protein_g: Math.round((estCal * 0.2) / 4),
      carbs_g: Math.round((estCal * 0.5) / 4),
      fat_g: Math.round((estCal * 0.3) / 9),
      fiber_g: effectiveGoals.fiber_g,
      water_ml: effectiveGoals.water_ml
    };
    await handleSaveHealthInfo(nextGoals);
  };

  const handlePasswordUpdate = async () => {
    setErrorMsg("");
    setPwMsg("");
    if (!curPw || newPw.length < 8 || !/[A-Za-z]/.test(newPw) || !/\d/.test(newPw)) {
      setErrorMsg("Enter current password and a new password (min 8 chars, letter + number).");
      return;
    }
    try {
      await onChangePassword(curPw, newPw);
      setCurPw("");
      setNewPw("");
      setPwMsg("Password updated securely.");
    } catch (err) {
      setErrorMsg(err?.message || "Failed to change password.");
    }
  };

  const renderPills = (options, selected, onSelect) => (
    <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 7, marginBottom: SPACING.md }}>
      {options.map((opt) => {
        const active = selected === opt.key;
        return (
          <TouchableOpacity
            key={opt.key}
            onPress={() => onSelect(opt.key)}
            style={{
              paddingHorizontal: 11,
              paddingVertical: 7,
              borderRadius: RADII.pill,
              borderWidth: 1,
              borderColor: active ? theme.primary : theme.border,
              backgroundColor: active ? theme.primary : theme.surfaceMuted
            }}
          >
            <Text style={{ color: active ? theme.primaryText : theme.text, fontSize: 12.5, fontWeight: "700" }}>
              {opt.label}
            </Text>
          </TouchableOpacity>
        );
      })}
    </View>
  );

  const renderBottomNav = () =>
    onNavigateTab ? (
      <BottomNavBar theme={theme}>
        <BottomNavTab theme={theme} onPress={() => onNavigateTab("home")} icon="⌂">Home</BottomNavTab>
        <BottomNavTab theme={theme} onPress={() => onNavigateTab("scan")} icon="▣">Scan</BottomNavTab>
        <BottomNavTab
          theme={theme}
          onPress={() => onNavigateTab("history")}
          renderIcon={({ color, strokeWidth }) => (
            <DailyNutritionClockIcon color={color} size={22} strokeWidth={strokeWidth} />
          )}
        >
          Daily Nutrition
        </BottomNavTab>
        <BottomNavTab theme={theme} active onPress={() => setSectionView("overview")}>Profile</BottomNavTab>
      </BottomNavBar>
    ) : null;

  const headerTitle =
    sectionView === "personal"
      ? "Personal Information"
      : sectionView === "health"
      ? "Health Information"
      : "Profile";

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: theme.bg }}>
      <StatusBar backgroundColor={theme.bg} barStyle={theme.statusBarStyle} />
      <TopNavBar
        theme={theme}
        title={headerTitle}
        leftLabel={sectionView === "overview" ? (backLabel || "← Back") : "← Profile"}
        onLeft={() => {
          setErrorMsg("");
          setSavedBanner("");
          if (sectionView !== "overview") {
            setSectionView("overview");
          } else if (onBack) {
            onBack();
          }
        }}
        rightLabel={sectionView === "overview" && onOpenSettings ? "Settings" : themeMode === "dark" ? "☀️ Light" : "🌙 Dark"}
        rightIcon={sectionView === "overview" && onOpenSettings ? <SettingsGearIcon size={15} color={theme.primary} /> : null}
        onRight={() => {
          if (sectionView === "overview" && onOpenSettings) {
            onOpenSettings();
          } else if (onToggleTheme) {
            onToggleTheme();
          }
        }}
      />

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
        <SuccessBanner theme={theme} message={savedBanner} />

        {/* ========================= SECTION 4A: PROFILE DASHBOARD ========================= */}
        {sectionView === "overview" && (
          <>
            {/* OFFICIAL NUTRISCAN BRANDING & THEME BAR */}
            <View
              style={{
                flexDirection: "row",
                alignItems: "center",
                justifyContent: "space-between",
                flexWrap: "wrap",
                gap: 8,
                marginBottom: SPACING.md
              }}
            >
              <NutriScanLogo theme={theme} size={32} subtitle="" />
              <View style={{ flexDirection: "row", gap: 6, alignItems: "center" }}>
                <StatusBadge
                  theme={theme}
                  label={isSignedIn ? "Synced" : "Offline Local"}
                  tone={isSignedIn ? "success" : "info"}
                />
                {onToggleTheme && (
                  <TouchableOpacity
                    onPress={onToggleTheme}
                    style={{
                      paddingHorizontal: 10,
                      paddingVertical: 6,
                      borderRadius: RADII.pill,
                      borderWidth: 1,
                      borderColor: theme.border,
                      backgroundColor: theme.surface
                    }}
                  >
                    <Text style={{ color: theme.text, fontSize: 11.5, fontWeight: "700" }}>
                      {themeMode === "dark" ? "☀️ Light" : "🌙 Dark"}
                    </Text>
                  </TouchableOpacity>
                )}
              </View>
            </View>

            {/* USER IDENTITY CARD */}
            <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 12 }}>
                <View
                  style={{
                    width: 56,
                    height: 56,
                    borderRadius: 28,
                    backgroundColor: theme.primarySoft,
                    borderWidth: 1,
                    borderColor: theme.borderStrong,
                    alignItems: "center",
                    justifyContent: "center"
                  }}
                >
                  <Text style={{ color: theme.primary, fontSize: 20, fontWeight: "900" }}>{summary.initials}</Text>
                </View>

                <View style={{ flex: 1 }}>
                  <Text style={[TYPOGRAPHY.h2, { color: theme.text }]} numberOfLines={1}>
                    {summary.displayName}
                  </Text>
                  <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary, marginTop: 2 }]} numberOfLines={1}>
                    {summary.email}
                  </Text>
                  <Text style={{ color: theme.primary, fontSize: 12, fontWeight: "700", marginTop: 3 }}>
                    {summary.dietLabel} · {summary.goalLabel}
                  </Text>
                </View>

                {isSignedIn ? (
                  <TouchableOpacity
                    onPress={() => {
                      setErrorMsg("");
                      setSavedBanner("");
                      setSectionView("personal");
                    }}
                    style={{
                      paddingHorizontal: 12,
                      paddingVertical: 8,
                      borderRadius: RADII.md,
                      backgroundColor: theme.primarySoft
                    }}
                  >
                    <Text style={{ color: theme.primary, fontSize: 12.5, fontWeight: "800" }}>✎ Edit</Text>
                  </TouchableOpacity>
                ) : (
                  <TouchableOpacity
                    onPress={onOpenAuth}
                    style={{
                      paddingHorizontal: 12,
                      paddingVertical: 8,
                      borderRadius: RADII.md,
                      backgroundColor: theme.primary
                    }}
                  >
                    <Text style={{ color: theme.primaryText, fontSize: 12.5, fontWeight: "800" }}>Sign In</Text>
                  </TouchableOpacity>
                )}
              </View>

              {isSignedIn && summary.hasMissingOptionalInfo ? (
                <TouchableOpacity
                  onPress={() => setSectionView("health")}
                  style={{
                    marginTop: 12,
                    paddingHorizontal: 10,
                    paddingVertical: 8,
                    borderRadius: RADII.md,
                    backgroundColor: theme.surfaceContainerLow || theme.surfaceMuted,
                    flexDirection: "row",
                    justifyContent: "space-between",
                    alignItems: "center"
                  }}
                >
                  <Text style={{ color: theme.textSecondary, fontSize: 12, flex: 1 }}>
                    Optional profile info unset: {summary.missingFields.join(", ")}
                  </Text>
                  <Text style={{ color: theme.primary, fontSize: 12, fontWeight: "800", marginLeft: 8 }}>Complete ›</Text>
                </TouchableOpacity>
              ) : null}
            </AppCard>

            {/* FOREST HEALTH & GOAL SUMMARY CARD */}
            <AppCard theme={theme} style={{ backgroundColor: theme.heroCard, marginBottom: SPACING.md }}>
              <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                <Text style={[TYPOGRAPHY.micro, { color: "#A7D7BE" }]}>YOUR HEALTH &amp; GOAL SUMMARY</Text>
                <View
                  style={{
                    paddingHorizontal: 9,
                    paddingVertical: 4,
                    borderRadius: RADII.pill,
                    backgroundColor: theme.heroCardSubtle
                  }}
                >
                  <Text style={{ color: "#FFFFFF", fontSize: 11, fontWeight: "700" }}>{summary.activityLabel}</Text>
                </View>
              </View>

              <View style={{ flexDirection: "row", gap: 8, marginTop: SPACING.md }}>
                {[
                  {
                    label: "Weight",
                    value: summary.effectiveWeightKg !== null ? `${summary.effectiveWeightKg} kg` : "—",
                    hint: summary.weightSourceLabel
                  },
                  {
                    label: "BMI (Est.)",
                    value: summary.bmi !== null ? `${summary.bmi}` : "—",
                    hint: summary.bmiCategory || "Add height"
                  },
                  {
                    label: "Calorie Goal",
                    value: `${Math.round(summary.effectiveGoals.calories_kcal)}`,
                    hint: "kcal / day"
                  }
                ].map((tile) => (
                  <View
                    key={tile.label}
                    style={{
                      flex: 1,
                      backgroundColor: theme.heroCardSubtle,
                      borderRadius: RADII.md,
                      padding: 10
                    }}
                  >
                    <Text style={{ color: "#B8D0C2", fontSize: 11 }}>{tile.label}</Text>
                    <Text style={[TABULAR_NUMS, { color: "#FFFFFF", fontSize: 16, fontWeight: "900", marginTop: 2 }]}>
                      {tile.value}
                    </Text>
                    <Text style={{ color: "#9FE3BD", fontSize: 10.5, marginTop: 2 }} numberOfLines={1}>
                      {tile.hint}
                    </Text>
                  </View>
                ))}
              </View>

              <View
                style={{
                  flexDirection: "row",
                  justifyContent: "space-between",
                  flexWrap: "wrap",
                  gap: 6,
                  marginTop: 12
                }}
              >
                <Text style={[TABULAR_NUMS, { color: "#D6EFE1", fontSize: 12, fontWeight: "700" }]}>
                  P {summary.effectiveGoals.protein_g}g · C {summary.effectiveGoals.carbs_g}g · F {summary.effectiveGoals.fat_g}g · Fibre {summary.effectiveGoals.fiber_g}g
                </Text>
                <Text style={[TABULAR_NUMS, { color: "#9FE3BD", fontSize: 12, fontWeight: "700" }]}>
                  Water: {Math.round(summary.effectiveGoals.water_ml)} ml/day
                </Text>
              </View>
            </AppCard>

            {/* HEALTH & NUTRITION NAVIGATION LIST */}
            <AppCard theme={theme} style={{ marginBottom: SPACING.md, paddingVertical: SPACING.xs }}>
              <Text style={[TYPOGRAPHY.title, { color: theme.text, marginBottom: 4, paddingTop: 6 }]}>
                Health &amp; Nutrition
              </Text>

              {[
                {
                  key: "personal",
                  icon: "🪪",
                  title: "Personal Information",
                  subtitle: isSignedIn
                    ? `${user?.full_name || "Name"} · ${summary.sexLabel}${prof.age_years ? ` · Age ${prof.age_years}` : ""}`
                    : "Sign in to manage personal identity & DOB",
                  onPress: () => {
                    setErrorMsg("");
                    setSavedBanner("");
                    setSectionView("personal");
                  }
                },
                {
                  key: "health",
                  icon: "⚖️",
                  title: "Health Information",
                  subtitle: `${summary.heightCm ? `${summary.heightCm} cm` : "Height unset"} · ${summary.effectiveWeightKg !== null ? `${summary.effectiveWeightKg} kg (${summary.weightSourceLabel})` : "Weight unset"} · ${summary.activityLabel}`,
                  onPress: () => {
                    setErrorMsg("");
                    setSavedBanner("");
                    setSectionView("health");
                  }
                },
                {
                  key: "goals",
                  icon: "🎯",
                  title: "Nutrition Goals & Preferences",
                  subtitle: `${Math.round(summary.effectiveGoals.calories_kcal)} kcal · P ${summary.effectiveGoals.protein_g}g · Fibre ${summary.effectiveGoals.fiber_g}g · Water ${Math.round(summary.effectiveGoals.water_ml)} ml`,
                  onPress: () => {
                    if (onOpenNutritionGoals) {
                      onOpenNutritionGoals();
                    } else if (onOpenSettings) {
                      onOpenSettings();
                    }
                  }
                }
              ].map((row, idx) => (
                <TouchableOpacity
                  key={row.key}
                  onPress={row.onPress}
                  style={{
                    flexDirection: "row",
                    alignItems: "center",
                    gap: 12,
                    paddingVertical: 13,
                    borderTopWidth: idx === 0 ? 0 : 1,
                    borderTopColor: theme.border
                  }}
                >
                  <View
                    style={{
                      width: 38,
                      height: 38,
                      borderRadius: RADII.md,
                      backgroundColor: theme.primarySoft,
                      alignItems: "center",
                      justifyContent: "center"
                    }}
                  >
                    <Text style={{ fontSize: 17 }}>{row.icon}</Text>
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={{ color: theme.text, fontSize: 14, fontWeight: "800" }}>{row.title}</Text>
                    <Text style={[TABULAR_NUMS, { color: theme.textSecondary, fontSize: 12, marginTop: 2 }]} numberOfLines={1}>
                      {row.subtitle}
                    </Text>
                  </View>
                  <Text style={{ color: theme.textMuted, fontSize: 20, fontWeight: "700" }}>›</Text>
                </TouchableOpacity>
              ))}
            </AppCard>

            {/* SHORTCUTS & ANALYTICS GRID */}
            <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
              <Text style={[TYPOGRAPHY.title, { color: theme.text, marginBottom: SPACING.sm }]}>
                Analytics &amp; Shortcuts
              </Text>
              <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
                {[
                  onOpenReports && { key: "reports", icon: "📊", label: "Reports & Analytics", onPress: onOpenReports },
                  onOpenWaterWeight && { key: "water", icon: "💧", label: "Water & Weight", onPress: () => onOpenWaterWeight("water") },
                  onOpenDiary && { key: "diary", icon: "🕒", label: "Daily Nutrition", onPress: onOpenDiary },
                  onOpenMyFoods && { key: "favs", icon: "★", label: "Favorites & Custom", onPress: () => onOpenMyFoods("favorites") },
                  onOpenSettings && {
                    key: "settings",
                    renderIcon: () => <SettingsGearIcon size={17} color={theme.text} />,
                    label: "Settings & Privacy",
                    onPress: onOpenSettings
                  }
                ]
                  .filter(Boolean)
                  .map((sc) => (
                    <TouchableOpacity
                      key={sc.key}
                      onPress={sc.onPress}
                      style={{
                        width: "48.5%",
                        flexGrow: 1,
                        minHeight: 48,
                        borderRadius: RADII.md,
                        borderWidth: 1,
                        borderColor: theme.border,
                        backgroundColor: theme.surfaceContainerLow || theme.surfaceMuted,
                        paddingHorizontal: 12,
                        paddingVertical: 10,
                        flexDirection: "row",
                        alignItems: "center",
                        gap: 8
                      }}
                    >
                      {sc.renderIcon ? sc.renderIcon() : <Text style={{ fontSize: 16 }}>{sc.icon}</Text>}
                      <Text style={{ color: theme.text, fontSize: 12.5, fontWeight: "700", flex: 1 }} numberOfLines={1}>
                        {sc.label}
                      </Text>
                    </TouchableOpacity>
                  ))}
              </View>
            </AppCard>

            {/* ACCOUNT SECURITY, DATA PRIVACY & SIGN OUT */}
            {isSignedIn ? (
              <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
                <TouchableOpacity
                  onPress={() => setShowSecurityTools((v) => !v)}
                  style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", paddingVertical: 4 }}
                >
                  <View style={{ flex: 1 }}>
                    <Text style={[TYPOGRAPHY.title, { color: theme.text }]}>Account Security &amp; Data</Text>
                    <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary, marginTop: 2 }]}>
                      Password update, JSON export &amp; permanent deletion
                    </Text>
                  </View>
                  <Text style={{ color: theme.primary, fontSize: 13, fontWeight: "800" }}>
                    {showSecurityTools ? "Hide ▴" : "Manage ▾"}
                  </Text>
                </TouchableOpacity>

                {showSecurityTools && (
                  <View style={{ marginTop: SPACING.md, paddingTop: SPACING.md, borderTopWidth: 1, borderTopColor: theme.border }}>
                    {pwMsg ? (
                      <Text style={{ color: theme.success, fontWeight: "700", fontSize: 13, marginBottom: SPACING.sm }}>{pwMsg}</Text>
                    ) : null}
                    <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>CHANGE PASSWORD</Text>
                    <TextInput
                      style={[inputStyle, { marginBottom: SPACING.sm }]}
                      value={curPw}
                      onChangeText={setCurPw}
                      placeholder="Current password"
                      placeholderTextColor={theme.textMuted}
                      secureTextEntry
                    />
                    <TextInput
                      style={[inputStyle, { marginBottom: SPACING.md }]}
                      value={newPw}
                      onChangeText={setNewPw}
                      placeholder="New password (min 8 chars, letter + number)"
                      placeholderTextColor={theme.textMuted}
                      secureTextEntry
                    />
                    <SecondaryButton theme={theme} label="Update Password" onPress={handlePasswordUpdate} style={{ marginBottom: SPACING.md }} />

                    {onExportAccountData && (
                      <SecondaryButton
                        theme={theme}
                        label={exporting ? "Exporting..." : "Download / View My Data Summary (JSON)"}
                        onPress={async () => {
                          setErrorMsg("");
                          setExporting(true);
                          try {
                            const data = await onExportAccountData();
                            setExportPreview(data);
                          } catch (err) {
                            setErrorMsg(err?.message || "Could not export account data.");
                          } finally {
                            setExporting(false);
                          }
                        }}
                        style={{ marginBottom: SPACING.md }}
                      />
                    )}

                    {exportPreview && (
                      <View style={{ backgroundColor: theme.surfaceMuted, borderRadius: RADII.md, padding: SPACING.md, marginBottom: SPACING.md }}>
                        <Text style={{ color: theme.primary, fontSize: 12.5, fontWeight: "800" }}>
                          Account Data Export Ready ({exportPreview.exported_at?.slice(0, 10)})
                        </Text>
                        <Text style={{ color: theme.textSecondary, fontSize: 12, marginTop: 4, lineHeight: 18 }}>
                          Diary entries: {exportPreview.food_diary_entries?.length || 0} • Water logs: {exportPreview.water_entries?.length || 0} • Weight logs: {exportPreview.weight_entries?.length || 0} • Favorites: {exportPreview.favorite_foods?.length || 0} • Custom foods: {exportPreview.custom_foods?.length || 0}
                        </Text>
                      </View>
                    )}

                    {onDeleteAccount && (
                      <>
                        <TouchableOpacity onPress={() => setShowDeleteFlow((v) => !v)}>
                          <Text style={{ color: theme.danger, fontSize: 13, fontWeight: "800" }}>
                            {showDeleteFlow ? "▾ Cancel Account Deletion" : "▸ Delete My Account & All Stored Data..."}
                          </Text>
                        </TouchableOpacity>
                        {showDeleteFlow && (
                          <View style={{ marginTop: SPACING.sm, paddingTop: SPACING.sm, borderTopWidth: 1, borderTopColor: theme.border }}>
                            <Text style={{ color: theme.danger, fontSize: 12, lineHeight: 17, marginBottom: SPACING.sm }}>
                              Irreversible action: Permanently deletes your account, profile, diary, water, weight, favorites, custom foods, and scan history.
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
                              label={deletingAcc ? "Deleting..." : "Permanently Delete Account"}
                              disabled={deletingAcc}
                              onPress={() => {
                                if (!delPassword || delConfirmText.trim() !== "DELETE MY ACCOUNT") {
                                  setErrorMsg("Enter your password and type 'DELETE MY ACCOUNT' exactly to proceed.");
                                  return;
                                }
                                Alert.alert(
                                  "Confirm Permanent Deletion",
                                  "All your personal data will be erased permanently. This cannot be undone.",
                                  [
                                    { text: "Cancel", style: "cancel" },
                                    {
                                      text: "Delete Forever",
                                      style: "destructive",
                                      onPress: async () => {
                                        setDeletingAcc(true);
                                        try {
                                          await onDeleteAccount(delPassword, delConfirmText.trim());
                                        } catch (err) {
                                          setErrorMsg(err?.message || "Account deletion failed.");
                                        } finally {
                                          setDeletingAcc(false);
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
                    )}
                  </View>
                )}

                <SecondaryButton
                  theme={theme}
                  tone="danger"
                  label="Sign Out"
                  onPress={() => setShowLogoutModal(true)}
                  style={{ marginTop: SPACING.md }}
                />
              </AppCard>
            ) : (
              <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
                <Text style={[TYPOGRAPHY.h2, { color: theme.text }]}>Sign in to sync your profile</Text>
                <Text style={[TYPOGRAPHY.body, { color: theme.textSecondary, marginTop: 4 }]}>
                  Local nutrition tracking, goals, food search, and weight logs work offline right away. Sign in to store personal profile measurements &amp; sync across sessions.
                </Text>
                <PrimaryButton theme={theme} label="Sign In / Create Account" onPress={onOpenAuth} style={{ marginTop: SPACING.md }} />
              </AppCard>
            )}
          </>
        )}

        {/* ========================= SECTION 4B: PERSONAL INFORMATION ========================= */}
        {sectionView === "personal" && (
          <>
            {!isSignedIn ? (
              <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
                <Text style={[TYPOGRAPHY.h2, { color: theme.text }]}>Offline Guest Mode</Text>
                <Text style={[TYPOGRAPHY.body, { color: theme.textSecondary, marginTop: 4 }]}>
                  Personal profile identity fields require a signed-in account. Local daily goals and weight logs remain active on this device.
                </Text>
                <PrimaryButton theme={theme} label="Sign In / Create Account" onPress={onOpenAuth} style={{ marginTop: SPACING.md }} />
              </AppCard>
            ) : (
              <>
                <AppCard theme={theme} style={{ marginBottom: SPACING.md, flexDirection: "row", alignItems: "center", gap: 14 }}>
                  <View
                    style={{
                      width: 60,
                      height: 60,
                      borderRadius: 30,
                      backgroundColor: theme.primarySoft,
                      borderWidth: 1,
                      borderColor: theme.borderStrong,
                      alignItems: "center",
                      justifyContent: "center"
                    }}
                  >
                    <Text style={{ color: theme.primary, fontSize: 22, fontWeight: "900" }}>{summary.initials}</Text>
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={[TYPOGRAPHY.title, { color: theme.text }]}>{fullName.trim() || summary.displayName}</Text>
                    <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary, marginTop: 2 }]}>
                      Default initials avatar shown from your account name
                    </Text>
                  </View>
                </AppCard>

                <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
                  <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>FULL NAME *</Text>
                  <TextInput
                    style={[inputStyle, { marginBottom: SPACING.md }]}
                    value={fullName}
                    onChangeText={setFullName}
                    placeholder="Your full name"
                    placeholderTextColor={theme.textMuted}
                  />

                  <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>ACCOUNT EMAIL</Text>
                  <View
                    style={{
                      backgroundColor: theme.surfaceMuted,
                      borderWidth: 1,
                      borderColor: theme.border,
                      borderRadius: RADII.md,
                      paddingHorizontal: SPACING.md,
                      paddingVertical: 11,
                      marginBottom: SPACING.md
                    }}
                  >
                    <Text style={{ color: theme.textSecondary, fontSize: 14 }}>{user?.email || "Not available"}</Text>
                  </View>

                  <View style={{ flexDirection: "row", gap: 10, marginBottom: SPACING.md }}>
                    <View style={{ flex: 1 }}>
                      <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>AGE (YRS)</Text>
                      <TextInput
                        style={[inputStyle, TABULAR_NUMS]}
                        value={age}
                        onChangeText={setAge}
                        keyboardType="number-pad"
                        placeholder="e.g. 28"
                        placeholderTextColor={theme.textMuted}
                      />
                    </View>
                    <View style={{ flex: 1 }}>
                      <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>DOB (YYYY-MM-DD)</Text>
                      <TextInput
                        style={[inputStyle, TABULAR_NUMS]}
                        value={dob}
                        onChangeText={setDob}
                        placeholder="e.g. 1998-05-14"
                        placeholderTextColor={theme.textMuted}
                      />
                    </View>
                  </View>

                  <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 6 }]}>GENDER (OPTIONAL)</Text>
                  {renderPills(SEXES, sex, setSex)}

                  <View style={{ flexDirection: "row", gap: 8, marginTop: 4 }}>
                    <SecondaryButton
                      theme={theme}
                      label="Cancel"
                      onPress={() => {
                        setErrorMsg("");
                        setSectionView("overview");
                      }}
                      style={{ flex: 1 }}
                    />
                    <PrimaryButton
                      theme={theme}
                      label="Save Changes"
                      loading={saving}
                      onPress={handleSavePersonal}
                      style={{ flex: 1 }}
                    />
                  </View>
                </AppCard>
              </>
            )}
          </>
        )}

        {/* ========================= SECTION 4C: HEALTH INFORMATION & GOALS CONNECTION ========================= */}
        {sectionView === "health" && (
          <>
            {/* DISTINGUISHED CALCULATED ESTIMATE VS USER TARGETS HERO */}
            <AppCard theme={theme} style={{ backgroundColor: theme.heroCard, marginBottom: SPACING.md }}>
              <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
                <Text style={[TYPOGRAPHY.micro, { color: "#A7D7BE" }]}>CALCULATED ESTIMATES VS SAVED GOALS</Text>
                <StatusBadge theme={theme} label="Estimate Only" tone="warning" />
              </View>
              <View style={{ flexDirection: "row", gap: 14, marginTop: SPACING.md }}>
                <View style={{ flex: 1, backgroundColor: theme.heroCardSubtle, borderRadius: RADII.md, padding: 10 }}>
                  <Text style={{ color: "#B8D0C2", fontSize: 11.5 }}>Calculated BMI</Text>
                  <Text style={[TABULAR_NUMS, { color: "#FFFFFF", fontSize: 22, fontWeight: "900", marginTop: 2 }]}>
                    {liveMetrics.bmi !== null ? liveMetrics.bmi : "—"}
                  </Text>
                  <Text style={{ color: "#9FE3BD", fontSize: 11 }}>{liveMetrics.bmi_category || "Add height & weight"}</Text>
                </View>
                <View style={{ flex: 1, backgroundColor: theme.heroCardSubtle, borderRadius: RADII.md, padding: 10 }}>
                  <Text style={{ color: "#B8D0C2", fontSize: 11.5 }}>Saved Calorie Goal</Text>
                  <Text style={[TABULAR_NUMS, { color: "#FFFFFF", fontSize: 22, fontWeight: "900", marginTop: 2 }]}>
                    {Math.round(effectiveGoals.calories_kcal)} kcal
                  </Text>
                  <Text style={{ color: "#9FE3BD", fontSize: 11 }}>
                    {liveMetrics.estimated_daily_calories
                      ? `Calculated TDEE: ${liveMetrics.estimated_daily_calories} kcal`
                      : "User / default target"}
                  </Text>
                </View>
              </View>
            </AppCard>

            {isSignedIn ? (
              <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
                <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: SPACING.sm }}>
                  <Text style={[TYPOGRAPHY.title, { color: theme.text }]}>Body Measurements (User-Entered)</Text>
                  {onOpenWaterWeight && (
                    <TouchableOpacity onPress={() => onOpenWaterWeight("weight")}>
                      <Text style={{ color: theme.primary, fontSize: 12, fontWeight: "800" }}>Weight Log →</Text>
                    </TouchableOpacity>
                  )}
                </View>

                <View style={{ flexDirection: "row", gap: 10, marginBottom: SPACING.md }}>
                  <View style={{ flex: 1 }}>
                    <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>HEIGHT (CM)</Text>
                    <TextInput
                      style={[inputStyle, TABULAR_NUMS]}
                      value={heightCm}
                      onChangeText={setHeightCm}
                      keyboardType="decimal-pad"
                      placeholder="172"
                      placeholderTextColor={theme.textMuted}
                    />
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>WEIGHT (KG)</Text>
                    <TextInput
                      style={[inputStyle, TABULAR_NUMS]}
                      value={weightKg}
                      onChangeText={setWeightKg}
                      keyboardType="decimal-pad"
                      placeholder="68"
                      placeholderTextColor={theme.textMuted}
                    />
                  </View>
                </View>

                {latestWeightEntry?.weight_kg !== undefined && latestWeightEntry?.weight_kg !== null ? (
                  <Text style={{ color: theme.textSecondary, fontSize: 12, marginBottom: SPACING.md }}>
                    Latest weight tracker log: {latestWeightEntry.weight_kg} kg ({latestWeightEntry.recorded_date})
                  </Text>
                ) : null}

                <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 6 }]}>ACTIVITY LEVEL</Text>
                <View style={{ gap: 6, marginBottom: SPACING.md }}>
                  {ACTIVITIES.map((act) => {
                    const active = activityLevel === act.key;
                    return (
                      <TouchableOpacity
                        key={act.key}
                        onPress={() => setActivityLevel(act.key)}
                        style={{
                          borderRadius: RADII.md,
                          borderWidth: active ? 2 : 1,
                          borderColor: active ? theme.primary : theme.border,
                          backgroundColor: active ? theme.primarySoft : theme.surfaceContainerLow || theme.surfaceMuted,
                          paddingHorizontal: 12,
                          paddingVertical: 10,
                          flexDirection: "row",
                          alignItems: "center",
                          justifyContent: "space-between",
                          gap: 8
                        }}
                      >
                        <View style={{ flex: 1 }}>
                          <Text style={{ color: active ? theme.primary : theme.text, fontSize: 13.5, fontWeight: "800" }}>
                            {act.label}
                          </Text>
                          <Text style={{ color: theme.textSecondary, fontSize: 11.5, marginTop: 1 }}>{act.desc}</Text>
                        </View>
                        <Text style={{ color: active ? theme.primary : theme.textMuted, fontSize: 16, fontWeight: "800" }}>
                          {active ? "✓" : "○"}
                        </Text>
                      </TouchableOpacity>
                    );
                  })}
                </View>

                <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 6 }]}>DIETARY PREFERENCE</Text>
                {renderPills(PREFS, dietPref, setDietPref)}

                <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 6 }]}>LIFESTYLE GOAL</Text>
                {renderPills(GOALS, fitnessGoal, setFitnessGoal)}

                <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>DIETARY RESTRICTIONS</Text>
                <TextInput
                  style={[inputStyle, { marginBottom: SPACING.md }]}
                  value={restrictions}
                  onChangeText={setRestrictions}
                  placeholder="e.g. Low sodium, Jain"
                  placeholderTextColor={theme.textMuted}
                />

                <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>ALLERGIES</Text>
                <TextInput
                  style={[inputStyle, { marginBottom: SPACING.md }]}
                  value={allergies}
                  onChangeText={setAllergies}
                  placeholder="e.g. Peanuts, Lactose"
                  placeholderTextColor={theme.textMuted}
                />

                <PrimaryButton
                  theme={theme}
                  label="Save Health Information"
                  loading={saving}
                  onPress={() => handleSaveHealthInfo(null)}
                  style={{ marginBottom: SPACING.sm }}
                />

                {liveMetrics.estimated_daily_calories ? (
                  <SecondaryButton
                    theme={theme}
                    label={`Apply Calculated Estimate (${liveMetrics.estimated_daily_calories} kcal) to Goals`}
                    loading={saving}
                    onPress={handleApplyCalculatedSuggestions}
                  />
                ) : null}
              </AppCard>
            ) : null}

            {/* CONNECTED NUTRITION GOALS SUMMARY CARD (NO DUPLICATION OF SETTINGS -> NUTRITION GOALS) */}
            <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
              <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                <Text style={[TYPOGRAPHY.title, { color: theme.text }]}>Active Nutrition Goals</Text>
                <StatusBadge theme={theme} label="User Goals" tone="success" />
              </View>
              <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary, marginBottom: SPACING.sm }]}>
                Managed in Settings → Nutrition Preferences. User-saved goals are never overwritten automatically.
              </Text>
              <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8, marginBottom: SPACING.md }}>
                {[
                  { label: "Calories", value: `${Math.round(effectiveGoals.calories_kcal)} kcal`, dot: theme.primary },
                  { label: "Protein", value: `${effectiveGoals.protein_g} g`, dot: theme.proteinColor },
                  { label: "Carbs", value: `${effectiveGoals.carbs_g} g`, dot: theme.carbsColor },
                  { label: "Fat", value: `${effectiveGoals.fat_g} g`, dot: theme.fatColor },
                  { label: "Fibre", value: `${effectiveGoals.fiber_g} g`, dot: theme.fiberColor },
                  { label: "Water", value: `${Math.round(effectiveGoals.water_ml)} ml`, dot: theme.waterColor }
                ].map((g) => (
                  <View
                    key={g.label}
                    style={{
                      width: "48.5%",
                      flexGrow: 1,
                      backgroundColor: theme.surfaceContainerLow || theme.surfaceMuted,
                      borderRadius: RADII.md,
                      padding: 10
                    }}
                  >
                    <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
                      <View style={{ width: 7, height: 7, borderRadius: 4, backgroundColor: g.dot }} />
                      <Text style={{ color: theme.textSecondary, fontSize: 11.5 }}>{g.label}</Text>
                    </View>
                    <Text style={[TABULAR_NUMS, { color: theme.text, fontSize: 15, fontWeight: "800", marginTop: 2 }]}>
                      {g.value}
                    </Text>
                  </View>
                ))}
              </View>
              <SecondaryButton
                theme={theme}
                label="Edit Goals in Nutrition Preferences →"
                onPress={() => {
                  if (onOpenNutritionGoals) {
                    onOpenNutritionGoals();
                  } else if (onOpenSettings) {
                    onOpenSettings();
                  }
                }}
              />
            </AppCard>
          </>
        )}

        <DisclaimerNote theme={theme} text={liveMetrics.disclaimer} />
      </ScrollView>

      {renderBottomNav()}

      <ConfirmActionModal
        visible={showLogoutModal}
        theme={theme}
        title="Sign Out of NutriScan?"
        message="You will be signed out of this account on this device. Local offline tracking data remains intact."
        confirmLabel="Sign Out"
        cancelLabel="Stay Signed In"
        danger
        loading={loggingOut}
        onCancel={() => setShowLogoutModal(false)}
        onConfirm={async () => {
          setLoggingOut(true);
          try {
            if (onLogout) await onLogout();
          } finally {
            setLoggingOut(false);
            setShowLogoutModal(false);
          }
        }}
      />
    </SafeAreaView>
  );
}
