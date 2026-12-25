import React, { useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  ScrollView,
  StatusBar,
  Text,
  TextInput,
  TouchableOpacity,
  View
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { formatNutritionValue, getNovaClassificationInfo } from "../utils/productHelpers.js";
import { findOfflineIndianFoodById } from "../services/indianFoodService.js";
import {
  formatScanConfidenceLabel,
  normalizeHistoryTimestamp,
  resolveHistorySourceMeta
} from "../utils/historyHelpers.js";
import {
  MEAL_TYPES,
  SERVING_UNITS,
  computeLocalDashboardSummary,
  computeNutrientProgress,
  computePeriodSummaryAndSeries,
  formatShortChartDateLabel,
  isDuplicateFavorite,
  mapCustomFoodToSearchRecord,
  normalizeWeightChartPoints,
  rescaleDiaryEntryForServing,
  resolveDiaryNutritionStatusInfo,
  shiftIsoDate,
  todayIsoDate,
  validateNutritionGoals
} from "../utils/nutritionCalculator.js";
import {
  classifyDateRelativeToToday,
  computeMealCalorieShares,
  formatFriendlyDayLabel,
  mapFavoriteToDetailRecord,
  sortSavedFoodItems
} from "../utils/group3UiHelpers.js";
import { buildInputStyle, RADII, SPACING, TABULAR_NUMS, TYPOGRAPHY } from "../theme/designSystem.js";
import BottomNavBar, { BottomNavTab, DailyNutritionClockIcon } from "../components/BottomNavBar.js";
import {
  AppCard,
  CalorieProgressRing,
  DisclaimerNote,
  EmptyStateCard,
  ErrorBanner,
  MacroProgressBar,
  PrimaryButton,
  SecondaryButton,
  StatusBadge,
  SuccessBanner,
  TopNavBar
} from "../components/UiPrimitives.js";

const QUICK_WATER_AMOUNTS = [100, 200, 250, 500];

function sourceMeta(entrySource) {
  switch (entrySource) {
    case "ai_scan":
      return { label: "AI Scan", tone: "info" };
    case "barcode_scan":
      return { label: "Barcode Scan", tone: "success" };
    case "user_corrected":
      return { label: "User Corrected", tone: "warning" };
    case "indian_db_manual":
    case "custom_manual":
    default:
      return { label: "Manual Entry", tone: "neutral" };
  }
}

export default function HistoryAndDiaryScreen({
  theme,
  userSession,
  diaryEntries = [],
  scanHistory = [],
  favoriteFoods = [],
  customFoods = [],
  waterEntries = [],
  weightEntries = [],
  savedGoals = null,
  selectedDate = null,
  onChangeDate,
  onSaveGoals,
  onAddWater,
  onDeleteWater,
  onOpenWaterWeight,
  loading = false,
  errorMsg = "",
  onBack,
  onOpenAuth,
  onOpenManualEntry,
  onRefresh,
  onUpdateDiaryEntry,
  onDeleteDiaryEntry,
  onDeleteScanItem,
  onAddFavoriteToDiary,
  onToggleFavorite,
  onRemoveFavorite,
  onAddCustomFoodToDiary,
  onUpdateCustomFood,
  onDeleteCustomFood,
  onOpenDashboard,
  onOpenFullHistory,
  onOpenFoodDetails,
  onNavigateTab,
  initialSubTab = null,
  subTabNonce = 0,
  focusMeal = null,
  backLabel = ""
}) {
  const [subTab, setSubTab] = useState(initialSubTab || "diary"); // diary | trends | favorites | custom | scans
  useEffect(() => {
    if (initialSubTab) {
      setSubTab(initialSubTab);
    } else if (subTabNonce > 0) {
      setSubTab("diary");
    }
  }, [initialSubTab, subTabNonce]);

  const scrollViewRef = useRef(null);
  const editCardYRef = useRef(0);
  const mealOffsetsRef = useRef({});
  const scrollToY = (y) => {
    if (!scrollViewRef.current || typeof scrollViewRef.current.scrollTo !== "function") return;
    setTimeout(() => {
      scrollViewRef.current?.scrollTo?.({ y: Math.max(0, Number(y) || 0), animated: true });
    }, 70);
  };

  useEffect(() => {
    if (subTab !== "diary" || !focusMeal?.meal) return;
    const targetY = mealOffsetsRef.current[focusMeal.meal];
    if (Number.isFinite(targetY)) {
      scrollToY(Math.max(0, targetY - 12));
    }
  }, [focusMeal?.nonce, subTab]);
  const [savedSortMode, setSavedSortMode] = useState("recent"); // recent | az
  const [localDateFilter, setLocalDateFilter] = useState(selectedDate || todayIsoDate());
  const dateFilter = selectedDate || localDateFilter;
  const updateDateFilter = (nextD) => {
    setLocalDateFilter(nextD);
    onChangeDate?.(nextD);
  };
  const [showAllDates, setShowAllDates] = useState(false);
  const [categoryFilter, setCategoryFilter] = useState("");
  const [quickMeal, setQuickMeal] = useState("snacks");
  const [feedbackMsg, setFeedbackMsg] = useState("");
  const [localErrorMsg, setLocalErrorMsg] = useState("");

  // Inline Goals Editor state (Stage 2.51)
  const [showGoalEditor, setShowGoalEditor] = useState(false);
  const [goalCalText, setGoalCalText] = useState("");
  const [goalProText, setGoalProText] = useState("");
  const [goalCarbText, setGoalCarbText] = useState("");
  const [goalFatText, setGoalFatText] = useState("");
  const [goalFiberText, setGoalFiberText] = useState("");
  const [goalWaterText, setGoalWaterText] = useState("");
  const [savingGoals, setSavingGoals] = useState(false);

  // Custom water amount inline state
  const [customWaterText, setCustomWaterText] = useState("");
  const [savingWater, setSavingWater] = useState(false);

  // Weekly / Monthly Trends state
  const [trendPeriod, setTrendPeriod] = useState("weekly"); // weekly | monthly

  // Edit Diary Entry state
  const [editingEntry, setEditingEntry] = useState(null);
  const [editName, setEditName] = useState("");
  const [editQty, setEditQty] = useState("");
  const [editUnit, setEditUnit] = useState("g");
  const [editMeal, setEditMeal] = useState("lunch");
  const [savingEdit, setSavingEdit] = useState(false);

  // Edit Reusable Custom Food state
  const [editingCustom, setEditingCustom] = useState(null);
  const [editCfName, setEditCfName] = useState("");
  const [editCfBrand, setEditCfBrand] = useState("");
  const [editCfServing, setEditCfServing] = useState("");
  const [editCfKcal, setEditCfKcal] = useState("");
  const [editCfProtein, setEditCfProtein] = useState("");

  const filteredDiary = diaryEntries.filter((e) => {
    if (!showAllDates && dateFilter && e.consumed_date !== dateFilter) return false;
    if (categoryFilter.trim()) {
      const cat = String(e.food_category || "").toLowerCase();
      const name = String(e.food_name || "").toLowerCase();
      const q = categoryFilter.trim().toLowerCase();
      if (!cat.includes(q) && !name.includes(q)) return false;
    }
    return true;
  });

  const filteredHistory = scanHistory.filter((s) => {
    if (!showAllDates && dateFilter) {
      const scanDateKey = normalizeHistoryTimestamp({ scannedAt: s?.scanned_at }).dateKey;
      if (scanDateKey !== dateFilter) return false;
    }
    if (categoryFilter.trim()) {
      const cat = String(s.food_category || "").toLowerCase();
      const nm = String(s.confirmed_food_name || s.scanned_food_name || "").toLowerCase();
      const q = categoryFilter.trim().toLowerCase();
      if (!cat.includes(q) && !nm.includes(q)) return false;
    }
    return true;
  });

  const filteredFavorites = favoriteFoods.filter((f) => {
    if (!categoryFilter.trim()) return true;
    const q = categoryFilter.trim().toLowerCase();
    return String(f.food_name || "").toLowerCase().includes(q) || String(f.brand_or_region || "").toLowerCase().includes(q);
  });

  const filteredCustom = customFoods.filter((c) => {
    if (!categoryFilter.trim()) return true;
    const q = categoryFilter.trim().toLowerCase();
    return String(c.food_name || "").toLowerCase().includes(q) || String(c.brand || "").toLowerCase().includes(q);
  });

  const sortedFavorites = sortSavedFoodItems(filteredFavorites, savedSortMode);
  const sortedCustom = sortSavedFoodItems(filteredCustom, savedSortMode);
  const dateStatus = classifyDateRelativeToToday(dateFilter);
  const dayTotals = filteredDiary.reduce(
    (acc, e) => {
      const hasFib = e.fiber_g !== null && e.fiber_g !== undefined && Number.isFinite(Number(e.fiber_g));
      const hasSug = e.sugars_g !== null && e.sugars_g !== undefined && Number.isFinite(Number(e.sugars_g));
      const hasSod = e.sodium_mg !== null && e.sodium_mg !== undefined && Number.isFinite(Number(e.sodium_mg));
      return {
        kcal: acc.kcal + Number(e.calories_kcal || 0),
        pro: acc.pro + Number(e.protein_g || 0),
        carbs: acc.carbs + Number(e.carbs_g || 0),
        fat: acc.fat + Number(e.fat_g || 0),
        fiber: acc.fiber + (hasFib ? Number(e.fiber_g) : 0),
        hasFiber: acc.hasFiber || hasFib,
        sugars: acc.sugars + (hasSug ? Number(e.sugars_g) : 0),
        hasSugars: acc.hasSugars || hasSug,
        sodium: acc.sodium + (hasSod ? Number(e.sodium_mg) : 0),
        hasSodium: acc.hasSodium || hasSod
      };
    },
    { kcal: 0, pro: 0, carbs: 0, fat: 0, fiber: 0, hasFiber: false, sugars: 0, hasSugars: false, sodium: 0, hasSodium: false }
  );
  const mealShares = computeMealCalorieShares(filteredDiary, dayTotals.kcal);

  const daySummary = computeLocalDashboardSummary(
    diaryEntries,
    userSession?.user?.profile || {},
    dateFilter,
    waterEntries,
    weightEntries,
    savedGoals
  );
  const activeGoals = daySummary.goals;
  const dayWaterEntries = (Array.isArray(waterEntries) ? waterEntries : []).filter(
    (w) => w?.consumed_date === dateFilter
  );
  const calProg = computeNutrientProgress(
    dayTotals.kcal,
    activeGoals.calories_kcal,
    filteredDiary.length === 0 || daySummary.reported_nutrient_entries.calories_kcal > 0
  );
  const periodSummary = computePeriodSummaryAndSeries(
    diaryEntries,
    waterEntries,
    weightEntries,
    { endDate: dateFilter, period: trendPeriod, goals: activeGoals }
  );

  const openGoalEditor = () => {
    setLocalErrorMsg("");
    setGoalCalText(String(activeGoals.calories_kcal));
    setGoalProText(String(activeGoals.protein_g));
    setGoalCarbText(String(activeGoals.carbs_g));
    setGoalFatText(String(activeGoals.fat_g));
    setGoalFiberText(String(activeGoals.fiber_g));
    setGoalWaterText(String(activeGoals.water_ml));
    setShowGoalEditor((prev) => !prev);
  };

  const handleSaveGoalsSubmit = async () => {
    setLocalErrorMsg("");
    setFeedbackMsg("");
    const res = validateNutritionGoals({
      calories_kcal: goalCalText,
      protein_g: goalProText,
      carbs_g: goalCarbText,
      fat_g: goalFatText,
      fiber_g: goalFiberText,
      water_ml: goalWaterText
    });
    if (!res.valid) {
      setLocalErrorMsg(res.error);
      return;
    }
    if (!onSaveGoals) return;
    setSavingGoals(true);
    try {
      await onSaveGoals(res.goals);
      setShowGoalEditor(false);
      setFeedbackMsg("Daily nutrition goals updated and saved.");
    } catch (err) {
      setLocalErrorMsg(err?.message || "Failed to save nutrition goals.");
    } finally {
      setSavingGoals(false);
    }
  };

  const handleQuickWater = async (mlVal) => {
    setLocalErrorMsg("");
    setFeedbackMsg("");
    const amt = Number(mlVal);
    if (!Number.isFinite(amt) || amt <= 0 || amt > 5000) {
      setLocalErrorMsg("Water intake must be between 1 and 5000 ml.");
      return;
    }
    if (!onAddWater) return;
    setSavingWater(true);
    try {
      const now = new Date();
      const hh = String(now.getHours()).padStart(2, "0");
      const mm = String(now.getMinutes()).padStart(2, "0");
      await onAddWater({
        consumed_date: dateFilter,
        consumed_time: `${hh}:${mm}`,
        amount_ml: amt
      });
      setCustomWaterText("");
      setFeedbackMsg(`Added ${amt} ml water for ${dateFilter}.`);
    } catch (err) {
      setLocalErrorMsg(err?.message || "Could not add water entry.");
    } finally {
      setSavingWater(false);
    }
  };

  const startEdit = (entry) => {
    setEditingEntry(entry);
    setEditName(entry.food_name || "");
    setEditQty(String(entry.quantity_value || 100));
    setEditUnit(entry.quantity_unit || "g");
    setEditMeal(entry.meal_type || "lunch");
    scrollToY(Math.max(0, editCardYRef.current - 12));
  };

  const commitEdit = async () => {
    if (!editingEntry) return;
    const newQty = Number(editQty);
    if (!editName.trim() || !Number.isFinite(newQty) || newQty <= 0) {
      Alert.alert("Invalid Input", "Food name and positive quantity are required.");
      return;
    }
    const resolvedFood = editingEntry.database_record_id
      ? findOfflineIndianFoodById(editingEntry.database_record_id)
      : null;
    const rescaled = rescaleDiaryEntryForServing(editingEntry, newQty, editUnit, resolvedFood);
    if (!rescaled) {
      Alert.alert("Invalid Input", "Food name and positive quantity are required.");
      return;
    }

    const savedMealKey = editMeal || editingEntry.meal_type || "lunch";
    setSavingEdit(true);
    try {
      await onUpdateDiaryEntry(editingEntry.id, {
        food_name: editName.trim(),
        meal_type: savedMealKey,
        ...rescaled
      });
      setEditingEntry(null);
      setFeedbackMsg(`Updated entry in ${savedMealKey}.`);
      const targetY = mealOffsetsRef.current[savedMealKey];
      if (Number.isFinite(targetY)) {
        scrollToY(Math.max(0, targetY - 12));
      }
    } finally {
      setSavingEdit(false);
    }
  };

  const commitCustomFoodEdit = async () => {
    if (!editingCustom || !onUpdateCustomFood) return;
    const srv = Number(editCfServing);
    if (!editCfName.trim() || !Number.isFinite(srv) || srv <= 0) {
      Alert.alert("Invalid Input", "Name and positive serving size are required.");
      return;
    }
    const parseOpt = (s) => {
      const t = String(s ?? "").trim();
      if (!t) return null;
      const n = Number(t);
      return Number.isFinite(n) && n >= 0 ? n : Number.NaN;
    };
    const kc = parseOpt(editCfKcal);
    const pr = parseOpt(editCfProtein);
    if (Number.isNaN(kc) || Number.isNaN(pr)) {
      Alert.alert("Invalid Nutrition", "Calories and protein must be 0 or greater.");
      return;
    }
    setSavingEdit(true);
    try {
      await onUpdateCustomFood(editingCustom.id, {
        food_name: editCfName.trim(),
        brand: editCfBrand.trim(),
        serving_size: srv,
        calories_kcal: kc,
        protein_g: pr
      });
      setEditingCustom(null);
      setFeedbackMsg("Custom food updated.");
    } catch (err) {
      Alert.alert("Update Failed", err?.message || "Could not update custom food.");
    } finally {
      setSavingEdit(false);
    }
  };

  const confirmDeleteDiary = (entry) => {
    Alert.alert("Delete Food Entry", `Remove "${entry.food_name}" from your diary?`, [
      { text: "Cancel", style: "cancel" },
      { text: "Delete", style: "destructive", onPress: () => onDeleteDiaryEntry(entry.id) }
    ]);
  };

  const confirmDeleteScan = (scan) => {
    Alert.alert("Delete Scan Record", `Remove "${scan.confirmed_food_name || scan.scanned_food_name}" from history?`, [
      { text: "Cancel", style: "cancel" },
      { text: "Delete", style: "destructive", onPress: () => onDeleteScanItem(scan.id) }
    ]);
  };

  const inputStyle = buildInputStyle(theme, { paddingVertical: 9, fontSize: 13.5 });

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: theme.bg }}>
      <StatusBar backgroundColor={theme.bg} barStyle={theme.statusBarStyle} />
      <TopNavBar
        theme={theme}
        title="Daily Nutrition"
        leftLabel={backLabel || "← Home"}
        onLeft={onBack}
        rightLabel="+ Add"
        onRight={() => onOpenManualEntry(null)}
      />

      <ScrollView
        ref={scrollViewRef}
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={{
          padding: SPACING.lg,
          maxWidth: 620,
          width: "100%",
          alignSelf: "center",
          paddingBottom: 42
        }}
      >
        {!userSession && (
          <AppCard theme={theme} style={{ marginBottom: SPACING.md, backgroundColor: theme.surfaceMuted }}>
            <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
              <View style={{ flex: 1 }}>
                <Text style={{ color: theme.text, fontSize: 13.5, fontWeight: "800" }}>Local Tracking Active</Text>
                <Text style={{ color: theme.textSecondary, fontSize: 12 }}>
                  Saved on this device. Sign in anytime to sync across sessions.
                </Text>
              </View>
              <SecondaryButton theme={theme} label="Sign In" onPress={onOpenAuth} />
            </View>
          </AppCard>
        )}
          <>
            {/* SUB-TABS */}
            <View
              style={{
                flexDirection: "row",
                backgroundColor: theme.surfaceMuted,
                borderRadius: RADII.md,
                padding: 4,
                marginBottom: SPACING.md
              }}
            >
              {[
                { key: "diary", label: `Daily (${filteredDiary.length})` },
                { key: "trends", label: "Trends" },
                { key: "favorites", label: `★ Favs (${favoriteFoods.length})` },
                { key: "custom", label: `Custom (${customFoods.length})` },
                { key: "scans", label: `Scans (${filteredHistory.length})` }
              ].map((t) => {
                const active = subTab === t.key;
                return (
                  <TouchableOpacity
                    key={t.key}
                    onPress={() => {
                      setFeedbackMsg("");
                      setLocalErrorMsg("");
                      setSubTab(t.key);
                    }}
                    style={{
                      flex: 1,
                      paddingVertical: 9,
                      borderRadius: RADII.sm,
                      backgroundColor: active ? theme.surface : "transparent",
                      alignItems: "center"
                    }}
                  >
                    <Text numberOfLines={1} style={{ color: active ? theme.primary : theme.textSecondary, fontWeight: "800", fontSize: 11 }}>
                      {t.label}
                    </Text>
                  </TouchableOpacity>
                );
              })}
            </View>

            {/* DATE SWITCHER & FILTERS (STITCH DAILY NUTRITION) */}
            <AppCard theme={theme} style={{ marginBottom: SPACING.md, padding: SPACING.md }}>
              {(subTab === "diary" || subTab === "trends" || subTab === "scans") && (
                <>
                  <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                    <Text style={[TYPOGRAPHY.title, { color: theme.text }]}>
                      📅 {showAllDates ? "All Dates" : formatFriendlyDayLabel(dateFilter)}
                    </Text>
                    {dateStatus !== "today" && !showAllDates ? (
                      <TouchableOpacity
                        onPress={() => {
                          updateDateFilter(todayIsoDate());
                          setShowAllDates(false);
                        }}
                        style={{
                          paddingHorizontal: 10,
                          paddingVertical: 4,
                          borderRadius: RADII.pill,
                          backgroundColor: theme.primarySoft
                        }}
                      >
                        <Text style={{ color: theme.primary, fontSize: 11.5, fontWeight: "800" }}>Jump to Today</Text>
                      </TouchableOpacity>
                    ) : null}
                  </View>

                  <View style={{ flexDirection: "row", gap: 6, marginBottom: 8, alignItems: "center" }}>
                    <SecondaryButton
                      theme={theme}
                      label="←"
                      onPress={() => {
                        updateDateFilter(shiftIsoDate(dateFilter, -1));
                        setShowAllDates(false);
                      }}
                    />
                    <TextInput
                      style={[inputStyle, TABULAR_NUMS, { flex: 1, textAlign: "center", fontWeight: "700" }]}
                      value={dateFilter}
                      onChangeText={(v) => {
                        updateDateFilter(v);
                        setShowAllDates(false);
                      }}
                      placeholder="YYYY-MM-DD"
                      placeholderTextColor={theme.textMuted}
                    />
                    <SecondaryButton
                      theme={theme}
                      label="→"
                      onPress={() => {
                        updateDateFilter(shiftIsoDate(dateFilter, 1));
                        setShowAllDates(false);
                      }}
                    />
                    {subTab === "diary" && (
                      <SecondaryButton
                        theme={theme}
                        label={showAllDates ? "All ✓" : "All"}
                        onPress={() => setShowAllDates((prev) => !prev)}
                      />
                    )}
                    <SecondaryButton theme={theme} label="↻" onPress={onRefresh} />
                  </View>

                  {!showAllDates && dateStatus !== "today" ? (
                    <View
                      style={{
                        backgroundColor: dateStatus === "future" ? theme.infoBg : theme.warningBg,
                        borderRadius: RADII.sm,
                        paddingHorizontal: 10,
                        paddingVertical: 6,
                        marginBottom: 8
                      }}
                    >
                      <Text
                        style={{
                          color: dateStatus === "future" ? theme.info : theme.warning,
                          fontSize: 11.5,
                          fontWeight: "700"
                        }}
                      >
                        {dateStatus === "future"
                          ? "Future date selected — upcoming meal plans have no logs yet."
                          : `Viewing historical log for ${dateFilter}.`}
                      </Text>
                    </View>
                  ) : null}
                </>
              )}

              <TextInput
                style={inputStyle}
                value={categoryFilter}
                onChangeText={setCategoryFilter}
                placeholder="Search or filter by food name, brand, category..."
                placeholderTextColor={theme.textMuted}
              />

              {(subTab === "favorites" || subTab === "custom") && (
                <View style={{ marginTop: 10, gap: 8 }}>
                  <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 6 }}>
                    <View style={{ flexDirection: "row", alignItems: "center", flexWrap: "wrap", gap: 6 }}>
                      <Text style={{ color: theme.textMuted, fontSize: 11, fontWeight: "700" }}>QUICK-ADD TO:</Text>
                      {MEAL_TYPES.map((m) => (
                        <TouchableOpacity
                          key={m.key}
                          onPress={() => setQuickMeal(m.key)}
                          style={{
                            paddingHorizontal: 9,
                            paddingVertical: 4,
                            borderRadius: RADII.pill,
                            backgroundColor: quickMeal === m.key ? theme.primary : theme.surfaceMuted
                          }}
                        >
                          <Text style={{ color: quickMeal === m.key ? theme.primaryText : theme.textSecondary, fontSize: 11, fontWeight: "700" }}>
                            {m.label}
                          </Text>
                        </TouchableOpacity>
                      ))}
                    </View>

                    <View style={{ flexDirection: "row", gap: 6 }}>
                      {[
                        { key: "recent", label: "Recent" },
                        { key: "az", label: "A–Z" }
                      ].map((srt) => (
                        <TouchableOpacity
                          key={srt.key}
                          onPress={() => setSavedSortMode(srt.key)}
                          style={{
                            paddingHorizontal: 9,
                            paddingVertical: 4,
                            borderRadius: RADII.pill,
                            borderWidth: 1,
                            borderColor: savedSortMode === srt.key ? theme.primary : theme.border,
                            backgroundColor: savedSortMode === srt.key ? theme.primarySoft : theme.surface
                          }}
                        >
                          <Text style={{ color: savedSortMode === srt.key ? theme.primary : theme.textSecondary, fontSize: 11, fontWeight: "700" }}>
                            {srt.label}
                          </Text>
                        </TouchableOpacity>
                      ))}
                    </View>
                  </View>
                </View>
              )}
            </AppCard>

            <ErrorBanner theme={theme} message={localErrorMsg || errorMsg} onRetry={onRefresh} />
            <SuccessBanner theme={theme} message={feedbackMsg} />

            {/* INLINE EDIT DIARY ENTRY CARD */}
            <View
              onLayout={(e) => {
                editCardYRef.current = e?.nativeEvent?.layout?.y || 0;
              }}
            >
              {editingEntry && (
                <AppCard theme={theme} style={{ marginBottom: SPACING.md, borderColor: theme.primary }}>
                <Text style={[TYPOGRAPHY.title, { color: theme.primary, marginBottom: SPACING.sm }]}>
                  Edit Diary Entry (Auto-Scales Nutrition)
                </Text>
                <TextInput
                  style={[inputStyle, { marginBottom: SPACING.sm }]}
                  value={editName}
                  onChangeText={setEditName}
                  placeholder="Food name"
                  placeholderTextColor={theme.textMuted}
                />
                <View style={{ flexDirection: "row", gap: 8, marginBottom: SPACING.sm }}>
                  <TextInput
                    style={[inputStyle, { width: 95 }]}
                    value={editQty}
                    onChangeText={setEditQty}
                    keyboardType="decimal-pad"
                  />
                  <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6 }}>
                    {SERVING_UNITS.map((u) => (
                      <TouchableOpacity
                        key={u.key}
                        onPress={() => setEditUnit(u.key)}
                        style={{
                          paddingHorizontal: 10,
                          paddingVertical: 8,
                          borderRadius: RADII.md,
                          backgroundColor: editUnit === u.key ? theme.primary : theme.surfaceMuted
                        }}
                      >
                        <Text style={{ color: editUnit === u.key ? theme.primaryText : theme.text, fontSize: 12, fontWeight: "700" }}>
                          {u.key}
                        </Text>
                      </TouchableOpacity>
                    ))}
                  </ScrollView>
                </View>
                <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 6, marginBottom: SPACING.md }}>
                  {MEAL_TYPES.map((m) => (
                    <TouchableOpacity
                      key={m.key}
                      onPress={() => setEditMeal(m.key)}
                      style={{
                        paddingHorizontal: 10,
                        paddingVertical: 6,
                        borderRadius: RADII.pill,
                        backgroundColor: editMeal === m.key ? theme.primary : theme.surfaceMuted
                      }}
                    >
                      <Text style={{ color: editMeal === m.key ? theme.primaryText : theme.text, fontSize: 12, fontWeight: "700" }}>
                        {m.label}
                      </Text>
                    </TouchableOpacity>
                  ))}
                </View>
                <View style={{ flexDirection: "row", gap: 8 }}>
                  <PrimaryButton theme={theme} label="Save Changes" loading={savingEdit} onPress={commitEdit} style={{ flex: 1 }} />
                  <SecondaryButton theme={theme} label="Cancel" onPress={() => setEditingEntry(null)} />
                </View>
              </AppCard>
            )}
            </View>

            {/* INLINE EDIT CUSTOM FOOD CARD */}
            {editingCustom && (
              <AppCard theme={theme} style={{ marginBottom: SPACING.md, borderColor: theme.primary }}>
                <Text style={[TYPOGRAPHY.title, { color: theme.primary, marginBottom: SPACING.sm }]}>
                  Edit Saved Custom Food
                </Text>
                <TextInput style={[inputStyle, { marginBottom: SPACING.sm }]} value={editCfName} onChangeText={setEditCfName} placeholder="Food name" placeholderTextColor={theme.textMuted} />
                <TextInput style={[inputStyle, { marginBottom: SPACING.sm }]} value={editCfBrand} onChangeText={setEditCfBrand} placeholder="Brand (optional)" placeholderTextColor={theme.textMuted} />
                <View style={{ flexDirection: "row", gap: 8, marginBottom: SPACING.md }}>
                  <TextInput style={[inputStyle, { flex: 1 }]} value={editCfServing} onChangeText={setEditCfServing} keyboardType="decimal-pad" placeholder="Serving qty" placeholderTextColor={theme.textMuted} />
                  <TextInput style={[inputStyle, { flex: 1 }]} value={editCfKcal} onChangeText={setEditCfKcal} keyboardType="decimal-pad" placeholder="Kcal" placeholderTextColor={theme.textMuted} />
                  <TextInput style={[inputStyle, { flex: 1 }]} value={editCfProtein} onChangeText={setEditCfProtein} keyboardType="decimal-pad" placeholder="Protein g" placeholderTextColor={theme.textMuted} />
                </View>
                <View style={{ flexDirection: "row", gap: 8 }}>
                  <PrimaryButton theme={theme} label="Save Custom Food" loading={savingEdit} onPress={commitCustomFoodEdit} style={{ flex: 1 }} />
                  <SecondaryButton theme={theme} label="Cancel" onPress={() => setEditingCustom(null)} />
                </View>
              </AppCard>
            )}

            {loading ? (
              <ActivityIndicator color={theme.primary} style={{ marginVertical: 28 }} />
            ) : subTab === "trends" ? (
              <>
                <View
                  style={{
                    flexDirection: "row",
                    backgroundColor: theme.surfaceMuted,
                    borderRadius: RADII.md,
                    padding: 4,
                    marginBottom: SPACING.md
                  }}
                >
                  {[
                    { key: "weekly", label: "Weekly (Last 7 Days)" },
                    { key: "monthly", label: "Monthly (Last 30 Days)" }
                  ].map((p) => {
                    const active = trendPeriod === p.key;
                    return (
                      <TouchableOpacity
                        key={p.key}
                        onPress={() => setTrendPeriod(p.key)}
                        style={{
                          flex: 1,
                          paddingVertical: 9,
                          borderRadius: RADII.sm,
                          backgroundColor: active ? theme.surface : "transparent",
                          alignItems: "center"
                        }}
                      >
                        <Text style={{ color: active ? theme.primary : theme.textSecondary, fontWeight: "800", fontSize: 12 }}>
                          {p.label}
                        </Text>
                      </TouchableOpacity>
                    );
                  })}
                </View>

                <AppCard theme={theme} style={{ backgroundColor: theme.heroCard, marginBottom: SPACING.md }}>
                  <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
                    <Text style={[TYPOGRAPHY.micro, { color: "#A7D7BE" }]}>
                      {periodSummary.start_date} → {periodSummary.end_date}
                    </Text>
                    <StatusBadge
                      theme={theme}
                      label={`${periodSummary.logged_days}/${periodSummary.total_days} food days`}
                      tone="success"
                    />
                  </View>
                  <View style={{ flexDirection: "row", gap: 12, marginTop: SPACING.md }}>
                    <View style={{ flex: 1 }}>
                      <Text style={{ color: "#B8D0C2", fontSize: 12 }}>Avg Calories / Active Day</Text>
                      <Text style={{ color: "#FFFFFF", fontSize: 24, fontWeight: "800" }}>
                        {periodSummary.averages_per_logged_day
                          ? `${Math.round(periodSummary.averages_per_logged_day.calories_kcal)} kcal`
                          : "—"}
                      </Text>
                      <Text style={{ color: "#8ED9B0", fontSize: 11.5 }}>
                        Empty days excluded ({periodSummary.total_entries} meals)
                      </Text>
                    </View>
                    <View style={{ flex: 1 }}>
                      <Text style={{ color: "#B8D0C2", fontSize: 12 }}>Avg Water / Active Day</Text>
                      <Text style={{ color: "#FFFFFF", fontSize: 24, fontWeight: "800" }}>
                        {periodSummary.water_summary.avg_per_water_day_ml !== null
                          ? `${Math.round(periodSummary.water_summary.avg_per_water_day_ml)} ml`
                          : "—"}
                      </Text>
                      <Text style={{ color: "#8ED9B0", fontSize: 11.5 }}>
                        {periodSummary.water_summary.days_logged} day(s) logged
                      </Text>
                    </View>
                  </View>
                  <Text style={{ color: "#D6EFE1", fontSize: 12, marginTop: SPACING.md }}>
                    {periodSummary.averages_per_logged_day
                      ? `Avg P ${periodSummary.averages_per_logged_day.protein_g}g • C ${periodSummary.averages_per_logged_day.carbs_g}g • F ${periodSummary.averages_per_logged_day.fat_g}g • Fibre ${periodSummary.averages_per_logged_day.fiber_g !== null ? `${periodSummary.averages_per_logged_day.fiber_g}g` : "Unavailable"}`
                      : "Log meals to see macro & fibre averages."}
                  </Text>
                  {periodSummary.weight_trend.entry_count > 0 && (
                    <Text style={{ color: "#A7D7BE", fontSize: 12, marginTop: 4 }}>
                      Weight: {periodSummary.weight_trend.end_kg} kg
                      {periodSummary.weight_trend.change_kg !== null
                        ? ` (${periodSummary.weight_trend.change_kg > 0 ? "+" : ""}${periodSummary.weight_trend.change_kg} kg in window)`
                        : " (1 entry in window)"}
                    </Text>
                  )}
                </AppCard>

                {/* 4 READABLE TREND CHARTS: CALORIES, PROTEIN, WATER, WEIGHT */}
                {[
                  { key: "calories_kcal", title: "1. Daily Calorie Consumption", unit: "kcal", color: theme.primary },
                  { key: "protein_g", title: "2. Protein Trends", unit: "g", color: "#15804E" },
                  { key: "water_ml", title: "3. Water Intake Trends", unit: "ml", color: theme.waterColor }
                ].map((chart) => {
                  const dailySeries = Array.isArray(periodSummary?.daily_series) ? periodSummary.daily_series : [];
                  const series = trendPeriod === "monthly" ? dailySeries.slice(-14) : dailySeries;
                  const maxVal = Math.max(1, ...series.map((d) => Number(d[chart.key] || 0)));
                  const hasAny = series.some((d) => Number(d[chart.key] || 0) > 0);
                  return (
                    <AppCard key={chart.key} theme={theme} style={{ marginBottom: SPACING.md }}>
                      <Text style={[TYPOGRAPHY.title, { color: theme.text, marginBottom: SPACING.sm }]}>{chart.title}</Text>
                      {!hasAny ? (
                        <Text style={{ color: theme.textSecondary, fontSize: 12.5 }}>
                          No {chart.unit === "ml" ? "water" : "meal"} records in this {trendPeriod === "monthly" ? "30-day" : "7-day"} range.
                        </Text>
                      ) : (
                        <View style={{ flexDirection: "row", alignItems: "flex-end", justifyContent: "space-between", height: 108, paddingTop: 10 }}>
                          {series.map((d) => {
                            const val = Number(d[chart.key] || 0);
                            const barH = val > 0 ? Math.max(8, Math.round((val / maxVal) * 74)) : 4;
                            return (
                              <TouchableOpacity
                                key={`${chart.key}-${d.date}`}
                                onPress={() => updateDateFilter(d.date)}
                                style={{ flex: 1, alignItems: "center", justifyContent: "flex-end" }}
                              >
                                <Text style={{ color: theme.textMuted, fontSize: 8.5, marginBottom: 3 }}>
                                  {val > 0 ? Math.round(val) : ""}
                                </Text>
                                <View
                                  style={{
                                    width: trendPeriod === "monthly" ? 10 : 18,
                                    height: barH,
                                    borderRadius: 5,
                                    backgroundColor: val > 0 ? chart.color : theme.surfaceMuted
                                  }}
                                />
                                <Text style={{ color: theme.textSecondary, fontSize: 9, marginTop: 4 }}>
                                  {formatShortChartDateLabel(d)}
                                </Text>
                              </TouchableOpacity>
                            );
                          })}
                        </View>
                      )}
                    </AppCard>
                  );
                })}

                <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
                  <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: SPACING.sm }}>
                    <Text style={[TYPOGRAPHY.title, { color: theme.text }]}>4. Weight History</Text>
                    {onOpenWaterWeight && (
                      <TouchableOpacity onPress={() => onOpenWaterWeight("weight")}>
                        <Text style={{ color: theme.primary, fontSize: 12, fontWeight: "800" }}>Manage Weight →</Text>
                      </TouchableOpacity>
                    )}
                  </View>
                  {normalizeWeightChartPoints(periodSummary?.weight_series).length === 0 ? (
                    <Text style={{ color: theme.textSecondary, fontSize: 12.5 }}>
                      No body weight entries in this {trendPeriod === "monthly" ? "30-day" : "7-day"} range.
                    </Text>
                  ) : (() => {
                    const wPts = normalizeWeightChartPoints(periodSummary?.weight_series).slice(-14);
                    const minW = Math.min(...wPts.map((p) => p.weight_kg));
                    const maxW = Math.max(...wPts.map((p) => p.weight_kg));
                    const spanW = Math.max(0.5, maxW - minW);
                    return (
                      <View style={{ flexDirection: "row", alignItems: "flex-end", justifyContent: "space-between", height: 108, paddingTop: 10 }}>
                        {wPts.map((pt, idx) => {
                          const barH = Math.max(16, Math.round(20 + ((pt.weight_kg - minW) / spanW) * 58));
                          return (
                            <View key={`wt-${pt.date ?? idx}-${idx}`} style={{ flex: 1, alignItems: "center", justifyContent: "flex-end" }}>
                              <Text style={{ color: theme.textMuted, fontSize: 8.5, marginBottom: 3 }}>{pt.weight_kg}</Text>
                              <View style={{ width: 16, height: barH, borderRadius: 5, backgroundColor: theme.primary }} />
                              <Text style={{ color: theme.textSecondary, fontSize: 9, marginTop: 4 }}>{pt.label || formatShortChartDateLabel(pt)}</Text>
                            </View>
                          );
                        })}
                      </View>
                    );
                  })()}
                </AppCard>

                <DisclaimerNote theme={theme} text={periodSummary.disclaimer} />
              </>
            ) : subTab === "diary" ? (
              <>
                {/* STITCH DAILY NUTRITION FOREST HERO CARD (CALORIES, MACROS, FIBRE & GOALS) */}
                <AppCard theme={theme} style={{ backgroundColor: theme.heroCard, marginBottom: SPACING.md }}>
                  <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                    <Text style={[TYPOGRAPHY.micro, { color: "#9CE0BE" }]}>
                      DAILY NUTRITION ({showAllDates ? "Filtered" : formatFriendlyDayLabel(dateFilter)})
                    </Text>
                    <TouchableOpacity
                      onPress={openGoalEditor}
                      style={{
                        backgroundColor: "rgba(255,255,255,0.12)",
                        paddingHorizontal: 10,
                        paddingVertical: 5,
                        borderRadius: RADII.pill
                      }}
                    >
                      <Text style={{ color: "#FFFFFF", fontSize: 12, fontWeight: "800" }}>
                        {showGoalEditor ? "Close Goals" : "⚙ Edit Goals"}
                      </Text>
                    </TouchableOpacity>
                  </View>

                  <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
                    <View style={{ flex: 1 }}>
                      <Text style={{ color: "#CBE7D6", fontSize: 12, fontWeight: "700" }}>Calories Consumed</Text>
                      <Text style={[TABULAR_NUMS, { color: "#FFFFFF", fontSize: 27, fontWeight: "900", marginTop: 2 }]}>
                        {Math.round(dayTotals.kcal)}{" "}
                        <Text style={{ color: "#A7CDB9", fontSize: 14, fontWeight: "700" }}>
                          / {Math.round(activeGoals.calories_kcal)} kcal
                        </Text>
                      </Text>
                      <View style={{ marginTop: 6, alignSelf: "flex-start" }}>
                        <StatusBadge
                          theme={theme}
                          label={
                            calProg.isExceeded
                              ? `+${calProg.exceededBy} over (${calProg.pct}%)`
                              : `${calProg.remaining} left (${calProg.pct}%)`
                          }
                          tone={calProg.isExceeded ? "warning" : "success"}
                        />
                      </View>
                    </View>

                    <CalorieProgressRing
                      consumed={dayTotals.kcal}
                      goal={activeGoals.calories_kcal}
                      size={84}
                      strokeWidth={7}
                      trackColor="rgba(255,255,255,0.16)"
                      progressColor="#34D399"
                      exceededColor="#FBBF24"
                    />
                  </View>

                  <View style={{ height: 7, borderRadius: RADII.pill, backgroundColor: "rgba(255,255,255,0.14)", overflow: "hidden", marginTop: 12, marginBottom: 12 }}>
                    <View
                      style={{
                        height: "100%",
                        width: `${calProg.barPct}%`,
                        backgroundColor: calProg.isExceeded ? "#FBBF24" : "#34D399",
                        borderRadius: RADII.pill
                      }}
                    />
                  </View>

                  {/* 2x2 MACRO GRID (PROTEIN, CARBS, FAT, FIBRE) */}
                  <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
                    {[
                      { label: "Protein", cur: dayTotals.pro, goal: activeGoals.protein_g, color: theme.proteinColor, available: true },
                      { label: "Carbs", cur: dayTotals.carbs, goal: activeGoals.carbs_g, color: theme.carbsColor, available: true },
                      { label: "Fat", cur: dayTotals.fat, goal: activeGoals.fat_g, color: theme.fatColor, available: true },
                      {
                        label: "Fibre",
                        cur: dayTotals.fiber,
                        goal: activeGoals.fiber_g,
                        color: theme.fiberColor,
                        available: dayTotals.hasFiber
                      }
                    ].map((m) => {
                      const pct = m.available ? Math.min(100, Math.max(0, Math.round((Number(m.cur) / Math.max(1, Number(m.goal))) * 100))) : 0;
                      const rem = Math.max(0, Math.round(Number(m.goal) - Number(m.cur)));
                      return (
                        <View
                          key={m.label}
                          style={{
                            width: "48.5%",
                            flexGrow: 1,
                            backgroundColor: "rgba(255,255,255,0.08)",
                            borderRadius: RADII.md,
                            padding: 10
                          }}
                        >
                          <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
                            <Text style={{ color: "#CBE7D6", fontSize: 12, fontWeight: "700" }}>{m.label}</Text>
                            <View style={{ width: 8, height: 8, borderRadius: 99, backgroundColor: m.color }} />
                          </View>
                          <Text style={[TABULAR_NUMS, { color: "#FFFFFF", fontSize: 14, fontWeight: "800", marginTop: 3 }]}>
                            {m.available ? `${Math.round(m.cur * 10) / 10} / ${m.goal} g` : `Unavailable / ${activeGoals.fiber_g} g`}
                          </Text>
                          <View style={{ height: 4, borderRadius: 999, backgroundColor: "rgba(255,255,255,0.14)", overflow: "hidden", marginTop: 6 }}>
                            <View style={{ height: "100%", width: `${pct}%`, backgroundColor: m.color, borderRadius: 999 }} />
                          </View>
                          <Text style={{ color: "#9CE0BE", fontSize: 10.5, fontWeight: "600", marginTop: 4 }}>
                            {m.available ? `${rem} g left` : "Missing from logs"}
                          </Text>
                        </View>
                      );
                    })}
                  </View>
                </AppCard>

                {/* WATER TRACKING CARD */}
                <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
                  <View style={{ borderTopWidth: 0 }}>
                    <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 4 }}>
                      <Text style={{ color: theme.waterColor, fontSize: 14, fontWeight: "800" }}>
                        💧 Water: {daySummary.water_summary.total_ml} / {daySummary.water_summary.goal_ml} ml
                      </Text>
                      <Text style={[TABULAR_NUMS, { color: theme.textMuted, fontSize: 11.5, fontWeight: "700" }]}>
                        {daySummary.water_summary.is_exceeded
                          ? `0 ml left (+${daySummary.water_summary.exceeded_ml} ml)`
                          : `${daySummary.water_summary.remaining_ml} ml left`}
                      </Text>
                    </View>
                    <View style={{ height: 7, borderRadius: RADII.pill, backgroundColor: theme.surfaceMuted, overflow: "hidden", marginBottom: 8 }}>
                      <View
                        style={{
                          height: "100%",
                          width: `${daySummary.water_summary.bar_pct}%`,
                          backgroundColor: theme.waterColor,
                          borderRadius: RADII.pill
                        }}
                      />
                    </View>
                    {onAddWater && (
                      <View style={{ flexDirection: "row", gap: 6, marginBottom: 6 }}>
                        {QUICK_WATER_AMOUNTS.map((ml) => (
                          <TouchableOpacity
                            key={ml}
                            disabled={savingWater}
                            onPress={() => handleQuickWater(ml)}
                            style={{
                              flex: 1,
                              backgroundColor: theme.waterBg,
                              borderRadius: RADII.md,
                              paddingVertical: 8,
                              alignItems: "center"
                            }}
                          >
                            <Text style={[TABULAR_NUMS, { color: theme.waterColor, fontSize: 11.5, fontWeight: "800" }]}>+{ml}ml</Text>
                          </TouchableOpacity>
                        ))}
                      </View>
                    )}
                    {onAddWater && (
                      <View style={{ flexDirection: "row", gap: 8, marginTop: 4 }}>
                        <TextInput
                          style={[inputStyle, { flex: 1 }]}
                          value={customWaterText}
                          onChangeText={setCustomWaterText}
                          keyboardType="number-pad"
                          placeholder="Custom ml"
                          placeholderTextColor={theme.textMuted}
                        />
                        <SecondaryButton theme={theme} label="+ Water" onPress={() => handleQuickWater(customWaterText)} />
                        {onOpenWaterWeight && (
                          <SecondaryButton theme={theme} label="⚖️ Weight" onPress={() => onOpenWaterWeight("weight")} />
                        )}
                      </View>
                    )}
                    {dayWaterEntries.length > 0 && onDeleteWater && (
                      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 6, marginTop: 8 }}>
                        {dayWaterEntries.map((w) => (
                          <TouchableOpacity
                            key={`dw-${w.id}`}
                            onPress={() => onDeleteWater(w.id)}
                            style={{
                              paddingHorizontal: 8,
                              paddingVertical: 4,
                              borderRadius: RADII.pill,
                              backgroundColor: theme.surfaceMuted
                            }}
                          >
                            <Text style={{ color: theme.textSecondary, fontSize: 11 }}>
                              💧 {w.amount_ml}ml ({w.consumed_time}) ✕
                            </Text>
                          </TouchableOpacity>
                        ))}
                      </View>
                    )}
                  </View>

                  {onOpenDashboard && (
                    <TouchableOpacity onPress={onOpenDashboard} style={{ marginTop: 10 }}>
                      <Text style={{ color: theme.primary, fontSize: 12, fontWeight: "800" }}>
                        📊 Open Detailed Nutrition Dashboard &amp; Trends →
                      </Text>
                    </TouchableOpacity>
                  )}
                </AppCard>

                {/* DAILY NUTRITION DETAILS & MEAL CONTRIBUTION */}
                {filteredDiary.length > 0 && (
                  <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
                    <Text style={[TYPOGRAPHY.title, { color: theme.text, marginBottom: 8 }]}>
                      Daily Nutrition Details &amp; Meal Split
                    </Text>
                    <View style={{ flexDirection: "row", gap: 8, marginBottom: 10 }}>
                      <View style={{ flex: 1, backgroundColor: theme.surfaceContainerLow || theme.surfaceMuted, borderRadius: RADII.md, padding: 10 }}>
                        <Text style={{ color: theme.textSecondary, fontSize: 11.5, fontWeight: "700" }}>Total Sugars</Text>
                        <Text style={[TABULAR_NUMS, { color: theme.text, fontSize: 15, fontWeight: "800", marginTop: 2 }]}>
                          {dayTotals.hasSugars ? `${formatNutritionValue(dayTotals.sugars, 1)} g` : "Not reported"}
                        </Text>
                      </View>
                      <View style={{ flex: 1, backgroundColor: theme.surfaceContainerLow || theme.surfaceMuted, borderRadius: RADII.md, padding: 10 }}>
                        <Text style={{ color: theme.textSecondary, fontSize: 11.5, fontWeight: "700" }}>Total Sodium</Text>
                        <Text style={[TABULAR_NUMS, { color: theme.text, fontSize: 15, fontWeight: "800", marginTop: 2 }]}>
                          {dayTotals.hasSodium ? `${formatNutritionValue(dayTotals.sodium, 0)} mg` : "Not reported"}
                        </Text>
                      </View>
                    </View>
                    <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
                      {mealShares.map((ms) => (
                        <View
                          key={ms.key}
                          style={{
                            width: "48.5%",
                            backgroundColor: theme.surfaceMuted,
                            borderRadius: RADII.sm,
                            paddingHorizontal: 10,
                            paddingVertical: 7
                          }}
                        >
                          <Text style={[TABULAR_NUMS, { color: theme.text, fontSize: 12, fontWeight: "700" }]}>
                            {ms.label}: {ms.kcal} kcal ({ms.pct}%)
                          </Text>
                        </View>
                      ))}
                    </View>
                  </AppCard>
                )}

                {/* INLINE DAILY TARGETS EDITOR */}
                {showGoalEditor && (
                  <AppCard theme={theme} style={{ marginBottom: SPACING.md, borderColor: theme.primary }}>
                    <Text style={[TYPOGRAPHY.title, { color: theme.primary, marginBottom: SPACING.sm }]}>
                      Edit Daily Nutrition Targets
                    </Text>
                    <View style={{ flexDirection: "row", gap: 8, marginBottom: 8 }}>
                      <View style={{ flex: 1 }}>
                        <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 3 }]}>CALORIES</Text>
                        <TextInput style={inputStyle} value={goalCalText} onChangeText={setGoalCalText} keyboardType="number-pad" />
                      </View>
                      <View style={{ flex: 1 }}>
                        <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 3 }]}>WATER (ML)</Text>
                        <TextInput style={inputStyle} value={goalWaterText} onChangeText={setGoalWaterText} keyboardType="number-pad" />
                      </View>
                    </View>
                    <View style={{ flexDirection: "row", gap: 8, marginBottom: 8 }}>
                      <View style={{ flex: 1 }}>
                        <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 3 }]}>PROTEIN (G)</Text>
                        <TextInput style={inputStyle} value={goalProText} onChangeText={setGoalProText} keyboardType="decimal-pad" />
                      </View>
                      <View style={{ flex: 1 }}>
                        <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 3 }]}>CARBS (G)</Text>
                        <TextInput style={inputStyle} value={goalCarbText} onChangeText={setGoalCarbText} keyboardType="decimal-pad" />
                      </View>
                    </View>
                    <View style={{ flexDirection: "row", gap: 8, marginBottom: SPACING.md }}>
                      <View style={{ flex: 1 }}>
                        <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 3 }]}>FAT (G)</Text>
                        <TextInput style={inputStyle} value={goalFatText} onChangeText={setGoalFatText} keyboardType="decimal-pad" />
                      </View>
                      <View style={{ flex: 1 }}>
                        <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 3 }]}>FIBRE (G)</Text>
                        <TextInput style={inputStyle} value={goalFiberText} onChangeText={setGoalFiberText} keyboardType="decimal-pad" />
                      </View>
                    </View>
                    <View style={{ flexDirection: "row", gap: 8 }}>
                      <PrimaryButton theme={theme} label="Save Goals" loading={savingGoals} onPress={handleSaveGoalsSubmit} style={{ flex: 1 }} />
                      <SecondaryButton theme={theme} label="Cancel" onPress={() => setShowGoalEditor(false)} />
                    </View>
                  </AppCard>
                )}

                {filteredDiary.length === 0 ? (
                <EmptyStateCard
                  theme={theme}
                  emoji="🍽️"
                  title="No meals logged for this filter"
                  subtitle="Scan a dish or product, search foods, or tap '+ Add' above to log to Daily Nutrition."
                  actionLabel="Add Food Entry"
                  onAction={() => onOpenManualEntry(null)}
                />
              ) : (
                <>
                  {/* DAILY TOTAL SUMMARY STRIP */}
                  <AppCard theme={theme} style={{ marginBottom: SPACING.md, backgroundColor: theme.surfaceMuted }}>
                    <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
                      <Text style={{ color: theme.text, fontSize: 13.5, fontWeight: "800" }}>
                        {showAllDates ? "Filtered Daily Nutrition Total" : `Meals Summary (${dateFilter})`}
                      </Text>
                      <Text style={{ color: theme.primary, fontSize: 15, fontWeight: "800" }}>
                        {Math.round(dayTotals.kcal)} kcal
                      </Text>
                    </View>
                    <Text style={{ color: theme.textSecondary, fontSize: 12, marginTop: 3 }}>
                      Protein {Math.round(dayTotals.pro * 10) / 10}g • Carbs {Math.round(dayTotals.carbs * 10) / 10}g • Fat{" "}
                      {Math.round(dayTotals.fat * 10) / 10}g • Fibre{" "}
                      {dayTotals.hasFiber ? `${Math.round(dayTotals.fiber * 10) / 10}g` : "N/A"} ({filteredDiary.length} logs)
                    </Text>
                  </AppCard>

                  {/* MEAL-ORGANIZED SECTIONS: BREAKFAST, LUNCH, DINNER, SNACKS */}
                  {MEAL_TYPES.map((meal) => {
                    const mealRows = filteredDiary.filter((e) => (e.meal_type || "snacks") === meal.key);
                    const mealKcal = Math.round(mealRows.reduce((s, r) => s + Number(r.calories_kcal || 0), 0));
                    return (
                      <View
                        key={meal.key}
                        onLayout={(e) => {
                          mealOffsetsRef.current[meal.key] = e?.nativeEvent?.layout?.y || 0;
                        }}
                        style={{ marginBottom: SPACING.md }}
                      >
                        <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
                          <Text style={[TYPOGRAPHY.title, { color: theme.text }]}>
                            {meal.label} ({mealRows.length})
                          </Text>
                          <Text style={{ color: theme.primary, fontSize: 13, fontWeight: "800" }}>
                            {mealKcal} kcal
                          </Text>
                        </View>

                        {mealRows.length === 0 ? (
                          <TouchableOpacity
                            onPress={() => onOpenManualEntry(null, { initialTab: "custom", prefillCustomDraft: { mealType: meal.key } })}
                            style={{
                              borderWidth: 1,
                              borderStyle: "dashed",
                              borderColor: theme.borderStrong,
                              borderRadius: RADII.md,
                              paddingVertical: 10,
                              paddingHorizontal: SPACING.md
                            }}
                          >
                            <Text style={{ color: theme.textMuted, fontSize: 12.5, fontWeight: "600" }}>
                              + Add food to {meal.label}
                            </Text>
                          </TouchableOpacity>
                        ) : (
                          mealRows.map((e) => {
                            const meta = sourceMeta(e.entry_source);
                            const nutritionStatus = resolveDiaryNutritionStatusInfo(e);
                            const sourceLabel = nutritionStatus.isCalculatedEstimate
                              ? "Calculated Estimate (Needs Review)"
                              : nutritionStatus.label;
                            return (
                              <AppCard key={e.id} theme={theme} style={{ marginBottom: SPACING.sm }}>
                                <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "flex-start", gap: 8 }}>
                                  <View style={{ flex: 1 }}>
                                    <Text style={[TYPOGRAPHY.title, { color: theme.text }]}>{e.food_name}</Text>
                                    <Text style={{ color: theme.textSecondary, fontSize: 12, marginTop: 2 }}>
                                      {e.consumed_date} {e.consumed_time} • {e.quantity_value} {e.quantity_unit}
                                      {e.brand_or_region ? ` • ${e.brand_or_region}` : ""}
                                    </Text>
                                  </View>
                                  <StatusBadge theme={theme} label={meta.label} tone={meta.tone} />
                                </View>

                                <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginTop: 10 }}>
                                  <Text style={{ color: theme.primary, fontSize: 14, fontWeight: "800" }}>
                                    {e.calories_kcal !== null ? `${formatNutritionValue(e.calories_kcal, 0)} kcal` : "Calories unavailable"}
                                  </Text>
                                  <Text style={{ color: theme.textSecondary, fontSize: 12.5, fontWeight: "600" }}>
                                    P {e.protein_g !== null ? `${formatNutritionValue(e.protein_g, 1)}g` : "—"} • C{" "}
                                    {e.carbs_g !== null ? `${formatNutritionValue(e.carbs_g, 1)}g` : "—"} • F{" "}
                                    {e.fat_g !== null ? `${formatNutritionValue(e.fat_g, 1)}g` : "—"}
                                  </Text>
                                </View>

                                <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginTop: 10, paddingTop: 10, borderTopWidth: 1, borderTopColor: theme.border }}>
                                  <Text style={{ color: theme.textMuted, fontSize: 11.5, flex: 1, paddingRight: 8 }}>
                                    {sourceLabel}
                                    {e.food_category ? ` • ${e.food_category}` : ""}
                                    {e.barcode ? ` • #${e.barcode}` : ""}
                                  </Text>
                                  <View style={{ flexDirection: "row", gap: 12 }}>
                                    <TouchableOpacity onPress={() => startEdit(e)}>
                                      <Text style={{ color: theme.primary, fontSize: 13, fontWeight: "800" }}>Edit</Text>
                                    </TouchableOpacity>
                                    <TouchableOpacity onPress={() => confirmDeleteDiary(e)}>
                                      <Text style={{ color: theme.danger, fontSize: 13, fontWeight: "800" }}>Delete</Text>
                                    </TouchableOpacity>
                                  </View>
                                </View>
                              </AppCard>
                            );
                          })
                        )}
                      </View>
                    );
                  })}
                </>
              )}
              </>
            ) : subTab === "favorites" ? (
              sortedFavorites.length === 0 ? (
                <EmptyStateCard
                  theme={theme}
                  emoji="⭐"
                  title="No favorite foods saved yet"
                  subtitle="Open any Indian food or scanned product and tap '☆ Favorite' in the top bar for 1-tap logging."
                />
              ) : (
                sortedFavorites.map((f) => (
                  <AppCard key={f.id} theme={theme} style={{ marginBottom: SPACING.sm }}>
                    <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "flex-start", gap: 8 }}>
                      <View style={{ flex: 1 }}>
                        <Text style={[TYPOGRAPHY.title, { color: theme.text }]}>{f.food_name}</Text>
                        <Text style={{ color: theme.textSecondary, fontSize: 12, marginTop: 2 }}>
                          {f.brand_or_region || f.source_type} • {f.serving_quantity} {f.serving_unit}
                        </Text>
                      </View>
                      <StatusBadge theme={theme} label="★ Favorite" tone="success" />
                    </View>
                    <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginTop: 8, paddingTop: 8, borderTopWidth: 1, borderTopColor: theme.border }}>
                      <Text style={[TABULAR_NUMS, { color: theme.primary, fontSize: 13.5, fontWeight: "800" }]}>
                        {f.calories_kcal !== null ? `${formatNutritionValue(f.calories_kcal, 0)} kcal` : "Calories unavailable"}
                      </Text>
                      <Text style={[TABULAR_NUMS, { color: theme.textSecondary, fontSize: 12, fontWeight: "600" }]}>
                        P {f.protein_g !== null && f.protein_g !== undefined ? `${formatNutritionValue(f.protein_g, 1)}g` : "—"} • C{" "}
                        {f.carbs_g !== null && f.carbs_g !== undefined ? `${formatNutritionValue(f.carbs_g, 1)}g` : "—"} • F{" "}
                        {f.fat_g !== null && f.fat_g !== undefined ? `${formatNutritionValue(f.fat_g, 1)}g` : "—"}
                      </Text>
                    </View>
                    <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginTop: 10, gap: 8 }}>
                      <View style={{ flexDirection: "row", gap: 8, alignItems: "center" }}>
                        <SecondaryButton
                          theme={theme}
                          label={`+ Add to ${quickMeal}`}
                          onPress={async () => {
                            if (!onAddFavoriteToDiary) return;
                            await onAddFavoriteToDiary(f, quickMeal);
                            setFeedbackMsg(`Added "${f.food_name}" to ${quickMeal}.`);
                          }}
                        />
                        {onOpenFoodDetails && (
                          <SecondaryButton
                            theme={theme}
                            label="View Details"
                            onPress={() => {
                              const rec = mapFavoriteToDetailRecord(f);
                              if (rec) onOpenFoodDetails(rec, "favorites");
                            }}
                          />
                        )}
                      </View>
                      <TouchableOpacity onPress={() => onRemoveFavorite?.(f.id)}>
                        <Text style={{ color: theme.danger, fontSize: 13, fontWeight: "800" }}>Remove</Text>
                      </TouchableOpacity>
                    </View>
                  </AppCard>
                ))
              )
            ) : subTab === "custom" ? (
              sortedCustom.length === 0 ? (
                <EmptyStateCard
                  theme={theme}
                  emoji="📝"
                  title="No saved custom foods yet"
                  subtitle="When adding a manual food or product, keep 'Save to My Custom Foods library' checked to reuse it anytime."
                  actionLabel="Create Custom Food"
                  onAction={() => onOpenManualEntry(null, { initialTab: "custom" })}
                />
              ) : (
                <>
                  <PrimaryButton
                    theme={theme}
                    label="+ Add Custom Food"
                    onPress={() => onOpenManualEntry(null, { initialTab: "custom" })}
                    style={{ marginBottom: SPACING.md }}
                  />
                  {sortedCustom.map((c) => (
                  <AppCard key={c.id} theme={theme} style={{ marginBottom: SPACING.sm }}>
                    <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "flex-start", gap: 8 }}>
                      <View style={{ flex: 1 }}>
                        <Text style={[TYPOGRAPHY.title, { color: theme.text }]}>{c.food_name}</Text>
                        <Text style={{ color: theme.textSecondary, fontSize: 12, marginTop: 2 }}>
                          {c.brand || "User-Entered"} • {c.serving_size} {c.serving_unit} ({c.nutrition_basis})
                          {c.barcode ? ` • #${c.barcode}` : ""}
                        </Text>
                      </View>
                      <StatusBadge theme={theme} label="Custom Library" tone="info" />
                    </View>
                    <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginTop: 8, paddingTop: 8, borderTopWidth: 1, borderTopColor: theme.border }}>
                      <Text style={[TABULAR_NUMS, { color: theme.primary, fontSize: 13.5, fontWeight: "800" }]}>
                        {c.calories_kcal !== null ? `${formatNutritionValue(c.calories_kcal, 0)} kcal` : "Calories unavailable"}
                      </Text>
                      <Text style={[TABULAR_NUMS, { color: theme.textSecondary, fontSize: 12, fontWeight: "600" }]}>
                        P {c.protein_g !== null ? `${formatNutritionValue(c.protein_g, 1)}g` : "—"} • C{" "}
                        {c.carbs_g !== null ? `${formatNutritionValue(c.carbs_g, 1)}g` : "—"} • F{" "}
                        {c.fat_g !== null ? `${formatNutritionValue(c.fat_g, 1)}g` : "—"}
                      </Text>
                    </View>
                    <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginTop: 10, flexWrap: "wrap", gap: 8 }}>
                      <View style={{ flexDirection: "row", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                        <SecondaryButton
                          theme={theme}
                          label={`+ Add to ${quickMeal}`}
                          onPress={async () => {
                            if (!onAddCustomFoodToDiary) return;
                            await onAddCustomFoodToDiary(c, quickMeal);
                            setFeedbackMsg(`Added "${c.food_name}" to ${quickMeal}.`);
                          }}
                        />
                        {onOpenFoodDetails && (
                          <SecondaryButton
                            theme={theme}
                            label="View Details"
                            onPress={() => onOpenFoodDetails(mapCustomFoodToSearchRecord(c))}
                          />
                        )}
                        {onToggleFavorite && (() => {
                          const favCand = {
                            food_key: `custom_food:${String(c.food_name || "").toLowerCase()}|${String(c.brand || "").toLowerCase()}`,
                            source_type: "custom_food",
                            food_name: c.food_name,
                            brand_or_region: c.brand || "User-Entered",
                            food_category: c.food_category || "Custom Food",
                            barcode: c.barcode || "",
                            basis: c.nutrition_basis === "per_100ml" ? "per_100ml" : "per_100g",
                            serving_quantity: c.serving_size || 100,
                            serving_unit: c.serving_unit || "g",
                            calories_kcal: c.calories_kcal ?? null,
                            protein_g: c.protein_g ?? null,
                            carbs_g: c.carbs_g ?? null,
                            fat_g: c.fat_g ?? null,
                            fiber_g: c.fiber_g ?? null,
                            sugars_g: c.sugars_g ?? null,
                            sat_fat_g: c.sat_fat_g ?? null,
                            sodium_mg: c.sodium_mg ?? null,
                            nutrition_source_type: "user_entered_estimate"
                          };
                          const alreadyFav = isDuplicateFavorite(favoriteFoods, favCand);
                          return (
                            <TouchableOpacity
                              disabled={alreadyFav}
                              onPress={async () => {
                                await onToggleFavorite(favCand, false, null);
                                setFeedbackMsg(`Saved "${c.food_name}" to Favorites.`);
                              }}
                            >
                              <Text style={{ color: alreadyFav ? theme.textMuted : theme.primary, fontSize: 12.5, fontWeight: "800" }}>
                                {alreadyFav ? "★ Fav" : "☆ Fav"}
                              </Text>
                            </TouchableOpacity>
                          );
                        })()}
                      </View>
                      <View style={{ flexDirection: "row", gap: 12 }}>
                        <TouchableOpacity
                          onPress={() => {
                            setEditingCustom(c);
                            setEditCfName(c.food_name || "");
                            setEditCfBrand(c.brand || "");
                            setEditCfServing(String(c.serving_size || 100));
                            setEditCfKcal(c.calories_kcal !== null && c.calories_kcal !== undefined ? String(c.calories_kcal) : "");
                            setEditCfProtein(c.protein_g !== null && c.protein_g !== undefined ? String(c.protein_g) : "");
                          }}
                        >
                          <Text style={{ color: theme.primary, fontSize: 13, fontWeight: "800" }}>Edit</Text>
                        </TouchableOpacity>
                        <TouchableOpacity
                          onPress={() =>
                            Alert.alert("Delete Custom Food", `Remove "${c.food_name}" from your library?`, [
                              { text: "Cancel", style: "cancel" },
                              { text: "Delete", style: "destructive", onPress: () => onDeleteCustomFood?.(c.id) }
                            ])
                          }
                        >
                          <Text style={{ color: theme.danger, fontSize: 13, fontWeight: "800" }}>Delete</Text>
                        </TouchableOpacity>
                      </View>
                    </View>
                  </AppCard>
                  ))}
                </>
              )
            ) : filteredHistory.length === 0 ? (
              <>
                {onOpenFullHistory ? (
                  <SecondaryButton
                    theme={theme}
                    label="Open Searchable History & Filters →"
                    onPress={onOpenFullHistory}
                    style={{ marginBottom: SPACING.md }}
                  />
                ) : null}
                <EmptyStateCard
                  theme={theme}
                  emoji="🧾"
                  title="No scan history for this filter"
                  subtitle="Barcode scans, AI dish scans, and lookups saved on your device or account will appear here."
                />
              </>
            ) : (
              <>
                {onOpenFullHistory ? (
                  <SecondaryButton
                    theme={theme}
                    label="Open Searchable History & Filters →"
                    onPress={onOpenFullHistory}
                    style={{ marginBottom: SPACING.md }}
                  />
                ) : null}
                {filteredHistory.map((s) => (
                <AppCard key={s.id} theme={theme} style={{ marginBottom: SPACING.md }}>
                  <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "flex-start", gap: 8 }}>
                    <View style={{ flex: 1 }}>
                      <Text style={[TYPOGRAPHY.title, { color: theme.text }]}>
                        {s.confirmed_food_name || s.scanned_food_name}
                      </Text>
                      <Text style={{ color: theme.textSecondary, fontSize: 12, marginTop: 2 }}>
                        {resolveHistorySourceMeta("scan", s.scan_type, s).sourceLabel.toUpperCase()} •{" "}
                        {(() => {
                          const ts = normalizeHistoryTimestamp({ scannedAt: s.scanned_at });
                          return ts.dateKey ? `${ts.dateKey}${ts.timeLabel ? ` ${ts.timeLabel}` : ""}` : "Date unavailable";
                        })()}
                      </Text>
                      {s.predicted_label ? (
                        <Text style={{ color: theme.textMuted, fontSize: 11.5, marginTop: 3 }}>
                          Model prediction: {s.predicted_label} • Confidence: {formatScanConfidenceLabel(s.confidence_pct)}
                        </Text>
                      ) : resolveHistorySourceMeta("scan", s.scan_type, s).sourceType === "ai_scan" ? (
                        <Text style={{ color: theme.textMuted, fontSize: 11.5, marginTop: 3 }}>
                          Confidence: {formatScanConfidenceLabel(s.confidence_pct)}
                        </Text>
                      ) : null}
                      {s.barcode ? (
                        <Text style={{ color: theme.textMuted, fontSize: 11.5, marginTop: 2 }}>Barcode: {s.barcode}</Text>
                      ) : null}
                    </View>
                    <StatusBadge
                      theme={theme}
                      label={s.confirmation_status === "corrected" ? "User Corrected" : s.confirmation_status === "confirmed" ? "Confirmed" : "Preview Only"}
                      tone={s.confirmation_status === "corrected" ? "warning" : s.confirmation_status === "confirmed" ? "success" : "neutral"}
                    />
                  </View>

                  <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginTop: 10 }}>
                    <Text style={{ color: theme.primary, fontSize: 13.5, fontWeight: "700" }}>
                      {s.calories_kcal !== null && s.calories_kcal !== undefined ? `${formatNutritionValue(s.calories_kcal, 0)} kcal` : "Calories unavailable"}
                      {(() => {
                        const scanNova = getNovaClassificationInfo(s.nova_group);
                        return scanNova.available ? `  •  ${scanNova.label} (${scanNova.shortCode})` : "";
                      })()}
                    </Text>
                    <TouchableOpacity onPress={() => confirmDeleteScan(s)}>
                      <Text style={{ color: theme.danger, fontSize: 13, fontWeight: "800" }}>Delete</Text>
                    </TouchableOpacity>
                  </View>
                </AppCard>
                ))}
              </>
            )}
          </>
      </ScrollView>

      {typeof onNavigateTab === "function" && (
        <BottomNavBar theme={theme}>
          <BottomNavTab theme={theme} onPress={() => onNavigateTab("home")} icon="⌂">Home</BottomNavTab>
          <BottomNavTab theme={theme} onPress={() => onNavigateTab("scan")} icon="▣">Scan</BottomNavTab>
          <BottomNavTab
            theme={theme}
            active
            onPress={() => {
              setSubTab("diary");
              scrollToY(0);
            }}
            renderIcon={({ color, strokeWidth }) => (
              <DailyNutritionClockIcon color={color} size={22} strokeWidth={strokeWidth} />
            )}
          >Daily Nutrition</BottomNavTab>
          <BottomNavTab theme={theme} onPress={() => onNavigateTab("profile")}>Profile</BottomNavTab>
        </BottomNavBar>
      )}
    </SafeAreaView>
  );
}
