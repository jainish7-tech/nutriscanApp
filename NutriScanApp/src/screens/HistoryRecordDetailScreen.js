import React, { useState } from "react";
import { Image, ScrollView, StatusBar, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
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
import { ConfirmActionModal } from "../components/SettingsUi.js";
import { formatNutritionValue } from "../utils/productHelpers.js";
import { formatScanConfidenceLabel } from "../utils/historyHelpers.js";
import { formatFriendlyDate } from "../utils/nutritionCalculator.js";

export default function HistoryRecordDetailScreen({
  theme,
  record,
  backLabel = "← History",
  canViewInDailyNutrition = false,
  onViewInDailyNutrition = null,
  canOpenFoodDetails = false,
  onOpenFoodDetails = null,
  onDeleteRecord,
  onBack
}) {
  const [confirmDeleteOpen, setConfirmDeleteOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [imgFailed, setImgFailed] = useState(false);

  if (!record) {
    return (
      <SafeAreaView style={{ flex: 1, backgroundColor: theme.bg }}>
        <StatusBar backgroundColor={theme.bg} barStyle={theme.statusBarStyle} />
        <TopNavBar theme={theme} title="Record Details" leftLabel={backLabel || "← History"} onLeft={onBack} />
        <View style={{ padding: SPACING.lg }}>
          <AppCard theme={theme}>
            <Text style={[TYPOGRAPHY.title, { color: theme.text }]}>Historical record not found</Text>
            <SecondaryButton theme={theme} label="Return to History" onPress={onBack} style={{ marginTop: SPACING.md }} />
          </AppCard>
        </View>
      </SafeAreaView>
    );
  }

  const n = record.nutrition || {};
  const nutrientCards = [
    { key: "calories_kcal", name: "Calories", val: n.calories_kcal, unit: "kcal", dec: 0 },
    { key: "protein_g", name: "Protein", val: n.protein_g, unit: "g", dec: 1 },
    { key: "carbs_g", name: "Carbohydrates", val: n.carbs_g, unit: "g", dec: 1 },
    { key: "fat_g", name: "Total Fat", val: n.fat_g, unit: "g", dec: 1 },
    { key: "fiber_g", name: "Dietary Fibre", val: n.fiber_g, unit: "g", dec: 1 },
    { key: "sugars_g", name: "Sugars", val: n.sugars_g, unit: "g", dec: 1 },
    { key: "sat_fat_g", name: "Saturated Fat", val: n.sat_fat_g, unit: "g", dec: 1 },
    { key: "sodium_mg", name: "Sodium", val: n.sodium_mg, unit: "mg", dec: 1 }
  ];

  const hasQuantity =
    record.quantityValue !== null && record.quantityValue !== undefined && record.quantityValue > 0;
  const formattedDate = record.dateKey ? formatFriendlyDate(record.dateKey) : "Date unavailable";
  const dateDisplay = record.timeLabel ? `${formattedDate} at ${record.timeLabel}` : formattedDate;
  const sourceTone =
    record.sourceType === "ai_scan"
      ? "info"
      : record.sourceType === "barcode_scan"
      ? "success"
      : "neutral";

  const handleConfirmDelete = async () => {
    if (!onDeleteRecord) {
      setConfirmDeleteOpen(false);
      return;
    }
    setErrorMsg("");
    setDeleting(true);
    try {
      await onDeleteRecord(record);
      setConfirmDeleteOpen(false);
      onBack?.();
    } catch (err) {
      setErrorMsg(err?.message || "Could not delete historical record.");
      setConfirmDeleteOpen(false);
    } finally {
      setDeleting(false);
    }
  };

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: theme.bg }}>
      <StatusBar backgroundColor={theme.bg} barStyle={theme.statusBarStyle} />
      <TopNavBar theme={theme} title="Record Details" leftLabel={backLabel || "← History"} onLeft={onBack} />

      <ScrollView
        showsVerticalScrollIndicator={false}
        contentContainerStyle={{
          padding: SPACING.lg,
          maxWidth: 620,
          width: "100%",
          alignSelf: "center",
          paddingBottom: 42
        }}
      >
        <ErrorBanner theme={theme} message={errorMsg} />

        {record.imageUri && !imgFailed ? (
          <AppCard theme={theme} style={{ height: 190, alignItems: "center", justifyContent: "center", marginBottom: SPACING.md, overflow: "hidden" }}>
            <Image
              source={{ uri: record.imageUri }}
              style={{ width: "100%", height: "100%" }}
              resizeMode="contain"
              onError={() => setImgFailed(true)}
            />
          </AppCard>
        ) : null}

        {/* HISTORICAL SUMMARY HERO CARD */}
        <AppCard theme={theme} style={{ backgroundColor: theme.heroCard, marginBottom: SPACING.md }}>
          <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 6 }}>
            <StatusBadge theme={theme} label={`${record.sourceIcon} ${record.sourceLabel}`} tone={sourceTone} />
            <StatusBadge
              theme={theme}
              label={
                record.recordKind === "diary"
                  ? `Logged Meal${record.mealType ? ` • ${record.mealType.toUpperCase()}` : ""}`
                  : record.isLoggedInDiary
                  ? "Scan Record (Also Logged)"
                  : "Scan Record (Preview Only)"
              }
              tone={record.recordKind === "diary" || record.isLoggedInDiary ? "success" : "warning"}
            />
          </View>

          <Text style={{ color: "#FFFFFF", fontSize: 22, fontWeight: "800", marginTop: 10 }}>
            {record.foodName}
          </Text>
          {record.brand ? (
            <Text style={{ color: "#C5DDD0", fontSize: 13.5, fontWeight: "600", marginTop: 3 }}>{record.brand}</Text>
          ) : null}

          <View style={{ marginTop: 10, paddingTop: 10, borderTopWidth: 1, borderTopColor: theme.heroCardSubtle, gap: 4 }}>
            <Text style={{ color: "#A7D7BE", fontSize: 12.5, fontWeight: "700" }}>
              Recorded: {dateDisplay}
            </Text>
            <Text style={{ color: "#C5DDD0", fontSize: 12.5 }}>
              Stored Serving: {hasQuantity ? `${record.quantityValue} ${record.quantityUnit || "serving"}` : "Not stored"}
              {record.category ? `  •  ${record.category}` : ""}
            </Text>
            {record.barcode ? (
              <Text style={{ color: "#C5DDD0", fontSize: 12 }}>Barcode: #{record.barcode}</Text>
            ) : null}
            {record.predictedLabel && record.predictedLabel.toLowerCase() !== record.foodName.toLowerCase() ? (
              <Text style={{ color: "#A9BFB3", fontSize: 12 }}>
                AI prediction tag: {record.predictedLabel}
              </Text>
            ) : null}
            {record.recordKind === "scan" && record.sourceType === "ai_scan" ? (
              <Text style={{ color: "#A9BFB3", fontSize: 12 }}>
                AI Confidence: {formatScanConfidenceLabel(record.confidencePct)}
              </Text>
            ) : null}
          </View>
        </AppCard>

        {/* NOVA PROCESSING LEVEL (SHOWN WHEN AVAILABLE WITHOUT INVENTING) */}
        <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
          <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
            <View style={{ flex: 1 }}>
              <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted }]}>PROCESSING LEVEL</Text>
              <Text style={{ color: theme.text, fontSize: 16, fontWeight: "800", marginTop: 2 }}>
                {record.novaInfo?.available ? record.novaInfo.label : "Classification Unavailable"}
              </Text>
              {record.novaInfo?.available ? (
                <Text style={{ color: theme.textSecondary, fontSize: 12, fontWeight: "700", marginTop: 1 }}>
                  {record.novaInfo.shortCode}
                </Text>
              ) : (
                <Text style={{ color: theme.textMuted, fontSize: 12, marginTop: 1 }}>
                  No verified NOVA group stored on this record.
                </Text>
              )}
            </View>
            <StatusBadge
              theme={theme}
              label={record.novaInfo?.available ? record.novaInfo.shortCode : "Unavailable"}
              tone={record.novaInfo?.tone || "neutral"}
            />
          </View>
        </AppCard>

        {((canViewInDailyNutrition && typeof onViewInDailyNutrition === "function") ||
          (canOpenFoodDetails && typeof onOpenFoodDetails === "function")) && (
          <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
            <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 8 }]}>QUICK ACTIONS</Text>
            {canViewInDailyNutrition && typeof onViewInDailyNutrition === "function" ? (
              <PrimaryButton
                theme={theme}
                label="📅 View in Daily Nutrition →"
                onPress={onViewInDailyNutrition}
                style={{ marginBottom: canOpenFoodDetails && typeof onOpenFoodDetails === "function" ? SPACING.sm : 0 }}
              />
            ) : null}
            {canOpenFoodDetails && typeof onOpenFoodDetails === "function" ? (
              <SecondaryButton
                theme={theme}
                label="🍽 Open Interactive Food Details →"
                onPress={onOpenFoodDetails}
              />
            ) : null}
          </AppCard>
        )}

        {/* STORED HISTORICAL NUTRIENT VALUES (NEVER RECALCULATED) */}
        <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: SPACING.sm }}>
          <Text style={[TYPOGRAPHY.h2, { color: theme.text }]}>Saved Historical Nutrition</Text>
          <StatusBadge theme={theme} label="Read-Only Snapshot" tone="info" />
        </View>

        <View style={{ flexDirection: "row", flexWrap: "wrap", justifyContent: "space-between", gap: 10, marginBottom: SPACING.md }}>
          {nutrientCards.map((c) => {
            const missing = c.val === null || c.val === undefined;
            return (
              <AppCard key={c.key} theme={theme} style={{ width: "48.5%", padding: SPACING.md }}>
                <Text style={{ color: theme.textMuted, fontSize: 12.5, fontWeight: "600" }}>{c.name}</Text>
                <Text
                  style={{
                    color: missing ? theme.textMuted : theme.text,
                    fontSize: missing ? 14.5 : 21,
                    fontWeight: "800",
                    marginTop: 4
                  }}
                >
                  {missing ? "Not reported" : `${formatNutritionValue(c.val, c.dec)} ${c.unit}`}
                </Text>
                <Text style={{ color: theme.textMuted, fontSize: 11, marginTop: 2 }}>
                  {missing ? "Not stored in record" : "Original saved value"}
                </Text>
              </AppCard>
            );
          })}
        </View>

        {record.notes ? (
          <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
            <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>NOTES</Text>
            <Text style={{ color: theme.textSecondary, fontSize: 13.5, lineHeight: 19 }}>{record.notes}</Text>
          </AppCard>
        ) : null}

        {onDeleteRecord && (
          <SecondaryButton
            theme={theme}
            tone="danger"
            label={record.recordKind === "scan" ? "Delete Scan Record" : "Delete Diary Entry"}
            loading={deleting}
            onPress={() => setConfirmDeleteOpen(true)}
            style={{ marginBottom: SPACING.sm }}
          />
        )}

        <DisclaimerNote
          theme={theme}
          text={
            record.recordKind === "scan"
              ? "Viewing a historical scan never changes today's Daily Nutrition totals. Scan snapshots cannot be edited directly; deleting a scan record does not delete separate Daily Nutrition entries."
              : "Viewing a historical diary entry never recalculates old nutrient values or alters today's Daily Nutrition totals."
          }
        />
      </ScrollView>

      <ConfirmActionModal
        visible={confirmDeleteOpen}
        theme={theme}
        title={record.recordKind === "scan" ? "Delete Scan Record?" : "Delete Diary Entry?"}
        message={
          record.recordKind === "scan"
            ? `Remove "${record.foodName}" from Scan History? Any separate logged entry in Daily Nutrition will remain untouched.`
            : `Permanently delete "${record.foodName}" from ${record.dateKey || "your history"}?`
        }
        confirmLabel="Delete"
        cancelLabel="Cancel"
        danger
        loading={deleting}
        onCancel={() => setConfirmDeleteOpen(false)}
        onConfirm={handleConfirmDelete}
      />
    </SafeAreaView>
  );
}
