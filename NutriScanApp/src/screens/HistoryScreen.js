import React, { useMemo, useState } from "react";
import {
  Image,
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
  FilterChip,
  LoadingStateCard,
  SecondaryButton,
  StatusBadge,
  SuccessBanner,
  TopNavBar
} from "../components/UiPrimitives.js";
import { ConfirmActionModal } from "../components/SettingsUi.js";
import { formatNutritionValue } from "../utils/productHelpers.js";
import { todayIsoDate } from "../utils/nutritionCalculator.js";
import {
  HISTORY_DATE_RANGES,
  HISTORY_NOVA_FILTERS,
  HISTORY_SORT_ORDERS,
  HISTORY_SOURCE_FILTERS,
  buildUnifiedHistoryItems,
  filterAndSortHistoryItems,
  formatScanConfidenceLabel,
  groupHistoryItemsByDate
} from "../utils/historyHelpers.js";

export default function HistoryScreen({
  theme,
  userSession = null,
  scanHistory = [],
  diaryEntries = [],
  foodImageMap = {},
  loading = false,
  errorMsg = "",
  onBack,
  backLabel = "← Home",
  onRefresh,
  onSelectRecord,
  onDeleteScanItem,
  onDeleteDiaryEntry,
  onOpenScanner,
  onOpenFoodRecognition,
  onOpenManualEntry
}) {
  const [query, setQuery] = useState("");
  const [sourceFilter, setSourceFilter] = useState("all");
  const [dateRange, setDateRange] = useState("all");
  const [customStartDate, setCustomStartDate] = useState("");
  const [customEndDate, setCustomEndDate] = useState("");
  const [novaFilter, setNovaFilter] = useState("all");
  const [sortOrder, setSortOrder] = useState("newest");
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleting, setDeleting] = useState(false);
  const [actionError, setActionError] = useState("");
  const [actionSuccess, setActionSuccess] = useState("");

  const inputStyle = buildInputStyle(theme);
  const todayDate = todayIsoDate();

  const allItems = useMemo(
    () => buildUnifiedHistoryItems(scanHistory, diaryEntries, foodImageMap),
    [scanHistory, diaryEntries, foodImageMap]
  );

  const filteredItems = useMemo(
    () =>
      filterAndSortHistoryItems(allItems, {
        query,
        dateRange,
        startDate: customStartDate,
        endDate: customEndDate,
        sourceFilter,
        novaFilter,
        sortOrder,
        todayDate
      }),
    [allItems, query, dateRange, customStartDate, customEndDate, sourceFilter, novaFilter, sortOrder, todayDate]
  );

  const groupedSections = useMemo(
    () => groupHistoryItemsByDate(filteredItems, todayDate),
    [filteredItems, todayDate]
  );

  const hasActiveFilters =
    Boolean(query.trim()) ||
    sourceFilter !== "all" ||
    dateRange !== "all" ||
    novaFilter !== "all" ||
    sortOrder !== "newest";

  const resetAllFilters = () => {
    setQuery("");
    setSourceFilter("all");
    setDateRange("all");
    setCustomStartDate("");
    setCustomEndDate("");
    setNovaFilter("all");
    setSortOrder("newest");
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    setActionError("");
    setActionSuccess("");
    setDeleting(true);
    try {
      if (deleteTarget.recordKind === "scan") {
        if (!onDeleteScanItem) throw new Error("Scan deletion handler is unavailable.");
        await onDeleteScanItem(deleteTarget.rawId ?? deleteTarget.clientRequestId);
        setActionSuccess(`Removed "${deleteTarget.foodName}" from Scan History.`);
      } else {
        if (!onDeleteDiaryEntry) throw new Error("Diary entry deletion handler is unavailable.");
        await onDeleteDiaryEntry(deleteTarget.rawId);
        setActionSuccess(`Deleted "${deleteTarget.foodName}" from Daily Nutrition history.`);
      }
      setDeleteTarget(null);
    } catch (err) {
      setActionError(err?.message || "Could not delete selected record.");
      setDeleteTarget(null);
    } finally {
      setDeleting(false);
    }
  };

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: theme.bg }}>
      <StatusBar backgroundColor={theme.bg} barStyle={theme.statusBarStyle} />
      <TopNavBar
        theme={theme}
        title="History"
        leftLabel={backLabel || "← Home"}
        onLeft={onBack}
        rightLabel={onRefresh ? "↻ Refresh" : undefined}
        onRight={onRefresh}
      />

      <ScrollView
        showsVerticalScrollIndicator={false}
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={{
          padding: SPACING.lg,
          maxWidth: 640,
          width: "100%",
          alignSelf: "center",
          paddingBottom: 42
        }}
      >
        {!userSession ? (
          <AppCard theme={theme} style={{ marginBottom: SPACING.md, flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
            <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary, flex: 1 }]}>
              Offline device history active — showing saved scans and food logs stored on this device.
            </Text>
            <StatusBadge theme={theme} label="Offline" tone="info" />
          </AppCard>
        ) : null}

        <ErrorBanner theme={theme} message={errorMsg || actionError} onRetry={onRefresh} />
        <SuccessBanner theme={theme} message={actionSuccess} />

        {/* SEARCH BAR */}
        <View style={{ flexDirection: "row", alignItems: "center", gap: 8, marginBottom: SPACING.sm }}>
          <TextInput
            style={[inputStyle, { flex: 1 }]}
            value={query}
            onChangeText={setQuery}
            placeholder="Search history by food, brand, category or barcode..."
            placeholderTextColor={theme.textMuted}
          />
          {query ? (
            <SecondaryButton theme={theme} label="Clear" onPress={() => setQuery("")} />
          ) : null}
        </View>

        {/* FILTER & SORT CONTROLS */}
        <AppCard theme={theme} style={{ marginBottom: SPACING.md, padding: SPACING.md }}>
          <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
            <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted }]}>
              SOURCE &amp; DATE FILTERS ({filteredItems.length} of {allItems.length})
            </Text>
            {hasActiveFilters ? (
              <TouchableOpacity onPress={resetAllFilters}>
                <Text style={{ color: theme.primary, fontSize: 12, fontWeight: "800" }}>Reset Filters</Text>
              </TouchableOpacity>
            ) : null}
          </View>

          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 8 }}>
            <View style={{ flexDirection: "row", gap: 6 }}>
              {HISTORY_SOURCE_FILTERS.map((sf) => (
                <FilterChip
                  key={sf.key}
                  theme={theme}
                  label={sf.label}
                  active={sourceFilter === sf.key}
                  onPress={() => setSourceFilter(sf.key)}
                />
              ))}
            </View>
          </ScrollView>

          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 8 }}>
            <View style={{ flexDirection: "row", gap: 6 }}>
              {HISTORY_DATE_RANGES.map((dr) => (
                <FilterChip
                  key={dr.key}
                  theme={theme}
                  label={dr.label}
                  active={dateRange === dr.key}
                  onPress={() => setDateRange(dr.key)}
                />
              ))}
            </View>
          </ScrollView>

          {dateRange === "custom" ? (
            <View style={{ flexDirection: "row", gap: 8, marginBottom: 8 }}>
              <TextInput
                style={[inputStyle, { flex: 1, paddingVertical: 7, fontSize: 13 }]}
                value={customStartDate}
                onChangeText={setCustomStartDate}
                placeholder="From YYYY-MM-DD"
                placeholderTextColor={theme.textMuted}
              />
              <TextInput
                style={[inputStyle, { flex: 1, paddingVertical: 7, fontSize: 13 }]}
                value={customEndDate}
                onChangeText={setCustomEndDate}
                placeholder="To YYYY-MM-DD"
                placeholderTextColor={theme.textMuted}
              />
            </View>
          ) : null}

          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 8 }}>
            <View style={{ flexDirection: "row", gap: 6 }}>
              {HISTORY_NOVA_FILTERS.map((nf) => (
                <FilterChip
                  key={nf.key}
                  theme={theme}
                  label={nf.label}
                  active={novaFilter === nf.key}
                  onPress={() => setNovaFilter(nf.key)}
                />
              ))}
            </View>
          </ScrollView>

          <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
            <Text style={{ color: theme.textSecondary, fontSize: 12, fontWeight: "700" }}>Sort Order:</Text>
            <View style={{ flexDirection: "row", gap: 6 }}>
              {HISTORY_SORT_ORDERS.map((so) => (
                <FilterChip
                  key={so.key}
                  theme={theme}
                  label={so.label}
                  active={sortOrder === so.key}
                  onPress={() => setSortOrder(so.key)}
                />
              ))}
            </View>
          </View>
        </AppCard>

        {loading && allItems.length === 0 ? (
          <LoadingStateCard theme={theme} label="Loading saved scan & food history..." />
        ) : allItems.length === 0 ? (
          <EmptyStateCard
            theme={theme}
            emoji="🕘"
            title="No food or scan history yet"
            subtitle="Scan a packaged barcode, identify an Indian dish with AI, or log a meal manually to build your personal food history."
            actionLabel={onOpenManualEntry ? "+ Log a Meal" : undefined}
            onAction={onOpenManualEntry}
          />
        ) : filteredItems.length === 0 ? (
          <EmptyStateCard
            theme={theme}
            emoji="🔎"
            title="No matching history records"
            subtitle="Try adjusting your search query, source filter, date range, or NOVA selection."
            actionLabel="Reset All Filters"
            onAction={resetAllFilters}
          />
        ) : (
          groupedSections.map((section) => (
            <View key={section.dateKey} style={{ marginBottom: SPACING.md }}>
              <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 6, marginLeft: 4 }]}>
                {section.headerLabel.toUpperCase()} ({section.items.length})
              </Text>

              {section.items.map((item) => {
                const kcalVal = item.nutrition?.calories_kcal;
                const hasKcal = kcalVal !== null && kcalVal !== undefined;
                return (
                  <AppCard key={item.uid} theme={theme} style={{ marginBottom: SPACING.sm, padding: SPACING.md }}>
                    <TouchableOpacity
                      activeOpacity={0.85}
                      onPress={() => onSelectRecord?.(item)}
                      style={{ flexDirection: "row", gap: 12, alignItems: "flex-start" }}
                    >
                      {/* THUMBNAIL OR SOURCE PLACEHOLDER */}
                      <View
                        style={{
                          width: 52,
                          height: 52,
                          borderRadius: RADII.md,
                          backgroundColor: theme.surfaceMuted,
                          alignItems: "center",
                          justifyContent: "center",
                          overflow: "hidden",
                          borderWidth: 1,
                          borderColor: theme.border
                        }}
                      >
                        {item.imageUri ? (
                          <Image source={{ uri: item.imageUri }} style={{ width: "100%", height: "100%" }} resizeMode="cover" />
                        ) : (
                          <Text style={{ fontSize: 22 }}>{item.sourceIcon}</Text>
                        )}
                      </View>

                      <View style={{ flex: 1 }}>
                        <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "flex-start", gap: 6 }}>
                          <Text style={{ color: theme.text, fontSize: 15, fontWeight: "800", flex: 1 }} numberOfLines={2}>
                            {item.foodName}
                          </Text>
                          <StatusBadge
                            theme={theme}
                            label={item.sourceLabel}
                            tone={item.sourceType === "ai_scan" ? "info" : item.sourceType === "barcode_scan" ? "success" : "neutral"}
                          />
                        </View>

                        <Text style={{ color: theme.textSecondary, fontSize: 12, marginTop: 2 }}>
                          {item.dateKey || "Date unavailable"}
                          {item.timeLabel ? ` • ${item.timeLabel}` : ""}
                          {item.brand ? ` • ${item.brand}` : ""}
                        </Text>
                        {item.recordKind === "scan" && item.sourceType === "ai_scan" ? (
                          <Text style={{ color: theme.textMuted, fontSize: 11.5, marginTop: 2 }}>
                            AI Confidence: {formatScanConfidenceLabel(item.confidencePct)}
                          </Text>
                        ) : null}

                        <View style={{ flexDirection: "row", flexWrap: "wrap", alignItems: "center", gap: 6, marginTop: 6 }}>
                          <Text style={{ color: theme.primary, fontSize: 13, fontWeight: "800" }}>
                            {hasKcal ? `${formatNutritionValue(kcalVal, 0)} kcal` : "Calories unavailable"}
                          </Text>
                          {item.quantityValue ? (
                            <Text style={{ color: theme.textMuted, fontSize: 11.5 }}>
                              ({item.quantityValue} {item.quantityUnit || "serving"})
                            </Text>
                          ) : null}
                          <StatusBadge
                            theme={theme}
                            label={item.recordKind === "diary" ? "Logged" : item.isLoggedInDiary ? "Scan + Logged" : "Scan Only"}
                            tone={item.isLoggedInDiary ? "success" : "warning"}
                          />
                          {item.novaInfo?.available ? (
                            <StatusBadge
                              theme={theme}
                              label={`${item.novaInfo.label} (${item.novaInfo.shortCode})`}
                              tone={item.novaInfo.tone}
                            />
                          ) : null}
                        </View>
                      </View>
                    </TouchableOpacity>

                    <View
                      style={{
                        flexDirection: "row",
                        justifyContent: "space-between",
                        alignItems: "center",
                        marginTop: 10,
                        paddingTop: 8,
                        borderTopWidth: 1,
                        borderTopColor: theme.border
                      }}
                    >
                      <TouchableOpacity onPress={() => onSelectRecord?.(item)}>
                        <Text style={{ color: theme.primary, fontSize: 12.5, fontWeight: "800" }}>
                          View Saved Details →
                        </Text>
                      </TouchableOpacity>
                      <TouchableOpacity onPress={() => setDeleteTarget(item)}>
                        <Text style={{ color: theme.danger, fontSize: 12.5, fontWeight: "800" }}>Delete</Text>
                      </TouchableOpacity>
                    </View>
                  </AppCard>
                );
              })}
            </View>
          ))
        )}

        {allItems.length === 0 && (onOpenScanner || onOpenFoodRecognition) ? (
          <View style={{ flexDirection: "row", gap: 8, marginTop: SPACING.sm }}>
            {onOpenScanner ? (
              <SecondaryButton theme={theme} label="Scan Barcode" onPress={onOpenScanner} style={{ flex: 1 }} />
            ) : null}
            {onOpenFoodRecognition ? (
              <SecondaryButton theme={theme} label="AI Food Scan" onPress={onOpenFoodRecognition} style={{ flex: 1 }} />
            ) : null}
          </View>
        ) : null}

        <DisclaimerNote
          theme={theme}
          text="History displays stored scan events and logged meals separately without recalculating historical values or changing today's Daily Nutrition totals."
        />
      </ScrollView>

      <ConfirmActionModal
        visible={Boolean(deleteTarget)}
        theme={theme}
        title={deleteTarget?.recordKind === "scan" ? "Delete Scan Record?" : "Delete Diary Entry?"}
        message={
          deleteTarget?.recordKind === "scan"
            ? `Remove "${deleteTarget?.foodName}" from Scan History? Any separate diary entry in Daily Nutrition will remain untouched.`
            : `Remove "${deleteTarget?.foodName}" from ${deleteTarget?.dateKey || "history"}?`
        }
        confirmLabel="Delete"
        cancelLabel="Cancel"
        danger
        loading={deleting}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={handleConfirmDelete}
      />
    </SafeAreaView>
  );
}
