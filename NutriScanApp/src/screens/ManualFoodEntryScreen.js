import React, { useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  Image,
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
import * as ImagePicker from "expo-image-picker";
import { getUnifiedOfflineFoodsCount, searchIndianFoods } from "../services/indianFoodService.js";
import { formatNutritionStatusLabel, searchLocalIndianFoods } from "../utils/indianFoodSearch.js";
import { formatNutritionValue } from "../utils/productHelpers.js";
import {
  MEAL_TYPES,
  SERVING_UNITS,
  buildCustomFoodDiaryPayload,
  buildCustomFoodLibraryPayload,
  buildFavoriteKeyForCandidate,
  buildSelectedFoodDiaryPayload,
  calculateCustomNutrition,
  calculateScaledNutrition,
  currentTimeHm,
  generateClientRequestId,
  inferGramEquivalent,
  isDuplicateFavorite,
  mapCustomFoodToSearchRecord,
  todayIsoDate,
  validateManualFoodInput
} from "../utils/nutritionCalculator.js";
import { RADII, SPACING, TABULAR_NUMS, TYPOGRAPHY } from "../theme/designSystem.js";
import { buildSelectedServingSummary } from "../utils/group3UiHelpers.js";
import {
  AppCard,
  DisclaimerNote,
  ErrorBanner,
  PrimaryButton,
  SecondaryButton,
  StatusBadge,
  TopNavBar
} from "../components/UiPrimitives.js";

function parseOptionalMetric(txt) {
  const s = String(txt ?? "").trim();
  if (!s) return null;
  const n = Number(s);
  if (!Number.isFinite(n) || n < 0) return Number.NaN;
  return n;
}

export default function ManualFoodEntryScreen({
  theme,
  userSession,
  initialFood = null,
  initialTab = null,
  initialCustomDraft = null,
  customFoods = [],
  favoriteFoods = [],
  foodImageMap = {},
  onDraftChange,
  onBack,
  backLabel = "← Home",
  onRequireAuth,
  onSaveDiaryEntry,
  onSaveCustomFood,
  onToggleFavorite,
  onSaveFoodImage,
  onOpenSavedCustomFoods
}) {
  const draft = initialCustomDraft || {};
  const resolvedDefaultTab =
    initialTab || (initialFood ? "selected" : "manual");

  const [tab, setTab] = useState(resolvedDefaultTab); // search | manual | custom | selected
  const [query, setQuery] = useState("");
  const [searching, setSearching] = useState(false);
  const [searchResults, setSearchResults] = useState([]);
  const [searchSource, setSearchSource] = useState("offline");
  const [hasSearched, setHasSearched] = useState(false);

  const [selectedFood, setSelectedFood] = useState(initialFood);
  const [mealType, setMealType] = useState(draft.mealType || "lunch");
  const [consumedDate, setConsumedDate] = useState(draft.consumedDate || todayIsoDate());
  const [consumedTime, setConsumedTime] = useState(draft.consumedTime || currentTimeHm());
  const [qtyText, setQtyText] = useState(
    draft.qtyText ?? (initialFood?.basis === "per_100ml" ? "100" : "100")
  );
  const [unit, setUnit] = useState(
    draft.unit || (initialFood?.basis === "per_100ml" ? "ml" : "g")
  );
  const [customGramsMode, setCustomGramsMode] = useState(Boolean(draft.customGramsMode));
  const [customGramsText, setCustomGramsText] = useState(draft.customGramsText ?? "");
  const [notes, setNotes] = useState(draft.notes || "");

  // Custom / Manual food fields
  const [customKind, setCustomKind] = useState(draft.customKind || "food");
  const [entryMode, setEntryMode] = useState(draft.entryMode || "per_100");
  const [customName, setCustomName] = useState(draft.customName || "");
  const [customBrand, setCustomBrand] = useState(draft.customBrand || "");
  const [customBarcode, setCustomBarcode] = useState(draft.customBarcode || "");
  const [customCategory, setCustomCategory] = useState(draft.customCategory || "");
  const [customKcal, setCustomKcal] = useState(draft.customKcal ?? "");
  const [customProtein, setCustomProtein] = useState(draft.customProtein ?? "");
  const [customCarbs, setCustomCarbs] = useState(draft.customCarbs ?? "");
  const [customFat, setCustomFat] = useState(draft.customFat ?? "");
  const [customFiber, setCustomFiber] = useState(draft.customFiber ?? "");
  const [customSugars, setCustomSugars] = useState(draft.customSugars ?? "");
  const [customSatFat, setCustomSatFat] = useState(draft.customSatFat ?? "");
  const [customSodium, setCustomSodium] = useState(draft.customSodium ?? "");
  const [customImageUri, setCustomImageUri] = useState(draft.customImageUri || "");
  const [showMoreNutrients, setShowMoreNutrients] = useState(
    Boolean(draft.customSatFat)
  );
  const [saveToLibrary, setSaveToLibrary] = useState(
    draft.saveToLibrary ?? (resolvedDefaultTab === "custom")
  );
  const [saveAsFavorite, setSaveAsFavorite] = useState(Boolean(draft.saveAsFavorite));

  const [errorMsg, setErrorMsg] = useState("");
  const [submitting, setSubmitting] = useState(false);

  // Synchronous ref prevents accidental double-submission before state disables button
  const submitLockRef = useRef(false);
  const clientReqIdRef = useRef(draft.clientRequestId || generateClientRequestId("manual"));

  // Sync draft upward so auth redirect preserves the user's in-progress manual entry
  useEffect(() => {
    if (!onDraftChange) return;
    onDraftChange({
      tab,
      customKind,
      entryMode,
      customName,
      customBrand,
      customBarcode,
      customCategory,
      customKcal,
      customProtein,
      customCarbs,
      customFat,
      customFiber,
      customSugars,
      customSatFat,
      customSodium,
      customImageUri,
      mealType,
      consumedDate,
      consumedTime,
      qtyText,
      unit,
      customGramsMode,
      customGramsText,
      saveToLibrary,
      saveAsFavorite,
      notes,
      clientRequestId: clientReqIdRef.current
    });
  }, [
    tab,
    customKind,
    entryMode,
    customName,
    customBrand,
    customBarcode,
    customCategory,
    customKcal,
    customProtein,
    customCarbs,
    customFat,
    customFiber,
    customSugars,
    customSatFat,
    customSodium,
    customImageUri,
    mealType,
    consumedDate,
    consumedTime,
    qtyText,
    unit,
    customGramsMode,
    customGramsText,
    saveToLibrary,
    saveAsFavorite,
    notes
  ]);

  const runSearch = async (textVal) => {
    setSearching(true);
    setHasSearched(true);
    setErrorMsg("");
    try {
      const [res, customMatches] = await Promise.all([
        searchIndianFoods({ q: textVal, limit: 25 }),
        Promise.resolve(
          searchLocalIndianFoods(
            (Array.isArray(customFoods) ? customFoods : []).map(mapCustomFoodToSearchRecord).filter(Boolean),
            { q: textVal, dedupe: false, limit: 10 }
          )
        )
      ]);
      const seen = new Set();
      const combined = [];
      for (const c of customMatches.results || []) {
        if (c?.id && !seen.has(c.id)) {
          seen.add(c.id);
          combined.push(c);
        }
      }
      for (const r of res.results || []) {
        if (r?.id && !seen.has(r.id)) {
          seen.add(r.id);
          combined.push(r);
        }
      }
      setSearchResults(combined);
      setSearchSource(res.source || "offline");
    } catch {
      setErrorMsg("Search failed. Please try another food name or add manually.");
    } finally {
      setSearching(false);
    }
  };

  const handlePickOptionalImage = async () => {
    try {
      const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
      if (!perm?.granted) {
        setErrorMsg("Media library permission was declined (food photo is optional).");
        return;
      }
      const picked = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: ["images"],
        allowsEditing: false,
        quality: 0.7
      });
      if (!picked?.canceled && picked?.assets?.[0]?.uri) {
        setCustomImageUri(picked.assets[0].uri);
      }
    } catch {
      setErrorMsg("Could not select food image (optional).");
    }
  };

  const qtyNum = Number(qtyText);
  const validQty = Number.isFinite(qtyNum) && qtyNum > 0;
  const customGramsNum = customGramsText.trim() ? Number(customGramsText) : null;
  const effectiveCustomGrams =
    customGramsMode && customGramsNum !== null && Number.isFinite(customGramsNum) && customGramsNum > 0
      ? customGramsNum
      : null;

  const isManualOrCustomTab = tab === "manual" || tab === "custom";
  const effectiveWeightForCustom = customGramsMode
    ? (effectiveCustomGrams || 0)
    : (inferGramEquivalent(qtyNum, unit, null) || 0);

  const scaled = selectedFood && validQty
    ? calculateScaledNutrition(selectedFood, customGramsMode ? 1 : qtyNum, customGramsMode ? "g" : unit, effectiveCustomGrams)
    : null;

  const parsedCustomRaw = {
    calories_kcal: parseOptionalMetric(customKcal),
    protein_g: parseOptionalMetric(customProtein),
    carbs_g: parseOptionalMetric(customCarbs),
    fat_g: parseOptionalMetric(customFat),
    fiber_g: parseOptionalMetric(customFiber),
    sugars_g: parseOptionalMetric(customSugars),
    sat_fat_g: parseOptionalMetric(customSatFat),
    sodium_mg: parseOptionalMetric(customSodium)
  };
  const hasInvalidCustomNumber = Object.values(parsedCustomRaw).some((v) => Number.isNaN(v));
  const scaledCustomPreview =
    !hasInvalidCustomNumber && (customGramsMode ? Boolean(effectiveCustomGrams) : validQty)
      ? calculateCustomNutrition(
          parsedCustomRaw,
          entryMode,
          customGramsMode ? 1 : qtyNum,
          customGramsMode ? "g" : unit,
          effectiveCustomGrams
        )
      : null;

  const handleSaveSelected = async () => {
    if (submitLockRef.current) return;
    setErrorMsg("");
    if (!selectedFood) {
      setErrorMsg("Select a food first.");
      return;
    }
    if (customGramsMode) {
      if (!effectiveCustomGrams) {
        setErrorMsg("Custom serving weight must be greater than 0 grams.");
        return;
      }
    } else if (!validQty) {
      setErrorMsg("Please enter a valid positive quantity.");
      return;
    }

    submitLockRef.current = true;
    setSubmitting(true);
    try {
      const diaryPayload = buildSelectedFoodDiaryPayload({
        selectedFood,
        mealType,
        consumedDate,
        consumedTime,
        quantityValue: customGramsMode ? effectiveCustomGrams : qtyNum,
        quantityUnit: customGramsMode ? "g" : unit,
        customServingGrams: customGramsMode ? effectiveCustomGrams : null,
        notes,
        clientRequestId: clientReqIdRef.current
      });
      await onSaveDiaryEntry(diaryPayload);
    } catch (err) {
      setErrorMsg(err?.message || "Could not save food entry.");
    } finally {
      submitLockRef.current = false;
      setSubmitting(false);
    }
  };

  const handleSaveCustom = async () => {
    if (submitLockRef.current) return;
    setErrorMsg("");

    const validation = validateManualFoodInput({
      foodName: customName,
      calories: customKcal,
      protein: customProtein,
      carbs: customCarbs,
      fat: customFat,
      fiber: customFiber,
      sugars: customSugars,
      satFat: customSatFat,
      sodium: customSodium,
      servingWeightGrams: effectiveWeightForCustom,
      requireCoreMacros: true
    });
    if (!validation.valid) {
      setErrorMsg(validation.error);
      return;
    }

    const finalQty = customGramsMode ? effectiveCustomGrams : qtyNum;
    const finalUnit = customGramsMode ? "g" : unit;
    const shouldSaveToLibrary = tab === "custom" || saveToLibrary;

    submitLockRef.current = true;
    setSubmitting(true);
    try {
      if (shouldSaveToLibrary && onSaveCustomFood) {
        const libPayload = buildCustomFoodLibraryPayload({
          customKind,
          entryMode,
          customName,
          customBrand,
          customCategory,
          customBarcode,
          parsedCustomRaw: validation.parsed,
          quantityValue: finalQty,
          quantityUnit: finalUnit,
          notes,
          clientRequestId: `${clientReqIdRef.current}-lib`
        });
        await onSaveCustomFood(libPayload);
        if (customImageUri && onSaveFoodImage) {
          await onSaveFoodImage(`custom_food:${customName.trim().toLowerCase()}|${customBrand.trim().toLowerCase()}`, customImageUri);
        }
      }

      const diaryPayload = buildCustomFoodDiaryPayload({
        customKind,
        entryMode,
        customName,
        customBrand,
        customCategory,
        customBarcode,
        parsedCustomRaw: validation.parsed,
        mealType,
        consumedDate,
        consumedTime,
        quantityValue: finalQty,
        quantityUnit: finalUnit,
        notes,
        clientRequestId: clientReqIdRef.current
      });

      if (saveAsFavorite && onToggleFavorite) {
        const favCandidate = {
          food_key: `custom_food:${customName.trim().toLowerCase()}|${customBrand.trim().toLowerCase()}`,
          source_type: "custom_food",
          food_name: customName.trim(),
          brand_or_region: customBrand.trim() || "User-Entered",
          food_category: diaryPayload.food_category,
          barcode: customBarcode.trim(),
          basis: entryMode === "per_100" ? (finalUnit === "ml" ? "per_100ml" : "per_100g") : "per_serving",
          serving_quantity: finalQty,
          serving_unit: finalUnit,
          calories_kcal: validation.parsed.calories_kcal,
          protein_g: validation.parsed.protein_g,
          carbs_g: validation.parsed.carbs_g,
          fat_g: validation.parsed.fat_g,
          fiber_g: validation.parsed.fiber_g,
          sugars_g: validation.parsed.sugars_g,
          sat_fat_g: validation.parsed.sat_fat_g,
          sodium_mg: validation.parsed.sodium_mg,
          nutrition_source_type: "user_entered_estimate"
        };
        if (!isDuplicateFavorite(favoriteFoods, favCandidate)) {
          await onToggleFavorite(favCandidate, false, null);
        }
      }

      await onSaveDiaryEntry(diaryPayload);
    } catch (err) {
      setErrorMsg(err?.message || "Could not save food entry.");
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
    paddingVertical: 10,
    color: theme.text,
    fontSize: 14.5
  };

  const stickyCtaLabel =
    tab === "selected"
      ? "Add to Daily Nutrition"
      : tab === "custom"
      ? "Save Custom Food to Daily Nutrition"
      : customKind === "packaged_product"
      ? "Save Packaged Product"
      : "Save Food to Daily Nutrition";

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: theme.bg }}>
      <StatusBar backgroundColor={theme.bg} barStyle={theme.statusBarStyle} />
      <TopNavBar
        theme={theme}
        title="Add Food Entry"
        leftLabel={backLabel || "← Home"}
        onLeft={onBack}
        rightLabel={tab === "search" ? "+ Manual" : "Search DB"}
        onRight={() => {
          setErrorMsg("");
          setTab(tab === "search" ? "manual" : "search");
        }}
      />

      <KeyboardAvoidingView
        behavior={Platform.OS === "ios" ? "padding" : undefined}
        style={{ flex: 1 }}
      >
        <ScrollView
          keyboardShouldPersistTaps="handled"
          contentContainerStyle={{
            padding: SPACING.lg,
            maxWidth: 600,
            width: "100%",
            alignSelf: "center",
            paddingBottom: 24
          }}
        >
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
              { key: "search", label: "Search DB" },
              { key: "manual", label: "Manual Entry" },
              { key: "custom", label: "Custom Food" },
              ...(selectedFood ? [{ key: "selected", label: "Selected" }] : [])
            ].map((t) => {
              const active = tab === t.key;
              return (
                <TouchableOpacity
                  key={t.key}
                  onPress={() => {
                    setErrorMsg("");
                    if (t.key === "custom") setSaveToLibrary(true);
                    setTab(t.key);
                  }}
                  style={{
                    flex: 1,
                    paddingVertical: 9,
                    borderRadius: RADII.sm,
                    backgroundColor: active ? theme.surface : "transparent",
                    alignItems: "center"
                  }}
                >
                  <Text
                    numberOfLines={1}
                    style={{
                      color: active ? theme.primary : theme.textSecondary,
                      fontSize: 12,
                      fontWeight: "800"
                    }}
                  >
                    {t.label}
                  </Text>
                </TouchableOpacity>
              );
            })}
          </View>

          <ErrorBanner theme={theme} message={errorMsg} />

          {isManualOrCustomTab && onOpenSavedCustomFoods ? (
            <TouchableOpacity
              activeOpacity={0.85}
              onPress={onOpenSavedCustomFoods}
              style={{
                flexDirection: "row",
                justifyContent: "space-between",
                alignItems: "center",
                backgroundColor: theme.surface,
                borderWidth: 1,
                borderColor: theme.border,
                borderRadius: RADII.lg,
                paddingHorizontal: SPACING.md,
                paddingVertical: 11,
                marginBottom: SPACING.md
              }}
            >
              <View style={{ flex: 1, paddingRight: 10 }}>
                <Text style={{ color: theme.text, fontSize: 13.5, fontWeight: "800" }}>
                  Have a saved Custom Food?
                </Text>
                <Text style={{ color: theme.textSecondary, fontSize: 12, marginTop: 1 }}>
                  Reuse or edit your saved entries ({customFoods.length})
                </Text>
              </View>
              <View style={{ backgroundColor: theme.primarySoft, paddingHorizontal: 11, paddingVertical: 6, borderRadius: RADII.pill }}>
                <Text style={{ color: theme.primary, fontSize: 12, fontWeight: "800" }}>Browse</Text>
              </View>
            </TouchableOpacity>
          ) : null}

          {/* MEAL & SERVING SIZE CALCULATOR (SELECTED OR MANUAL / CUSTOM) */}
          {(tab === "selected" || isManualOrCustomTab) && (
            <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
              <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary, marginBottom: 8 }]}>
                MEAL TYPE &amp; SERVING SIZE CALCULATOR
              </Text>
              <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8, marginBottom: SPACING.md }}>
                {MEAL_TYPES.map((m) => {
                  const active = mealType === m.key;
                  return (
                    <TouchableOpacity
                      key={m.key}
                      onPress={() => setMealType(m.key)}
                      style={{
                        paddingHorizontal: 12,
                        paddingVertical: 7,
                        borderRadius: RADII.pill,
                        backgroundColor: active ? theme.primary : theme.surfaceMuted
                      }}
                    >
                      <Text style={{ color: active ? theme.primaryText : theme.text, fontSize: 12.5, fontWeight: "700" }}>
                        {m.label}
                      </Text>
                    </TouchableOpacity>
                  );
                })}
              </View>

              <View style={{ flexDirection: "row", gap: 10, marginBottom: SPACING.md }}>
                <View style={{ flex: 1 }}>
                  <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>DATE (YYYY-MM-DD)</Text>
                  <TextInput
                    style={inputStyle}
                    value={consumedDate}
                    onChangeText={setConsumedDate}
                    placeholder="2026-12-08"
                    placeholderTextColor={theme.textMuted}
                  />
                </View>
                <View style={{ width: 105 }}>
                  <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>TIME (24H)</Text>
                  <TextInput
                    style={inputStyle}
                    value={consumedTime}
                    onChangeText={setConsumedTime}
                    placeholder="13:00"
                    placeholderTextColor={theme.textMuted}
                  />
                </View>
              </View>

              <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 6 }]}>SERVING PRESETS</Text>
              <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 6, marginBottom: SPACING.md }}>
                {[
                  { key: "g_100", label: "100 g", unit: "g", qty: "100", custom: false },
                  { key: "piece_1", label: "1 piece", unit: "piece", qty: "1", custom: false },
                  { key: "bowl_1", label: "1 bowl", unit: "bowl", qty: "1", custom: false },
                  { key: "plate_1", label: "1 plate", unit: "plate", qty: "1", custom: false },
                  { key: "custom_g", label: "Custom grams", unit: "g", qty: "1", custom: true }
                ].map((preset) => {
                  const isActive = preset.custom
                    ? customGramsMode
                    : !customGramsMode && unit === preset.unit && qtyText === preset.qty;
                  return (
                    <TouchableOpacity
                      key={preset.key}
                      onPress={() => {
                        if (preset.custom) {
                          setCustomGramsMode(true);
                          const baseG =
                            inferGramEquivalent(qtyNum > 0 ? qtyNum : 1, unit, selectedFood) || 100;
                          if (!customGramsText.trim()) setCustomGramsText(String(baseG));
                          setUnit("g");
                          setQtyText(String(customGramsText.trim() || baseG));
                        } else {
                          setCustomGramsMode(false);
                          setCustomGramsText("");
                          setUnit(preset.unit);
                          setQtyText(preset.qty);
                        }
                      }}
                      style={{
                        paddingHorizontal: 11,
                        paddingVertical: 8,
                        borderRadius: RADII.pill,
                        borderWidth: 1,
                        borderColor: isActive ? theme.primary : theme.borderStrong,
                        backgroundColor: isActive ? theme.primarySoft : theme.surfaceMuted
                      }}
                    >
                      <Text style={{ color: isActive ? theme.primary : theme.text, fontSize: 12, fontWeight: "700" }}>
                        {preset.label}
                      </Text>
                    </TouchableOpacity>
                  );
                })}
              </View>

              {customGramsMode ? (
                <View style={{ marginBottom: SPACING.xs }}>
                  <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>
                    CUSTOM SERVING WEIGHT (GRAMS) *
                  </Text>
                  <TextInput
                    style={inputStyle}
                    value={customGramsText}
                    onChangeText={(txt) => {
                      setCustomGramsText(txt);
                      setQtyText(txt);
                      setUnit("g");
                    }}
                    keyboardType="decimal-pad"
                    placeholder="e.g. 145"
                    placeholderTextColor={theme.textMuted}
                  />
                </View>
              ) : (
                <View style={{ flexDirection: "row", gap: 10, alignItems: "flex-end", marginBottom: SPACING.xs }}>
                  <View style={{ width: 142 }}>
                    <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>QUANTITY *</Text>
                    <View style={{ flexDirection: "row", alignItems: "center", gap: 4 }}>
                      <TouchableOpacity
                        onPress={() => {
                          const step = unit === "g" || unit === "ml" ? 25 : 0.5;
                          const minVal = unit === "g" || unit === "ml" ? 5 : 0.5;
                          const next = Math.max(minVal, Math.round(((Number(qtyText) || 1) - step) * 10) / 10);
                          setQtyText(String(next));
                        }}
                        style={{
                          width: 34,
                          height: 42,
                          borderRadius: RADII.sm,
                          backgroundColor: theme.surfaceMuted,
                          borderWidth: 1,
                          borderColor: theme.border,
                          alignItems: "center",
                          justifyContent: "center"
                        }}
                      >
                        <Text style={{ color: theme.primary, fontSize: 18, fontWeight: "800" }}>−</Text>
                      </TouchableOpacity>
                      <TextInput
                        style={[inputStyle, TABULAR_NUMS, { flex: 1, textAlign: "center", paddingHorizontal: 4 }]}
                        value={qtyText}
                        onChangeText={setQtyText}
                        keyboardType="decimal-pad"
                        placeholder="100"
                        placeholderTextColor={theme.textMuted}
                      />
                      <TouchableOpacity
                        onPress={() => {
                          const step = unit === "g" || unit === "ml" ? 25 : 0.5;
                          const next = Math.round(((Number(qtyText) || 0) + step) * 10) / 10;
                          setQtyText(String(next));
                        }}
                        style={{
                          width: 34,
                          height: 42,
                          borderRadius: RADII.sm,
                          backgroundColor: theme.surfaceMuted,
                          borderWidth: 1,
                          borderColor: theme.border,
                          alignItems: "center",
                          justifyContent: "center"
                        }}
                      >
                        <Text style={{ color: theme.primary, fontSize: 18, fontWeight: "800" }}>+</Text>
                      </TouchableOpacity>
                    </View>
                  </View>
                  <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6 }}>
                    {SERVING_UNITS.map((u) => {
                      const active = unit === u.key;
                      return (
                        <TouchableOpacity
                          key={u.key}
                          onPress={() => {
                            setUnit(u.key);
                            if (u.key === "g" || u.key === "ml") {
                              if (qtyText === "1") setQtyText("100");
                            } else if (qtyText === "100") {
                              setQtyText("1");
                            }
                          }}
                          style={{
                            paddingHorizontal: 11,
                            paddingVertical: 10,
                            borderRadius: RADII.md,
                            backgroundColor: active ? theme.primary : theme.surfaceMuted
                          }}
                        >
                          <Text style={{ color: active ? theme.primaryText : theme.text, fontSize: 12, fontWeight: "700" }}>
                            {u.label}
                          </Text>
                        </TouchableOpacity>
                      );
                    })}
                  </ScrollView>
                </View>
              )}
              <Text style={{ color: theme.textSecondary, fontSize: 11.5, marginTop: 6 }}>
                Calculated serving weight:{" "}
                {customGramsMode
                  ? `${effectiveCustomGrams || "?"} g`
                  : `${inferGramEquivalent(qtyNum, unit, selectedFood) || "?"} ${selectedFood?.basis === "per_100ml" ? "ml" : "g"}`}
                {"  •  "}Formula: nutrient_per_100g × serving_grams / 100
              </Text>
            </AppCard>
          )}

          {tab === "search" && (
            <View>
              <View style={{ flexDirection: "row", gap: 8, marginBottom: SPACING.md }}>
                <TextInput
                  style={[inputStyle, { flex: 1 }]}
                  value={query}
                  onChangeText={(t) => {
                    setQuery(t);
                    runSearch(t);
                  }}
                  placeholder="Search dhokla, dal tadka, poha, roti..."
                  placeholderTextColor={theme.textMuted}
                  returnKeyType="search"
                  onSubmitEditing={() => runSearch(query)}
                />
                <SecondaryButton theme={theme} label="Search" onPress={() => runSearch(query)} />
              </View>

              <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: SPACING.sm }}>
                <Text style={{ color: theme.textSecondary, fontSize: 12.5, fontWeight: "700" }}>
                  Source:{" "}
                  {searchSource === "server"
                    ? "Unified Indian Food DB (Server + Custom)"
                    : `Offline Unified DB (${getUnifiedOfflineFoodsCount().toLocaleString()} foods)`}
                </Text>
                <TouchableOpacity onPress={() => setTab("custom")}>
                  <Text style={{ color: theme.primary, fontSize: 12.5, fontWeight: "800" }}>
                    + Create Custom Food
                  </Text>
                </TouchableOpacity>
              </View>

              {searching ? (
                <ActivityIndicator color={theme.primary} style={{ marginVertical: 24 }} />
              ) : searchResults.length === 0 ? (
                <AppCard theme={theme} style={{ marginTop: 4 }}>
                  <Text style={[TYPOGRAPHY.title, { color: theme.text }]}>
                    {hasSearched ? "No matching Indian DB foods found" : "Search Unified Food Database"}
                  </Text>
                  <Text style={{ color: theme.textSecondary, fontSize: 13, marginTop: 4, lineHeight: 19 }}>
                    {hasSearched
                      ? `Nothing matched "${query}". Create a custom food or enter nutrition manually instead.`
                      : "Search all 8,773 Indian dishes, packaged products, recipe estimates & your custom foods."}
                  </Text>
                  <SecondaryButton
                    theme={theme}
                    label="Add Custom Food / Product"
                    onPress={() => {
                      if (query.trim() && !customName.trim()) {
                        setCustomName(query.trim());
                      }
                      setSaveToLibrary(true);
                      setTab("custom");
                    }}
                    style={{ marginTop: SPACING.md }}
                  />
                </AppCard>
              ) : (
                searchResults.map((item) => (
                  <TouchableOpacity
                    key={item.id}
                    onPress={() => {
                      setSelectedFood(item);
                      setCustomGramsMode(false);
                      setCustomGramsText("");
                      setUnit(item.basis === "per_100ml" ? "ml" : "g");
                      setQtyText("100");
                      setTab("selected");
                    }}
                  >
                    <AppCard theme={theme} style={{ marginBottom: SPACING.sm, padding: SPACING.md }}>
                      <View style={{ flexDirection: "row", justifyContent: "space-between", gap: 8 }}>
                        <View style={{ flex: 1 }}>
                          <Text style={[TYPOGRAPHY.title, { color: theme.text }]}>{item.name}</Text>
                          <Text style={{ color: theme.textSecondary, fontSize: 12, marginTop: 2 }}>
                            {item.brand || item.region} • {item.category} • {item.source}
                          </Text>
                        </View>
                        <StatusBadge
                          theme={theme}
                          label={formatNutritionStatusLabel(item.nutritionStatus, item.dataQuality)}
                          tone={
                            item.nutritionStatus === "verified" && !item.isCalculatedEstimate
                              ? "success"
                              : item.nutritionStatus === "user_entered"
                              ? "info"
                              : "warning"
                          }
                        />
                      </View>
                      <Text style={{ color: theme.primary, fontSize: 12.5, fontWeight: "700", marginTop: 6 }}>
                        {item.kcal !== null ? `${formatNutritionValue(item.kcal, 0)} kcal` : "Calories unavailable"} per{" "}
                        {item.basis === "per_100ml" ? "100ml" : "100g"}
                        {item.protein !== null ? `  • P ${formatNutritionValue(item.protein, 1)}g` : ""}
                        {item.carbs !== null ? ` • C ${formatNutritionValue(item.carbs, 1)}g` : ""}
                        {item.fat !== null ? ` • F ${formatNutritionValue(item.fat, 1)}g` : ""}
                      </Text>
                    </AppCard>
                  </TouchableOpacity>
                ))
              )}
            </View>
          )}

          {tab === "selected" && selectedFood && (
            <AppCard theme={theme}>
              <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "flex-start", gap: 8 }}>
                <View style={{ flex: 1 }}>
                  <Text style={[TYPOGRAPHY.h2, { color: theme.text }]}>{selectedFood.name}</Text>
                  <Text style={{ color: theme.textSecondary, fontSize: 12.5, marginTop: 2 }}>
                    {selectedFood.brand || selectedFood.region} • {selectedFood.category}
                  </Text>
                </View>
                <StatusBadge
                  theme={theme}
                  label={formatNutritionStatusLabel(selectedFood.nutritionStatus, selectedFood.dataQuality)}
                  tone={
                    selectedFood.nutritionStatus === "verified" && !selectedFood.isCalculatedEstimate
                      ? "success"
                      : selectedFood.nutritionStatus === "user_entered"
                      ? "info"
                      : "warning"
                  }
                />
              </View>

              {(selectedFood.isCalculatedEstimate || selectedFood.dataQuality === "calculated_recipe_estimate") && (
                <View
                  style={{
                    marginTop: SPACING.sm,
                    padding: SPACING.sm,
                    borderRadius: RADII.md,
                    backgroundColor: theme.warningBg,
                    borderWidth: 1,
                    borderColor: theme.borderStrong
                  }}
                >
                  <Text style={{ color: theme.warning, fontSize: 12.5, fontWeight: "800" }}>
                    Calculated Estimate (Needs Review)
                  </Text>
                  <Text style={{ color: theme.textSecondary, fontSize: 12, marginTop: 2, lineHeight: 17 }}>
                    {selectedFood.sourceReference ||
                      "Calculated from ingredient tables because no verified table record exists for the complete dish."}
                  </Text>
                </View>
              )}

              <View
                style={{
                  backgroundColor: theme.surfaceMuted,
                  borderRadius: RADII.md,
                  padding: SPACING.md,
                  marginTop: SPACING.md
                }}
              >
                <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary, marginBottom: 8 }]}>
                  CALCULATED NUTRITION ({customGramsMode ? `${effectiveCustomGrams || "?"} g` : `${qtyText || "?"} ${unit}`}
                  {scaled?.gramsEquivalent ? ` ≈ ${scaled.gramsEquivalent} ${selectedFood.basis === "per_100ml" ? "ml" : "g"}` : ""})
                </Text>
                {[
                  ["Calories", scaled?.calories_kcal, "kcal", 0],
                  ["Protein", scaled?.protein_g, "g", 1],
                  ["Carbohydrates", scaled?.carbs_g, "g", 1],
                  ["Fat", scaled?.fat_g, "g", 1],
                  ["Dietary Fibre", scaled?.fiber_g, "g", 1],
                  ["Sugars", scaled?.sugars_g, "g", 1],
                  ["Sodium", scaled?.sodium_mg, "mg", 1]
                ].map(([lbl, val, u, dec]) => (
                  <View key={lbl} style={{ flexDirection: "row", justifyContent: "space-between", paddingVertical: 4 }}>
                    <Text style={{ color: theme.textSecondary, fontSize: 13.5 }}>{lbl}</Text>
                    <Text style={{ color: val === null ? theme.textMuted : theme.text, fontSize: 13.5, fontWeight: "700" }}>
                      {val === null ? "Unavailable" : `${formatNutritionValue(val, dec)} ${u}`}
                    </Text>
                  </View>
                ))}
              </View>

              <TextInput
                style={[inputStyle, { marginTop: SPACING.md }]}
                value={notes}
                onChangeText={setNotes}
                placeholder="Optional note (e.g. homemade, less ghee)"
                placeholderTextColor={theme.textMuted}
              />
            </AppCard>
          )}

          {isManualOrCustomTab && (
            <AppCard theme={theme}>
              <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: SPACING.md, gap: 8 }}>
                <Text style={[TYPOGRAPHY.h2, { color: theme.text, flex: 1 }]}>
                  {tab === "custom"
                    ? "Create Custom Food (user_entered)"
                    : customKind === "packaged_product"
                    ? "Manual Packaged Product"
                    : "Manual Food Entry"}
                </Text>
                <StatusBadge theme={theme} label="user_entered" tone="info" />
              </View>

              {/* FOOD VS PACKAGED PRODUCT TOGGLE */}
              <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 6 }]}>ITEM TYPE</Text>
              <View style={{ flexDirection: "row", gap: 8, marginBottom: SPACING.md }}>
                {[
                  { key: "food", label: "🍽️ Home / Loose Food" },
                  { key: "packaged_product", label: "📦 Packaged Product" }
                ].map((k) => {
                  const active = customKind === k.key;
                  return (
                    <TouchableOpacity
                      key={k.key}
                      onPress={() => setCustomKind(k.key)}
                      style={{
                        flex: 1,
                        paddingVertical: 9,
                        paddingHorizontal: 10,
                        borderRadius: RADII.md,
                        borderWidth: 1,
                        borderColor: active ? theme.primary : theme.borderStrong,
                        backgroundColor: active ? theme.primarySoft : theme.surfaceMuted,
                        alignItems: "center"
                      }}
                    >
                      <Text style={{ color: active ? theme.primary : theme.text, fontSize: 12.5, fontWeight: "800" }}>
                        {k.label}
                      </Text>
                    </TouchableOpacity>
                  );
                })}
              </View>

              <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>
                {customKind === "packaged_product" ? "PRODUCT NAME *" : "FOOD NAME *"}
              </Text>
              <TextInput
                style={[inputStyle, { marginBottom: SPACING.md }]}
                value={customName}
                onChangeText={setCustomName}
                placeholder={
                  customKind === "packaged_product"
                    ? "e.g. Britannia NutriChoice Digestive"
                    : "e.g. Homemade Kutchi Dabeli"
                }
                placeholderTextColor={theme.textMuted}
              />

              <View style={{ flexDirection: "row", gap: 10, marginBottom: SPACING.md }}>
                <View style={{ flex: 1 }}>
                  <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>BRAND (OPTIONAL)</Text>
                  <TextInput
                    style={inputStyle}
                    value={customBrand}
                    onChangeText={setCustomBrand}
                    placeholder={customKind === "packaged_product" ? "e.g. Amul, Parle" : "e.g. Homemade"}
                    placeholderTextColor={theme.textMuted}
                  />
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>FOOD CATEGORY</Text>
                  <TextInput
                    style={inputStyle}
                    value={customCategory}
                    onChangeText={setCustomCategory}
                    placeholder="e.g. Breakfast / Snacks"
                    placeholderTextColor={theme.textMuted}
                  />
                </View>
              </View>

              <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6, marginBottom: SPACING.md }}>
                {["Homemade Food", "Indian Food", "Breakfast", "Lunch", "Dinner", "Snacks", "Beverages"].map((cat) => {
                  const active = customCategory.trim().toLowerCase() === cat.toLowerCase();
                  return (
                    <TouchableOpacity
                      key={cat}
                      onPress={() => setCustomCategory(cat)}
                      style={{
                        paddingHorizontal: 10,
                        paddingVertical: 5,
                        borderRadius: RADII.pill,
                        borderWidth: 1,
                        borderColor: active ? theme.primary : theme.border,
                        backgroundColor: active ? theme.primarySoft : theme.surfaceMuted
                      }}
                    >
                      <Text style={{ color: active ? theme.primary : theme.textSecondary, fontSize: 11.5, fontWeight: "700" }}>
                        {cat}
                      </Text>
                    </TouchableOpacity>
                  );
                })}
              </ScrollView>

              {/* OPTIONAL FOOD IMAGE */}
              <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 6 }]}>FOOD IMAGE (OPTIONAL)</Text>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 10, marginBottom: SPACING.md }}>
                {customImageUri ? (
                  <Image
                    source={{ uri: customImageUri }}
                    style={{ width: 54, height: 54, borderRadius: RADII.md, backgroundColor: theme.surfaceMuted }}
                  />
                ) : null}
                <SecondaryButton
                  theme={theme}
                  label={customImageUri ? "Change Photo" : "📷 Add Food Photo (Optional)"}
                  onPress={handlePickOptionalImage}
                  style={{ flex: 1 }}
                />
                {customImageUri ? (
                  <TouchableOpacity onPress={() => setCustomImageUri("")}>
                    <Text style={{ color: theme.danger, fontSize: 12.5, fontWeight: "700" }}>Remove</Text>
                  </TouchableOpacity>
                ) : null}
              </View>

              {(customKind === "packaged_product" || customBarcode.trim() !== "") && (
                <View style={{ marginBottom: SPACING.md }}>
                  <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>BARCODE (OPTIONAL)</Text>
                  <TextInput
                    style={inputStyle}
                    value={customBarcode}
                    onChangeText={setCustomBarcode}
                    placeholder="e.g. 8901063142114"
                    placeholderTextColor={theme.textMuted}
                    keyboardType="number-pad"
                  />
                </View>
              )}

              {/* NUTRITION ENTRY BASIS: PER LOGGED PORTION VS PER 100G/100ML */}
              <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 6 }]}>NUTRITION VALUES ENTERED AS</Text>
              <View style={{ flexDirection: "row", gap: 8, marginBottom: SPACING.md }}>
                {[
                  { key: "per_portion", label: `For This Portion (${qtyText || "?"} ${unit})` },
                  { key: "per_100", label: "Per 100g / 100ml (Auto-Scale)" }
                ].map((m) => {
                  const active = entryMode === m.key;
                  return (
                    <TouchableOpacity
                      key={m.key}
                      onPress={() => setEntryMode(m.key)}
                      style={{
                        flex: 1,
                        paddingVertical: 8,
                        paddingHorizontal: 8,
                        borderRadius: RADII.md,
                        backgroundColor: active ? theme.primary : theme.surfaceMuted,
                        alignItems: "center"
                      }}
                    >
                      <Text
                        numberOfLines={1}
                        style={{ color: active ? theme.primaryText : theme.text, fontSize: 11.5, fontWeight: "700" }}
                      >
                        {m.label}
                      </Text>
                    </TouchableOpacity>
                  );
                })}
              </View>

              <View style={{ flexDirection: "row", gap: 10, marginBottom: SPACING.md }}>
                <View style={{ flex: 1 }}>
                  <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>CALORIES (KCAL) *</Text>
                  <TextInput
                    style={inputStyle}
                    value={customKcal}
                    onChangeText={setCustomKcal}
                    keyboardType="decimal-pad"
                    placeholder="Required (e.g. 240)"
                    placeholderTextColor={theme.textMuted}
                  />
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>PROTEIN (G) *</Text>
                  <TextInput
                    style={inputStyle}
                    value={customProtein}
                    onChangeText={setCustomProtein}
                    keyboardType="decimal-pad"
                    placeholder="Required (0 allowed)"
                    placeholderTextColor={theme.textMuted}
                  />
                </View>
              </View>

              <View style={{ flexDirection: "row", gap: 10, marginBottom: SPACING.md }}>
                <View style={{ flex: 1 }}>
                  <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>CARBS (G) *</Text>
                  <TextInput
                    style={inputStyle}
                    value={customCarbs}
                    onChangeText={setCustomCarbs}
                    keyboardType="decimal-pad"
                    placeholder="Required"
                    placeholderTextColor={theme.textMuted}
                  />
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>FAT (G) *</Text>
                  <TextInput
                    style={inputStyle}
                    value={customFat}
                    onChangeText={setCustomFat}
                    keyboardType="decimal-pad"
                    placeholder="Required"
                    placeholderTextColor={theme.textMuted}
                  />
                </View>
              </View>

              <View style={{ flexDirection: "row", gap: 10, marginBottom: SPACING.md }}>
                <View style={{ flex: 1 }}>
                  <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>FIBRE (G)</Text>
                  <TextInput
                    style={inputStyle}
                    value={customFiber}
                    onChangeText={setCustomFiber}
                    keyboardType="decimal-pad"
                    placeholder="Optional"
                    placeholderTextColor={theme.textMuted}
                  />
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>SUGAR (G)</Text>
                  <TextInput
                    style={inputStyle}
                    value={customSugars}
                    onChangeText={setCustomSugars}
                    keyboardType="decimal-pad"
                    placeholder="Optional"
                    placeholderTextColor={theme.textMuted}
                  />
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>SODIUM (MG)</Text>
                  <TextInput
                    style={inputStyle}
                    value={customSodium}
                    onChangeText={setCustomSodium}
                    keyboardType="decimal-pad"
                    placeholder="Optional"
                    placeholderTextColor={theme.textMuted}
                  />
                </View>
              </View>

              <TouchableOpacity
                onPress={() => setShowMoreNutrients((v) => !v)}
                style={{ marginBottom: showMoreNutrients ? SPACING.sm : SPACING.md }}
              >
                <Text style={{ color: theme.primary, fontSize: 12.5, fontWeight: "800" }}>
                  {showMoreNutrients ? "▾ Hide saturated fat" : "▸ Add Saturated Fat (Optional)"}
                </Text>
              </TouchableOpacity>

              {showMoreNutrients && (
                <View style={{ marginBottom: SPACING.md }}>
                  <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>SAT. FAT (G)</Text>
                  <TextInput style={inputStyle} value={customSatFat} onChangeText={setCustomSatFat} keyboardType="decimal-pad" placeholder="Optional" placeholderTextColor={theme.textMuted} />
                </View>
              )}

              {entryMode === "per_100" && scaledCustomPreview && (
                <View
                  style={{
                    backgroundColor: theme.heroCard,
                    borderRadius: RADII.lg,
                    padding: SPACING.md,
                    marginBottom: SPACING.md
                  }}
                >
                  <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                    <Text style={[TYPOGRAPHY.micro, { color: "#9CE0BE" }]}>
                      CALCULATED PREVIEW ({buildSelectedServingSummary(
                        customGramsMode ? effectiveCustomGrams : qtyNum,
                        customGramsMode ? "g" : unit,
                        scaledCustomPreview.gramsEquivalent
                      )})
                    </Text>
                    <Text style={[TABULAR_NUMS, { color: "#FFFFFF", fontSize: 20, fontWeight: "900" }]}>
                      {scaledCustomPreview.calories_kcal !== null ? `${formatNutritionValue(scaledCustomPreview.calories_kcal, 0)} kcal` : "kcal N/A"}
                    </Text>
                  </View>
                  <View style={{ flexDirection: "row", gap: 6 }}>
                    {[
                      ["Protein", scaledCustomPreview.protein_g, theme.proteinColor],
                      ["Carbs", scaledCustomPreview.carbs_g, theme.carbsColor],
                      ["Fat", scaledCustomPreview.fat_g, theme.fatColor],
                      ["Fibre", scaledCustomPreview.fiber_g, theme.fiberColor]
                    ].map(([lbl, val, col]) => (
                      <View key={lbl} style={{ flex: 1, backgroundColor: "rgba(255,255,255,0.08)", borderRadius: RADII.sm, padding: 7 }}>
                        <Text style={{ color: "#CBE7D6", fontSize: 10.5, fontWeight: "700" }}>{lbl}</Text>
                        <Text style={[TABULAR_NUMS, { color: "#FFFFFF", fontSize: 12, fontWeight: "800", marginTop: 2 }]}>
                          {val !== null ? `${formatNutritionValue(val, 1)}g` : "—"}
                        </Text>
                      </View>
                    ))}
                  </View>
                </View>
              )}

              <TouchableOpacity
                onPress={() => setSaveToLibrary((v) => !v)}
                style={{
                  flexDirection: "row",
                  alignItems: "center",
                  gap: 10,
                  backgroundColor: theme.surfaceMuted,
                  borderRadius: RADII.md,
                  padding: SPACING.md,
                  marginBottom: SPACING.sm
                }}
              >
                <View
                  style={{
                    width: 20,
                    height: 20,
                    borderRadius: 5,
                    borderWidth: 2,
                    borderColor: theme.primary,
                    backgroundColor: saveToLibrary ? theme.primary : "transparent",
                    alignItems: "center",
                    justifyContent: "center"
                  }}
                >
                  {saveToLibrary && (
                    <Text style={{ color: theme.primaryText, fontSize: 12, fontWeight: "900" }}>✓</Text>
                  )}
                </View>
                <Text style={{ color: theme.text, fontSize: 12.5, fontWeight: "700", flex: 1 }}>
                  Save to Custom Foods library (searchable &amp; editable later, source: user_entered)
                </Text>
              </TouchableOpacity>

              <TouchableOpacity
                onPress={() => setSaveAsFavorite((v) => !v)}
                style={{
                  flexDirection: "row",
                  alignItems: "center",
                  gap: 10,
                  backgroundColor: theme.surfaceMuted,
                  borderRadius: RADII.md,
                  padding: SPACING.md,
                  marginBottom: SPACING.md
                }}
              >
                <View
                  style={{
                    width: 20,
                    height: 20,
                    borderRadius: 5,
                    borderWidth: 2,
                    borderColor: theme.primary,
                    backgroundColor: saveAsFavorite ? theme.primary : "transparent",
                    alignItems: "center",
                    justifyContent: "center"
                  }}
                >
                  {saveAsFavorite && (
                    <Text style={{ color: theme.primaryText, fontSize: 12, fontWeight: "900" }}>✓</Text>
                  )}
                </View>
                <Text style={{ color: theme.text, fontSize: 12.5, fontWeight: "700", flex: 1 }}>
                  ★ Also save to Favorite Foods
                </Text>
              </TouchableOpacity>

              <TextInput
                style={inputStyle}
                value={notes}
                onChangeText={setNotes}
                placeholder="Optional notes (e.g. homemade, nutrition label)"
                placeholderTextColor={theme.textMuted}
              />
            </AppCard>
          )}

          <DisclaimerNote
            theme={theme}
            text="Verified database nutrition is kept strictly separate from user-entered values. Blank nutrient boxes remain 'Unavailable' (null), while 0 is preserved as 0."
          />
        </ScrollView>

        {/* STICKY BOTTOM ACTION BAR — ALWAYS VISIBLE WITHOUT SCROLLING */}
        <View
          style={{
            backgroundColor: theme.surface,
            borderTopWidth: 1,
            borderTopColor: theme.border,
            paddingHorizontal: SPACING.lg,
            paddingVertical: SPACING.md,
            maxWidth: 600,
            width: "100%",
            alignSelf: "center"
          }}
        >
          {errorMsg ? (
            <Text style={{ color: theme.danger, fontSize: 12.5, fontWeight: "700", marginBottom: 8 }}>
              {errorMsg}
            </Text>
          ) : null}

          {tab === "search" ? (
            <SecondaryButton
              theme={theme}
              label="+ Add Food or Packaged Product Manually"
              onPress={() => {
                setErrorMsg("");
                if (query.trim() && !customName.trim()) {
                  setCustomName(query.trim());
                }
                setTab("custom");
              }}
            />
          ) : (
            <PrimaryButton
              theme={theme}
              label={stickyCtaLabel}
              loading={submitting}
              onPress={tab === "selected" ? handleSaveSelected : handleSaveCustom}
            />
          )}
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}
