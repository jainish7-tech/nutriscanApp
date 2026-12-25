import React, { useState } from "react";
import { ScrollView, StatusBar, Text, TextInput, TouchableOpacity, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { buildInputStyle, RADII, SPACING, TABULAR_NUMS, TYPOGRAPHY } from "../theme/designSystem.js";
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
import {
  DEFAULT_NUTRITION_GOALS,
  validateNutritionGoals
} from "../utils/nutritionCalculator.js";

const DIET_PREFS = [
  { key: "none", label: "No Restriction" },
  { key: "vegetarian", label: "Vegetarian" },
  { key: "eggetarian", label: "Eggetarian" },
  { key: "non_vegetarian", label: "Non-Veg" },
  { key: "vegan", label: "Vegan" }
];

const FITNESS_GOALS = [
  { key: "lose", label: "Weight Loss" },
  { key: "maintain", label: "Maintain" },
  { key: "gain", label: "Gain Weight" },
  { key: "general_health", label: "General Health" }
];

export default function NutritionPreferencesScreen({
  theme,
  userSession = null,
  savedGoals = DEFAULT_NUTRITION_GOALS,
  onSaveGoals,
  onSaveProfile,
  onOpenHealthProfile,
  backLabel = "← Settings",
  onBack
}) {
  const prof = userSession?.user?.profile || {};
  const initGoals = savedGoals || DEFAULT_NUTRITION_GOALS;

  const [dietPref, setDietPref] = useState(prof.dietary_preference || "none");
  const [fitnessGoal, setFitnessGoal] = useState(prof.fitness_goal || "maintain");
  const [caloriesText, setCaloriesText] = useState(String(Math.round(initGoals.calories_kcal ?? 2000)));
  const [proteinText, setProteinText] = useState(String(initGoals.protein_g ?? 100));
  const [carbsText, setCarbsText] = useState(String(initGoals.carbs_g ?? 250));
  const [fatText, setFatText] = useState(String(initGoals.fat_g ?? 65));
  const [fiberText, setFiberText] = useState(String(initGoals.fiber_g ?? 30));
  const [waterText, setWaterText] = useState(String(Math.round(initGoals.water_ml ?? 2000)));
  const [restrictions, setRestrictions] = useState(prof.dietary_restrictions || "");
  const [allergies, setAllergies] = useState(prof.allergies || "");

  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [successMsg, setSuccessMsg] = useState("");
  const inputStyle = buildInputStyle(theme);

  const handleSave = async () => {
    setErrorMsg("");
    setSuccessMsg("");
    const check = validateNutritionGoals({
      calories_kcal: caloriesText,
      protein_g: proteinText,
      carbs_g: carbsText,
      fat_g: fatText,
      fiber_g: fiberText,
      water_ml: waterText
    });
    if (!check.valid) {
      setErrorMsg(check.error);
      return;
    }
    setSaving(true);
    try {
      if (onSaveProfile && userSession?.access_token) {
        await onSaveProfile({
          dietary_preference: dietPref,
          fitness_goal: fitnessGoal,
          daily_calorie_goal: check.goals.calories_kcal,
          protein_goal_g: check.goals.protein_g,
          carbs_goal_g: check.goals.carbs_g,
          fat_goal_g: check.goals.fat_g,
          fiber_goal_g: check.goals.fiber_g,
          daily_water_goal_ml: check.goals.water_ml,
          dietary_restrictions: restrictions.trim(),
          allergies: allergies.trim()
        });
      } else if (onSaveGoals) {
        await onSaveGoals(check.goals);
      }
      setSuccessMsg(
        `Saved targets: ${check.goals.calories_kcal} kcal, P ${check.goals.protein_g}g, C ${check.goals.carbs_g}g, F ${check.goals.fat_g}g, Fibre ${check.goals.fiber_g}g, Water ${check.goals.water_ml}ml.`
      );
    } catch (err) {
      setErrorMsg(err?.message || "Could not save nutrition preferences.");
    } finally {
      setSaving(false);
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

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: theme.bg }}>
      <StatusBar backgroundColor={theme.bg} barStyle={theme.statusBarStyle} />
      <TopNavBar
        theme={theme}
        title="Nutrition Preferences"
        leftLabel={backLabel}
        onLeft={onBack}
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
        {/* CONFIRMED DAILY TARGETS ANCHOR CARD */}
        <AppCard theme={theme} style={{ backgroundColor: theme.heroCard, marginBottom: SPACING.md }}>
          <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
            <Text style={[TYPOGRAPHY.micro, { color: "#A7D7BE" }]}>CONFIRMED DAILY TARGETS</Text>
            <StatusBadge theme={theme} label="User-Defined" tone="success" />
          </View>
          <Text style={[TABULAR_NUMS, { color: "#FFFFFF", fontSize: 28, fontWeight: "900", marginTop: 6 }]}>
            {Math.round(Number(caloriesText) || initGoals.calories_kcal || 2000)}{" "}
            <Text style={{ color: "#B8D0C2", fontSize: 14, fontWeight: "700" }}>kcal / day</Text>
          </Text>
          <Text style={[TABULAR_NUMS, { color: "#D6EFE1", fontSize: 12, fontWeight: "700", marginTop: 6 }]}>
            Protein {proteinText || initGoals.protein_g} g · Carbs {carbsText || initGoals.carbs_g} g · Fat{" "}
            {fatText || initGoals.fat_g} g · Fibre {fiberText || initGoals.fiber_g} g · Water{" "}
            {waterText || initGoals.water_ml} ml
          </Text>
        </AppCard>

        <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
          <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: SPACING.sm }}>
            <Text style={[TYPOGRAPHY.h2, { color: theme.text }]}>Daily Reference Targets</Text>
            <StatusBadge
              theme={theme}
              label={userSession ? "Sync + Local" : "Offline Local"}
              tone={userSession ? "success" : "info"}
            />
          </View>
          <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary, marginBottom: SPACING.md }]}>
            Updates Home, Dashboard, Daily Nutrition, and Hydration progress immediately. Your dietary fibre goal is preserved locally alongside backend goals.
          </Text>

          <ErrorBanner theme={theme} message={errorMsg} />
          <SuccessBanner theme={theme} message={successMsg} />

          <View style={{ flexDirection: "row", gap: 8, marginBottom: SPACING.sm }}>
            <View style={{ flex: 1 }}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 5, marginBottom: 4 }}>
                <View style={{ width: 7, height: 7, borderRadius: 4, backgroundColor: theme.primary }} />
                <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted }]}>CALORIES (KCAL)</Text>
              </View>
              <TextInput
                style={[inputStyle, TABULAR_NUMS]}
                value={caloriesText}
                onChangeText={setCaloriesText}
                keyboardType="number-pad"
                placeholder="2000"
                placeholderTextColor={theme.textMuted}
              />
            </View>
            <View style={{ flex: 1 }}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 5, marginBottom: 4 }}>
                <View style={{ width: 7, height: 7, borderRadius: 4, backgroundColor: theme.waterColor }} />
                <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted }]}>WATER (ML)</Text>
              </View>
              <TextInput
                style={[inputStyle, TABULAR_NUMS]}
                value={waterText}
                onChangeText={setWaterText}
                keyboardType="number-pad"
                placeholder="2000"
                placeholderTextColor={theme.textMuted}
              />
            </View>
          </View>

          <View style={{ flexDirection: "row", gap: 8, marginBottom: SPACING.sm }}>
            <View style={{ flex: 1 }}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 5, marginBottom: 4 }}>
                <View style={{ width: 7, height: 7, borderRadius: 4, backgroundColor: theme.proteinColor }} />
                <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted }]}>PROTEIN (G)</Text>
              </View>
              <TextInput style={[inputStyle, TABULAR_NUMS]} value={proteinText} onChangeText={setProteinText} keyboardType="decimal-pad" />
            </View>
            <View style={{ flex: 1 }}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 5, marginBottom: 4 }}>
                <View style={{ width: 7, height: 7, borderRadius: 4, backgroundColor: theme.carbsColor }} />
                <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted }]}>CARBS (G)</Text>
              </View>
              <TextInput style={[inputStyle, TABULAR_NUMS]} value={carbsText} onChangeText={setCarbsText} keyboardType="decimal-pad" />
            </View>
          </View>

          <View style={{ flexDirection: "row", gap: 8, marginBottom: SPACING.md }}>
            <View style={{ flex: 1 }}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 5, marginBottom: 4 }}>
                <View style={{ width: 7, height: 7, borderRadius: 4, backgroundColor: theme.fatColor }} />
                <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted }]}>FAT (G)</Text>
              </View>
              <TextInput style={[inputStyle, TABULAR_NUMS]} value={fatText} onChangeText={setFatText} keyboardType="decimal-pad" />
            </View>
            <View style={{ flex: 1 }}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 5, marginBottom: 4 }}>
                <View style={{ width: 7, height: 7, borderRadius: 4, backgroundColor: theme.fiberColor }} />
                <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted }]}>FIBRE (G)</Text>
              </View>
              <TextInput style={[inputStyle, TABULAR_NUMS]} value={fiberText} onChangeText={setFiberText} keyboardType="decimal-pad" />
            </View>
          </View>

          {userSession && (
            <>
              <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 6 }]}>DIETARY PREFERENCE</Text>
              {renderPills(DIET_PREFS, dietPref, setDietPref)}

              <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 6 }]}>FITNESS GOAL</Text>
              {renderPills(FITNESS_GOALS, fitnessGoal, setFitnessGoal)}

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
            </>
          )}

          <PrimaryButton theme={theme} label="Save Nutrition Preferences" loading={saving} onPress={handleSave} />
          {onOpenHealthProfile && (
            <SecondaryButton
              theme={theme}
              label="Open Full Measurements & BMI Estimator"
              onPress={onOpenHealthProfile}
              style={{ marginTop: SPACING.sm }}
            />
          )}
        </AppCard>

        <DisclaimerNote
          theme={theme}
          text="Targets provide general reference progress tracking only and are not medical or clinical prescriptions."
        />
      </ScrollView>
    </SafeAreaView>
  );
}
