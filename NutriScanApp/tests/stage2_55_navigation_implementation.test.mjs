import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import {
  PRIMARY_SCAN_SCREEN,
  buildHistoryDetailActions,
  getScreenBackLabel,
  resolveBackDestination,
  resolvePrimaryTabNavigation,
  sanitizeReturnScreen
} from "../src/utils/navigationHelpers.js";
import { findOfflineIndianFoodById } from "../src/services/indianFoodService.js";

const APP_ROOT = path.resolve(import.meta.dirname, "..");

test("Stage 2.55 Nav (BUG-NAV-02 & 03): Bottom-nav 4 primary tabs are consistent across all screens and safe against no-ops", () => {
  const allTabScreens = [
    "home",
    "manual_entry",
    "profile",
    "history",
    "reports",
    "food_recognition",
    "scanner",
    "indian_search"
  ];

  for (const current of allTabScreens) {
    const scanNav = resolvePrimaryTabNavigation("scan", current);
    assert.equal(scanNav.target, PRIMARY_SCAN_SCREEN);
    assert.equal(scanNav.target, "food_recognition");
    assert.equal(
      scanNav.isNoop,
      current === "food_recognition" || current === "scanner",
      `Scan tab no-op mismatch for ${current}`
    );

    const diaryNav = resolvePrimaryTabNavigation("history", current);
    assert.equal(diaryNav.target, "history");
    assert.equal(diaryNav.subTab, "diary");
    assert.equal(diaryNav.resetHistorySubTab, true);
    assert.equal(diaryNav.isNoop, current === "history");

    const profileNav = resolvePrimaryTabNavigation("profile", current);
    assert.equal(profileNav.target, "profile");
    assert.equal(profileNav.isNoop, current === "profile");

    const homeNav = resolvePrimaryTabNavigation("home", current);
    assert.equal(homeNav.target, "home");
    assert.equal(homeNav.isNoop, current === "home");
  }
});

test("Stage 2.55 Nav (BUG-NAV-01 & 04): Multi-origin Back stack & labels avoid loops, fallback to Home, and match origin screens", () => {
  // Home never handles hardware Back (lets Android minimize/exit naturally)
  assert.equal(resolveBackDestination("home", {}), null);

  // Unknown or self-referential candidate safely falls back
  assert.equal(sanitizeReturnScreen("reports", "reports", "home"), "home");
  assert.equal(sanitizeReturnScreen("nonexistent_screen", "settings", "home"), "home");

  // Multi-origin tracking for Settings, Reports, WaterWeight, Dashboard, FoodHistory
  const returnMap = {
    settings: "profile",
    reports: "history",
    water_weight: "dashboard",
    food_history: "settings",
    food_history_detail: "food_history",
    indian_detail: "indian_search",
    product: "scanner",
    scanner: "food_recognition"
  };

  assert.equal(resolveBackDestination("settings", returnMap), "profile");
  assert.equal(resolveBackDestination("reports", returnMap), "history");
  assert.equal(resolveBackDestination("water_weight", returnMap), "dashboard");
  assert.equal(resolveBackDestination("food_history", returnMap), "settings");
  assert.equal(resolveBackDestination("food_history_detail", returnMap), "food_history");
  assert.equal(resolveBackDestination("indian_detail", returnMap), "indian_search");
  assert.equal(resolveBackDestination("product", returnMap), "scanner");
  assert.equal(resolveBackDestination("scanner", returnMap), "food_recognition");

  // Contextual back labels
  assert.equal(getScreenBackLabel("indian_detail", "food_recognition"), "← Scan Result");
  assert.equal(getScreenBackLabel("indian_detail", "indian_search"), "← Search");
  assert.equal(getScreenBackLabel("indian_detail", "history"), "← Daily Nutrition");
  assert.equal(getScreenBackLabel("indian_detail", "food_history_detail"), "← Scan Details");
  assert.equal(getScreenBackLabel("product", "scanner"), "← Scanner");
  assert.equal(getScreenBackLabel("settings", "profile"), "← Profile");
  assert.equal(getScreenBackLabel("settings", "home"), "← Home");
  assert.equal(getScreenBackLabel("scanner", "food_recognition"), "← Food Scan");
});

test("Stage 2.55 Nav (BUG-NAV-07): HistoryRecordDetail actions link verified diary entries cleanly without fabricating links for Preview Only scans", () => {
  // Linked AI scan -> offers BOTH View in Daily Nutrition and Interactive Food Details
  const linkedAiActions = buildHistoryDetailActions(
    {
      recordKind: "scan",
      sourceType: "ai_scan",
      isLoggedInDiary: true,
      dateKey: "2026-12-10",
      predictedLabel: "chole_bhature",
      rawRecord: {
        database_record_id: "RECOG_EXT_CHOLE_BHATURE"
      }
    },
    { findFoodByIdFn: findOfflineIndianFoodById }
  );
  assert.equal(linkedAiActions.canViewDiary, true);
  assert.equal(linkedAiActions.diaryDateKey, "2026-12-10");
  assert.equal(linkedAiActions.indianFoodCandidate?.id, "RECOG_EXT_CHOLE_BHATURE");

  // Unlinked Preview Only AI scan -> NEVER fabricates a diary link!
  const previewOnlyActions = buildHistoryDetailActions(
    {
      recordKind: "scan",
      sourceType: "ai_scan",
      isLoggedInDiary: false,
      dateKey: "2026-12-10",
      predictedLabel: "chole_bhature",
      rawRecord: {}
    },
    {
      findFoodByIdFn: findOfflineIndianFoodById,
      findClassFoodFn: () => findOfflineIndianFoodById("RECOG_EXT_CHOLE_BHATURE")
    }
  );
  assert.equal(previewOnlyActions.canViewDiary, false);
  assert.equal(previewOnlyActions.diaryDateKey, null);
  assert.equal(previewOnlyActions.indianFoodCandidate?.id, "RECOG_EXT_CHOLE_BHATURE");

  // Preview Only barcode scan without diary entry -> canViewDiary stays false
  const previewBarcode = buildHistoryDetailActions({
    recordKind: "scan",
    sourceType: "barcode_scan",
    isLoggedInDiary: false,
    barcode: "8901234567890",
    rawRecord: { barcode: "8901234567890" }
  });
  assert.equal(previewBarcode.canViewDiary, false);
  assert.equal(previewBarcode.diaryDateKey, null);
  assert.equal(previewBarcode.barcodeCandidate, "8901234567890");
});

