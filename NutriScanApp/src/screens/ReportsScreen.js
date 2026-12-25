import React, { useState } from "react";
import {
  ActivityIndicator,
  ScrollView,
  StatusBar,
  Text,
  TouchableOpacity,
  View
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { RADII, SPACING, TABULAR_NUMS, TYPOGRAPHY } from "../theme/designSystem.js";
import BottomNavBar, { BottomNavTab, DailyNutritionClockIcon } from "../components/BottomNavBar.js";
import {
  AppCard,
  DisclaimerNote,
  EmptyStateCard,
  ErrorBanner,
  StatusBadge,
  TopNavBar
} from "../components/UiPrimitives.js";
import {
  calculateMacroSplitPercentages,
  formatShortChartDateLabel,
  normalizeWeightChartPoints,
  todayIsoDate
} from "../utils/nutritionCalculator.js";
import {
  computeReportAnalyticsBreakdown,
  formatReportRangeLabel,
  shiftReportAnchorDate
} from "../utils/group4UiHelpers.js";

const TREND_METRICS = [
  { key: "calories_kcal", label: "Calories", unit: "kcal" },
  { key: "protein_g", label: "Protein", unit: "g" },
  { key: "carbs_g", label: "Carbs", unit: "g" },
  { key: "fat_g", label: "Fat", unit: "g" },
  { key: "fiber_g", label: "Fibre", unit: "g" },
  { key: "water_ml", label: "Water", unit: "ml" },
  { key: "weight_kg", label: "Weight", unit: "kg" }
];

export default function ReportsScreen({
  theme,
  userSession,
  period = "weekly", // "weekly" | "monthly"
  endDate = todayIsoDate(),
  onChangePeriod,
  onChangeEndDate,
  diaryEntries = [],
  goals = null,
  report,
  loading = false,
  errorMsg = "",
  onBack,
  backLabel = "← Home",
  onOpenAuth,
  onRefresh,
  onNavigateTab
}) {
  const [chartMetric, setChartMetric] = useState("calories_kcal");
  const todayIso = todayIsoDate();
  const activeEndDate = endDate || report?.end_date || todayIso;
  const isHistoricalWindow = activeEndDate < todayIso;

  const totals = report?.totals || { calories_kcal: 0, protein_g: 0, carbs_g: 0, fat_g: 0, fiber_g: null };
  const avgLogged = report?.averages_per_logged_day || null;
  const water = report?.water_summary || { total_ml: 0, days_logged: 0, avg_per_water_day_ml: null };
  const weight = report?.weight_trend || { entry_count: 0, start_kg: null, end_kg: null, change_kg: null };
  const series = Array.isArray(report?.daily_series) ? report.daily_series : [];
  const visibleSeries = period === "monthly" ? series.slice(-14) : series;
  const maxChartVal = Math.max(
    1,
    ...visibleSeries.map((d) => Number(d[chartMetric] || 0))
  );
  const macroSplit = calculateMacroSplitPercentages(totals);
  const analytics = computeReportAnalyticsBreakdown({
    report,
    diaryEntries,
    goals: goals || report?.goals,
    period
  });

  const barColorForMetric = (val) => {
    if (val <= 0) return theme.surfaceMuted;
    switch (chartMetric) {
      case "water_ml":
        return theme.waterColor;
      case "protein_g":
        return theme.proteinColor;
      case "carbs_g":
        return theme.carbsColor;
      case "fat_g":
        return theme.fatColor;
      case "fiber_g":
        return theme.fiberColor;
      default:
        return theme.primary;
    }
  };

  const completionRows = [
    { key: "calories", label: "Calories", color: theme.primary, ...analytics.goalCompletion.calories },
    { key: "protein", label: "Protein", color: theme.proteinColor, ...analytics.goalCompletion.protein },
    { key: "carbs", label: "Carbs", color: theme.carbsColor, ...analytics.goalCompletion.carbs },
    { key: "fat", label: "Fat", color: theme.fatColor, ...analytics.goalCompletion.fat },
    { key: "fiber", label: "Fibre", color: theme.fiberColor, ...analytics.goalCompletion.fiber },
    { key: "water", label: "Water", color: theme.waterColor, ...analytics.goalCompletion.water }
  ];

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: theme.bg }}>
      <StatusBar backgroundColor={theme.bg} barStyle={theme.statusBarStyle} />
      <TopNavBar
        theme={theme}
        title="Reports & Analytics"
        leftLabel={backLabel || "← Home"}
        onLeft={onBack}
        rightLabel="↻ Refresh"
        onRight={onRefresh}
      />

      <ScrollView
        showsVerticalScrollIndicator={false}
        contentContainerStyle={{
          padding: SPACING.lg,
          maxWidth: 620,
          width: "100%",
          alignSelf: "center",
          paddingBottom: 44
        }}
      >
        {!userSession ? (
          <AppCard
            theme={theme}
            style={{
              marginBottom: SPACING.md,
              flexDirection: "row",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 10
            }}
          >
            <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary, flex: 1 }]}>
              Offline summary active — analytics reflect your saved local nutrition, water &amp; weight logs.
            </Text>
            <TouchableOpacity onPress={onOpenAuth}>
              <Text style={{ color: theme.primary, fontWeight: "800", fontSize: 12.5 }}>Sign In</Text>
            </TouchableOpacity>
          </AppCard>
        ) : null}

        {/* PERIOD TOGGLE */}
        <View
          style={{
            flexDirection: "row",
            backgroundColor: theme.surfaceMuted,
            borderRadius: RADII.md,
            padding: 4,
            marginBottom: SPACING.sm
          }}
        >
          {[
            { key: "weekly", label: "Weekly (7 Days)" },
            { key: "monthly", label: "Monthly (30 Days)" }
          ].map((p) => {
            const active = period === p.key;
            return (
              <TouchableOpacity
                key={p.key}
                onPress={() => onChangePeriod && onChangePeriod(p.key)}
                style={{
                  flex: 1,
                  paddingVertical: 10,
                  borderRadius: RADII.sm,
                  backgroundColor: active ? theme.surface : "transparent",
                  alignItems: "center"
                }}
              >
                <Text style={{ color: active ? theme.primary : theme.textSecondary, fontWeight: "800", fontSize: 13 }}>
                  {p.label}
                </Text>
              </TouchableOpacity>
            );
          })}
        </View>

        {/* HISTORICAL DATE WINDOW NAVIGATION (LOCAL TIMEZONE SAFE) */}
        <AppCard theme={theme} style={{ marginBottom: SPACING.md, paddingVertical: 10 }}>
          <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
            <TouchableOpacity
              onPress={() => {
                if (onChangeEndDate) {
                  onChangeEndDate(shiftReportAnchorDate(activeEndDate, period, -1, todayIso));
                }
              }}
              style={{
                width: 38,
                height: 38,
                borderRadius: RADII.md,
                backgroundColor: theme.surfaceMuted,
                alignItems: "center",
                justifyContent: "center"
              }}
            >
              <Text style={{ color: theme.primary, fontSize: 18, fontWeight: "800" }}>←</Text>
            </TouchableOpacity>

            <View style={{ flex: 1, alignItems: "center" }}>
              <Text style={[TABULAR_NUMS, { color: theme.text, fontSize: 13.5, fontWeight: "800" }]}>
                {formatReportRangeLabel(report?.start_date || activeEndDate, report?.end_date || activeEndDate, period)}
              </Text>
              {isHistoricalWindow ? (
                <Text style={{ color: theme.textSecondary, fontSize: 11, marginTop: 2 }}>
                  Historical window (Daily Nutrition untouched)
                </Text>
              ) : (
                <Text style={{ color: theme.textMuted, fontSize: 11, marginTop: 2 }}>Ending Today ({todayIso})</Text>
              )}
            </View>

            <TouchableOpacity
              disabled={!isHistoricalWindow}
              onPress={() => {
                if (onChangeEndDate && isHistoricalWindow) {
                  onChangeEndDate(shiftReportAnchorDate(activeEndDate, period, 1, todayIso));
                }
              }}
              style={{
                width: 38,
                height: 38,
                borderRadius: RADII.md,
                backgroundColor: theme.surfaceMuted,
                opacity: isHistoricalWindow ? 1 : 0.4,
                alignItems: "center",
                justifyContent: "center"
              }}
            >
              <Text style={{ color: theme.primary, fontSize: 18, fontWeight: "800" }}>→</Text>
            </TouchableOpacity>
          </View>

          {isHistoricalWindow && onChangeEndDate ? (
            <TouchableOpacity
              onPress={() => onChangeEndDate(todayIso)}
              style={{ alignSelf: "center", marginTop: 8, paddingHorizontal: 12, paddingVertical: 4, borderRadius: RADII.pill, backgroundColor: theme.primarySoft }}
            >
              <Text style={{ color: theme.primary, fontSize: 11.5, fontWeight: "800" }}>Jump to Current Period</Text>
            </TouchableOpacity>
          ) : null}
        </AppCard>

        <ErrorBanner theme={theme} message={errorMsg} onRetry={onRefresh} />

        {loading && !report ? (
          <ActivityIndicator color={theme.primary} style={{ marginVertical: 32 }} />
        ) : !analytics.hasAnyData ? (
          <EmptyStateCard
            theme={theme}
            emoji="📊"
            title="Not Enough Data for Insights"
            subtitle={`No meals, water, or weight entries recorded between ${report?.start_date || activeEndDate} and ${report?.end_date || activeEndDate}. Log entries cleanly to view averages and trends without fabricated placeholders.`}
          />
        ) : (
          <>
            {/* PERIOD OVERVIEW HERO CARD */}
            <AppCard theme={theme} style={{ backgroundColor: theme.heroCard, marginBottom: SPACING.md }}>
              <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 6 }}>
                <StatusBadge
                  theme={theme}
                  label={`${analytics.loggedDays}/${analytics.totalDays} active food days`}
                  tone="success"
                />
                {analytics.bestDay ? (
                  <View
                    style={{
                      paddingHorizontal: 10,
                      paddingVertical: 4,
                      borderRadius: RADII.pill,
                      backgroundColor: theme.heroCardSubtle
                    }}
                  >
                    <Text style={[TABULAR_NUMS, { color: "#FFFFFF", fontSize: 11.5, fontWeight: "700" }]}>
                      Best: {analytics.bestDay.shortLabel} ({analytics.bestDay.calories_kcal} kcal)
                    </Text>
                  </View>
                ) : null}
              </View>

              <View style={{ flexDirection: "row", gap: 16, marginTop: SPACING.md }}>
                <View style={{ flex: 1 }}>
                  <Text style={{ color: "#B8D0C2", fontSize: 12 }}>Total Calories</Text>
                  <Text style={[TABULAR_NUMS, { color: "#FFFFFF", fontSize: 25, fontWeight: "900" }]}>
                    {Math.round(totals.calories_kcal)} kcal
                  </Text>
                  <Text style={{ color: "#8ED9B0", fontSize: 12 }}>
                    {report?.total_entries || 0} confirmed logs
                  </Text>
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={{ color: "#B8D0C2", fontSize: 12 }}>Avg / Active Day</Text>
                  <Text style={[TABULAR_NUMS, { color: "#FFFFFF", fontSize: 25, fontWeight: "900" }]}>
                    {avgLogged ? `${Math.round(avgLogged.calories_kcal)} kcal` : "—"}
                  </Text>
                  <Text style={{ color: "#8ED9B0", fontSize: 12 }}>
                    {avgLogged ? "Active days only" : "No meals logged"}
                  </Text>
                </View>
              </View>

              {analytics.incompleteDays > 0 ? (
                <Text style={{ color: "#C5DDD0", fontSize: 11.5, marginTop: 10 }}>
                  {analytics.incompleteDays} unlogged day{analytics.incompleteDays === 1 ? "" : "s"} in this window excluded from active-day averages.
                </Text>
              ) : null}
            </AppCard>

            {/* GOAL COMPLETION SUMMARIES */}
            <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
              <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: SPACING.sm }}>
                <Text style={[TYPOGRAPHY.h2, { color: theme.text }]}>Goal Completion (Daily Avg)</Text>
                <Text style={{ color: theme.textMuted, fontSize: 11.5 }}>Active days</Text>
              </View>

              <View style={{ gap: 10 }}>
                {completionRows.map((row) => {
                  const pctBar = row.pct !== null ? Math.min(100, Math.max(0, row.pct)) : 0;
                  return (
                    <View key={row.key}>
                      <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 4 }}>
                        <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
                          <View style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: row.color }} />
                          <Text style={{ color: theme.text, fontSize: 13, fontWeight: "700" }}>{row.label}</Text>
                        </View>
                        <Text style={[TABULAR_NUMS, { color: row.available ? theme.textSecondary : theme.textMuted, fontSize: 12.5, fontWeight: "700" }]}>
                          {row.available
                            ? `${Math.round(row.actual * 10) / 10} / ${Math.round(row.goal)} ${row.unit} (${row.pct}%)`
                            : `Unavailable / ${Math.round(row.goal)} ${row.unit}`}
                        </Text>
                      </View>
                      <View style={{ height: 6, borderRadius: RADII.pill, backgroundColor: theme.surfaceMuted, overflow: "hidden" }}>
                        <View
                          style={{
                            height: "100%",
                            width: `${pctBar}%`,
                            borderRadius: RADII.pill,
                            backgroundColor: row.available ? row.color : theme.surfaceMuted
                          }}
                        />
                      </View>
                    </View>
                  );
                })}
              </View>
            </AppCard>

            {/* MACRONUTRIENTS & ENERGY SPLIT */}
            <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
              <Text style={[TYPOGRAPHY.h2, { color: theme.text, marginBottom: SPACING.sm }]}>
                Macronutrient Summary
              </Text>
              <View style={{ flexDirection: "row", gap: 8, marginBottom: SPACING.sm }}>
                {[
                  ["Protein", `${totals.protein_g} g`, `${macroSplit.protein_pct}% kcal`, theme.proteinColor],
                  ["Carbs", `${totals.carbs_g} g`, `${macroSplit.carbs_pct}% kcal`, theme.carbsColor],
                  ["Fat", `${totals.fat_g} g`, `${macroSplit.fat_pct}% kcal`, theme.fatColor]
                ].map(([lbl, amt, pct, col]) => (
                  <View key={lbl} style={{ flex: 1, backgroundColor: theme.surfaceContainerLow || theme.surfaceMuted, borderRadius: RADII.md, padding: SPACING.md }}>
                    <Text style={{ color: theme.textSecondary, fontSize: 12 }}>{lbl}</Text>
                    <Text style={[TABULAR_NUMS, { color: col, fontSize: 16.5, fontWeight: "800", marginTop: 2 }]}>{amt}</Text>
                    <Text style={[TABULAR_NUMS, { color: theme.textMuted, fontSize: 11 }]}>{pct}</Text>
                  </View>
                ))}
              </View>
              <Text style={[TABULAR_NUMS, { color: theme.textSecondary, fontSize: 12.5 }]}>
                Avg per logged day:{" "}
                {avgLogged
                  ? `P ${avgLogged.protein_g}g · C ${avgLogged.carbs_g}g · F ${avgLogged.fat_g}g · Fibre ${
                      avgLogged.fiber_g !== null && avgLogged.fiber_g !== undefined ? `${avgLogged.fiber_g}g` : "Unavailable"
                    }`
                  : "Unavailable until at least one meal is logged"}
              </Text>
            </AppCard>

            {/* DAILY COMPARISON CHART (CALORIES, PROTEIN, CARBS, FAT, FIBRE, WATER, WEIGHT) */}
            <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
              <Text style={[TYPOGRAPHY.title, { color: theme.text, marginBottom: 8 }]}>
                Daily Trend Comparison {period === "monthly" ? "(Last 14d)" : "(7 Days)"}
              </Text>
              <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6, marginBottom: SPACING.md }}>
                {TREND_METRICS.map((m) => {
                  const active = chartMetric === m.key;
                  return (
                    <TouchableOpacity
                      key={m.key}
                      onPress={() => setChartMetric(m.key)}
                      style={{
                        paddingHorizontal: 10,
                        paddingVertical: 6,
                        borderRadius: RADII.pill,
                        backgroundColor: active ? theme.primary : theme.surfaceMuted
                      }}
                    >
                      <Text style={{ color: active ? theme.primaryText : theme.textSecondary, fontSize: 11.5, fontWeight: "700" }}>
                        {m.label}
                      </Text>
                    </TouchableOpacity>
                  );
                })}
              </ScrollView>

              {chartMetric === "weight_kg" ? (
                (() => {
                  const wSeries = normalizeWeightChartPoints(report?.weight_series);
                  if (wSeries.length === 0) {
                    return (
                      <Text style={{ color: theme.textSecondary, fontSize: 13 }}>
                        No recorded body weight entries in this {period === "monthly" ? "30-day" : "7-day"} window yet.
                      </Text>
                    );
                  }
                  const minW = Math.min(...wSeries.map((p) => Number(p.weight_kg)));
                  const maxW = Math.max(...wSeries.map((p) => Number(p.weight_kg)));
                  const spanW = Math.max(0.5, maxW - minW);
                  return (
                    <View style={{ flexDirection: "row", alignItems: "flex-end", justifyContent: "space-between", height: 118, paddingTop: 12 }}>
                      {wSeries.slice(-14).map((pt, idx) => {
                        const h = Math.max(18, Math.round(24 + ((Number(pt.weight_kg) - minW) / spanW) * 62));
                        return (
                          <View key={`${pt.date ?? idx}-${idx}`} style={{ flex: 1, alignItems: "center", justifyContent: "flex-end" }}>
                            <Text style={[TABULAR_NUMS, { color: theme.textMuted, fontSize: 8.5, marginBottom: 3 }]}>{pt.weight_kg}</Text>
                            <View style={{ width: period === "monthly" ? 10 : 18, height: h, borderRadius: 5, backgroundColor: theme.primary }} />
                            <Text style={{ color: theme.textSecondary, fontSize: 9, marginTop: 4 }}>{pt.label || formatShortChartDateLabel(pt)}</Text>
                          </View>
                        );
                      })}
                    </View>
                  );
                })()
              ) : chartMetric === "fiber_g" && !analytics.fibreTrendReady ? (
                <Text style={{ color: theme.textSecondary, fontSize: 13 }}>
                  Fibre data is unavailable for logged items in this period. Entries missing fibre are never treated as 0 g.
                </Text>
              ) : (
                <View style={{ flexDirection: "row", alignItems: "flex-end", justifyContent: "space-between", height: 118, paddingTop: 12 }}>
                  {visibleSeries.map((d) => {
                    const val = Number(d[chartMetric] || 0);
                    const barH = val > 0 ? Math.max(8, Math.round((val / maxChartVal) * 80)) : 4;
                    return (
                      <View key={d.date} style={{ flex: 1, alignItems: "center", justifyContent: "flex-end" }}>
                        <Text style={[TABULAR_NUMS, { color: theme.textMuted, fontSize: 8.5, marginBottom: 3 }]}>
                          {val > 0 ? Math.round(val) : ""}
                        </Text>
                        <View
                          style={{
                            width: period === "monthly" ? 10 : 18,
                            height: barH,
                            borderRadius: 5,
                            backgroundColor: barColorForMetric(val)
                          }}
                        />
                        <Text style={{ color: theme.textSecondary, fontSize: 9, marginTop: 4 }}>{formatShortChartDateLabel(d)}</Text>
                      </View>
                    );
                  })}
                </View>
              )}
            </AppCard>

            {/* MEAL ANALYTICS */}
            <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
              <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: SPACING.sm }}>
                <Text style={[TYPOGRAPHY.title, { color: theme.text }]}>Meal Averages</Text>
                {analytics.mostLoggedMeal ? (
                  <Text style={{ color: theme.primary, fontSize: 12, fontWeight: "800" }}>
                    Most logged: {analytics.mostLoggedMeal}
                  </Text>
                ) : null}
              </View>
              <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
                {analytics.mealAverages.map((m) => (
                  <View
                    key={m.key}
                    style={{
                      width: "48.5%",
                      flexGrow: 1,
                      backgroundColor: theme.surfaceContainerLow || theme.surfaceMuted,
                      borderRadius: RADII.md,
                      padding: 10
                    }}
                  >
                    <Text style={{ color: theme.textSecondary, fontSize: 12 }}>{m.label} ({m.sharePct}%)</Text>
                    <Text style={[TABULAR_NUMS, { color: theme.text, fontSize: 16, fontWeight: "800", marginTop: 2 }]}>
                      {m.avgPerLoggedDay !== null ? `${m.avgPerLoggedDay} kcal/day` : "—"}
                    </Text>
                    <Text style={{ color: theme.textMuted, fontSize: 11, marginTop: 1 }}>
                      {m.entryCount} log{m.entryCount === 1 ? "" : "s"}
                    </Text>
                  </View>
                ))}
              </View>
            </AppCard>

            {/* WATER & WEIGHT SUMMARIES */}
            <View style={{ flexDirection: "row", gap: 10, marginBottom: SPACING.md }}>
              <AppCard theme={theme} style={{ flex: 1 }}>
                <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary }]}>💧 HYDRATION</Text>
                <Text style={[TABULAR_NUMS, { color: theme.waterColor, fontSize: 20, fontWeight: "800", marginTop: 4 }]}>
                  {Math.round(water.total_ml)} ml
                </Text>
                <Text style={[TABULAR_NUMS, { color: theme.textMuted, fontSize: 12, marginTop: 2 }]}>
                  {water.avg_per_water_day_ml !== null
                    ? `${Math.round(water.avg_per_water_day_ml)} ml/day (${water.days_logged}d)`
                    : "No water logged"}
                </Text>
              </AppCard>

              <AppCard theme={theme} style={{ flex: 1 }}>
                <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary }]}>⚖️ WEIGHT TREND</Text>
                <Text style={[TABULAR_NUMS, { color: theme.text, fontSize: 20, fontWeight: "800", marginTop: 4 }]}>
                  {weight.end_kg !== null ? `${weight.end_kg} kg` : "—"}
                </Text>
                <Text style={[TABULAR_NUMS, { color: theme.textMuted, fontSize: 12, marginTop: 2 }]}>
                  {weight.change_kg !== null
                    ? `${weight.change_kg > 0 ? "+" : ""}${weight.change_kg} kg (${weight.entry_count} logs)`
                    : `${weight.entry_count} weight log(s)`}
                </Text>
              </AppCard>
            </View>

            {/* MOST FREQUENTLY CONSUMED FOODS */}
            <AppCard theme={theme}>
              <Text style={[TYPOGRAPHY.title, { color: theme.text, marginBottom: SPACING.sm }]}>
                Most Frequently Logged Foods
              </Text>
              {analytics.topFoods.length === 0 ? (
                <Text style={{ color: theme.textSecondary, fontSize: 13 }}>
                  Log meals over multiple days to see your most frequent foods.
                </Text>
              ) : (
                analytics.topFoods.map((tf, i) => (
                  <View
                    key={`${tf.food_name}-${i}`}
                    style={{
                      flexDirection: "row",
                      justifyContent: "space-between",
                      alignItems: "center",
                      paddingVertical: 8,
                      borderBottomWidth: i === analytics.topFoods.length - 1 ? 0 : 1,
                      borderBottomColor: theme.border
                    }}
                  >
                    <Text style={{ color: theme.text, fontSize: 13.5, fontWeight: "700", flex: 1 }} numberOfLines={1}>
                      {i + 1}. {tf.food_name}
                    </Text>
                    <Text style={[TABULAR_NUMS, { color: theme.textSecondary, fontSize: 12.5, fontWeight: "700" }]}>
                      {tf.log_count}×{tf.avg_calories_kcal !== null ? ` • ~${Math.round(tf.avg_calories_kcal)} kcal` : ""}
                    </Text>
                  </View>
                ))
              )}
            </AppCard>
          </>
        )}

        <DisclaimerNote
          theme={theme}
          text={report?.disclaimer || "Reports reflect only actual logged user entries without fabricated statistics."}
        />
      </ScrollView>

      {onNavigateTab ? (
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
          <BottomNavTab theme={theme} onPress={() => onNavigateTab("profile")}>Profile</BottomNavTab>
        </BottomNavBar>
      ) : null}
    </SafeAreaView>
  );
}
