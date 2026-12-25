import React from "react";
import {
  ActivityIndicator,
  ScrollView,
  StatusBar,
  Text,
  TouchableOpacity,
  View
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { MEAL_TYPES, formatShortChartDateLabel } from "../utils/nutritionCalculator.js";
import { formatFriendlyDayLabel } from "../utils/group3UiHelpers.js";
import { RADII, SPACING, TABULAR_NUMS, TYPOGRAPHY } from "../theme/designSystem.js";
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
  TopNavBar
} from "../components/UiPrimitives.js";

function shiftIsoDate(dateStr, deltaDays) {
  const d = new Date(`${dateStr}T12:00:00`);
  d.setDate(d.getDate() + deltaDays);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export default function DashboardScreen({
  theme,
  userSession,
  selectedDate,
  onChangeDate,
  summary,
  loading,
  errorMsg,
  onRefresh,
  onBack,
  backLabel = "← Home",
  onOpenAuth,
  onOpenManualEntry,
  onOpenDiary,
  onOpenWaterWeight,
  onOpenReports
}) {
  const calGoal = summary?.goals?.calories_kcal || 2000;
  const calIntake = summary?.totals?.calories_kcal || 0;
  const rawCalRemaining = summary?.progress?.calories_remaining ?? (calGoal - calIntake);
  const calRemainingClamped = Math.max(0, Math.round(rawCalRemaining));
  const calExceededBy = rawCalRemaining < 0 ? Math.round(Math.abs(rawCalRemaining)) : 0;
  const calRawPct = Math.round(summary?.progress?.calories_pct || 0);
  const calBarPct = Math.min(100, Math.max(0, calRawPct));

  const weeklyDays = Array.isArray(summary?.weekly_days) ? summary.weekly_days : [];
  const maxWeekKcal = Math.max(calGoal, ...weeklyDays.map((d) => Number(d.calories_kcal || 0)), 1);
  const proGoal = summary?.goals?.protein_g || 100;
  const maxWeekPro = Math.max(proGoal, ...weeklyDays.map((d) => Number(d.protein_g || 0)), 1);
  const fiberGoal = summary?.goals?.fiber_g || 30;
  const fiberReported = summary?.progress?.fiber_reported !== false && summary?.entry_count > 0;
  const waterSummary = summary?.water_summary || { total_ml: 0, goal_ml: summary?.goals?.water_ml || 2000, remaining_ml: summary?.goals?.water_ml || 2000, progress_pct: 0 };
  const weightSummary = summary?.weight_summary || { latest_kg: null, latest_date: null, previous_kg: null, change_from_previous_kg: null, change_kg: null };

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: theme.bg }}>
      <StatusBar backgroundColor={theme.bg} barStyle={theme.statusBarStyle} />
      <TopNavBar
        theme={theme}
        title="Nutrition Dashboard"
        leftLabel={backLabel || "← Home"}
        onLeft={onBack}
        rightLabel="+ Log"
        onRight={() => onOpenManualEntry(null)}
      />

      <ScrollView
        contentContainerStyle={{
          padding: SPACING.lg,
          maxWidth: 620,
          width: "100%",
          alignSelf: "center",
          paddingBottom: 44
        }}
      >
        {!userSession ? (
          <AppCard theme={theme} style={{ marginBottom: SPACING.md, flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
            <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary, flex: 1 }]}>
              Offline mode active — nutrition totals &amp; goals save locally on this device.
            </Text>
            <TouchableOpacity onPress={onOpenAuth}>
              <Text style={{ color: theme.primary, fontWeight: "800", fontSize: 12.5 }}>Sign In</Text>
            </TouchableOpacity>
          </AppCard>
        ) : null}
        <>
            {/* DATE SWITCHER */}
            <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginBottom: SPACING.md }}>
              <SecondaryButton theme={theme} label="← Prev" onPress={() => onChangeDate(shiftIsoDate(selectedDate, -1))} />
              <View style={{ alignItems: "center" }}>
                <Text style={[TYPOGRAPHY.title, { color: theme.text }]}>{formatFriendlyDayLabel(selectedDate)}</Text>
                <Text style={[TABULAR_NUMS, { color: theme.textMuted, fontSize: 11, fontWeight: "600" }]}>{selectedDate}</Text>
              </View>
              <SecondaryButton theme={theme} label="Next →" onPress={() => onChangeDate(shiftIsoDate(selectedDate, 1))} />
            </View>

            <ErrorBanner theme={theme} message={errorMsg} onRetry={onRefresh} />

            {loading && !summary ? (
              <ActivityIndicator color={theme.primary} style={{ marginVertical: 32 }} />
            ) : (
              <>
                {/* HERO CALORIE GOAL CARD */}
                <AppCard theme={theme} style={{ backgroundColor: theme.heroCard, marginBottom: SPACING.lg }}>
                  <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                    <Text style={[TYPOGRAPHY.micro, { color: "#A7D7BE" }]}>DAILY CALORIE INTAKE</Text>
                    <StatusBadge
                      theme={theme}
                      label={`${summary?.entry_count || 0} logged`}
                      tone="success"
                    />
                  </View>

                  <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
                    <View style={{ flex: 1 }}>
                      <Text style={[TABULAR_NUMS, { color: "#FFFFFF", fontSize: 30, fontWeight: "900" }]}>
                        {Math.round(calIntake)}{" "}
                        <Text style={{ color: "#B8D0C2", fontSize: 14.5, fontWeight: "700" }}>
                          / {Math.round(calGoal)} kcal
                        </Text>
                      </Text>
                      <Text style={{ color: calExceededBy > 0 ? "#FCD34D" : "#D6EFE1", fontSize: 12.5, marginTop: 4, fontWeight: "700" }}>
                        {calExceededBy > 0
                          ? `0 kcal remaining • ${calExceededBy} kcal above target`
                          : `${calRemainingClamped} kcal remaining toward daily reference target`}
                      </Text>
                    </View>
                    <CalorieProgressRing
                      consumed={calIntake}
                      goal={calGoal}
                      size={80}
                      strokeWidth={7}
                      trackColor="rgba(255,255,255,0.16)"
                      progressColor="#34D399"
                      exceededColor="#FBBF24"
                    />
                  </View>

                  <View style={{ height: 9, borderRadius: RADII.pill, backgroundColor: theme.heroCardSubtle, overflow: "hidden", marginTop: SPACING.md }}>
                    <View style={{ height: "100%", width: `${calBarPct}%`, backgroundColor: calExceededBy > 0 ? "#F59E0B" : "#34D399", borderRadius: RADII.pill }} />
                  </View>
                </AppCard>

                {/* MACROS & MICRO NUTRIENT PROGRESS */}
                <AppCard theme={theme} style={{ marginBottom: SPACING.lg }}>
                  <Text style={[TYPOGRAPHY.h2, { color: theme.text, marginBottom: SPACING.md }]}>
                    Macronutrient Progress
                  </Text>
                  <MacroProgressBar
                    theme={theme}
                    label="Protein"
                    current={summary?.totals?.protein_g || 0}
                    goal={summary?.goals?.protein_g || 100}
                    color={theme.proteinColor}
                  />
                  <MacroProgressBar
                    theme={theme}
                    label="Carbohydrates"
                    current={summary?.totals?.carbs_g || 0}
                    goal={summary?.goals?.carbs_g || 250}
                    color={theme.carbsColor}
                  />
                  <MacroProgressBar
                    theme={theme}
                    label="Fat"
                    current={summary?.totals?.fat_g || 0}
                    goal={summary?.goals?.fat_g || 65}
                    color={theme.fatColor}
                  />
                  {fiberReported ? (
                    <MacroProgressBar
                      theme={theme}
                      label="Fibre"
                      current={summary?.totals?.fiber_g || 0}
                      goal={fiberGoal}
                      color={theme.fiberColor}
                    />
                  ) : (
                    <View style={{ marginBottom: SPACING.sm }}>
                      <View style={{ flexDirection: "row", justifyContent: "space-between", marginBottom: 4 }}>
                        <Text style={{ color: theme.textSecondary, fontSize: 12.5, fontWeight: "700" }}>Fibre</Text>
                        <Text style={{ color: theme.textMuted, fontSize: 12.5, fontWeight: "700" }}>
                          Unavailable / {fiberGoal} g
                        </Text>
                      </View>
                    </View>
                  )}

                  <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: 4 }}>
                    {[
                      ["Sugars", summary?.totals?.sugars_g, "g"],
                      ["Sat. Fat", summary?.totals?.sat_fat_g, "g"],
                      ["Sodium", summary?.totals?.sodium_mg, "mg"]
                    ].map(([lbl, val, unit]) => (
                      <View
                        key={lbl}
                        style={{
                          width: "48.5%",
                          backgroundColor: theme.surfaceMuted,
                          borderRadius: RADII.md,
                          padding: SPACING.md
                        }}
                      >
                        <Text style={{ color: theme.textSecondary, fontSize: 12 }}>{lbl}</Text>
                        <Text style={{ color: theme.text, fontSize: 16, fontWeight: "800", marginTop: 2 }}>
                          {val !== null && val !== undefined ? `${val} ${unit}` : "—"}
                        </Text>
                      </View>
                    ))}
                  </View>
                </AppCard>

                {/* MEAL GROUP SUMMARY */}
                <AppCard theme={theme} style={{ marginBottom: SPACING.lg }}>
                  <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: SPACING.md }}>
                    <Text style={[TYPOGRAPHY.h2, { color: theme.text }]}>Meals Breakdown</Text>
                    <TouchableOpacity onPress={onOpenDiary}>
                      <Text style={{ color: theme.primary, fontSize: 13, fontWeight: "800" }}>Daily Nutrition →</Text>
                    </TouchableOpacity>
                  </View>
                  {MEAL_TYPES.map((m) => {
                    const g = summary?.meals?.[m.key] || { entry_count: 0, calories_kcal: 0, protein_g: 0 };
                    return (
                      <View
                        key={m.key}
                        style={{
                          flexDirection: "row",
                          justifyContent: "space-between",
                          alignItems: "center",
                          paddingVertical: 9,
                          borderBottomWidth: m.key === "snacks" ? 0 : 1,
                          borderBottomColor: theme.border
                        }}
                      >
                        <View>
                          <Text style={{ color: theme.text, fontSize: 14, fontWeight: "700" }}>{m.label}</Text>
                          <Text style={{ color: theme.textMuted, fontSize: 12 }}>
                            {g.entry_count} item(s)
                          </Text>
                        </View>
                        <Text style={{ color: theme.primary, fontSize: 14, fontWeight: "800" }}>
                          {Math.round(g.calories_kcal || 0)} kcal
                        </Text>
                      </View>
                    );
                  })}
                </AppCard>

                {/* 7-DAY WEEKLY CALORIE & PROTEIN CHARTS */}
                {weeklyDays.length > 0 && (
                  <>
                    <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
                      <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: SPACING.md }}>
                        <Text style={[TYPOGRAPHY.h2, { color: theme.text }]}>7-Day Calorie Trend</Text>
                        <Text style={{ color: theme.textSecondary, fontSize: 12, fontWeight: "700" }}>
                          Avg: {Math.round(summary?.weekly_avg_calories_kcal || 0)} kcal/active day
                        </Text>
                      </View>
                      <View style={{ flexDirection: "row", alignItems: "flex-end", justifyContent: "space-between", height: 118, paddingTop: 12 }}>
                        {weeklyDays.map((d) => {
                          const val = Number(d.calories_kcal || 0);
                          const barH = val > 0 ? Math.max(8, Math.round((val / maxWeekKcal) * 84)) : 4;
                          const isToday = d.date === selectedDate;
                          return (
                            <TouchableOpacity
                              key={d.date}
                              onPress={() => onChangeDate(d.date)}
                              style={{ flex: 1, alignItems: "center", justifyContent: "flex-end" }}
                            >
                              <Text style={{ color: theme.textMuted, fontSize: 9.5, marginBottom: 4 }}>
                                {val > 0 ? Math.round(val) : ""}
                              </Text>
                              <View
                                style={{
                                  width: 18,
                                  height: barH,
                                  borderRadius: 6,
                                  backgroundColor: isToday ? theme.primary : val > 0 ? theme.borderStrong : theme.surfaceMuted
                                }}
                              />
                              <Text style={{ color: isToday ? theme.primary : theme.textSecondary, fontSize: 10.5, fontWeight: isToday ? "800" : "600", marginTop: 5 }}>
                                {formatShortChartDateLabel(d)}
                              </Text>
                            </TouchableOpacity>
                          );
                        })}
                      </View>
                    </AppCard>

                    <AppCard theme={theme} style={{ marginBottom: SPACING.lg }}>
                      <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: SPACING.md }}>
                        <Text style={[TYPOGRAPHY.h2, { color: theme.text }]}>7-Day Protein Chart</Text>
                        <Text style={{ color: theme.textSecondary, fontSize: 12, fontWeight: "700" }}>
                          Avg: {summary?.weekly_avg_protein_g ?? 0} g/active day
                        </Text>
                      </View>
                      <View style={{ flexDirection: "row", alignItems: "flex-end", justifyContent: "space-between", height: 112, paddingTop: 12 }}>
                        {weeklyDays.map((d) => {
                          const val = Number(d.protein_g || 0);
                          const barH = val > 0 ? Math.max(8, Math.round((val / maxWeekPro) * 78)) : 4;
                          const isToday = d.date === selectedDate;
                          return (
                            <TouchableOpacity
                              key={`pro-${d.date}`}
                              onPress={() => onChangeDate(d.date)}
                              style={{ flex: 1, alignItems: "center", justifyContent: "flex-end" }}
                            >
                              <Text style={{ color: theme.textMuted, fontSize: 9.5, marginBottom: 4 }}>
                                {val > 0 ? `${Math.round(val)}g` : ""}
                              </Text>
                              <View
                                style={{
                                  width: 18,
                                  height: barH,
                                  borderRadius: 6,
                                  backgroundColor: isToday ? theme.proteinColor : val > 0 ? theme.info : theme.surfaceMuted
                                }}
                              />
                              <Text style={{ color: isToday ? theme.primary : theme.textSecondary, fontSize: 10.5, fontWeight: isToday ? "800" : "600", marginTop: 5 }}>
                                {formatShortChartDateLabel(d)}
                              </Text>
                            </TouchableOpacity>
                          );
                        })}
                      </View>
                    </AppCard>
                  </>
                )}

                {/* WATER, WEIGHT & FULL REPORTS QUICK ROW */}
                <View style={{ flexDirection: "row", gap: 10, marginBottom: SPACING.md }}>
                  <TouchableOpacity style={{ flex: 1 }} onPress={() => onOpenWaterWeight?.("water")}>
                    <AppCard theme={theme}>
                      <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary }]}>💧 WATER</Text>
                      <Text style={{ color: theme.waterColor, fontSize: 19, fontWeight: "800", marginTop: 4 }}>
                        {Math.round(waterSummary.total_ml || 0)} / {Math.round(waterSummary.goal_ml || 2000)} ml
                      </Text>
                      <Text style={{ color: theme.textMuted, fontSize: 11.5, marginTop: 2 }}>
                        {Math.max(0, Math.round((waterSummary.goal_ml || 2000) - (waterSummary.total_ml || 0)))} ml remaining →
                      </Text>
                    </AppCard>
                  </TouchableOpacity>
                  <TouchableOpacity style={{ flex: 1 }} onPress={() => onOpenWaterWeight?.("weight")}>
                    <AppCard theme={theme}>
                      <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary }]}>⚖️ WEIGHT</Text>
                      <Text style={{ color: theme.text, fontSize: 19, fontWeight: "800", marginTop: 4 }}>
                        {weightSummary.latest_kg !== null && weightSummary.latest_kg !== undefined ? `${weightSummary.latest_kg} kg` : "Log Weight"}
                      </Text>
                      <Text style={{ color: theme.textMuted, fontSize: 11.5, marginTop: 2 }}>
                        {weightSummary.change_from_previous_kg !== null && weightSummary.change_from_previous_kg !== undefined
                          ? `${weightSummary.change_from_previous_kg > 0 ? "+" : ""}${weightSummary.change_from_previous_kg} kg vs prev →`
                          : weightSummary.change_kg !== null && weightSummary.change_kg !== undefined
                          ? `${weightSummary.change_kg > 0 ? "+" : ""}${weightSummary.change_kg} kg trend →`
                          : "Open tracker →"}
                      </Text>
                    </AppCard>
                  </TouchableOpacity>
                </View>

                {onOpenReports && (
                  <SecondaryButton
                    theme={theme}
                    label="📈 Open Weekly & Monthly Reports →"
                    onPress={onOpenReports}
                    style={{ marginBottom: SPACING.lg }}
                  />
                )}

                {/* INSIGHTS */}
                <AppCard theme={theme}>
                  <Text style={[TYPOGRAPHY.title, { color: theme.text, marginBottom: SPACING.sm }]}>
                    Nutrition Insights
                  </Text>
                  {(summary?.insights || []).map((ins, idx) => (
                    <Text key={idx} style={[TYPOGRAPHY.body, { color: theme.textSecondary, marginBottom: 6 }]}>
                      • {ins}
                    </Text>
                  ))}
                  <PrimaryButton
                    theme={theme}
                    label="Log Another Food"
                    onPress={() => onOpenManualEntry(null)}
                    style={{ marginTop: SPACING.md }}
                  />
                </AppCard>
              </>
            )}

            <DisclaimerNote
              theme={theme}
              text={summary?.disclaimer || "Dashboard metrics summarize confirmed logs and general estimates, not medical diagnosis."}
            />
        </>
      </ScrollView>
    </SafeAreaView>
  );
}