test("Stage 2.55 Nav (All 7 Bugs & 4 UX Recs): App.js and screens wire state-driven navigation, drafts, scroll-to-edit, and post-save CTAs without React Navigation", () => {
  const appSrc = fs.readFileSync(path.join(APP_ROOT, "App.js"), "utf8");
  const detailsSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/FoodDetailsScreen.js"), "utf8");
  const recogSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/FoodRecognitionScreen.js"), "utf8");
  const diarySrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/HistoryAndDiaryScreen.js"), "utf8");
  const histDetailSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/HistoryRecordDetailScreen.js"), "utf8");
  const profileSrc = fs.readFileSync(path.join(APP_ROOT, "src/screens/HealthProfileScreen.js"), "utf8");

  // Safeguard: preserve state-driven router and 4-item bottom nav; no React Navigation
  assert.doesNotMatch(appSrc, /@react-navigation/);
  assert.match(appSrc, /resolvePrimaryTabNavigation/);
  assert.match(appSrc, /resolveBackDestination/);
  assert.match(appSrc, /hardwareBackActionRef\.current\s*=\s*handleGoBack/);

  // Guest & signed-in Profile parity + Scan uniformity
  assert.doesNotMatch(appSrc, /onNavigateTab=\{\(tab\)\s*=>\s*\{[\s\S]*?openAuth|setScreen\(userSession\s*\?\s*"profile"\s*:\s*"auth"\)/);
  assert.match(appSrc, /onPress=\{\(\)\s*=>\s*navigateToScreen\("profile",\s*\{\s*returnTo:\s*"home"\s*\}\)\}/);

  // UX-REC-01 distinguishable Home labels
  assert.match(appSrc, /Today Summary →/);
  assert.match(appSrc, /Daily Nutrition →/);
  assert.match(appSrc, /All History →/);
  assert.match(appSrc, /Reports →/);

  // BUG-NAV-01, BUG-NAV-03, UX-REC-02: FoodDetails post-save actions, duplicate save prevention, dynamic back & draft restoration
  assert.match(detailsSrc, /savedDraft = null/);
  assert.match(detailsSrc, /onDraftChange = null/);
  assert.match(detailsSrc, /savedConfirmation/);
  assert.match(detailsSrc, /if \(submitLockRef\.current \|\| savedConfirmation\) return;/);
  assert.match(detailsSrc, /View Daily Nutrition →/);
  assert.match(detailsSrc, /Scan Another Food/);
  assert.match(detailsSrc, /Scan Another Product/);
  assert.match(detailsSrc, /disabled=\{Boolean\(savedConfirmation\)\}/);
  assert.match(detailsSrc, /leftLabel=\{backLabel \|\| \(isProduct \? "← Scanner" : "← Search"\)\}/);

  // UX-REC-03: FoodRecognition result Clear vs Camera/Exit clarity
  assert.match(recogSrc, /leftLabel=\{selectedImage \? \(backLabel \|\| "← Exit"\) : \(backLabel \|\| "← Back"\)\}/);
  assert.match(recogSrc, /rightLabel=\{selectedImage \? "← Camera" : undefined\}/);

  // BUG-NAV-05 & BUG-NAV-06: Diary auto-scroll to edit form, return to saved meal section, subTabNonce reset
  assert.match(diarySrc, /scrollViewRef = useRef\(null\)/);
  assert.match(diarySrc, /editCardYRef = useRef\(0\)/);
  assert.match(diarySrc, /mealOffsetsRef = useRef\(\{\}\)/);
  assert.match(diarySrc, /else if \(subTabNonce > 0\)\s*\{\s*setSubTab\("diary"\);/);
  assert.match(diarySrc, /scrollToY\(Math\.max\(0, editCardYRef\.current - 12\)\)/);
  assert.match(diarySrc, /onOpenFoodDetails\(rec,\s*"favorites"\)/);

  // BUG-NAV-07: HistoryRecordDetail Quick Actions gated on real data
  assert.match(histDetailSrc, /canViewInDailyNutrition/);
  assert.match(histDetailSrc, /📅 View in Daily Nutrition →/);
  assert.match(histDetailSrc, /🍽 Open Interactive Food Details →/);

  // UX-REC-04: Profile unsaved draft & section view preservation
  assert.match(profileSrc, /draftState = null/);
  assert.match(profileSrc, /sectionViewState = null/);
  assert.match(profileSrc, /hydratedAccountRef/);
  assert.match(appSrc, /setProfileDraft\(null\);\s*setProfileSectionView\("overview"\);/);
});
