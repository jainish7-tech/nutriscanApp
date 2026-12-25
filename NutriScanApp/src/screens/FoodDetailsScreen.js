import React, { useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  Image,
  ScrollView,
  StatusBar,
  Text,
  TextInput,
  TouchableOpacity,
  View
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { buildInputStyle, RADII, SPACING, TABULAR_NUMS, TYPOGRAPHY } from "../theme/designSystem.js";
import { buildSelectedServingSummary } from "../utils/group3UiHelpers.js";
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
  MEAL_TYPES,
  SERVING_UNITS,
  calculateProductScaledNutrition,
  calculateScaledNutrition,
  currentTimeHm,
  generateClientRequestId,
  todayIsoDate
} from "../utils/nutritionCalculator.js";
import {
  extractProductNutrition,
  formatNutritionValue,
  getNovaClassificationInfo,
  getUniqueProductImageUrls
} from "../utils/productHelpers.js";
import {
  formatDietaryLabel,
  formatNutritionStatusLabel,
  formatRecordTypeLabel,
  hasEnergyMacroWarning,
  hasSaltSodiumWarning
} from "../utils/indianFoodSearch.js";

/**
 * Unified reusable Food Details screen for:
 * - Indian Food Database items (`indianFood`)
 * - Scanned Open Food Facts products (`scannedProduct`)
 *
 * Supports live serving-size recalculation, zero vs missing nutrient clarity,
 * favorite toggling, and direct diary logging.
 */
