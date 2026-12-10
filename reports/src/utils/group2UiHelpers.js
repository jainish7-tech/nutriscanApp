import { calculateScaledNutrition } from "./nutritionCalculator.js";

/**
 * Pure helper utilities for Stage 2.54 Group 2 visual components
 * (Home Dashboard calorie ring, Unified Food Scanner mode tabs,
 * and AI Food Recognition serving preview scaling).
 */

/**
 * Computes pure-RN dual-half-circle rotation angles and tabular summary values
 * from real consumed kcal and goal kcal without fabricating nutrition data.
 */
export function computeCalorieRingMetrics(consumedKcal, goalKcal) {
  const consumed = Number.isFinite(Number(consumedKcal)) ? Math.max(0, Number(consumedKcal)) : 0;
  const goal = Number.isFinite(Number(goalKcal)) ? Math.max(0, Number(goalKcal)) : 0;

  if (goal <= 0) {
    return {
      consumed: Math.round(consumed),
      goal: 0,
      remaining: 0,
      exceeded: 0,
      isExceeded: false,
      ratio: 0,
      clampedRatio: 0,
      percent: 0,
      rightHalfDeg: -135,
      leftHalfDeg: -135
    };
  }

  const ratio = Math.max(0, consumed / goal);
  const clampedRatio = Math.min(1, ratio);
  const rightProgress = Math.min(clampedRatio, 0.5);
  const leftProgress = Math.max(0, clampedRatio - 0.5);
  const diff = goal - consumed;

  return {
    consumed: Math.round(consumed),
    goal: Math.round(goal),
    remaining: diff >= 0 ? Math.round(diff) : 0,
    exceeded: diff < 0 ? Math.round(Math.abs(diff)) : 0,
    isExceeded: diff < 0,
    ratio,
    clampedRatio,
    percent: Math.round(ratio * 100),
    rightHalfDeg: Number((-135 + rightProgress * 360).toFixed(2)),
    leftHalfDeg: Number((-135 + leftProgress * 360).toFixed(2))
  };
}

/**
 * Extracts 1-2 uppercase initials for the compact Home header avatar pill.
 */
export function buildUserInitials(userSession) {
  const user = userSession?.user;
  const rawName = String(user?.full_name || user?.name || user?.profile?.full_name || "").trim();
  if (rawName) {
    const parts = rawName.split(/\s+/).filter(Boolean);
    if (parts.length >= 2) {
      return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
    }
    return rawName.slice(0, 2).toUpperCase();
  }
  const email = String(user?.email || "").trim();
  if (email) {
    return email[0].toUpperCase();
  }
  return "NS";
}

/**
 * Formats an optional ISO date/timestamp cleanly for recent activity rows.
 */
export function formatRecentEntrySubtitle(entry) {
  const parts = [];
  const meal = String(entry?.meal_type || "").trim();
  if (meal) {
    parts.push(meal.charAt(0).toUpperCase() + meal.slice(1));
  }
  const qty = entry?.quantity_label || (entry?.quantity && entry?.unit ? `${entry.quantity} ${entry.unit}` : "");
  if (qty) {
    parts.push(String(qty));
  }
  const rawTime = entry?.updated_at || entry?.created_at || "";
  if (rawTime) {
    const dt = new Date(rawTime);
    if (!Number.isNaN(dt.getTime())) {
      const hh = dt.getHours();
      const mm = String(dt.getMinutes()).padStart(2, "0");
      const suffix = hh >= 12 ? "PM" : "AM";
      const h12 = hh % 12 || 12;
      parts.push(`${h12}:${mm} ${suffix}`);
    }
  }
  return parts.join(" · ") || "Logged food";
}

/**
 * Standard non-destructive portion multipliers for AI Recognition quick nutrition preview.
 */
export const AI_PREVIEW_MULTIPLIERS = [
  { key: "half", multiplier: 0.5, shortLabel: "0.5×" },
  { key: "standard", multiplier: 1, shortLabel: "1× (Default)" },
  { key: "one_half", multiplier: 1.5, shortLabel: "1.5×" },
  { key: "double", multiplier: 2, shortLabel: "2×" }
];

/**
 * Scales verified nutrition values from the matched Indian/Local food record
 * for display preview without altering underlying database records.
 */
export function scaleAiFoodPreview(food, multiplier = 1) {
  if (!food) return null;
  const factor = Number.isFinite(Number(multiplier)) && Number(multiplier) > 0 ? Number(multiplier) : 1;
  const hasServing = Boolean(food.servingUnit) && Number.isFinite(Number(food.servingGrams)) && Number(food.servingGrams) > 0;
  const scaled = hasServing
    ? calculateScaledNutrition(food, factor, food.servingUnit)
    : calculateScaledNutrition(food, Math.round(100 * factor), "g");
  const grams = scaled?.gramsEquivalent ?? Math.round(100 * factor);

  return {
    multiplier: factor,
    grams,
    servingNote: hasServing
      ? `${factor === 1 ? "Default" : `${factor}×`} (${grams} g · ${factor} ${food.servingUnit})`
      : `${grams} g reference`,
    totals: scaled
  };
}

/**
 * Computes responsive rectangular barcode frame bounds inside the measured
 * CameraView preview area so the target frame stays centered and separated
 * from the instruction pill below it across compact and tall Android screens.
 */
