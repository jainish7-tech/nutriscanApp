import React, { useRef, useState } from "react";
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
import { buildInputStyle, RADII, SPACING, TYPOGRAPHY } from "../theme/designSystem.js";
import {
  AppCard,
  DisclaimerNote,
  EmptyStateCard,
  ErrorBanner,
  PrimaryButton,
  SecondaryButton,
  StatusBadge,
  SuccessBanner,
  TopNavBar
} from "../components/UiPrimitives.js";
import {
  computeWaterProgress,
  computeWeightTrend,
  currentTimeHm,
  formatShortChartDateLabel,
  generateClientRequestId,
  isDuplicateWeightEntry,
  normalizeWeightChartPoints,
  shiftIsoDate,
  todayIsoDate,
  validateWeightEntry
} from "../utils/nutritionCalculator.js";

const WATER_PRESETS = [100, 200, 250, 500];

export default function WaterWeightScreen({
  theme,
  userSession,
  initialSubTab = "water", // "water" | "weight"
  waterData = { entries: [], goal_ml: 2000 },
  weightData = { entries: [], weekly_points: [], monthly_points: [] },
  loading = false,
  onBack,
  backLabel = "← Home",
  onOpenAuth,
  onRefresh,
  onAddWater,
  onUpdateWater,
  onDeleteWater,
  onUpdateWaterGoal,
  onAddWeight,
  onUpdateWeight,
  onDeleteWeight
}) {
  const [subTab, setSubTab] = useState(initialSubTab);
  const [selectedDate, setSelectedDate] = useState(todayIsoDate());
  const [waterAmountText, setWaterAmountText] = useState("250");
  const [waterGoalText, setWaterGoalText] = useState(String(waterData?.goal_ml || 2000));
  const [editingWater, setEditingWater] = useState(null);
  const [editWaterAmt, setEditWaterAmt] = useState("");

  const [weightKgText, setWeightKgText] = useState(
    weightData?.latest?.weight_kg ? String(weightData.latest.weight_kg) : ""
  );
  const [weightDate, setWeightDate] = useState(todayIsoDate());
  const [weightNotes, setWeightNotes] = useState("");
  const [weightChartRange, setWeightChartRange] = useState("weekly"); // "weekly" | "monthly"
  const [editingWeight, setEditingWeight] = useState(null);
  const [editWeightKg, setEditWeightKg] = useState("");
  const [editWeightDate, setEditWeightDate] = useState("");

  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [successMsg, setSuccessMsg] = useState("");
  const lockRef = useRef(false);

  const inputStyle = buildInputStyle(theme);
  const allWaterEntries = Array.isArray(waterData?.entries) ? waterData.entries : [];
  const waterEntries = allWaterEntries.filter((w) => !w?.consumed_date || w.consumed_date === selectedDate);
  const waterStats = computeWaterProgress(allWaterEntries, waterData?.goal_ml || 2000, selectedDate);
  const weightEntries = Array.isArray(weightData?.entries) ? weightData.entries : [];
  const weightStats = computeWeightTrend(weightEntries);

  const rawChartPoints =
    weightChartRange === "monthly"
      ? (Array.isArray(weightData?.monthly_points) && weightData.monthly_points.length > 0
          ? weightData.monthly_points
          : weightStats.monthly_points)
      : (Array.isArray(weightData?.weekly_points) && weightData.weekly_points.length > 0
          ? weightData.weekly_points
          : weightStats.weekly_points);
  const chartPoints = normalizeWeightChartPoints(rawChartPoints);
  const minW = chartPoints.length ? Math.min(...chartPoints.map((p) => Number(p.weight_kg))) : 0;
  const maxW = chartPoints.length ? Math.max(...chartPoints.map((p) => Number(p.weight_kg))) : 1;
  const spanW = Math.max(0.5, maxW - minW);

  const handleQuickAddWater = async (ml) => {
    if (lockRef.current) return;
    setErrorMsg("");
    setSuccessMsg("");
    const amt = Number(ml);
    if (!Number.isFinite(amt) || amt <= 0 || amt > 5000) {
      setErrorMsg("Water quantity must be between 1 and 5000 ml.");
      return;
    }
    lockRef.current = true;
    setSaving(true);
    try {
      await onAddWater({
        client_request_id: generateClientRequestId("water"),
        consumed_date: selectedDate,
        consumed_time: currentTimeHm(),
        amount_ml: amt
      });
      setSuccessMsg(`Added ${amt} ml to hydration log.`);
    } catch (err) {
      setErrorMsg(err?.message || "Could not add water entry.");
    } finally {
      lockRef.current = false;
      setSaving(false);
    }
  };

  const handleSaveWaterGoal = async () => {
    setErrorMsg("");
    setSuccessMsg("");
    const g = Number(waterGoalText);
    if (!Number.isFinite(g) || g < 250 || g > 10000) {
      setErrorMsg("Daily water target must be between 250 ml and 10,000 ml.");
      return;
    }
    setSaving(true);
    try {
      await onUpdateWaterGoal(Math.round(g));
      setSuccessMsg(`Updated reference water goal to ${Math.round(g)} ml.`);
    } catch (err) {
      setErrorMsg(err?.message || "Failed to update water goal.");
    } finally {
      setSaving(false);
    }
  };

  const commitWaterEdit = async () => {
    if (!editingWater) return;
    const amt = Number(editWaterAmt);
    if (!Number.isFinite(amt) || amt <= 0 || amt > 5000) {
      setErrorMsg("Water quantity must be between 1 and 5000 ml.");
      return;
    }
    setSaving(true);
    try {
      await onUpdateWater(editingWater.id, { amount_ml: amt });
      setEditingWater(null);
      setSuccessMsg("Water entry updated.");
    } catch (err) {
      setErrorMsg(err?.message || "Failed to update water entry.");
    } finally {
      setSaving(false);
    }
  };

  const handleLogWeight = async () => {
    if (lockRef.current) return;
    setErrorMsg("");
    setSuccessMsg("");
    const check = validateWeightEntry(weightKgText, weightDate.trim() || todayIsoDate());
    if (!check.valid) {
      setErrorMsg(check.error);
      return;
    }
    const nowTime = currentTimeHm();
    const candidate = {
      recorded_date: check.recorded_date,
      recorded_time: nowTime,
      weight_kg: check.weight_kg
    };
    if (isDuplicateWeightEntry(weightEntries, candidate)) {
      setErrorMsg("Duplicate weight entry for the same date, time, and weight was prevented.");
      return;
    }
    lockRef.current = true;
    setSaving(true);
    try {
      await onAddWeight({
        client_request_id: generateClientRequestId("weight"),
        ...candidate,
        notes: weightNotes.trim()
      });
      setWeightNotes("");
      setSuccessMsg(`Logged ${check.weight_kg} kg.`);
    } catch (err) {
      setErrorMsg(err?.message || "Failed to save weight entry.");
    } finally {
      lockRef.current = false;
      setSaving(false);
    }
  };

  const commitWeightEdit = async () => {
    if (!editingWeight) return;
    const kg = Number(editWeightKg);
    if (!Number.isFinite(kg) || kg < 20 || kg > 350) {
      setErrorMsg("Weight must be between 20 kg and 350 kg.");
      return;
    }
    setSaving(true);
    try {
      await onUpdateWeight(editingWeight.id, {
        weight_kg: Math.round(kg * 100) / 100,
        recorded_date: editWeightDate.trim() || editingWeight.recorded_date
      });
      setEditingWeight(null);
      setSuccessMsg("Weight entry updated.");
    } catch (err) {
      setErrorMsg(err?.message || "Failed to update weight entry.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: theme.bg }}>
      <StatusBar backgroundColor={theme.bg} barStyle={theme.statusBarStyle} />
      <TopNavBar
        theme={theme}
        title="Hydration & Weight"
        leftLabel={backLabel || "← Home"}
        onLeft={onBack}
        rightLabel="↻ Refresh"
        onRight={onRefresh}
      />

      <ScrollView
        keyboardShouldPersistTaps="handled"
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
              Offline tracking active — hydration and weight entries save locally on this device.
            </Text>
            <TouchableOpacity onPress={onOpenAuth}>
              <Text style={{ color: theme.primary, fontWeight: "800", fontSize: 12.5 }}>Sign In</Text>
            </TouchableOpacity>
          </AppCard>
        ) : null}
        <>
            {/* SUB-TAB SWITCHER */}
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
                { key: "water", label: `💧 Water (${waterStats.total_ml} ml)` },
                { key: "weight", label: `⚖️ Weight (${weightStats.latest_kg ?? "—"} kg)` }
              ].map((t) => {
                const active = subTab === t.key;
                return (
                  <TouchableOpacity
                    key={t.key}
                    onPress={() => {
                      setErrorMsg("");
                      setSuccessMsg("");
                      setSubTab(t.key);
                    }}
                    style={{
                      flex: 1,
                      paddingVertical: 10,
                      borderRadius: RADII.sm,
                      backgroundColor: active ? theme.surface : "transparent",
                      alignItems: "center"
                    }}
                  >
                    <Text style={{ color: active ? theme.primary : theme.textSecondary, fontWeight: "800", fontSize: 13 }}>
                      {t.label}
                    </Text>
                  </TouchableOpacity>
                );
              })}
            </View>

            <ErrorBanner theme={theme} message={errorMsg} onRetry={onRefresh} />
            <SuccessBanner theme={theme} message={successMsg} />

            {loading ? (
              <ActivityIndicator color={theme.primary} style={{ marginVertical: 20 }} />
            ) : subTab === "water" ? (
              <>
                {/* WATER PROGRESS CARD */}
                <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
                  {/* DATE SWITCHER FOR WATER LOGS */}
                  <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginBottom: SPACING.sm }}>
                    <SecondaryButton theme={theme} label="← Prev" onPress={() => setSelectedDate(shiftIsoDate(selectedDate, -1))} />
                    <Text style={{ color: theme.text, fontWeight: "800", fontSize: 13 }}>{selectedDate}</Text>
                    <SecondaryButton theme={theme} label="Next →" onPress={() => setSelectedDate(shiftIsoDate(selectedDate, 1))} />
                  </View>

                  <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
                    <Text style={[TYPOGRAPHY.h2, { color: theme.text }]}>Daily Hydration</Text>
                    <StatusBadge
                      theme={theme}
                      label={`${Math.min(100, Math.round(waterStats.progress_pct))}% of target`}
                      tone={waterStats.progress_pct >= 100 ? "success" : "info"}
                    />
                  </View>

                  <Text style={{ color: theme.waterColor, fontSize: 28, fontWeight: "800", marginTop: 8 }}>
                    {waterStats.total_ml} <Text style={{ color: theme.textSecondary, fontSize: 15, fontWeight: "600" }}>/ {waterStats.goal_ml} ml</Text>
                  </Text>
                  <Text style={{ color: theme.textSecondary, fontSize: 12.5, fontWeight: "600", marginTop: 2 }}>
                    {waterStats.is_exceeded
                      ? `0 ml remaining • +${waterStats.exceeded_ml} ml above target`
                      : `${waterStats.remaining_ml} ml remaining today`}
                  </Text>

                  <View style={{ height: 10, borderRadius: RADII.pill, backgroundColor: theme.surfaceMuted, overflow: "hidden", marginTop: 10 }}>
                    <View
                      style={{
                        height: "100%",
                        width: `${waterStats.bar_pct}%`,
                        backgroundColor: theme.waterColor,
                        borderRadius: RADII.pill
                      }}
                    />
                  </View>

                  <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginTop: SPACING.md, marginBottom: 6 }]}>
                    QUICK ADD ({selectedDate})
                  </Text>
                  <View style={{ flexDirection: "row", gap: 8, marginBottom: SPACING.md }}>
                    {WATER_PRESETS.map((ml) => (
                      <TouchableOpacity
                        key={ml}
                        onPress={() => handleQuickAddWater(ml)}
                        disabled={saving}
                        style={{
                          flex: 1,
                          backgroundColor: theme.waterBg,
                          borderWidth: 1,
                          borderColor: theme.borderStrong,
                          borderRadius: RADII.md,
                          paddingVertical: 11,
                          alignItems: "center"
                        }}
                      >
                        <Text style={{ color: theme.waterColor, fontWeight: "800", fontSize: 13.5 }}>+{ml} ml</Text>
                      </TouchableOpacity>
                    ))}
                  </View>

                  <View style={{ flexDirection: "row", gap: 8 }}>
                    <TextInput
                      style={[inputStyle, { flex: 1 }]}
                      value={waterAmountText}
                      onChangeText={setWaterAmountText}
                      keyboardType="decimal-pad"
                      placeholder="Custom ml"
                      placeholderTextColor={theme.textMuted}
                    />
                    <PrimaryButton
                      theme={theme}
                      label="Add Water"
                      loading={saving}
                      onPress={() => handleQuickAddWater(waterAmountText)}
                    />
                  </View>
                </AppCard>

                {/* WATER GOAL SETTING */}
                <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
                  <Text style={[TYPOGRAPHY.title, { color: theme.text, marginBottom: 6 }]}>
                    Daily Water Reference Target (ml)
                  </Text>
                  <Text style={{ color: theme.textSecondary, fontSize: 12, marginBottom: SPACING.sm }}>
                    Set your own hydration goal (250–10,000 ml). NutriScan never prescribes medical fluid targets.
                  </Text>
                  <View style={{ flexDirection: "row", gap: 8 }}>
                    <TextInput
                      style={[inputStyle, { flex: 1 }]}
                      value={waterGoalText}
                      onChangeText={setWaterGoalText}
                      keyboardType="number-pad"
                      placeholder="2000"
                      placeholderTextColor={theme.textMuted}
                    />
                    <SecondaryButton theme={theme} label="Save Target" onPress={handleSaveWaterGoal} />
                  </View>
                </AppCard>

                {editingWater && (
                  <AppCard theme={theme} style={{ borderColor: theme.primary, marginBottom: SPACING.md }}>
                    <Text style={[TYPOGRAPHY.title, { color: theme.primary, marginBottom: 8 }]}>
                      Edit Water Entry ({editingWater.consumed_time})
                    </Text>
                    <View style={{ flexDirection: "row", gap: 8 }}>
                      <TextInput
                        style={[inputStyle, { flex: 1 }]}
                        value={editWaterAmt}
                        onChangeText={setEditWaterAmt}
                        keyboardType="decimal-pad"
                      />
                      <PrimaryButton theme={theme} label="Save" loading={saving} onPress={commitWaterEdit} />
                      <SecondaryButton theme={theme} label="Cancel" onPress={() => setEditingWater(null)} />
                    </View>
                  </AppCard>
                )}

                {/* WATER HISTORY LIST */}
                <Text style={[TYPOGRAPHY.title, { color: theme.text, marginBottom: SPACING.sm }]}>
                  Today's Water Log ({waterEntries.length})
                </Text>
                {waterEntries.length === 0 ? (
                  <AppCard theme={theme}>
                    <Text style={{ color: theme.textSecondary, fontSize: 13 }}>
                      No water entries logged for {selectedDate} yet. Tap a preset above to start tracking.
                    </Text>
                  </AppCard>
                ) : (
                  waterEntries.map((w) => (
                    <AppCard key={w.id} theme={theme} style={{ marginBottom: SPACING.sm, padding: SPACING.md }}>
                      <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
                        <View>
                          <Text style={{ color: theme.waterColor, fontSize: 16, fontWeight: "800" }}>
                            {w.amount_ml} ml
                          </Text>
                          <Text style={{ color: theme.textSecondary, fontSize: 12 }}>
                            {w.consumed_date} at {w.consumed_time}
                          </Text>
                        </View>
                        <View style={{ flexDirection: "row", gap: 12 }}>
                          <TouchableOpacity
                            onPress={() => {
                              setEditingWater(w);
                              setEditWaterAmt(String(w.amount_ml));
                            }}
                          >
                            <Text style={{ color: theme.primary, fontWeight: "800", fontSize: 13 }}>Edit</Text>
                          </TouchableOpacity>
                          <TouchableOpacity
                            onPress={() =>
                              Alert.alert("Delete Water Entry", `Delete ${w.amount_ml} ml entry?`, [
                                { text: "Cancel", style: "cancel" },
                                { text: "Delete", style: "destructive", onPress: () => onDeleteWater(w.id) }
                              ])
                            }
                          >
                            <Text style={{ color: theme.danger, fontWeight: "800", fontSize: 13 }}>Delete</Text>
                          </TouchableOpacity>
                        </View>
                      </View>
                    </AppCard>
                  ))
                )}
              </>
            ) : (
              <>
                {/* WEIGHT ENTRY FORM */}
                <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
                  <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: SPACING.sm }}>
                    <Text style={[TYPOGRAPHY.h2, { color: theme.text }]}>Log Body Weight (kg)</Text>
                    {weightStats.change_from_previous_kg !== null ? (
                      <StatusBadge
                        theme={theme}
                        label={`${weightStats.change_from_previous_kg > 0 ? "+" : ""}${weightStats.change_from_previous_kg} kg vs prev`}
                        tone="info"
                      />
                    ) : weightStats.change_kg !== null ? (
                      <StatusBadge
                        theme={theme}
                        label={`${weightStats.change_kg > 0 ? "+" : ""}${weightStats.change_kg} kg trend`}
                        tone="info"
                      />
                    ) : null}
                  </View>
                  {weightStats.latest_kg !== null && (
                    <Text style={{ color: theme.textSecondary, fontSize: 12.5, marginBottom: SPACING.sm }}>
                      Latest: {weightStats.latest_kg} kg ({weightStats.latest_date || "—"})
                      {weightStats.previous_kg !== null ? `  •  Previous: ${weightStats.previous_kg} kg (${weightStats.previous_date || "—"})` : ""}
                    </Text>
                  )}

                  <View style={{ flexDirection: "row", gap: 10, marginBottom: SPACING.sm }}>
                    <View style={{ flex: 1 }}>
                      <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>WEIGHT (KG) *</Text>
                      <TextInput
                        style={inputStyle}
                        value={weightKgText}
                        onChangeText={setWeightKgText}
                        keyboardType="decimal-pad"
                        placeholder="68.5"
                        placeholderTextColor={theme.textMuted}
                      />
                    </View>
                    <View style={{ flex: 1 }}>
                      <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>DATE</Text>
                      <TextInput
                        style={inputStyle}
                        value={weightDate}
                        onChangeText={setWeightDate}
                        placeholder="YYYY-MM-DD"
                        placeholderTextColor={theme.textMuted}
                      />
                    </View>
                  </View>

                  <TextInput
                    style={[inputStyle, { marginBottom: SPACING.md }]}
                    value={weightNotes}
                    onChangeText={setWeightNotes}
                    placeholder="Optional note (e.g. morning weigh-in)"
                    placeholderTextColor={theme.textMuted}
                  />

                  <PrimaryButton theme={theme} label="Save Weight Entry" loading={saving} onPress={handleLogWeight} />
                </AppCard>

                {/* WEEKLY / MONTHLY WEIGHT PROGRESS CHART */}
                <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
                  <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: SPACING.md }}>
                    <Text style={[TYPOGRAPHY.title, { color: theme.text }]}>Weight Progress</Text>
                    <View style={{ flexDirection: "row", gap: 6 }}>
                      {["weekly", "monthly"].map((r) => {
                        const active = weightChartRange === r;
                        return (
                          <TouchableOpacity
                            key={r}
                            onPress={() => setWeightChartRange(r)}
                            style={{
                              paddingHorizontal: 10,
                              paddingVertical: 5,
                              borderRadius: RADII.pill,
                              backgroundColor: active ? theme.primary : theme.surfaceMuted
                            }}
                          >
                            <Text style={{ color: active ? theme.primaryText : theme.textSecondary, fontSize: 11.5, fontWeight: "700" }}>
                              {r === "weekly" ? "7 Days" : "30 Days"}
                            </Text>
                          </TouchableOpacity>
                        );
                      })}
                    </View>
                  </View>

                  {chartPoints.length === 0 ? (
                    <Text style={{ color: theme.textSecondary, fontSize: 13 }}>
                      No weight entries in this {weightChartRange === "weekly" ? "7-day" : "30-day"} window yet.
                    </Text>
                  ) : (
                    <View style={{ flexDirection: "row", alignItems: "flex-end", justifyContent: "space-between", height: 120, paddingTop: 14 }}>
                      {chartPoints.slice(-10).map((pt, idx) => {
                        const ratio = (Number(pt.weight_kg) - minW) / spanW;
                        const h = Math.max(18, Math.round(24 + ratio * 66));
                        return (
                          <View key={`${pt.id ?? "wt"}-${pt.date ?? idx}-${idx}`} style={{ flex: 1, alignItems: "center" }}>
                            <Text style={{ color: theme.textMuted, fontSize: 9.5, marginBottom: 4 }}>{pt.weight_kg}</Text>
                            <View style={{ width: 14, height: h, borderRadius: 6, backgroundColor: theme.primary }} />
                            <Text style={{ color: theme.textSecondary, fontSize: 9.5, marginTop: 4 }}>
                              {pt.label || formatShortChartDateLabel(pt)}
                            </Text>
                          </View>
                        );
                      })}
                    </View>
                  )}
                </AppCard>

                {editingWeight && (
                  <AppCard theme={theme} style={{ borderColor: theme.primary, marginBottom: SPACING.md }}>
                    <Text style={[TYPOGRAPHY.title, { color: theme.primary, marginBottom: 8 }]}>Edit Weight Record</Text>
                    <View style={{ flexDirection: "row", gap: 8, marginBottom: 8 }}>
                      <TextInput style={[inputStyle, { flex: 1 }]} value={editWeightKg} onChangeText={setEditWeightKg} keyboardType="decimal-pad" />
                      <TextInput style={[inputStyle, { flex: 1 }]} value={editWeightDate} onChangeText={setEditWeightDate} />
                    </View>
                    <View style={{ flexDirection: "row", gap: 8 }}>
                      <PrimaryButton theme={theme} label="Save" loading={saving} onPress={commitWeightEdit} style={{ flex: 1 }} />
                      <SecondaryButton theme={theme} label="Cancel" onPress={() => setEditingWeight(null)} />
                    </View>
                  </AppCard>
                )}

                {/* WEIGHT HISTORY */}
                <Text style={[TYPOGRAPHY.title, { color: theme.text, marginBottom: SPACING.sm }]}>
                  Weight History ({weightEntries.length})
                </Text>
                {weightEntries.length === 0 ? (
                  <AppCard theme={theme}>
                    <Text style={{ color: theme.textSecondary, fontSize: 13 }}>No weight entries recorded yet.</Text>
                  </AppCard>
                ) : (
                  weightEntries.map((w, idx) => (
                    <AppCard key={w?.id ?? `weight-row-${idx}`} theme={theme} style={{ marginBottom: SPACING.sm, padding: SPACING.md }}>
                      <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
                        <View>
                          <Text style={{ color: theme.text, fontSize: 16, fontWeight: "800" }}>
                            {w?.weight_kg !== null && w?.weight_kg !== undefined && w?.weight_kg !== "" ? `${w.weight_kg} kg` : "—"}
                          </Text>
                          <Text style={{ color: theme.textSecondary, fontSize: 12 }}>
                            {w?.recorded_date || w?.date || "Date unavailable"}
                            {w?.recorded_time ? ` at ${w.recorded_time}` : ""}
                            {w?.notes ? ` • ${w.notes}` : ""}
                          </Text>
                        </View>
                        <View style={{ flexDirection: "row", gap: 12 }}>
                          <TouchableOpacity
                            onPress={() => {
                              setEditingWeight(w);
                              setEditWeightKg(w?.weight_kg !== null && w?.weight_kg !== undefined ? String(w.weight_kg) : "");
                              setEditWeightDate(w?.recorded_date || w?.date || todayIsoDate());
                            }}
                          >
                            <Text style={{ color: theme.primary, fontWeight: "800", fontSize: 13 }}>Edit</Text>
                          </TouchableOpacity>
                          <TouchableOpacity
                            onPress={() =>
                              Alert.alert(
                                "Delete Weight Entry",
                                `Delete ${w?.weight_kg ?? "—"} kg record${w?.recorded_date || w?.date ? ` from ${w.recorded_date || w.date}` : ""}?`,
                                [
                                  { text: "Cancel", style: "cancel" },
                                  { text: "Delete", style: "destructive", onPress: () => onDeleteWeight(w.id) }
                                ]
                              )
                            }
                          >
                            <Text style={{ color: theme.danger, fontWeight: "800", fontSize: 13 }}>Delete</Text>
                          </TouchableOpacity>
                        </View>
                      </View>
                    </AppCard>
                  ))
                )}
              </>
            )}

            <DisclaimerNote
              theme={theme}
              text={
                subTab === "water"
                  ? "Hydration goals are personal reference targets you control. No medical hydration prescription is generated."
                  : "Weight tracking logs summarize personal entries over time for informational awareness only."
              }
            />
        </>
      </ScrollView>
    </SafeAreaView>
  );
}