export default function FoodDetailsScreen({
  theme,
  mode = "indian", // "indian" | "product"
  indianFood = null,
  scannedProduct = null,
  aiRecognitionMeta = null,
  userSession = null,
  isFavorited = false,
  favoriteRecordId = null,
  onToggleFavorite,
  backLabel = "",
  savedDraft = null,
  onDraftChange = null,
  onBack,
  onBackHome,
  onGoToDailyNutrition = null,
  onScanAnotherFood = null,
  onRetryScan,
  onRetryAi,
  isRetryingAi = false,
  onOpenScanner,
  onOpenManualProduct,
  onOpenManualFood,
  onSaveDiaryEntry,
  onRequireAuth
}) {
  const isProduct = mode === "product" && scannedProduct;
  const product = isProduct ? scannedProduct.product || {} : null;
  const productNutrition = isProduct ? extractProductNutrition(product) : null;
  const imageUrls = isProduct ? getUniqueProductImageUrls(product) : [];

  const defaultUnit = isProduct
    ? (productNutrition?.basisLabel === "100ml" ? "ml" : "g")
    : (indianFood?.basis === "per_100ml" ? "ml" : "g");

  const [qtyText, setQtyText] = useState("100");
  const [unit, setUnit] = useState(defaultUnit);
  const [customGramsMode, setCustomGramsMode] = useState(false);
  const [customGramsText, setCustomGramsText] = useState("");
  const [customFoodName, setCustomFoodName] = useState("");
  const [editingName, setEditingName] = useState(false);
  const [mealType, setMealType] = useState("snacks");
  const [imageIndex, setImageIndex] = useState(0);
  const [imageLoading, setImageLoading] = useState(imageUrls.length > 0);
  const [submitting, setSubmitting] = useState(false);
  const [togglingFav, setTogglingFav] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [successMsg, setSuccessMsg] = useState("");
  const [savedConfirmation, setSavedConfirmation] = useState(null);
  const submitLockRef = useRef(false);
  const pendingReqIdRef = useRef("");
  const hydratedKeyRef = useRef("");
  const isAiOrigin = Boolean(
    !isProduct &&
      indianFood &&
      !indianFood.customFoodId &&
      !indianFood.isUserEntered &&
      aiRecognitionMeta
  );
  const aiConfidenceNum =
    isAiOrigin && Number.isFinite(Number(aiRecognitionMeta?.confidencePct))
      ? Math.round(Number(aiRecognitionMeta.confidencePct) * 10) / 10
      : null;

  // Reset or restore local defaults whenever the active item changes
  const activeKey = isProduct ? `p:${scannedProduct.scanId}:${scannedProduct.barcode}` : `i:${indianFood?.id || indianFood?.code || indianFood?.name || ""}`;
  useEffect(() => {
    const matchingDraft = savedDraft && savedDraft.activeKey === activeKey ? savedDraft : null;
    if (matchingDraft) {
      setQtyText(matchingDraft.qtyText || "100");
      setUnit(matchingDraft.unit || defaultUnit);
      setCustomGramsMode(Boolean(matchingDraft.customGramsMode));
      setCustomGramsText(matchingDraft.customGramsText || "");
      setCustomFoodName(matchingDraft.customFoodName || "");
      if (matchingDraft.mealType) setMealType(matchingDraft.mealType);
    } else {
      setQtyText("100");
      setUnit(defaultUnit);
      setCustomGramsMode(false);
      setCustomGramsText("");
      setCustomFoodName("");
    }
    setEditingName(false);
    setImageIndex(0);
    setImageLoading(imageUrls.length > 0);
    setErrorMsg("");
    setSuccessMsg("");
    setSavedConfirmation(null);
    pendingReqIdRef.current = "";
    hydratedKeyRef.current = activeKey;
  }, [activeKey]);

  useEffect(() => {
    pendingReqIdRef.current = "";
    setSavedConfirmation(null);
    if (hydratedKeyRef.current === activeKey && typeof onDraftChange === "function") {
      onDraftChange({
        activeKey,
        qtyText,
        unit,
        customGramsMode,
        customGramsText,
        customFoodName,
        mealType
      });
    }
  }, [activeKey, qtyText, unit, customGramsMode, customGramsText, mealType, customFoodName]);

  const qtyNum = Number(qtyText);
  const validQty = Number.isFinite(qtyNum) && qtyNum > 0;
  const customGramsNum = customGramsText.trim() ? Number(customGramsText) : null;
  const effectiveCustomGrams =
    customGramsMode && customGramsNum !== null && Number.isFinite(customGramsNum) && customGramsNum > 0
      ? customGramsNum
      : null;

  const scaled = !validQty || (customGramsMode && !effectiveCustomGrams)
    ? null
    : isProduct
    ? calculateProductScaledNutrition(
        productNutrition,
        customGramsMode && effectiveCustomGrams ? effectiveCustomGrams : qtyNum,
        customGramsMode ? "g" : unit
      )
    : calculateScaledNutrition(indianFood, customGramsMode ? 1 : qtyNum, customGramsMode ? "g" : unit, effectiveCustomGrams);

  const activeImageUrl = isProduct && imageIndex < imageUrls.length ? imageUrls[imageIndex] : null;
  const rawDefaultName = isProduct
    ? (product.product_name || "").trim() || `Product ${scannedProduct.barcode}`
    : indianFood?.name || "Food Item";
  const displayName = customFoodName.trim() || rawDefaultName;
  const displayBrand = isProduct
    ? (product.brands || "").trim() || "Brand unavailable"
    : indianFood?.brand || indianFood?.region || "";

  const rawNovaGroup = isProduct
    ? (scannedProduct.aiNovaGroup ?? product.nova_group ?? null)
    : (indianFood?.novaGroup ?? null);
  const novaInfo = getNovaClassificationInfo(rawNovaGroup);
  const novaGroup = novaInfo.group;

  const inputStyle = buildInputStyle(theme);

  const buildFavoritePayload = () => {
    if (isProduct) {
      return {
        food_key: `open_food_facts:${scannedProduct.barcode}`,
        source_type: "open_food_facts",
        barcode: scannedProduct.barcode,
        food_name: displayName,
        brand_or_region: (product.brands || "").trim(),
        food_category: "Packaged Food",
        basis: productNutrition?.basisLabel === "100ml" ? "per_100ml" : "per_100g",
        serving_quantity: 100,
        serving_unit: productNutrition?.basisLabel === "100ml" ? "ml" : "g",
        nova_group: novaGroup,
        calories_kcal: productNutrition?.energyKcal ?? null,
        protein_g: productNutrition?.protein ?? null,
        carbs_g: productNutrition?.carbohydrates ?? null,
        fat_g: productNutrition?.fat ?? null,
        fiber_g: productNutrition?.fiber ?? null,
        sugars_g: productNutrition?.sugars ?? null,
        sat_fat_g: productNutrition?.saturatedFat ?? null,
        sodium_mg:
          productNutrition?.sodium !== null && productNutrition?.sodium !== undefined
            ? Math.round(productNutrition.sodium * 1000 * 10) / 10
            : null,
        nutrition_source_type: productNutrition?.hasAnyNutrition ? "open_food_facts" : "user_entered_estimate"
      };
    }
    return {
      food_key: `indian_db:${indianFood.id || indianFood.code || displayName.toLowerCase()}`,
      source_type: indianFood.customFoodId || indianFood.isUserEntered ? "custom_food" : "indian_db",
      database_record_id: indianFood.customFoodId ? "" : (indianFood.id || ""),
      barcode: indianFood.barcode || "",
      food_name: displayName,
      brand_or_region: indianFood.brand || indianFood.region || "",
      food_category: indianFood.category || "",
      basis: indianFood.basis === "per_100ml" ? "per_100ml" : "per_100g",
      serving_quantity: 100,
      serving_unit: indianFood.basis === "per_100ml" ? "ml" : "g",
      nova_group: indianFood.novaGroup ?? null,
      calories_kcal: indianFood.kcal ?? null,
      protein_g: indianFood.protein ?? null,
      carbs_g: indianFood.carbs ?? null,
      fat_g: indianFood.fat ?? null,
      fiber_g: indianFood.fiber ?? null,
      sugars_g: indianFood.sugars ?? indianFood.freeSugar ?? null,
      sat_fat_g: indianFood.satFat ?? null,
      sodium_mg: indianFood.sodiumMg ?? null,
      nutrition_source_type:
        indianFood.nutritionStatus === "user_entered" || indianFood.dataQuality === "user_entered"
          ? "user_entered_estimate"
          : indianFood.nutritionStatus === "verified" && !indianFood.isCalculatedEstimate
          ? "verified_database"
          : "unverified_database"
    };
  };

  const handleFavoritePress = async () => {
    setErrorMsg("");
    setSuccessMsg("");
    if (!onToggleFavorite) return;
    setTogglingFav(true);
    try {
      const added = await onToggleFavorite(buildFavoritePayload(), isFavorited, favoriteRecordId);
      setSuccessMsg(added ? "Added to your Favorite Foods." : "Removed from Favorite Foods.");
    } catch (err) {
      setErrorMsg(err?.message || "Could not update favorite status.");
    } finally {
      setTogglingFav(false);
    }
  };

  const handleLogToDiary = async () => {
    if (submitLockRef.current || savedConfirmation) return;
    setErrorMsg("");
    setSuccessMsg("");
    if (!validQty || !scaled) {
      setErrorMsg("Please enter a valid positive serving quantity.");
      return;
    }

    submitLockRef.current = true;
    setSubmitting(true);
    try {
      if (!pendingReqIdRef.current) {
        pendingReqIdRef.current = generateClientRequestId(
          isProduct ? "scan-detail" : isAiOrigin ? "aiscan-detail" : "indb-detail"
        );
      }
      const reqId = pendingReqIdRef.current;
      const payload = isProduct
        ? {
            client_request_id: reqId,
            entry_source: "barcode_scan",
            nutrition_source_type: productNutrition?.hasAnyNutrition ? "open_food_facts" : "user_entered_estimate",
            meal_type: mealType,
            consumed_date: todayIsoDate(),
            consumed_time: currentTimeHm(),
            food_name: displayName,
            brand_or_region: (product.brands || "").trim(),
            food_category: "Packaged Food",
            barcode: scannedProduct.barcode,
            nova_group: novaGroup,
            quantity_value: customGramsMode && effectiveCustomGrams ? effectiveCustomGrams : qtyNum,
            quantity_unit: customGramsMode ? "g" : unit,
            grams_equivalent: scaled.gramsEquivalent,
            calories_kcal: scaled.calories_kcal,
            protein_g: scaled.protein_g,
            carbs_g: scaled.carbs_g,
            fat_g: scaled.fat_g,
            fiber_g: scaled.fiber_g,
            sugars_g: scaled.sugars_g,
            sat_fat_g: scaled.sat_fat_g,
            sodium_mg: scaled.sodium_mg
          }
        : {
            client_request_id: reqId,
            entry_source:
              indianFood.customFoodId || indianFood.isUserEntered
                ? "custom_manual"
                : isAiOrigin
                ? "ai_scan"
                : "indian_db_manual",
            nutrition_source_type:
              indianFood.nutritionStatus === "user_entered" || indianFood.dataQuality === "user_entered"
                ? "user_entered_estimate"
                : indianFood.nutritionStatus === "verified" && !indianFood.isCalculatedEstimate
                ? "verified_database"
                : "unverified_database",
            notes:
              indianFood.isCalculatedEstimate || indianFood.dataQuality === "calculated_recipe_estimate"
                ? "calculated_recipe_estimate (needs verification)"
                : "",
            meal_type: mealType,
            consumed_date: todayIsoDate(),
            consumed_time: currentTimeHm(),
            food_name: displayName,
            brand_or_region: indianFood.brand || indianFood.region || "",
            food_category: indianFood.category || "",
            database_record_id: indianFood.customFoodId ? "" : (indianFood.id || ""),
            nova_group: indianFood.novaGroup ?? null,
            quantity_value: customGramsMode && effectiveCustomGrams ? effectiveCustomGrams : qtyNum,
            quantity_unit: customGramsMode ? "g" : unit,
            grams_equivalent: scaled.gramsEquivalent,
            calories_kcal: scaled.calories_kcal,
            protein_g: scaled.protein_g,
            carbs_g: scaled.carbs_g,
            fat_g: scaled.fat_g,
            fiber_g: scaled.fiber_g,
            sugars_g: scaled.sugars_g,
            sat_fat_g: scaled.sat_fat_g,
            sodium_mg: scaled.sodium_mg
          };

      await onSaveDiaryEntry(payload, isProduct ? scannedProduct : null, isAiOrigin ? aiRecognitionMeta : null);
      setSuccessMsg(`Added "${displayName}" (${customGramsMode && effectiveCustomGrams ? `${effectiveCustomGrams} g` : `${qtyNum} ${unit}`}) to ${mealType}.`);
      setSavedConfirmation({
        mealType,
        consumedDate: payload.consumed_date || todayIsoDate(),
        label: displayName
      });
    } catch (err) {
      setErrorMsg(err?.message || "Failed to log food to diary.");
    } finally {
      submitLockRef.current = false;
      setSubmitting(false);
    }
  };

  const nutrientCards = [
    { key: "kcal", name: "Calories", val: scaled?.calories_kcal ?? null, unit: "kcal", dec: 0, accent: theme.primary },
    { key: "protein", name: "Protein", val: scaled?.protein_g ?? null, unit: "g", dec: 1, accent: theme.proteinColor },
    { key: "carbs", name: "Carbohydrates", val: scaled?.carbs_g ?? null, unit: "g", dec: 1, accent: theme.carbsColor },
    { key: "fat", name: "Total Fat", val: scaled?.fat_g ?? null, unit: "g", dec: 1, accent: theme.fatColor },
    { key: "fiber", name: "Dietary Fibre", val: scaled?.fiber_g ?? null, unit: "g", dec: 1, accent: theme.fiberColor },
    { key: "sugars", name: "Sugars", val: scaled?.sugars_g ?? null, unit: "g", dec: 1, accent: null },
    { key: "sat_fat", name: "Saturated Fat", val: scaled?.sat_fat_g ?? null, unit: "g", dec: 1, accent: null },
    { key: "sodium", name: "Sodium", val: scaled?.sodium_mg ?? null, unit: "mg", dec: 1, accent: null }
  ];

  const isLiquidBasis = isProduct
    ? productNutrition?.basisLabel === "100ml"
    : indianFood?.basis === "per_100ml";
  const activeQtyValue = customGramsMode && effectiveCustomGrams ? effectiveCustomGrams : qtyNum;
  const activeUnitValue = customGramsMode ? "g" : unit;
  const activeServingSummary = buildSelectedServingSummary(
    activeQtyValue,
    activeUnitValue,
    scaled?.gramsEquivalent ?? null,
    isLiquidBasis
  );

  const stepQuantity = (direction) => {
    if (customGramsMode) {
      const current = Number.isFinite(customGramsNum) && customGramsNum > 0 ? customGramsNum : 100;
      const next = Math.max(10, Math.round((current + direction * 25) * 10) / 10);
      setCustomGramsText(String(next));
      setQtyText(String(next));
      setUnit("g");
      return;
    }
    const isMassUnit = unit === "g" || unit === "ml";
    const step = isMassUnit ? 25 : 0.5;
    const minVal = isMassUnit ? 10 : 0.5;
    const current = Number.isFinite(qtyNum) && qtyNum > 0 ? qtyNum : isMassUnit ? 100 : 1;
    const next = Math.max(minVal, Math.round((current + direction * step) * 10) / 10);
    setQtyText(String(next));
  };

  const ingredientsText = isProduct
    ? (typeof product.ingredients_text === "string" ? product.ingredients_text.trim() : "")
    : (indianFood?.ingredientsText || "");

  const microCards = !isProduct && indianFood
    ? [
        { key: "calcium", name: "Calcium", val: indianFood.calciumMg, unit: "mg", dec: 1 },
        { key: "iron", name: "Iron", val: indianFood.ironMg, unit: "mg", dec: 2 },
        { key: "potassium", name: "Potassium", val: indianFood.potassiumMg, unit: "mg", dec: 1 },
        { key: "vitc", name: "Vitamin C", val: indianFood.vitCMg, unit: "mg", dec: 1 }
      ].filter((m) => m.val !== null && m.val !== undefined)
    : [];

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: theme.bg }}>
      <StatusBar backgroundColor={theme.bg} barStyle={theme.statusBarStyle} />
      <TopNavBar
        theme={theme}
        title={isProduct ? "Product Details" : "Food Details"}
        leftLabel={backLabel || (isProduct ? "← Scanner" : "← Search")}
        onLeft={onBack}
        rightLabel={togglingFav ? "..." : isFavorited ? "★ Saved" : "☆ Favorite"}
        onRight={handleFavoritePress}
      />

      <ScrollView
        showsVerticalScrollIndicator={false}
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={{
          padding: SPACING.lg,
          maxWidth: 620,
          width: "100%",
          alignSelf: "center",
          paddingBottom: 24
        }}
      >
        <ErrorBanner theme={theme} message={errorMsg} />
        <SuccessBanner theme={theme} message={successMsg} />

        {/* NOT FOUND BANNER FOR BARCODE SCAN */}
        {isProduct && scannedProduct.notFound && (
          <AppCard theme={theme} style={{ backgroundColor: theme.warningBg, borderColor: theme.borderStrong, marginBottom: SPACING.md }}>
            <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
              <View style={{ flex: 1 }}>
                <Text style={{ color: theme.warning, fontWeight: "800", fontSize: 15 }}>Product not found</Text>
                <Text style={{ color: theme.textSecondary, fontSize: 12.5, marginTop: 2 }}>
                  Barcode {scannedProduct.barcode} is not in Open Food Facts yet.
                </Text>
              </View>
              {onRetryScan && <SecondaryButton theme={theme} label="Retry" onPress={onRetryScan} />}
            </View>
            {onOpenManualProduct && (
              <PrimaryButton
                theme={theme}
                label="+ Add Packaged Product Manually"
                onPress={onOpenManualProduct}
                style={{ marginTop: SPACING.md }}
              />
            )}
          </AppCard>
        )}

        {/* DATASET REVIEW FLAG / CALCULATED ESTIMATE BANNER FOR INDIAN FOOD */}
        {!isProduct && (indianFood?.isCalculatedEstimate || indianFood?.dataQuality === "calculated_recipe_estimate") && (
          <AppCard theme={theme} style={{ backgroundColor: theme.warningBg, borderColor: theme.borderStrong, marginBottom: SPACING.md }}>
            <Text style={{ color: theme.warning, fontWeight: "800", fontSize: 14 }}>
              Calculated Recipe Estimate (Needs Verification)
            </Text>
            <Text style={{ color: theme.textSecondary, fontSize: 12.5, marginTop: 4, lineHeight: 18 }}>
              {indianFood.sourceReference ||
                "Computed from documented ingredient tables because no verified table record exists for the complete dish. Uncited nutrients remain 'Not reported'."}
            </Text>
            {onOpenManualFood && (
              <SecondaryButton
                theme={theme}
                label="✎ Enter / Customize Exact Nutrition Instead"
                onPress={onOpenManualFood}
                style={{ marginTop: SPACING.sm }}
              />
            )}
          </AppCard>
        )}

        {!isProduct &&
          indianFood?.needsReview &&
          !indianFood?.isCalculatedEstimate &&
          indianFood?.dataQuality !== "calculated_recipe_estimate" && (
          <AppCard theme={theme} style={{ backgroundColor: theme.warningBg, borderColor: theme.borderStrong, marginBottom: SPACING.md }}>
            <Text style={{ color: theme.warning, fontWeight: "800", fontSize: 14 }}>Flagged for nutrition review</Text>
            <Text style={{ color: theme.textSecondary, fontSize: 12.5, marginTop: 2 }}>
              Flags: {String(indianFood.qualityFlags || "").replace(/;/g, ", ")}
            </Text>
            {onOpenManualFood && (
              <SecondaryButton
                theme={theme}
                label="✎ Enter / Customize Nutrition Manually"
                onPress={onOpenManualFood}
                style={{ marginTop: SPACING.sm }}
              />
            )}
          </AppCard>
        )}

        {/* OPTIONAL CUSTOM FOOD IMAGE */}
        {!isProduct && indianFood?.foodImageUri ? (
          <AppCard theme={theme} style={{ height: 180, alignItems: "center", justifyContent: "center", marginBottom: SPACING.md, overflow: "hidden" }}>
            <Image
              source={{ uri: indianFood.foodImageUri }}
              style={{ width: "100%", height: "100%" }}
              resizeMode="contain"
            />
          </AppCard>
        ) : null}

        {/* PRODUCT IMAGE (IF BARCODE MODE) */}
        {isProduct && (
          <AppCard theme={theme} style={{ height: 210, alignItems: "center", justifyContent: "center", marginBottom: SPACING.md, overflow: "hidden" }}>
            {activeImageUrl ? (
              <>
                <Image
                  key={`${scannedProduct.scanId}-${activeImageUrl}`}
                  source={{ uri: activeImageUrl }}
                  style={{ width: "100%", height: "100%" }}
                  resizeMode="contain"
                  onLoadStart={() => setImageLoading(true)}
                  onLoadEnd={() => setImageLoading(false)}
                  onError={() => {
                    setImageLoading(false);
                    setImageIndex((prev) => prev + 1);
                  }}
                />
                {imageLoading && (
                  <View style={{ position: "absolute", inset: 0, alignItems: "center", justifyContent: "center" }}>
                    <ActivityIndicator size="small" color={theme.primary} />
                  </View>
                )}
              </>
            ) : (
              <View style={{ alignItems: "center", paddingHorizontal: 16 }}>
                <Text style={{ fontSize: 46 }}>🥗</Text>
                <Text style={{ color: theme.text, fontSize: 14.5, fontWeight: "700", marginTop: 8 }}>
                  Product image unavailable
                </Text>
                <Text style={{ color: theme.textMuted, fontSize: 12, marginTop: 3, textAlign: "center" }}>
                  No front photo was provided for this barcode.
                </Text>
              </View>
            )}
          </AppCard>
        )}

        {/* HERO FOOD SUMMARY CARD */}
        <AppCard theme={theme} style={{ backgroundColor: theme.heroCard, marginBottom: SPACING.md }}>
          <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 6 }}>
            <Text style={[TYPOGRAPHY.micro, { color: "#A7D7BE" }]}>
              {isProduct
                ? `PACKAGED PRODUCT • #${scannedProduct.barcode}`
                : `${String(indianFood?.region || "").toUpperCase()} • ${String(indianFood?.category || "").toUpperCase()}`}
            </Text>
            {!isProduct && indianFood ? (
              <View style={{ flexDirection: "row", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                {isAiOrigin && (
                  <StatusBadge
                    theme={theme}
                    label={aiConfidenceNum !== null ? `🤖 AI Scan • ${aiConfidenceNum.toFixed(1)}%` : "🤖 AI Scan"}
                    tone="info"
                  />
                )}
                <StatusBadge
                  theme={theme}
                  label={formatDietaryLabel(indianFood.dietaryType)}
                  tone={indianFood.dietaryType === "vegetarian" ? "success" : "warning"}
                />
              </View>
            ) : (
              <StatusBadge
                theme={theme}
                label={novaInfo.available ? novaInfo.label : "NOVA Unavailable"}
                tone={novaInfo.tone}
              />
            )}
          </View>

          <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 8, marginTop: 8 }}>
            <Text style={{ color: "#FFFFFF", fontSize: 22, fontWeight: "800", flex: 1 }}>{displayName}</Text>
            <TouchableOpacity
              onPress={() => setEditingName((prev) => !prev)}
              style={{
                paddingHorizontal: 10,
                paddingVertical: 5,
                borderRadius: RADII.pill,
                backgroundColor: theme.heroCardSubtle
              }}
            >
              <Text style={{ color: "#A7D7BE", fontSize: 11.5, fontWeight: "700" }}>
                {editingName ? "Done" : "✎ Edit Name"}
              </Text>
            </TouchableOpacity>
          </View>
          {editingName && (
            <TextInput
              style={[
                inputStyle,
                {
                  marginTop: 8,
                  backgroundColor: "rgba(255,255,255,0.12)",
                  color: "#FFFFFF",
                  borderColor: "rgba(167,215,190,0.4)"
                }
              ]}
              value={customFoodName}
              onChangeText={setCustomFoodName}
              placeholder={rawDefaultName}
              placeholderTextColor="#A9BFB3"
            />
          )}
          {displayBrand ? (
            <Text style={{ color: "#C5DDD0", fontSize: 13.5, fontWeight: "600", marginTop: 4 }}>{displayBrand}</Text>
          ) : null}

          {!isProduct && indianFood?.indianName && indianFood.indianName.toLowerCase() !== displayName.toLowerCase() && (
            <Text style={{ color: "#A7D7BE", fontSize: 12.5, marginTop: 4 }}>Indian name: {indianFood.indianName}</Text>
          )}
          {!isProduct && indianFood?.altNames ? (
            <Text style={{ color: "#A9BFB3", fontSize: 12, marginTop: 4 }}>Also known as: {indianFood.altNames}</Text>
          ) : null}

          <View
            style={{
              marginTop: 12,
              padding: 12,
              borderRadius: RADII.lg,
              backgroundColor: theme.heroCardSubtle
            }}
          >
            <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "baseline", flexWrap: "wrap", gap: 8 }}>
              <View>
                <Text style={[TYPOGRAPHY.micro, { color: "#A7D7BE" }]}>ACTIVE SERVING</Text>
                <Text style={[{ color: "#FFFFFF", fontSize: 14, fontWeight: "700", marginTop: 2 }, TABULAR_NUMS]}>
                  {activeServingSummary}
                </Text>
              </View>
              <View style={{ alignItems: "flex-end" }}>
                <Text style={[TYPOGRAPHY.micro, { color: "#A7D7BE" }]}>ENERGY</Text>
                <Text style={[{ color: "#FFFFFF", fontSize: 22, fontWeight: "900", marginTop: 1 }, TABULAR_NUMS]}>
                  {scaled?.calories_kcal !== null && scaled?.calories_kcal !== undefined
                    ? `${formatNutritionValue(scaled.calories_kcal, 0)} kcal`
                    : "Not reported"}
                </Text>
              </View>
            </View>
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 12, marginTop: 8 }}>
              {[
                { label: "Protein", val: scaled?.protein_g },
                { label: "Carbs", val: scaled?.carbs_g },
                { label: "Fat", val: scaled?.fat_g },
                { label: "Fibre", val: scaled?.fiber_g }
              ].map((m) => (
                <Text key={m.label} style={[{ color: "#D6EFE1", fontSize: 12, fontWeight: "700" }, TABULAR_NUMS]}>
                  {m.label}: {m.val !== null && m.val !== undefined ? `${formatNutritionValue(m.val, 1)} g` : "—"}
                </Text>
              ))}
            </View>
          </View>

          <View style={{ marginTop: 10, paddingTop: 10, borderTopWidth: 1, borderTopColor: theme.heroCardSubtle }}>
            {isProduct ? (
              <>
                <View style={{ marginBottom: 8 }}>
                  <Text style={[TYPOGRAPHY.micro, { color: "#A7D7BE" }]}>PROCESSING LEVEL</Text>
                  <View style={{ flexDirection: "row", alignItems: "baseline", gap: 8, marginTop: 2, flexWrap: "wrap" }}>
                    <Text style={{ color: novaInfo.available ? "#FFFFFF" : "#C3D4CA", fontSize: 16, fontWeight: "800" }}>
                      {novaInfo.available ? novaInfo.label : "Classification Unavailable"}
                    </Text>
                    {novaInfo.available ? (
                      <Text style={{ color: "#A7D7BE", fontSize: 11.5, fontWeight: "700" }}>
                        {novaInfo.shortCode}
                      </Text>
                    ) : null}
                  </View>
                  {!novaInfo.available && scannedProduct?.aiError ? (
                    <Text style={{ color: "#A9BFB3", fontSize: 11.5, marginTop: 2 }}>{scannedProduct.aiError}</Text>
                  ) : null}
                </View>
                <Text style={{ color: "#C3D4CA", fontSize: 12.5 }}>
                  Pack size: {product.quantity || "Not reported"}
                  {productNutrition?.servingSize ? `  •  Declared serving: ${productNutrition.servingSize}` : ""}
                </Text>
                {scannedProduct.aiCanRetry && onRetryAi && (
                  <TouchableOpacity onPress={onRetryAi} disabled={isRetryingAi} style={{ marginTop: 6 }}>
                    <Text style={{ color: "#6EE7B7", fontSize: 12.5, fontWeight: "800" }}>
                      {isRetryingAi ? "Retrying AI NOVA prediction..." : "↻ Retry AI NOVA Classification"}
                    </Text>
                  </TouchableOpacity>
                )}
              </>
            ) : (
              <>
                <Text style={{ color: "#A7D7BE", fontSize: 12 }}>
                  Source: {indianFood?.source} ({formatRecordTypeLabel(indianFood?.recordType)}) • Reference basis:{" "}
                  {indianFood?.basis === "per_100ml" ? "100ml" : "100g"}
                  {indianFood?.servingUnit ? ` • Std serving: 1 ${indianFood.servingUnit}` : ""}
                </Text>
                {indianFood?.sourceReference ? (
                  <Text style={{ color: "#95B3A3", fontSize: 11, marginTop: 4 }}>{indianFood.sourceReference}</Text>
                ) : null}
              </>
            )}
          </View>
        </AppCard>

        {/* SERVING-SIZE ADJUSTMENT CARD */}
        <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
          <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
            <Text style={[TYPOGRAPHY.title, { color: theme.text }]}>Adjust Serving Size</Text>
            <Text style={{ color: theme.primary, fontSize: 12, fontWeight: "700" }}>
              {scaled?.gramsEquivalent ? `≈ ${scaled.gramsEquivalent} ${unit === "ml" ? "ml" : "g"}` : "Invalid qty"}
            </Text>
          </View>

          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 6, marginBottom: SPACING.sm }}>
            {[
              { key: "g100", label: "100 g", unit: "g", qty: "100", custom: false },
              { key: "piece1", label: "1 piece", unit: "piece", qty: "1", custom: false },
              { key: "bowl1", label: "1 bowl", unit: "bowl", qty: "1", custom: false },
              { key: "plate1", label: "1 plate", unit: "plate", qty: "1", custom: false },
              { key: "customg", label: "Custom grams", unit: "g", qty: "1", custom: true }
            ].map((p) => {
              const active = p.custom
                ? customGramsMode
                : !customGramsMode && unit === p.unit && qtyText === p.qty;
              return (
                <TouchableOpacity
                  key={p.key}
                  onPress={() => {
                    if (p.custom) {
                      setCustomGramsMode(true);
                      const fallbackG = scaled?.gramsEquivalent || 100;
                      if (!customGramsText.trim()) setCustomGramsText(String(fallbackG));
                      setUnit("g");
                      setQtyText(String(customGramsText.trim() || fallbackG));
                    } else {
                      setCustomGramsMode(false);
                      setCustomGramsText("");
                      setUnit(p.unit);
                      setQtyText(p.qty);
                    }
                  }}
                  style={{
                    paddingHorizontal: 10,
                    paddingVertical: 6,
                    borderRadius: RADII.pill,
                    borderWidth: 1,
                    borderColor: active ? theme.primary : theme.borderStrong,
                    backgroundColor: active ? theme.primarySoft : theme.surfaceMuted
                  }}
                >
                  <Text style={{ color: active ? theme.primary : theme.text, fontSize: 11.5, fontWeight: "700" }}>
                    {p.label}
                  </Text>
                </TouchableOpacity>
              );
            })}
          </View>

          {customGramsMode ? (
            <View style={{ marginBottom: SPACING.md }}>
              <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>CUSTOM GRAMS *</Text>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
                <TouchableOpacity
                  onPress={() => stepQuantity(-1)}
                  style={{
                    width: 40,
                    height: 44,
                    borderRadius: RADII.md,
                    borderWidth: 1,
                    borderColor: theme.borderStrong,
                    backgroundColor: theme.surfaceMuted,
                    alignItems: "center",
                    justifyContent: "center"
                  }}
                >
                  <Text style={{ color: theme.text, fontSize: 18, fontWeight: "800" }}>-</Text>
                </TouchableOpacity>
                <TextInput
                  style={[inputStyle, { flex: 1, textAlign: "center" }, TABULAR_NUMS]}
                  value={customGramsText}
                  onChangeText={(txt) => {
                    setCustomGramsText(txt);
                    setQtyText(txt);
                    setUnit("g");
                  }}
                  keyboardType="decimal-pad"
                  placeholder="e.g. 135"
                  placeholderTextColor={theme.textMuted}
                />
                <TouchableOpacity
                  onPress={() => stepQuantity(1)}
                  style={{
                    width: 40,
                    height: 44,
                    borderRadius: RADII.md,
                    borderWidth: 1,
                    borderColor: theme.borderStrong,
                    backgroundColor: theme.surfaceMuted,
                    alignItems: "center",
                    justifyContent: "center"
                  }}
                >
                  <Text style={{ color: theme.text, fontSize: 18, fontWeight: "800" }}>+</Text>
                </TouchableOpacity>
              </View>
            </View>
          ) : (
            <View style={{ flexDirection: "row", gap: 10, alignItems: "flex-end", marginBottom: SPACING.md }}>
              <View style={{ width: 148 }}>
                <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 4 }]}>QUANTITY</Text>
                <View style={{ flexDirection: "row", alignItems: "center", gap: 4 }}>
                  <TouchableOpacity
                    onPress={() => stepQuantity(-1)}
                    style={{
                      width: 34,
                      height: 44,
                      borderRadius: RADII.md,
                      borderWidth: 1,
                      borderColor: theme.borderStrong,
                      backgroundColor: theme.surfaceMuted,
                      alignItems: "center",
                      justifyContent: "center"
                    }}
                  >
                    <Text style={{ color: theme.text, fontSize: 17, fontWeight: "800" }}>-</Text>
                  </TouchableOpacity>
                  <TextInput
                    style={[inputStyle, { flex: 1, textAlign: "center", paddingHorizontal: 4 }, TABULAR_NUMS]}
                    value={qtyText}
                    onChangeText={setQtyText}
                    keyboardType="decimal-pad"
                    placeholder="100"
                    placeholderTextColor={theme.textMuted}
                  />
                  <TouchableOpacity
                    onPress={() => stepQuantity(1)}
                    style={{
                      width: 34,
                      height: 44,
                      borderRadius: RADII.md,
                      borderWidth: 1,
                      borderColor: theme.borderStrong,
                      backgroundColor: theme.surfaceMuted,
                      alignItems: "center",
                      justifyContent: "center"
                    }}
                  >
                    <Text style={{ color: theme.text, fontSize: 17, fontWeight: "800" }}>+</Text>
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

          {!isProduct && Array.isArray(indianFood?.servingOptions) && indianFood.servingOptions.length > 0 && (
            <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6, marginBottom: SPACING.md }}>
              {indianFood.servingOptions.map((opt) => (
                <TouchableOpacity
                  key={`${opt.unit}-${opt.grams}`}
                  onPress={() => {
                    setUnit("g");
                    setQtyText(String(opt.grams));
                  }}
                  style={{
                    paddingHorizontal: 10,
                    paddingVertical: 6,
                    borderRadius: RADII.pill,
                    borderWidth: 1,
                    borderColor: theme.borderStrong,
                    backgroundColor: theme.primarySoft
                  }}
                >
                  <Text style={{ color: theme.primary, fontSize: 11.5, fontWeight: "700" }}>
                    {opt.label || `${opt.grams} g`}
                  </Text>
                </TouchableOpacity>
              ))}
            </ScrollView>
          )}

          <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 6 }]}>MEAL CATEGORY</Text>
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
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
        </AppCard>

        {/* SCALED NUTRITION GRID (MISSING VS ZERO DISTINGUISHED) */}
        <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: SPACING.sm }}>
          <Text style={[TYPOGRAPHY.h2, { color: theme.text }]}>
            Nutrition ({qtyText || "?"} {unit})
          </Text>
          {!isProduct && indianFood ? (
            <StatusBadge
              theme={theme}
              label={formatNutritionStatusLabel(indianFood.nutritionStatus, indianFood.dataQuality)}
              tone={
                indianFood.nutritionStatus === "verified" && !indianFood.isCalculatedEstimate
                  ? "success"
                  : indianFood.nutritionStatus === "unverified"
                  ? "danger"
                  : "warning"
              }
            />
          ) : (
            <StatusBadge
              theme={theme}
              label={`${nutrientCards.filter((c) => c.val !== null).length}/8 reported`}
              tone="info"
            />
          )}
        </View>

        <View style={{ flexDirection: "row", flexWrap: "wrap", justifyContent: "space-between", gap: 10, marginBottom: SPACING.md }}>
          {nutrientCards.map((c) => {
            const missing = c.val === null || c.val === undefined;
            const flagged =
              !isProduct &&
              indianFood &&
              !missing &&
              ((c.key === "sodium" && hasSaltSodiumWarning(indianFood.qualityFlags)) ||
                (c.key === "kcal" && hasEnergyMacroWarning(indianFood.qualityFlags)));

            return (
              <AppCard
                key={c.key}
                theme={theme}
                style={{
                  width: "48.5%",
                  padding: SPACING.md,
                  borderColor: flagged ? theme.danger : theme.border,
                  backgroundColor: flagged ? theme.dangerBg : theme.surface
                }}
              >
                <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
                  {c.accent ? (
                    <View
                      style={{
                        width: 7,
                        height: 7,
                        borderRadius: 4,
                        backgroundColor: c.accent
                      }}
                    />
                  ) : null}
                  <Text style={{ color: theme.textMuted, fontSize: 12.5, fontWeight: "600" }}>{c.name}</Text>
                </View>
                <Text
                  style={[
                    {
                      color: missing ? theme.textMuted : flagged ? theme.danger : theme.text,
                      fontSize: missing ? 15 : 22,
                      fontWeight: "800",
                      marginTop: 4
                    },
                    TABULAR_NUMS
                  ]}
                >
                  {missing ? "Not reported" : `${formatNutritionValue(c.val, c.dec)}`}
                </Text>
                <Text style={{ color: missing ? theme.textMuted : theme.textSecondary, fontSize: 11.5, marginTop: 2 }}>
                  {missing ? "Missing (not 0)" : `${c.unit} for ${qtyText || "?"} ${unit}`}
                </Text>
              </AppCard>
            );
          })}
        </View>

        {microCards.length > 0 && (
          <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
            <Text style={[TYPOGRAPHY.title, { color: theme.text, marginBottom: SPACING.sm }]}>
              Key Micronutrients (per 100g baseline)
            </Text>
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 10 }}>
              {microCards.map((m) => (
                <View key={m.key} style={{ width: "47%", backgroundColor: theme.surfaceMuted, borderRadius: RADII.md, padding: SPACING.sm }}>
                  <Text style={{ color: theme.textSecondary, fontSize: 12 }}>{m.name}</Text>
                  <Text style={{ color: theme.text, fontSize: 15, fontWeight: "800", marginTop: 2 }}>
                    {formatNutritionValue(m.val, m.dec)} {m.unit}
                  </Text>
                </View>
              ))}
            </View>
          </AppCard>
        )}

        {/* INGREDIENTS */}
        <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
          <Text style={[TYPOGRAPHY.title, { color: theme.text, marginBottom: 4 }]}>Ingredients</Text>
          <Text style={{ color: theme.textSecondary, fontSize: 13, lineHeight: 20 }}>
            {ingredientsText || "Ingredients unavailable"}
          </Text>
        </AppCard>

        {isProduct && onOpenScanner && (
          <SecondaryButton
            theme={theme}
            label="Scan Another Product →"
            onPress={onOpenScanner}
            style={{ marginBottom: SPACING.sm }}
          />
        )}

        <DisclaimerNote
          theme={theme}
          text="Nutrients reported as 0 reflect declared zero values; fields without verified data remain 'Not reported' and are never fabricated."
        />
      </ScrollView>

      {/* STICKY BOTTOM LOG BAR */}
      <View
        style={{
          backgroundColor: theme.surface,
          borderTopWidth: 1,
          borderTopColor: theme.border,
          paddingHorizontal: SPACING.lg,
          paddingVertical: SPACING.md,
          maxWidth: 620,
          width: "100%",
          alignSelf: "center"
        }}
      >
        {savedConfirmation ? (
          <View
            style={{
              backgroundColor: theme.primarySoft,
              borderColor: theme.primary,
              borderWidth: 1,
              borderRadius: RADII.md,
              padding: 10,
              marginBottom: SPACING.sm
            }}
          >
            <Text style={{ color: theme.primary, fontSize: 12.5, fontWeight: "800", marginBottom: 6 }}>
              ✓ Saved to {savedConfirmation.mealType.charAt(0).toUpperCase() + savedConfirmation.mealType.slice(1)} · Adjust serving or meal above to log again
            </Text>
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
              {onGoToDailyNutrition ? (
                <TouchableOpacity
                  onPress={() => onGoToDailyNutrition(savedConfirmation.consumedDate, savedConfirmation.mealType)}
                  style={{
                    backgroundColor: theme.primary,
                    paddingHorizontal: 12,
                    paddingVertical: 7,
                    borderRadius: RADII.pill
                  }}
                >
                  <Text style={{ color: theme.primaryText, fontSize: 12.5, fontWeight: "800" }}>
                    View Daily Nutrition →
                  </Text>
                </TouchableOpacity>
              ) : null}
              {!isProduct && isAiOrigin && onScanAnotherFood ? (
                <TouchableOpacity
                  onPress={onScanAnotherFood}
                  style={{
                    backgroundColor: theme.surface,
                    borderColor: theme.borderStrong,
                    borderWidth: 1,
                    paddingHorizontal: 12,
                    paddingVertical: 7,
                    borderRadius: RADII.pill
                  }}
                >
                  <Text style={{ color: theme.primary, fontSize: 12.5, fontWeight: "800" }}>
                    Scan Another Food
                  </Text>
                </TouchableOpacity>
              ) : null}
              {isProduct && onOpenScanner ? (
                <TouchableOpacity
                  onPress={onOpenScanner}
                  style={{
                    backgroundColor: theme.surface,
                    borderColor: theme.borderStrong,
                    borderWidth: 1,
                    paddingHorizontal: 12,
                    paddingVertical: 7,
                    borderRadius: RADII.pill
                  }}
                >
                  <Text style={{ color: theme.primary, fontSize: 12.5, fontWeight: "800" }}>
                    Scan Another Product
                  </Text>
                </TouchableOpacity>
              ) : null}
            </View>
          </View>
        ) : null}
        <PrimaryButton
          theme={theme}
          label={
            savedConfirmation
              ? `✓ Saved to ${savedConfirmation.mealType.charAt(0).toUpperCase() + savedConfirmation.mealType.slice(1)}`
              : isProduct && scannedProduct.notFound
              ? "Add Product Manually Instead"
              : `Add ${qtyText || "?"} ${unit} to ${mealType.charAt(0).toUpperCase() + mealType.slice(1)}`
          }
          loading={submitting}
          disabled={Boolean(savedConfirmation)}
          onPress={isProduct && scannedProduct.notFound && onOpenManualProduct ? onOpenManualProduct : handleLogToDiary}
        />
      </View>
    </SafeAreaView>
  );
}