export function computeBarcodeCameraFrameRect(previewWidth, previewHeight) {
  const w = Number.isFinite(Number(previewWidth)) && Number(previewWidth) > 0 ? Math.round(Number(previewWidth)) : 320;
  const h = Number.isFinite(Number(previewHeight)) && Number(previewHeight) > 0 ? Math.round(Number(previewHeight)) : 400;
  const boxWidth = Math.min(296, Math.max(180, Math.min(w - 24, Math.round(w * 0.84))));
  const pillGap = h < 280 ? 10 : 16;
  const estimatedPillHeight = 32;
  const minEdgeMargin = Math.max(16, Math.round(h * 0.08));
  const maxBoxHeight = Math.max(72, h - minEdgeMargin * 2 - pillGap - estimatedPillHeight);
  const targetHeight = Math.max(96, Math.round(h * 0.34));
  const boxHeight = Math.min(156, maxBoxHeight, targetHeight);

  const x = Math.round((w - boxWidth) / 2);
  const idealTop = Math.round((h - boxHeight) / 2);
  const maxTop = Math.max(minEdgeMargin, h - boxHeight - pillGap - estimatedPillHeight - minEdgeMargin);
  const y = Math.max(minEdgeMargin, Math.min(idealTop, maxTop));
  const scanLineInset = Math.min(20, Math.max(12, Math.round(boxWidth * 0.06)));
  const scanLineTop = Math.round(boxHeight / 2) - 1;
  const pillTop = y + boxHeight + pillGap;

  return {
    previewWidth: w,
    previewHeight: h,
    x,
    y,
    width: boxWidth,
    height: boxHeight,
    boxWidth,
    boxHeight,
    pillGap,
    pillTop,
    scanLineInset,
    scanLineTop
  };
}

/**
 * Computes proportional, balanced idle viewfinder and recognition card spacing metrics
 * for AI Food Scan across compact and tall Android screens, keeping centered instructions
 * clear of edges and avoiding oversized blank voids inside the card.
 */
export function computeAiScannerViewfinderMetrics(screenWidth, screenHeight) {
  const w = Number.isFinite(Number(screenWidth)) && Number(screenWidth) > 0 ? Math.round(Number(screenWidth)) : 390;
  const h = Number.isFinite(Number(screenHeight)) && Number(screenHeight) > 0 ? Math.round(Number(screenHeight)) : 844;
  const isCompactHeight = h < 680;
  const availableHeight = Math.max(220, h - 320);

  const cardPaddingHorizontal = w < 360 ? 14 : 18;
  const cardPaddingVertical = isCompactHeight ? 12 : 16;
  const sectionGap = isCompactHeight ? 10 : 12;

  const viewfinderWidth = Math.min(340, Math.max(220, w - 64));
  const targetHeight = Math.round(Math.min(availableHeight * 0.46, (w - 64) * 0.62));
  const viewfinderHeight = Math.min(220, Math.max(148, targetHeight));
  const cornerSize = viewfinderHeight < 176 ? 20 : 22;
  const cornerInset = viewfinderHeight < 176 ? 10 : 12;
  const instructionMaxWidth = Math.min(236, Math.max(176, Math.round((w - 68) * 0.72)));

  return {
    screenWidth: w,
    screenHeight: h,
    isCompactHeight,
    cardPaddingHorizontal,
    cardPaddingVertical,
    sectionGap,
    viewfinderWidth,
    viewfinderHeight,
    cornerSize,
    cornerInset,
    instructionMaxWidth
  };
}

/**
 * Guards inline live CameraView mounting on AI Food Scan so only a single
 * active camera session binds at any time across mode switches, modal fallback,
 * external pickers, background app state, and recognition result views.
 */
export function resolveInlineAiCameraMountState({
  isIdleScannerView = false,
  appIsForeground = true,
  permissionGranted = false,
  inAppCameraOpen = false,
  pickerActive = false,
  handoffReady = false,
  inlineMountError = ""
} = {}) {
  return Boolean(
    isIdleScannerView &&
    appIsForeground &&
    permissionGranted &&
    !inAppCameraOpen &&
    !pickerActive &&
    handoffReady &&
    !inlineMountError
  );
}

/**
 * Computes centered dish-framing bracket bounds and below-frame instruction
 * placement inside the full-bleed AI Food Scan CameraView preview, matching
 * Barcode Scan's preview proportions without a horizontal barcode scan line.
 */
export function computeAiCameraFrameRect(previewWidth, previewHeight) {
  const w = Number.isFinite(Number(previewWidth)) && Number(previewWidth) > 0 ? Math.round(Number(previewWidth)) : 320;
  const h = Number.isFinite(Number(previewHeight)) && Number(previewHeight) > 0 ? Math.round(Number(previewHeight)) : 400;
  const pillGap = h < 280 ? 10 : 14;
  const estimatedOverlayTextHeight = 64;
  const minEdgeMargin = Math.max(16, Math.round(h * 0.08));
  const maxSide = Math.max(120, Math.min(w - 36, h - minEdgeMargin * 2 - pillGap - estimatedOverlayTextHeight));
  const targetSide = Math.min(256, Math.max(150, Math.round(Math.min(w * 0.72, h * 0.52))));
  const side = Math.min(maxSide, targetSide);

  const x = Math.round((w - side) / 2);
  const idealTop = Math.round((h - side) / 2);
  const maxTop = Math.max(minEdgeMargin, h - side - pillGap - estimatedOverlayTextHeight - minEdgeMargin);
  const y = Math.max(minEdgeMargin, Math.min(idealTop, maxTop));
  const pillTop = y + side + pillGap;
  const cornerSize = side < 170 ? 20 : 24;
  const instructionMaxWidth = Math.min(280, Math.max(200, w - 40));

  return {
    previewWidth: w,
    previewHeight: h,
    x,
    y,
    width: side,
    height: side,
    pillGap,
    pillTop,
    cornerSize,
    instructionMaxWidth
  };
}
