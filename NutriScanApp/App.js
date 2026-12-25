import AsyncStorage from "@react-native-async-storage/async-storage";
import React, { useEffect, useRef, useState } from "react";

import {
  ActivityIndicator,
  Alert,
  AppState,
  BackHandler,
  Image,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
  useWindowDimensions
} from "react-native";

import {
  SafeAreaProvider,
  SafeAreaView
} from "react-native-safe-area-context";

import {
  CameraView,
  useCameraPermissions
} from "expo-camera";

import {
  fetchProductByBarcode,
  getBackendConnectionDiagnostics,
  predictNovaFromIngredients
} from "./src/services/foodApi";
import {
  findOfflineIndianFoodById,
  getUnifiedOfflineFoods,
  getUnifiedOfflineFoodsCount,
  searchIndianFoods
} from "./src/services/indianFoodService";
import {
  addCustomFood,
  addDiaryEntry,
  addFavoriteFood,
  addScanHistoryItem,
  addWaterEntry,
  addWeightEntry,
  changeUserPassword,
  clearStoredSession,
  deleteAccount,
  deleteCustomFood,
  deleteDiaryEntry,
  deleteScanHistoryItem,
  deleteWaterEntry,
  deleteWeightEntry,
  editCustomFood,
  editDiaryEntry,
  editWaterEntry,
  editWeightEntry,
  exportAccountData,
  fetchCurrentUser,
  fetchCustomFoods,
  fetchDashboardSummary,
  fetchDiaryEntries,
  fetchFavoriteFoods,
  fetchNutritionReport,
  fetchScanHistory,
  fetchWaterEntries,
  fetchWeightEntries,
  linkScanHistoryDiary,
  loadLocalFoodImages,
  loadStoredSession,
  loadThemeMode,
  loginUser,
  logoutUser,
  registerUser,
  removeFavoriteFood,
  saveLocalFoodImage,
  saveThemeMode,
  updateNutritionGoals,
  updateUserProfile
} from "./src/services/userApi";
import { TABULAR_NUMS, getTheme } from "./src/theme/designSystem";
import { CalorieProgressRing, SettingsGearIcon, UnifiedScannerHeader } from "./src/components/UiPrimitives";
import {
  buildUserInitials,
  computeBarcodeCameraFrameRect,
  formatRecentEntrySubtitle
} from "./src/utils/group2UiHelpers";
import { buildRecentSearchTerms } from "./src/utils/group3UiHelpers";
import {
  DEFAULT_NUTRITION_GOALS,
  calculateScaledNutrition,
  computeLocalDashboardSummary,
  computePeriodSummaryAndSeries,
  computeWaterProgress,
  computeWeightTrend,
  currentTimeHm,
  formatFriendlyDate,
  isDuplicateFavorite,
  mapCustomFoodToSearchRecord,
  resolveEffectiveGoals,
  todayIsoDate
} from "./src/utils/nutritionCalculator";
import {
  addLocalCustomFoodRecord,
  addLocalDiaryRecord,
  addLocalScanHistoryRecord,
  addLocalWaterRecord,
  addLocalWeightRecord,
  deleteLocalCustomFoodRecord,
  deleteLocalDiaryRecord,
  deleteLocalScanHistoryRecord,
  deleteLocalWaterRecord,
  deleteLocalWeightRecord,
  linkLocalScanToDiaryRecord,
  loadTrackingSnapshot,
  saveLocalGoals,
  saveTrackingSnapshot,
  toggleLocalFavoriteRecord,
  updateLocalCustomFoodRecord,
  updateLocalDiaryRecord,
  updateLocalWaterRecord,
  updateLocalWeightRecord
} from "./src/services/nutritionTrackingStore.v1";
import {
  mergeCustomFoodLists,
  mergeDiaryEntryLists,
  mergeFavoriteFoodLists,
  mergeScanHistoryLists,
  mergeWaterEntryLists,
  mergeWeightEntryLists
} from "./src/utils/historyHelpers";
import {
  buildResetScannerState,
  canAttemptBarcodeRetry,
  resolveCameraRetryOutcome
} from "./src/utils/scannerRetryHelpers";
import {
  computeCameraMountDelayMs,
  recordCameraSessionUnmounted
} from "./src/utils/inAppCameraController";
import { searchLocalIndianFoods } from "./src/utils/indianFoodSearch";
import {
  getFoodClassResolutionRule,
  isValidClassNutritionCandidate,
  scoreClassNutritionCandidate
} from "./src/utils/foodClassNutritionMap.v1";
import {
  buildHistoryDetailActions,
  getScreenBackLabel,
  resolveBackDestination,
  resolvePrimaryTabNavigation,
  sanitizeReturnScreen
} from "./src/utils/navigationHelpers";
import AuthScreen from "./src/screens/AuthScreen";
import ManualFoodEntryScreen from "./src/screens/ManualFoodEntryScreen";
import HealthProfileScreen from "./src/screens/HealthProfileScreen";
import HistoryAndDiaryScreen from "./src/screens/HistoryAndDiaryScreen";
import HistoryScreen from "./src/screens/HistoryScreen";
import HistoryRecordDetailScreen from "./src/screens/HistoryRecordDetailScreen";
import DashboardScreen from "./src/screens/DashboardScreen";
import NovaGuideScreen from "./src/screens/NovaGuideScreen";
import FoodDetailsScreen from "./src/screens/FoodDetailsScreen";
import FoodRecognitionScreen from "./src/screens/FoodRecognitionScreen";
import WaterWeightScreen from "./src/screens/WaterWeightScreen";
import ReportsScreen from "./src/screens/ReportsScreen";
import SettingsScreen from "./src/screens/SettingsScreen";
import NotificationSettingsScreen from "./src/screens/NotificationSettingsScreen";
import NutritionPreferencesScreen from "./src/screens/NutritionPreferencesScreen";
import PrivacyDataScreen from "./src/screens/PrivacyDataScreen";
import AboutNutriScanScreen from "./src/screens/AboutNutriScanScreen";
import NutriScanLogo from "./src/components/NutriScanLogo";
import BottomNavBar, { BottomNavTab, DailyNutritionClockIcon } from "./src/components/BottomNavBar";
import {
  DEFAULT_USER_PREFERENCES,
  loadUserPreferences,
  resetUserPreferences,
  updateNotificationPreferences
} from "./src/services/userPreferencesStore.v1";
import {
  DIETARY_FILTERS,
  INDIAN_REGIONS,
  RECORD_TYPE_FILTERS,
  formatDietaryLabel,
  formatNutritionStatusLabel,
  formatRecordTypeLabel,
  hasEnergyMacroWarning,
  hasSaltSodiumWarning
} from "./src/utils/indianFoodSearch";
import {
  extractProductNutrition,
  formatNutritionValue,
  getUniqueProductImageUrls
} from "./src/utils/productHelpers";

const GREEN = "#168653";
const DARK = "#173B2D";
const MUTED = "#82938A";
const BG = "#F5F8F6";
const BORDER = "#EAF0EC";

function NutriScanContent() {
  // RESPONSIVE SCREEN DIMENSIONS & DESIGN THEME
  const { width } = useWindowDimensions();
  const compact = width < 380;
  const horizontalPadding = compact ? 16 : 22;
  const [themeMode, setThemeMode] = useState("light");
  const theme = getTheme(themeMode);

  // USER SESSION, PROFILE, DIARY & DASHBOARD STATES (PHASES 4.2 - 5)
  const [userSession, setUserSession] = useState(null);
  const [authBannerNote, setAuthBannerNote] = useState("");
  const [authReturnScreen, setAuthReturnScreen] = useState("home");
  const [manualPrefillFood, setManualPrefillFood] = useState(null);
  const [manualInitialTab, setManualInitialTab] = useState(null);
  const [manualDraft, setManualDraft] = useState(null);
  const [diaryEntries, setDiaryEntries] = useState([]);
  const [scanHistory, setScanHistory] = useState([]);
  const [dashboardDate, setDashboardDate] = useState(todayIsoDate());
  const [dashboardSummary, setDashboardSummary] = useState(null);
  const [trackerLoading, setTrackerLoading] = useState(false);
  const [isHydratingTracker, setIsHydratingTracker] = useState(true);
  const [trackerError, setTrackerError] = useState("");
  const [savingScannedProduct, setSavingScannedProduct] = useState(false);

  // PHASE 10 + STAGE 2.51: NUTRITION GOALS, WATER, WEIGHT, FAVORITES, CUSTOM FOODS & REPORTS STATES
  const [savedGoals, setSavedGoals] = useState(DEFAULT_NUTRITION_GOALS);
  const [userPrefs, setUserPrefs] = useState(DEFAULT_USER_PREFERENCES);
  const [allWaterEntries, setAllWaterEntries] = useState([]);
  const [waterData, setWaterData] = useState({ entries: [], total_ml: 0, remaining_ml: DEFAULT_NUTRITION_GOALS.water_ml, exceeded_ml: 0, goal_ml: DEFAULT_NUTRITION_GOALS.water_ml, progress_pct: 0, bar_pct: 0 });
  const [weightData, setWeightData] = useState({ entries: [], weekly_points: [], monthly_points: [], latest: null, previous: null, change_kg: null, change_from_previous_kg: null });
  const [favoriteFoods, setFavoriteFoods] = useState([]);
  const [customFoods, setCustomFoods] = useState([]);
  const [foodImageMap, setFoodImageMap] = useState({});
  const [waterWeightTab, setWaterWeightTab] = useState("water");
  const [reportPeriod, setReportPeriod] = useState("weekly");
  const [reportEndDate, setReportEndDate] = useState(todayIsoDate());
  const [reportData, setReportData] = useState(null);
  const [nutritionPrefsReturnScreen, setNutritionPrefsReturnScreen] = useState("settings");
  const [reportLoading, setReportLoading] = useState(false);
  const [reportError, setReportError] = useState("");

  // SCANNER & PRODUCT STATES
  const [screen, setScreen] = useState("home");
  const [permission, requestPermission] = useCameraPermissions();
  const [scanned, setScanned] = useState(false);
  const [isFetchingProduct, setIsFetchingProduct] = useState(false);
  const [lookupError, setLookupError] = useState(null);
  const [cameraError, setCameraError] = useState("");
  const [selectedProduct, setSelectedProduct] = useState(null);
  const [selectedHistoryRecord, setSelectedHistoryRecord] = useState(null);
  const [imageIndex, setImageIndex] = useState(0);
  const [imageLoading, setImageLoading] = useState(false);
  const [isRetryingAi, setIsRetryingAi] = useState(false);
  const [sessionScanCount, setSessionScanCount] = useState(0);
  const [scannerSessionKey, setScannerSessionKey] = useState(0);
  const [barcodePreviewBounds, setBarcodePreviewBounds] = useState({ width: 0, height: 0 });
  const [barcodeCameraMountReady, setBarcodeCameraMountReady] = useState(false);
  const [scannerAppForeground, setScannerAppForeground] = useState(true);
  const barcodeCameraWasMountedRef = useRef(false);
  barcodeCameraWasMountedRef.current =
    screen === "scanner" &&
    scannerAppForeground &&
    barcodeCameraMountReady &&
    barcodePreviewBounds.width > 0 &&
    barcodePreviewBounds.height > 0;

  useEffect(() => {
    const sub =
      typeof AppState?.addEventListener === "function"
        ? AppState.addEventListener("change", (nextState) => {
            const active = nextState === "active";
            setScannerAppForeground(active);
            if (!active && barcodeCameraWasMountedRef.current) {
              recordCameraSessionUnmounted();
              setBarcodeCameraMountReady(false);
            }
          })
        : null;
    return () => sub?.remove?.();
  }, []);

  useEffect(() => {
    if (screen !== "scanner" || !scannerAppForeground) {
      if (barcodeCameraWasMountedRef.current) {
        recordCameraSessionUnmounted();
      }
      setBarcodeCameraMountReady(false);
      return undefined;
    }
    const delayMs = computeCameraMountDelayMs({ minDelayMs: 180 });
    const timer = setTimeout(() => {
      setBarcodeCameraMountReady(true);
    }, delayMs);
    return () => {
      clearTimeout(timer);
      if (barcodeCameraWasMountedRef.current) {
        recordCameraSessionUnmounted();
      }
      setBarcodeCameraMountReady(false);
    };
  }, [screen, scannerAppForeground]);

  // Synchronous ref lock prevents duplicate CameraView callbacks before React state updates
  const scanLockRef = useRef(false);
  const lookupInFlightRef = useRef(false);
  const scanSequenceRef = useRef(0);
  const indianSearchSeqRef = useRef(0);

  // INDIAN FOOD DATABASE SEARCH STATES
  const [indianQuery, setIndianQuery] = useState("");
  const [indianRegion, setIndianRegion] = useState("All");
  const [indianDietary, setIndianDietary] = useState("");
  const [indianRecordType, setIndianRecordType] = useState("");
  const [indianResults, setIndianResults] = useState([]);
  const [indianTotal, setIndianTotal] = useState(0);
  const [indianSource, setIndianSource] = useState("offline");
  const [indianFallbackNote, setIndianFallbackNote] = useState("");
  const [isSearchingIndian, setIsSearchingIndian] = useState(false);
  const [selectedIndianFood, setSelectedIndianFood] = useState(null);
  const [selectedAiScanMeta, setSelectedAiScanMeta] = useState(null);
  const [indianDetailOrigin, setIndianDetailOrigin] = useState("indian_search");
  const aiScanPayloadsByReqRef = useRef({});
  const [indianSearchFocused, setIndianSearchFocused] = useState(false);
  const [recentSearchTerms, setRecentSearchTerms] = useState([]);
  const [historyInitialSubTab, setHistoryInitialSubTab] = useState(null);
  const [historySubTabNonce, setHistorySubTabNonce] = useState(0);
  const [historyFocusMeal, setHistoryFocusMeal] = useState(null);
  const [indianDetailBackSubTab, setIndianDetailBackSubTab] = useState(null);
  const [screenReturnMap, setScreenReturnMap] = useState({});
  const [profileDraft, setProfileDraft] = useState(null);
  const [profileSectionView, setProfileSectionView] = useState("overview");
  const foodDetailsDraftsRef = useRef({});
  const indianSearchInputRef = useRef(null);
  const focusIndianSearchRef = useRef(false);

  useEffect(() => {
    if (screen !== "indian_search" || !focusIndianSearchRef.current) return;
    focusIndianSearchRef.current = false;
    const timer = setTimeout(() => {
      indianSearchInputRef.current?.focus?.();
    }, 90);
    return () => clearTimeout(timer);
  }, [screen]);

  const toggleTheme = async () => {
    const next = themeMode === "dark" ? "light" : "dark";
    setThemeMode(next);
    await saveThemeMode(next);
  };

  const applyTrackingSnapshot = (snap, profileOverride = undefined, dateOverride = undefined, periodOverride = undefined) => {
    const dStr = dateOverride || dashboardDate;
    const pPeriod = periodOverride || reportPeriod;
    const profileObj = profileOverride !== undefined ? profileOverride : (userSession?.user?.profile || {});
    const effGoals = resolveEffectiveGoals(snap?.goals, profileObj);
    const diary = Array.isArray(snap?.diaryEntries) ? snap.diaryEntries : [];
    const waterAll = Array.isArray(snap?.waterEntries) ? snap.waterEntries : [];
    const weights = Array.isArray(snap?.weightEntries) ? snap.weightEntries : [];
    const favs = Array.isArray(snap?.favoriteFoods) ? snap.favoriteFoods : [];
    const cfs = Array.isArray(snap?.customFoods) ? snap.customFoods : [];
    const scans = Array.isArray(snap?.scanHistory) ? snap.scanHistory : [];

    setSavedGoals(effGoals);
    setDiaryEntries(diary);
    setScanHistory(scans);
    setAllWaterEntries(waterAll);
    setFavoriteFoods(favs);
    setCustomFoods(cfs);
    setDashboardSummary(computeLocalDashboardSummary(diary, profileObj, dStr, waterAll, weights, effGoals));
    setWaterData(computeWaterProgress(waterAll, effGoals.water_ml, dStr));
    setWeightData(computeWeightTrend(weights));
    setReportData(
      computePeriodSummaryAndSeries(diary, waterAll, weights, {
        endDate: reportEndDate || dStr,
        period: pPeriod,
        goals: effGoals
      })
    );
  };

  const refreshTrackerData = async (sessionOverride = undefined, dateOverride = undefined) => {
    const sess = sessionOverride !== undefined ? sessionOverride : userSession;
    const dStr = dateOverride || dashboardDate;
    const uid = sess?.user?.id || null;
    const localSnap = await loadTrackingSnapshot(uid);
    applyTrackingSnapshot(localSnap, sess?.user?.profile || {}, dStr, reportPeriod);

    if (!sess?.access_token) {
      setTrackerError("");
      return;
    }
    setTrackerLoading(true);
    setTrackerError("");
    try {
      const [diaryRes, histRes, waterRes, weightRes, favRes, cfRes] = await Promise.all([
        fetchDiaryEntries(sess.access_token),
        fetchScanHistory(sess.access_token),
        fetchWaterEntries(sess.access_token, {}),
        fetchWeightEntries(sess.access_token),
        fetchFavoriteFoods(sess.access_token),
        fetchCustomFoods(sess.access_token)
      ]);
      const preservedGoals = localSnap.hasCustomSavedGoals
        ? localSnap.goals
        : resolveEffectiveGoals(localSnap.goals, sess.user?.profile || {});
      const mergedScans = mergeScanHistoryLists(histRes?.items || [], localSnap.scanHistory || []);
      const mergedDiary = mergeDiaryEntryLists(diaryRes?.entries || [], localSnap.diaryEntries || []);
      const mergedWater = mergeWaterEntryLists(waterRes?.entries || [], localSnap.waterEntries || []);
      const mergedWeight = mergeWeightEntryLists(weightRes?.entries || [], localSnap.weightEntries || []);
      const mergedFavorites = mergeFavoriteFoodLists(favRes?.items || [], localSnap.favoriteFoods || []);
      const mergedCustom = mergeCustomFoodLists(cfRes?.items || [], localSnap.customFoods || []);
      const mergedSnap = {
        ...localSnap,
        goals: preservedGoals,
        diaryEntries: mergedDiary,
        waterEntries: mergedWater,
        weightEntries: mergedWeight,
        favoriteFoods: mergedFavorites,
        customFoods: mergedCustom,
        scanHistory: mergedScans
      };
      await saveTrackingSnapshot(mergedSnap, uid);
      applyTrackingSnapshot(mergedSnap, sess.user?.profile || {}, dStr, reportPeriod);
    } catch (err) {
      if (err?.status === 401) {
        await clearStoredSession();
        clearInMemoryPrivateState();
        const anonSnap = await loadTrackingSnapshot(null);
        applyTrackingSnapshot(anonSnap, {}, dStr, reportPeriod);
        setTrackerError("Session expired. Showing local offline nutrition data.");
      } else {
        setTrackerError(err?.message || "Server unreachable; using local saved nutrition data.");
      }
    } finally {
      setTrackerLoading(false);
    }
  };

  useEffect(() => {
    let mounted = true;
    (async () => {
      try {
        try {
          const pendingFlow = await AsyncStorage.getItem("nutriscan.pending_photo_flow.v1");
          if (mounted && pendingFlow === "food_recognition") {
            setScreen("food_recognition");
          }
        } catch {
          // Ignore storage read errors safely
        }

        const savedMode = await loadThemeMode();
        if (mounted) setThemeMode(savedMode);
        const savedImgMap = await loadLocalFoodImages();
        if (mounted) setFoodImageMap(savedImgMap);

        const stored = await loadStoredSession();
        if (!mounted) return;
        const initialSnap = await loadTrackingSnapshot(stored?.user?.id || null);
        if (!mounted) return;
        applyTrackingSnapshot(initialSnap, stored?.user?.profile || {}, todayIsoDate(), "weekly");
        const initialPrefs = await loadUserPreferences(stored?.user?.id || null);
        if (!mounted) return;
        setUserPrefs(initialPrefs);

        if (!stored?.access_token) return;
        setUserSession(stored);
        try {
          const meRes = await fetchCurrentUser(stored.access_token);
          if (!mounted) return;
          const freshSess = { access_token: stored.access_token, user: meRes.user };
          setUserSession(freshSess);
          await refreshTrackerData(freshSess, todayIsoDate());
        } catch (err) {
          if (err?.status === 401) {
            await clearStoredSession();
            if (mounted) setUserSession(null);
          }
        }
      } finally {
        if (mounted) setIsHydratingTracker(false);
      }
    })();
    return () => {
      mounted = false;
    };
  }, []);

  const navigateToScreen = (targetScreen, options = {}) => {
    const { returnTo, preserveReturn = false, fallback = "home" } = options || {};
    if (barcodeCameraWasMountedRef.current && targetScreen !== "scanner") {
      recordCameraSessionUnmounted();
    }
    setScreenReturnMap((prev) => {
      if (preserveReturn && prev[targetScreen]) return prev;
      const origin = sanitizeReturnScreen(returnTo ?? screen, targetScreen, fallback);
      if (prev[targetScreen] === origin) return prev;
      return { ...prev, [targetScreen]: origin };
    });
    setScreen(targetScreen);
  };

  const resolveHistoryClassFood = (predictedLabel) => {
    const clean = String(predictedLabel || "").trim().toLowerCase().replace(/\s+/g, "_");
    if (!clean) return null;
    const rule = getFoodClassResolutionRule(clean);
    if (!rule) return null;
    const allFoods = getUnifiedOfflineFoods();
    if (Array.isArray(rule.preferredRecordIds)) {
      for (const id of rule.preferredRecordIds) {
        const hit = findOfflineIndianFoodById(id);
        if (hit && isValidClassNutritionCandidate(hit, rule)) return hit;
      }
    }
    const candidates = allFoods
      .filter((item) => isValidClassNutritionCandidate(item, rule))
      .map((item) => ({ item, score: scoreClassNutritionCandidate(item, rule, rule.recommendedSearchQuery || clean) }))
      .sort((a, b) => b.score - a.score);
    return candidates[0]?.item || null;
  };

  const openDailyNutrition = (options = {}) => {
    const {
      subTab = "diary",
      dateKey = null,
      focusMeal = null,
      returnTo,
      preserveReturn = false
    } = options && !options.nativeEvent ? options : {};
    if (dateKey && dateKey !== dashboardDate) {
      setDashboardDate(dateKey);
      refreshTrackerData(userSession, dateKey);
    }
    setHistoryInitialSubTab(subTab || "diary");
    setHistorySubTabNonce((n) => n + 1);
    setHistoryFocusMeal(focusMeal ? { meal: focusMeal, nonce: Date.now() } : null);
    navigateToScreen("history", { returnTo, preserveReturn });
  };

  const openAuth = (note = "", returnTo = screen) => {
    setAuthBannerNote(note);
    const origin = returnTo === "auth" ? "home" : returnTo;
    setAuthReturnScreen(origin);
    navigateToScreen("auth", { returnTo: origin });
  };

  const openManualEntry = (prefillFood = null, options = {}) => {
    setManualPrefillFood(prefillFood);
    setManualInitialTab(options.initialTab || (prefillFood ? "selected" : "custom"));
    if (options.prefillCustomDraft) {
      setManualDraft(options.prefillCustomDraft);
    } else if (!prefillFood && options.resetDraft !== false) {
      setManualDraft(null);
    }
    navigateToScreen("manual_entry", { returnTo: options.returnTo });
  };

  const handleLogin = async ({ email, password }) => {
    const res = await loginUser({ email, password });
    const sess = { access_token: res.access_token, user: res.user };
    setUserSession(sess);
    setAuthBannerNote("");
    const loadedPrefs = await loadUserPreferences(sess?.user?.id || null);
    setUserPrefs(loadedPrefs);
    await refreshTrackerData(sess, dashboardDate);
    const nextScreen = authReturnScreen && authReturnScreen !== "auth" ? authReturnScreen : "home";
    setAuthReturnScreen("home");
    setScreen(nextScreen);
  };

  const handleRegister = async ({ email, fullName, password }) => {
    const res = await registerUser({ email, fullName, password });
    const sess = { access_token: res.access_token, user: res.user };
    setUserSession(sess);
    setAuthBannerNote("");
    const loadedPrefs = await loadUserPreferences(sess?.user?.id || null);
    setUserPrefs(loadedPrefs);
    await refreshTrackerData(sess, dashboardDate);
    const nextScreen = authReturnScreen && authReturnScreen !== "auth" ? authReturnScreen : "home";
    setAuthReturnScreen("home");
    setScreen(nextScreen);
  };

  const clearInMemoryPrivateState = async () => {
    setUserSession(null);
    setScanHistory([]);
    setManualDraft(null);
    setManualPrefillFood(null);
    setProfileDraft(null);
    setProfileSectionView("overview");
    foodDetailsDraftsRef.current = {};
    setScreenReturnMap({});
    setReportError("");
    setTrackerError("");
    const todayStr = todayIsoDate();
    setDashboardDate(todayStr);
    const localSnap = await loadTrackingSnapshot(null);
    applyTrackingSnapshot(localSnap, {}, todayStr, reportPeriod);
    const localPrefs = await loadUserPreferences(null);
    setUserPrefs(localPrefs);
  };

  const handleSaveNotificationPrefs = async (nextNotifications) => {
    const uid = userSession?.user?.id || null;
    const saved = await updateNotificationPreferences(nextNotifications, uid);
    setUserPrefs(saved);
    return saved.notifications;
  };

  const handleResetNotificationPrefs = async () => {
    const uid = userSession?.user?.id || null;
    const reset = await resetUserPreferences(uid);
    setUserPrefs(reset);
    return reset.notifications;
  };

  const handleLogout = async () => {
    await logoutUser(userSession?.access_token);
    await clearInMemoryPrivateState();
    setScreen("home");
  };

  const handleSaveGoals = async (goalsPayload) => {
    const uid = userSession?.user?.id || null;
    const snap = await saveLocalGoals(goalsPayload, uid);
    applyTrackingSnapshot(snap, userSession?.user?.profile || {}, dashboardDate, reportPeriod);

    if (userSession?.access_token) {
      try {
        const res = await updateNutritionGoals(userSession.access_token, {
          daily_calorie_goal: snap.goals.calories_kcal,
          protein_goal_g: snap.goals.protein_g,
          carbs_goal_g: snap.goals.carbs_g,
          fat_goal_g: snap.goals.fat_g,
          daily_water_goal_ml: snap.goals.water_ml
        });
        if (res?.user) {
          setUserSession({ access_token: userSession.access_token, user: res.user });
        }
      } catch {
        // Local AsyncStorage retains all 6 goals including fiber_goal_g safely offline
      }
    }
    return snap.goals;
  };

  const handleSaveProfile = async (payload) => {
    const uid = userSession?.user?.id || null;
    const goalUpdates = {
      calories_kcal: payload.daily_calorie_goal ?? savedGoals.calories_kcal,
      protein_g: payload.protein_goal_g ?? savedGoals.protein_g,
      carbs_g: payload.carbs_goal_g ?? savedGoals.carbs_g,
      fat_g: payload.fat_goal_g ?? savedGoals.fat_g,
      fiber_g: payload.fiber_goal_g ?? savedGoals.fiber_g,
      water_ml: payload.daily_water_goal_ml ?? savedGoals.water_ml
    };
    const snap = await saveLocalGoals(goalUpdates, uid);
    if (userSession?.access_token) {
      const serverPayload = { ...payload };
      delete serverPayload.fiber_goal_g;
      const res = await updateUserProfile(userSession.access_token, serverPayload);
      const updatedSess = { access_token: userSession.access_token, user: res.user };
      setUserSession(updatedSess);
      applyTrackingSnapshot(snap, res.user?.profile || {}, dashboardDate, reportPeriod);
      await refreshTrackerData(updatedSess, dashboardDate);
    } else {
      applyTrackingSnapshot(snap, {}, dashboardDate, reportPeriod);
    }
  };

  const handleChangePassword = async (curPw, newPw) => {
    if (!userSession?.access_token) return;
    await changeUserPassword(userSession.access_token, curPw, newPw);
  };

  const handleSaveDiaryEntry = async (payload) => {
    const uid = userSession?.user?.id || null;
    const targetDate = payload.consumed_date || dashboardDate;
    const { snapshot } = await addLocalDiaryRecord(payload, uid);
    setManualDraft(null);
    setManualPrefillFood(null);
    setDashboardDate(targetDate);
    applyTrackingSnapshot(snapshot, userSession?.user?.profile || {}, targetDate, reportPeriod);

    if (userSession?.access_token) {
      try {
        await addDiaryEntry(userSession.access_token, payload);
        await refreshTrackerData(userSession, targetDate);
      } catch {
        // Entry is safely persisted in local store even when API is offline
      }
    }
    Alert.alert("Saved", `"${payload.food_name}" added to Daily Nutrition.`);
    setScreen("history");
  };

  const handleUpdateDiaryEntry = async (entryId, updates) => {
    const uid = userSession?.user?.id || null;
    const snap = await updateLocalDiaryRecord(entryId, updates, uid);
    applyTrackingSnapshot(snap, userSession?.user?.profile || {}, dashboardDate, reportPeriod);
    if (userSession?.access_token && typeof entryId === "number") {
      try {
        await editDiaryEntry(userSession.access_token, entryId, updates);
        await refreshTrackerData(userSession, dashboardDate);
      } catch {
        // Local update already preserved
      }
    }
  };

  const handleDeleteDiaryEntry = async (entryId) => {
    const uid = userSession?.user?.id || null;
    const snap = await deleteLocalDiaryRecord(entryId, uid);
    applyTrackingSnapshot(snap, userSession?.user?.profile || {}, dashboardDate, reportPeriod);
    if (userSession?.access_token && typeof entryId === "number") {
      try {
        await deleteDiaryEntry(userSession.access_token, entryId);
        await refreshTrackerData(userSession, dashboardDate);
      } catch {
        // Local delete already preserved
      }
    }
  };

  const recordScanEventLocallyAndSync = async (scanPayload) => {
    const uid = userSession?.user?.id || null;
    const { snapshot, created } = await addLocalScanHistoryRecord(scanPayload, uid);
    applyTrackingSnapshot(snapshot, userSession?.user?.profile || {}, dashboardDate, reportPeriod);
    if (created && userSession?.access_token) {
      try {
        const apiPayload = { ...scanPayload };
        delete apiPayload.image_url;
        const res = await addScanHistoryItem(userSession.access_token, apiPayload);
        if (res?.item && typeof res.item === "object") {
          const syncedSnap = await loadTrackingSnapshot(uid);
          const merged = mergeScanHistoryLists([res.item], syncedSnap.scanHistory || []);
          const updatedSnap = { ...syncedSnap, scanHistory: merged };
          await saveTrackingSnapshot(updatedSnap, uid);
          applyTrackingSnapshot(updatedSnap, userSession?.user?.profile || {}, dashboardDate, reportPeriod);
        }
      } catch {
        // Offline / transient network errors keep local scan record intact
      }
    }
  };

  const handleRecordAiFoodScan = async ({ scanId, clientRequestId, prediction, nutritionFood }) => {
    const top = prediction?.topPrediction;
    if (!top?.classKey) return;
    const isConf = Boolean(prediction?.isConfirmed);
    const hasNutrition = isConf && nutritionFood && typeof nutritionFood === "object";
    const resolvedConfirmedName = isConf ? (nutritionFood?.name || top.displayName || top.classKey) : "";
    const confidencePct = Number.isFinite(Number(top.confidencePct))
      ? Math.round(Number(top.confidencePct) * 10) / 10
      : null;
    const reqId = clientRequestId || `ai-scan-${Date.now()}-${scanId}-${top.classKey}`;
    const scanPayload = {
      client_request_id: reqId,
      scan_type: "image_recognition_preview",
      barcode: "",
      scanned_food_name: top.displayName || top.classKey,
      brand: hasNutrition ? (nutritionFood.region || nutritionFood.source || "") : "",
      predicted_label: top.classKey,
      confirmed_food_name: resolvedConfirmedName,
      confirmation_status: isConf ? "confirmed" : "preview_only",
      nova_group: hasNutrition ? (nutritionFood.novaGroup ?? null) : null,
      food_category: hasNutrition ? (nutritionFood.category || "") : "",
      quantity_value: hasNutrition ? 100 : null,
      quantity_unit: hasNutrition ? (nutritionFood.basis === "per_100ml" ? "ml" : "g") : "",
      calories_kcal: hasNutrition ? (nutritionFood.kcal ?? null) : null,
      protein_g: hasNutrition ? (nutritionFood.protein ?? null) : null,
      carbs_g: hasNutrition ? (nutritionFood.carbs ?? null) : null,
      fat_g: hasNutrition ? (nutritionFood.fat ?? null) : null,
      fiber_g: hasNutrition ? (nutritionFood.fiber ?? null) : null,
      confidence_pct: confidencePct,
      diary_entry_id: null
    };
    aiScanPayloadsByReqRef.current[reqId] = scanPayload;
    await recordScanEventLocallyAndSync(scanPayload);
  };

  const handleDeleteScanItem = async (scanId) => {
    const uid = userSession?.user?.id || null;
    const snap = await deleteLocalScanHistoryRecord(scanId, uid);
    applyTrackingSnapshot(snap, userSession?.user?.profile || {}, dashboardDate, reportPeriod);
    if (userSession?.access_token && typeof scanId === "number" && scanId > 0) {
      try {
        await deleteScanHistoryItem(userSession.access_token, scanId);
        await refreshTrackerData(userSession, dashboardDate);
      } catch {
        // Local deletion already preserved
      }
    }
  };

  // Phase 10 + Stage 2.51 handlers: Water, Weight, Favorites, Custom Foods, Reports & Unified Food Details
  const openWaterWeight = (tab = "water", returnTo = screen) => {
    setWaterWeightTab(tab);
    navigateToScreen("water_weight", { returnTo });
  };

  const handleAddWater = async (payload) => {
    const uid = userSession?.user?.id || null;
    const targetDate = payload.consumed_date || dashboardDate;
    const { snapshot } = await addLocalWaterRecord(payload, uid);
    applyTrackingSnapshot(snapshot, userSession?.user?.profile || {}, targetDate, reportPeriod);
    if (userSession?.access_token) {
      try {
        await addWaterEntry(userSession.access_token, payload);
        await refreshTrackerData(userSession, targetDate);
      } catch {
        // Local water entry safely persisted
      }
    }
  };

  const handleUpdateWater = async (entryId, updates) => {
    const uid = userSession?.user?.id || null;
    const snap = await updateLocalWaterRecord(entryId, updates, uid);
    applyTrackingSnapshot(snap, userSession?.user?.profile || {}, dashboardDate, reportPeriod);
    if (userSession?.access_token && typeof entryId === "number") {
      try {
        await editWaterEntry(userSession.access_token, entryId, updates);
        await refreshTrackerData(userSession, dashboardDate);
      } catch {
        // Local update preserved
      }
    }
  };

  const handleDeleteWater = async (entryId) => {
    const uid = userSession?.user?.id || null;
    const snap = await deleteLocalWaterRecord(entryId, uid);
    applyTrackingSnapshot(snap, userSession?.user?.profile || {}, dashboardDate, reportPeriod);
    if (userSession?.access_token && typeof entryId === "number") {
      try {
        await deleteWaterEntry(userSession.access_token, entryId);
        await refreshTrackerData(userSession, dashboardDate);
      } catch {
        // Local delete preserved
      }
    }
  };

  const handleAddWeight = async (payload) => {
    const uid = userSession?.user?.id || null;
    const { snapshot, duplicate } = await addLocalWeightRecord(payload, uid);
    if (duplicate) {
      throw new Error("A matching weight entry for this date was just recorded.");
    }
    applyTrackingSnapshot(snapshot, userSession?.user?.profile || {}, dashboardDate, reportPeriod);
    if (userSession?.access_token) {
      try {
        await addWeightEntry(userSession.access_token, payload);
        await refreshTrackerData(userSession, dashboardDate);
      } catch {
        // Local weight entry safely persisted
      }
    }
  };

  const handleUpdateWeight = async (entryId, updates) => {
    const uid = userSession?.user?.id || null;
    const snap = await updateLocalWeightRecord(entryId, updates, uid);
    applyTrackingSnapshot(snap, userSession?.user?.profile || {}, dashboardDate, reportPeriod);
    if (userSession?.access_token && typeof entryId === "number") {
      try {
        await editWeightEntry(userSession.access_token, entryId, updates);
        await refreshTrackerData(userSession, dashboardDate);
      } catch {
        // Local update preserved
      }
    }
  };

  const handleDeleteWeight = async (entryId) => {
    const uid = userSession?.user?.id || null;
    const snap = await deleteLocalWeightRecord(entryId, uid);
    applyTrackingSnapshot(snap, userSession?.user?.profile || {}, dashboardDate, reportPeriod);
    if (userSession?.access_token && typeof entryId === "number") {
      try {
        await deleteWeightEntry(userSession.access_token, entryId);
        await refreshTrackerData(userSession, dashboardDate);
      } catch {
        // Local delete preserved
      }
    }
  };

  const loadReport = async (period = reportPeriod, sessionOverride = userSession, endDateOverride = null) => {
    const uid = sessionOverride?.user?.id || null;
    const targetEndDate = endDateOverride || reportEndDate || todayIsoDate();
    const localSnap = await loadTrackingSnapshot(uid);
    const localReport = computePeriodSummaryAndSeries(
      localSnap.diaryEntries || [],
      localSnap.waterEntries || [],
      localSnap.weightEntries || [],
      { endDate: targetEndDate, period, goals: resolveEffectiveGoals(localSnap.goals, sessionOverride?.user?.profile || {}) }
    );
    setReportData(localReport);
    setReportError("");
    if (!sessionOverride?.access_token) return;

    setReportLoading(true);
    try {
      const res = await fetchNutritionReport(sessionOverride.access_token, period, targetEndDate);
      setReportData({
        ...localReport,
        ...res,
        averages_per_logged_day: res?.averages_per_logged_day
          ? { ...(localReport.averages_per_logged_day || {}), ...res.averages_per_logged_day }
          : localReport.averages_per_logged_day,
        water_summary: res?.water_summary
          ? { ...localReport.water_summary, ...res.water_summary }
          : localReport.water_summary,
        weight_series: localReport.weight_series
      });
    } catch {
      // Keep computed local report when server is unreachable
    } finally {
      setReportLoading(false);
    }
  };

  const openReports = (period = "weekly", returnTo = screen) => {
    const todayStr = todayIsoDate();
    setReportPeriod(period);
    setReportEndDate(todayStr);
    navigateToScreen("reports", { returnTo });
    loadReport(period, userSession, todayStr);
  };

  const handleToggleFavorite = async (favPayload, isFav, existingFavId) => {
    const uid = userSession?.user?.id || null;
    const { snapshot, added } = await toggleLocalFavoriteRecord(favPayload, isFav, existingFavId, uid);
    applyTrackingSnapshot(snapshot, userSession?.user?.profile || {}, dashboardDate, reportPeriod);
    if (userSession?.access_token) {
      try {
        if (isFav && existingFavId && typeof existingFavId === "number") {
          await removeFavoriteFood(userSession.access_token, existingFavId);
        } else if (added) {
          await addFavoriteFood(userSession.access_token, favPayload);
        }
        await refreshTrackerData(userSession, dashboardDate);
      } catch {
        // Local favorites state preserved
      }
    }
    return added;
  };

  const handleAddFavoriteToDiary = async (fav, mealType = "snacks") => {
    const qty = fav.serving_quantity || 100;
    const unit = fav.serving_unit || "g";
    const resolvedDbFood =
      fav.source_type === "indian_db" && fav.database_record_id
        ? findOfflineIndianFoodById(fav.database_record_id)
        : null;
    const rescaled = resolvedDbFood ? calculateScaledNutrition(resolvedDbFood, qty, unit) : null;
    const isCalc = Boolean(
      resolvedDbFood &&
        (resolvedDbFood.isCalculatedEstimate || resolvedDbFood.dataQuality === "calculated_recipe_estimate")
    );
    const payload = {
      entry_source: fav.source_type === "open_food_facts" ? "barcode_scan" : fav.source_type === "custom_food" ? "custom_manual" : "indian_db_manual",
      nutrition_source_type: fav.nutrition_source_type || "verified_database",
      notes: isCalc ? "calculated_recipe_estimate (needs verification)" : "",
      meal_type: mealType,
      consumed_date: todayIsoDate(),
      consumed_time: currentTimeHm(),
      food_name: fav.food_name,
      brand_or_region: fav.brand_or_region || "",
      food_category: resolvedDbFood?.category || fav.food_category || "",
      database_record_id: fav.database_record_id || "",
      barcode: fav.barcode || "",
      nova_group: fav.nova_group ?? null,
      quantity_value: qty,
      quantity_unit: unit,
      grams_equivalent: rescaled?.gramsEquivalent ?? null,
      calories_kcal: rescaled ? rescaled.calories_kcal : fav.calories_kcal,
      protein_g: rescaled ? rescaled.protein_g : fav.protein_g,
      carbs_g: rescaled ? rescaled.carbs_g : fav.carbs_g,
      fat_g: rescaled ? rescaled.fat_g : fav.fat_g,
      fiber_g: rescaled ? rescaled.fiber_g : fav.fiber_g,
      sugars_g: rescaled ? rescaled.sugars_g : fav.sugars_g,
      sat_fat_g: rescaled ? rescaled.sat_fat_g : fav.sat_fat_g,
      sodium_mg: rescaled ? rescaled.sodium_mg : fav.sodium_mg
    };
    const uid = userSession?.user?.id || null;
    const { snapshot } = await addLocalDiaryRecord(payload, uid);
    applyTrackingSnapshot(snapshot, userSession?.user?.profile || {}, payload.consumed_date, reportPeriod);
    if (userSession?.access_token) {
      try {
        await addDiaryEntry(userSession.access_token, payload);
        await refreshTrackerData(userSession, payload.consumed_date);
      } catch {
        // Local diary entry preserved
      }
    }
  };

  const handleSaveCustomFood = async (payload) => {
    const uid = userSession?.user?.id || null;
    const { snapshot } = await addLocalCustomFoodRecord(payload, uid);
    applyTrackingSnapshot(snapshot, userSession?.user?.profile || {}, dashboardDate, reportPeriod);
    if (userSession?.access_token) {
      try {
        await addCustomFood(userSession.access_token, payload);
        await refreshTrackerData(userSession, dashboardDate);
      } catch {
        // Local custom food persisted
      }
    }
  };

  const handleAddCustomFoodToDiary = async (cf, mealType = "snacks") => {
    const payload = {
      entry_source: "custom_manual",
      nutrition_source_type: "user_entered_estimate",
      meal_type: mealType,
      consumed_date: todayIsoDate(),
      consumed_time: currentTimeHm(),
      food_name: cf.food_name,
      brand_or_region: cf.brand || "User-Entered",
      food_category: cf.food_category || "Custom Food",
      barcode: cf.barcode || "",
      quantity_value: cf.serving_size || 100,
      quantity_unit: cf.serving_unit || "g",
      calories_kcal: cf.calories_kcal,
      protein_g: cf.protein_g,
      carbs_g: cf.carbs_g,
      fat_g: cf.fat_g,
      fiber_g: cf.fiber_g,
      sugars_g: cf.sugars_g,
      sat_fat_g: cf.sat_fat_g,
      sodium_mg: cf.sodium_mg
    };
    const uid = userSession?.user?.id || null;
    const { snapshot } = await addLocalDiaryRecord(payload, uid);
    applyTrackingSnapshot(snapshot, userSession?.user?.profile || {}, payload.consumed_date, reportPeriod);
    if (userSession?.access_token) {
      try {
        await addDiaryEntry(userSession.access_token, payload);
        await refreshTrackerData(userSession, payload.consumed_date);
      } catch {
        // Local diary entry preserved
      }
    }
  };

  const handleSaveFoodDetailsToDiary = async (payload, prodObj = null, aiMeta = null) => {
    const uid = userSession?.user?.id || null;
    const targetDate = payload.consumed_date || todayIsoDate();
    const { snapshot, entry } = await addLocalDiaryRecord(payload, uid);
    let latestSnap = snapshot;
    const aiScanReqId = aiMeta?.scanClientRequestId ? String(aiMeta.scanClientRequestId).trim() : "";
    if (aiScanReqId && entry?.id !== null && entry?.id !== undefined) {
      const linkedLocalSnap = await linkLocalScanToDiaryRecord(aiScanReqId, entry.id, uid);
      if (linkedLocalSnap) latestSnap = linkedLocalSnap;
    }
    setDashboardDate(targetDate);
    applyTrackingSnapshot(latestSnap, userSession?.user?.profile || {}, targetDate, reportPeriod);
    if (!userSession?.access_token) return;
    try {
      const diaryRes = await addDiaryEntry(userSession.access_token, payload);
      const serverDiaryId = diaryRes?.entry?.id ?? null;
      if (prodObj) {
        await addScanHistoryItem(userSession.access_token, {
          client_request_id: `scan-hist-${prodObj.barcode}-${prodObj.scanId}`,
          scan_type: "barcode",
          barcode: prodObj.barcode,
          scanned_food_name: payload.food_name,
          brand: payload.brand_or_region || "",
          confirmed_food_name: payload.food_name,
          confirmation_status: "confirmed",
          nova_group: payload.nova_group ?? null,
          food_category: payload.food_category || "Packaged Food",
          quantity_value: payload.quantity_value,
          quantity_unit: payload.quantity_unit,
          calories_kcal: payload.calories_kcal,
          protein_g: payload.protein_g,
          carbs_g: payload.carbs_g,
          fat_g: payload.fat_g,
          fiber_g: payload.fiber_g,
          diary_entry_id: serverDiaryId
        });
      } else if (aiScanReqId && serverDiaryId) {
        await linkLocalScanToDiaryRecord(aiScanReqId, serverDiaryId, uid);
        let linkedOnServer = false;
        try {
          await linkScanHistoryDiary(userSession.access_token, {
            client_request_id: aiScanReqId,
            diary_entry_id: serverDiaryId
          });
          linkedOnServer = true;
        } catch {
          linkedOnServer = false;
        }
        if (!linkedOnServer) {
          const fallbackScan =
            aiScanPayloadsByReqRef.current[aiScanReqId] ||
            latestSnap.scanHistory?.find((s) => s?.client_request_id === aiScanReqId) ||
            null;
          if (fallbackScan) {
            const apiScanPayload = { ...fallbackScan, diary_entry_id: serverDiaryId };
            delete apiScanPayload.id;
            delete apiScanPayload.image_url;
            await addScanHistoryItem(userSession.access_token, apiScanPayload);
          }
        }
      }
      await refreshTrackerData(userSession, targetDate);
    } catch {
      // Local diary entry safely preserved
    }
  };

  const handleSaveScannedProductToDiary = async () => {
    if (!selectedProduct || savingScannedProduct) return;
    const product = selectedProduct.product || {};
    const nutrition = extractProductNutrition(product);
    const cleanName = (product.product_name || "").trim() || `Product ${selectedProduct.barcode}`;
    const payload = {
      client_request_id: `scan-diary-${selectedProduct.barcode}-${selectedProduct.scanId}`,
      entry_source: "barcode_scan",
      nutrition_source_type: nutrition.hasAnyNutrition ? "open_food_facts" : "user_entered_estimate",
      meal_type: "snacks",
      consumed_date: todayIsoDate(),
      consumed_time: currentTimeHm(),
      food_name: cleanName,
      brand_or_region: product.brands || "",
      food_category: "Packaged Food",
      barcode: selectedProduct.barcode,
      nova_group: selectedProduct.aiNovaGroup ?? product.nova_group ?? null,
      quantity_value: 100,
      quantity_unit: nutrition.basisLabel === "100ml" ? "ml" : "g",
      grams_equivalent: 100,
      calories_kcal: nutrition.energyKcal ?? null,
      protein_g: nutrition.protein ?? null,
      carbs_g: nutrition.carbohydrates ?? null,
      fat_g: nutrition.fat ?? null,
      fiber_g: nutrition.fiber ?? null,
      sugars_g: nutrition.sugars ?? null,
      sat_fat_g: nutrition.saturatedFat ?? null,
      sodium_mg: nutrition.sodium !== null && nutrition.sodium !== undefined ? Math.round(nutrition.sodium * 1000 * 10) / 10 : null
    };
    setSavingScannedProduct(true);
    try {
      const uid = userSession?.user?.id || null;
      const { snapshot } = await addLocalDiaryRecord(payload, uid);
      applyTrackingSnapshot(snapshot, userSession?.user?.profile || {}, payload.consumed_date, reportPeriod);

      if (userSession?.access_token) {
        try {
          const diaryRes = await addDiaryEntry(userSession.access_token, payload);
          await addScanHistoryItem(userSession.access_token, {
            client_request_id: `scan-hist-${selectedProduct.barcode}-${selectedProduct.scanId}`,
            scan_type: "barcode",
            barcode: selectedProduct.barcode,
            scanned_food_name: cleanName,
            brand: product.brands || "",
            confirmed_food_name: cleanName,
            confirmation_status: "confirmed",
            nova_group: selectedProduct.aiNovaGroup ?? product.nova_group ?? null,
            food_category: "Packaged Food",
            quantity_value: 100,
            quantity_unit: nutrition.basisLabel === "100ml" ? "ml" : "g",
            calories_kcal: nutrition.energyKcal ?? null,
            protein_g: nutrition.protein ?? null,
            carbs_g: nutrition.carbohydrates ?? null,
            fat_g: nutrition.fat ?? null,
            fiber_g: nutrition.fiber ?? null,
            diary_entry_id: diaryRes?.entry?.id ?? null
          });
          await refreshTrackerData(userSession, payload.consumed_date);
        } catch {
          // Local entry already persisted
        }
      }
      Alert.alert("Saved to Daily Nutrition", `"${cleanName}" (100${nutrition.basisLabel === "100ml" ? "ml" : "g"} baseline) has been logged.`);
    } catch (err) {
      Alert.alert("Save Failed", err?.message || "Could not save scanned product right now.");
    } finally {
      setSavingScannedProduct(false);
    }
  };

  const resetScannerState = (opts = {}) => {
    const safeOpts = opts && !opts.nativeEvent ? opts : {};
    const { clearSelectedProduct = false, remountCamera = false } = safeOpts;
    const next = buildResetScannerState();
    scanLockRef.current = next.scanLock;
    lookupInFlightRef.current = false;
    setScanned(next.scanned);
    setIsFetchingProduct(next.isFetchingProduct);
    setLookupError(next.lookupError);
    setCameraError(next.cameraError);
    if (clearSelectedProduct) {
      setSelectedProduct(null);
    }
    if (remountCamera) {
      setScannerSessionKey((k) => k + 1);
    }
  };

  const goHome = () => {
    if (barcodeCameraWasMountedRef.current) {
      recordCameraSessionUnmounted();
    }
    resetScannerState();
    setScreen("home");
  };

  const openFoodRecognition = () => {
    if (barcodeCameraWasMountedRef.current) {
      recordCameraSessionUnmounted();
    }
    const origin = sanitizeReturnScreen(screen, "food_recognition", "home");
    setScreenReturnMap((prev) => (prev.food_recognition === origin ? prev : { ...prev, food_recognition: origin }));
    resetScannerState({ clearSelectedProduct: true });
    setScreen("food_recognition");
  };

  const navigatePrimaryTab = (tab) => {
    const nav = resolvePrimaryTabNavigation(tab, screen);
    if (nav.isNoop) {
      if (nav.target === "history" && nav.resetHistorySubTab) {
        setHistoryInitialSubTab("diary");
        setHistorySubTabNonce((n) => n + 1);
        setHistoryFocusMeal(null);
      }
      return;
    }
    if (nav.target === "home") {
      goHome();
    } else if (nav.target === "food_recognition") {
      openFoodRecognition();
    } else if (nav.target === "history") {
      openDailyNutrition({ subTab: nav.subTab || "diary" });
    } else if (nav.target === "profile") {
      navigateToScreen("profile");
    }
  };

  const resolveCurrentBackOrigin = (target = screen) =>
    resolveBackDestination(target, screenReturnMap, {
      authReturnScreen,
      indianDetailOrigin,
      nutritionPrefsReturnScreen,
      productOrigin: screenReturnMap.product || "scanner"
    });

  const handleGoBack = () => {
    const dest = resolveCurrentBackOrigin(screen);
    if (!dest) {
      return false;
    }
    if (screen === "food_recognition" || screen === "scanner") {
      if (barcodeCameraWasMountedRef.current) {
        recordCameraSessionUnmounted();
      }
      resetScannerState();
    }
    if (screen === "product" && dest === "scanner") {
      openScanner({ preserveReturn: true });
      return true;
    }
    if (screen === "indian_detail" && dest === "history" && indianDetailBackSubTab) {
      setHistoryInitialSubTab(indianDetailBackSubTab);
      setHistorySubTabNonce((n) => n + 1);
      setScreen("history");
      return true;
    }
    setScreen(dest);
    return true;
  };

  const hardwareBackActionRef = useRef(() => false);
  hardwareBackActionRef.current = handleGoBack;

  useEffect(() => {
    if (typeof BackHandler?.addEventListener !== "function") {
      return undefined;
    }
    const sub = BackHandler.addEventListener("hardwareBackPress", () => {
      return Boolean(hardwareBackActionRef.current?.());
    });
    return () => sub?.remove?.();
  }, []);

  const openScanner = async (options = {}) => {
    const safeOpts = options && !options.nativeEvent ? options : {};
    const result = permission?.granted
      ? permission
      : await requestPermission();

    if (result.granted) {
      resetScannerState();
      if (!safeOpts.preserveReturn) {
        const origin = sanitizeReturnScreen(safeOpts.returnTo ?? screen, "scanner", "home");
        setScreenReturnMap((prev) => (prev.scanner === origin ? prev : { ...prev, scanner: origin }));
      }
      setScreen("scanner");
    } else {
      Alert.alert(
        "Camera permission required",
        "Please allow camera access to scan product barcodes."
      );
    }
  };

  const lookupBarcode = async (rawBarcode) => {
    const barcode = String(rawBarcode || "").trim();
    if (!barcode || lookupInFlightRef.current) return;

    scanLockRef.current = true;
    lookupInFlightRef.current = true;
    setScanned(true);
    setIsFetchingProduct(true);
    setLookupError(null);
    setCameraError("");

    try {
      const offResult = await fetchProductByBarcode(barcode);
      const product = offResult.product;
      const ingredients = typeof product.ingredients_text === "string"
        ? product.ingredients_text.trim()
        : "";

      let aiPrediction = {
        ok: false,
        novaGroup: null,
        error: offResult.status === "not_found"
          ? "Product details are not available in Open Food Facts."
          : "Ingredients are not available for AI prediction.",
        canRetry: false
      };

      if (ingredients) {
        aiPrediction = await predictNovaFromIngredients(ingredients);
      }

      scanSequenceRef.current += 1;
      const scanEpoch = Date.now();
      const imageUrls = getUniqueProductImageUrls(product);
      const barcodeScanPayload = {
        scanId: scanSequenceRef.current,
        barcode: offResult.barcode,
        product,
        notFound: offResult.status === "not_found",
        aiNovaGroup: aiPrediction.novaGroup,
        aiError: aiPrediction.error,
        aiCanRetry: aiPrediction.canRetry
      };

      setImageIndex(0);
      setImageLoading(imageUrls.length > 0);
      setSelectedProduct(barcodeScanPayload);
      setSessionScanCount((count) => count + 1);
      setIsFetchingProduct(false);
      lookupInFlightRef.current = false;
      navigateToScreen("product", { returnTo: "scanner" });

      if (offResult.status === "found") {
        const pNutr = extractProductNutrition(product);
        const cleanBarcodeName = (product.product_name || "").trim() || `Product ${offResult.barcode}`;
        recordScanEventLocallyAndSync({
          client_request_id: `scan-lookup-${offResult.barcode}-${scanEpoch}-${scanSequenceRef.current}`,
          scan_type: "barcode",
          barcode: offResult.barcode,
          scanned_food_name: cleanBarcodeName,
          brand: (product.brands || "").trim(),
          confirmed_food_name: cleanBarcodeName,
          confirmation_status: "preview_only",
          nova_group: aiPrediction.novaGroup ?? product.nova_group ?? null,
          food_category: "Packaged Food",
          quantity_value: 100,
          quantity_unit: pNutr.basisLabel === "100ml" ? "ml" : "g",
          calories_kcal: pNutr.energyKcal ?? null,
          protein_g: pNutr.protein ?? null,
          carbs_g: pNutr.carbohydrates ?? null,
          fat_g: pNutr.fat ?? null,
          fiber_g: pNutr.fiber ?? null,
          image_url: imageUrls[0] || null,
          diary_entry_id: null
        }).catch(() => {});
      }
    } catch (error) {
      lookupInFlightRef.current = false;
      setIsFetchingProduct(false);
      setLookupError({
        barcode,
        message: error?.message || "Unable to fetch product details. Please try again."
      });
    }
  };

  const handleBarcodeScanned = ({ data }) => {
    if (scanLockRef.current || lookupInFlightRef.current || scanned || isFetchingProduct || lookupError) {
      return;
    }
    lookupBarcode(data);
  };

  const handleRetryScanCamera = async () => {
    if (lookupInFlightRef.current || isFetchingProduct) return;
    const permOutcome = await resolveCameraRetryOutcome({
      permission,
      requestPermissionFn: requestPermission
    });
    if (!permOutcome.granted) {
      scanLockRef.current = false;
      setScanned(false);
      setLookupError(null);
      setCameraError(permOutcome.error);
      return;
    }
    resetScannerState({ clearSelectedProduct: true, remountCamera: true });
  };

  const handleRetryLookup = () => {
    if (!canAttemptBarcodeRetry({
      barcode: lookupError?.barcode,
      isFetchingProduct,
      isLookupInFlight: lookupInFlightRef.current
    })) {
      if (!lookupError?.barcode && !isFetchingProduct && !lookupInFlightRef.current) {
        handleRetryScanCamera();
      }
      return;
    }
    lookupBarcode(lookupError.barcode);
  };

  const handleRetryProductFromAnalysis = async () => {
    if (lookupInFlightRef.current || isFetchingProduct) return;
    setScreen("scanner");
    const permOutcome = await resolveCameraRetryOutcome({
      permission,
      requestPermissionFn: requestPermission
    });
    if (!permOutcome.granted) {
      scanLockRef.current = false;
      setScanned(false);
      setLookupError(null);
      setSelectedProduct(null);
      setCameraError(permOutcome.error);
      return;
    }
    resetScannerState({ clearSelectedProduct: true, remountCamera: true });
  };

  const handleRetryAiPrediction = async () => {
    if (!selectedProduct || isRetryingAi) return;
    const ingredients = selectedProduct.product?.ingredients_text || "";
    if (!ingredients.trim()) return;

    setIsRetryingAi(true);
    const aiPrediction = await predictNovaFromIngredients(ingredients);
    setSelectedProduct((prev) => {
      if (!prev || prev.scanId !== selectedProduct.scanId) return prev;
      return {
        ...prev,
        aiNovaGroup: aiPrediction.novaGroup,
        aiError: aiPrediction.error,
        aiCanRetry: aiPrediction.canRetry
      };
    });
    setIsRetryingAi(false);
  };

  const runIndianSearch = async (overrides = {}) => {
    const q = overrides.q !== undefined ? overrides.q : indianQuery;
    const region = overrides.region !== undefined ? overrides.region : indianRegion;
    const dietaryType = overrides.dietaryType !== undefined ? overrides.dietaryType : indianDietary;
    const recordType = overrides.recordType !== undefined ? overrides.recordType : indianRecordType;

    const seq = ++indianSearchSeqRef.current;
    setIsSearchingIndian(true);
    const [res, customSearch] = await Promise.all([
      searchIndianFoods({
        q,
        region,
        dietaryType,
        recordType,
        limit: 40
      }),
      Promise.resolve(
        searchLocalIndianFoods(
          customFoods.map(mapCustomFoodToSearchRecord).filter(Boolean),
          {
            q,
            region,
            dietaryType,
            recordType,
            dedupe: false,
            limit: 10
          }
        )
      )
    ]);
    if (seq !== indianSearchSeqRef.current) return;
    const customList = customSearch.results || [];
    const seenIds = new Set(customList.map((c) => c.id));
    const mergedResults = [...customList, ...res.results.filter((r) => !seenIds.has(r.id))];
    setIndianResults(mergedResults);
    setIndianTotal(res.total + customList.length);
    setIndianSource(res.source);
    setIndianFallbackNote(res.fallbackReason || "");
    setIsSearchingIndian(false);
  };

  const openIndianSearch = (opts = {}) => {
    const safeOpts = opts && !opts.nativeEvent ? opts : {};
    const shouldFocus = Boolean(safeOpts.autoFocus);
    focusIndianSearchRef.current = shouldFocus;
    navigateToScreen("indian_search", { returnTo: safeOpts.returnTo });
    runIndianSearch();
  };

  if (screen === "auth") {
    return (
      <AuthScreen
        theme={theme}
        onBack={handleGoBack}
        onLogin={handleLogin}
        onRegister={handleRegister}
        bannerNote={authBannerNote}
      />
    );
  }

  if (screen === "manual_entry") {
    return (
      <ManualFoodEntryScreen
        theme={theme}
        userSession={userSession}
        initialFood={manualPrefillFood}
        initialTab={manualInitialTab}
        initialCustomDraft={manualDraft}
        customFoods={customFoods}
        favoriteFoods={favoriteFoods}
        foodImageMap={foodImageMap}
        onDraftChange={setManualDraft}
        backLabel={getScreenBackLabel("manual_entry", resolveCurrentBackOrigin("manual_entry"))}
        onBack={handleGoBack}
        onRequireAuth={(msg) => openAuth(msg, "manual_entry")}
        onSaveDiaryEntry={handleSaveDiaryEntry}
        onSaveCustomFood={handleSaveCustomFood}
        onToggleFavorite={handleToggleFavorite}
        onSaveFoodImage={async (foodKey, uri) => {
          await saveLocalFoodImage(foodKey, uri);
          setFoodImageMap((prev) => ({ ...prev, [foodKey]: uri }));
        }}
        onOpenSavedCustomFoods={() => openDailyNutrition({ subTab: "custom", returnTo: "manual_entry" })}
        onNavigateTab={navigatePrimaryTab}
      />
    );
  }

  if (screen === "profile") {
    return (
      <HealthProfileScreen
        theme={theme}
        themeMode={themeMode}
        onToggleTheme={toggleTheme}
        userSession={userSession}
        savedNutritionGoals={savedGoals}
        latestWeightEntry={weightData?.latest || null}
        backLabel={getScreenBackLabel("profile", resolveCurrentBackOrigin("profile"))}
        sectionViewState={profileSectionView}
        onChangeSectionView={setProfileSectionView}
        draftState={profileDraft}
        onDraftChange={setProfileDraft}
        onBack={handleGoBack}
        onOpenAuth={() => openAuth("Sign in to save personal health goals and BMI estimates.", "profile")}
        onOpenSettings={() => navigateToScreen("settings", { returnTo: "profile" })}
        onOpenNutritionGoals={() => {
          setNutritionPrefsReturnScreen("profile");
          navigateToScreen("settings_nutrition", { returnTo: "profile" });
        }}
        onOpenReports={() => openReports("weekly", "profile")}
        onOpenWaterWeight={(tab = "water") => openWaterWeight(tab, "profile")}
        onOpenDiary={() => openDailyNutrition({ subTab: "diary", returnTo: "profile" })}
        onOpenMyFoods={(sub = "favorites") => openDailyNutrition({ subTab: sub, returnTo: "profile" })}
        onNavigateTab={navigatePrimaryTab}
        onSaveProfile={async (profilePayload) => {
          const updated = await handleSaveProfile(profilePayload);
          setProfileDraft(null);
          return updated;
        }}
        onChangePassword={handleChangePassword}
        onLogout={handleLogout}
        onExportAccountData={async () => {
          if (!userSession?.access_token) return null;
          return exportAccountData(userSession.access_token);
        }}
        onDeleteAccount={async (curPw, confirmText) => {
          if (!userSession?.access_token) return;
          await deleteAccount(userSession.access_token, curPw, confirmText);
          await clearInMemoryPrivateState();
          setScreen("home");
        }}
      />
    );
  }

  if (screen === "settings") {
    return (
      <SettingsScreen
        theme={theme}
        themeMode={themeMode}
        onToggleTheme={toggleTheme}
        userSession={userSession}
        savedGoals={savedGoals}
        notificationPrefs={userPrefs?.notifications}
        backLabel={getScreenBackLabel("settings", resolveCurrentBackOrigin("settings"))}
        onBack={handleGoBack}
        onOpenProfile={() => navigateToScreen("profile", { returnTo: "settings" })}
        onOpenAuth={() => openAuth("Sign in to sync your account and settings across devices.", "settings")}
        onOpenNotifications={() => navigateToScreen("settings_notifications", { returnTo: "settings" })}
        onOpenNutritionPrefs={() => {
          setNutritionPrefsReturnScreen("settings");
          navigateToScreen("settings_nutrition", { returnTo: "settings" });
        }}
        onOpenPrivacyData={() => navigateToScreen("settings_privacy", { returnTo: "settings" })}
        onOpenAbout={() => navigateToScreen("settings_about", { returnTo: "settings" })}
        onOpenNovaGuide={() => navigateToScreen("nova_guide", { returnTo: "settings" })}
        onOpenHistory={() => navigateToScreen("food_history", { returnTo: "settings" })}
        onLogout={handleLogout}
      />
    );
  }

  if (screen === "settings_notifications") {
    return (
      <NotificationSettingsScreen
        theme={theme}
        notificationPrefs={userPrefs?.notifications}
        onSaveNotificationPrefs={handleSaveNotificationPrefs}
        onResetNotificationPrefs={handleResetNotificationPrefs}
        onBack={handleGoBack}
      />
    );
  }

  if (screen === "settings_nutrition") {
    const nutritionBackOrigin = resolveCurrentBackOrigin("settings_nutrition");
    return (
      <NutritionPreferencesScreen
        theme={theme}
        userSession={userSession}
        savedGoals={savedGoals}
        onSaveGoals={handleSaveGoals}
        onSaveProfile={handleSaveProfile}
        onOpenHealthProfile={() => navigateToScreen("profile", { returnTo: "settings_nutrition" })}
        backLabel={getScreenBackLabel("settings_nutrition", nutritionBackOrigin)}
        onBack={handleGoBack}
      />
    );
  }

  if (screen === "settings_privacy") {
    return (
      <PrivacyDataScreen
        theme={theme}
        userSession={userSession}
        onOpenAuth={() => openAuth("Sign in to manage server account export and deletion.", "settings_privacy")}
        onExportAccountData={async () => {
          if (!userSession?.access_token) return null;
          return exportAccountData(userSession.access_token);
        }}
        onDeleteAccount={async (curPw, confirmText) => {
          if (!userSession?.access_token) return;
          await deleteAccount(userSession.access_token, curPw, confirmText);
          await clearInMemoryPrivateState();
          setScreen("home");
        }}
        onBack={handleGoBack}
      />
    );
  }

  if (screen === "settings_about") {
    return (
      <AboutNutriScanScreen
        theme={theme}
        onOpenNovaGuide={() => navigateToScreen("nova_guide", { returnTo: "settings_about" })}
        onBack={handleGoBack}
      />
    );
  }

  if (screen === "food_history") {
    return (
      <HistoryScreen
        theme={theme}
        userSession={userSession}
        scanHistory={scanHistory}
        diaryEntries={diaryEntries}
        foodImageMap={foodImageMap}
        loading={trackerLoading || isHydratingTracker}
        errorMsg={trackerError}
        backLabel={getScreenBackLabel("food_history", resolveCurrentBackOrigin("food_history"))}
        onBack={handleGoBack}
        onRefresh={() => refreshTrackerData(userSession, dashboardDate)}
        onSelectRecord={(item) => {
          setSelectedHistoryRecord(item);
          navigateToScreen("food_history_detail", { returnTo: "food_history" });
        }}
        onDeleteScanItem={handleDeleteScanItem}
        onDeleteDiaryEntry={handleDeleteDiaryEntry}
        onOpenScanner={() => openScanner({ returnTo: "food_history" })}
        onOpenFoodRecognition={openFoodRecognition}
        onOpenManualEntry={() => openManualEntry(null, { returnTo: "food_history" })}
      />
    );
  }

  if (screen === "food_history_detail") {
    const historyDetailActions = buildHistoryDetailActions(selectedHistoryRecord, {
      findFoodByIdFn: findOfflineIndianFoodById,
      findClassFoodFn: resolveHistoryClassFood
    });
    return (
      <HistoryRecordDetailScreen
        theme={theme}
        record={selectedHistoryRecord}
        backLabel={getScreenBackLabel("food_history_detail", resolveCurrentBackOrigin("food_history_detail"))}
        canViewInDailyNutrition={historyDetailActions.canViewDiary}
        onViewInDailyNutrition={() => {
          if (!historyDetailActions.canViewDiary) return;
          openDailyNutrition({
            subTab: "diary",
            dateKey: historyDetailActions.diaryDateKey || dashboardDate,
            focusMeal: selectedHistoryRecord?.mealType || selectedHistoryRecord?.rawRecord?.meal_type || null,
            returnTo: "food_history_detail"
          });
        }}
        canOpenFoodDetails={Boolean(historyDetailActions.indianFoodCandidate)}
        onOpenFoodDetails={() => {
          if (!historyDetailActions.indianFoodCandidate) return;
          setSelectedIndianFood(historyDetailActions.indianFoodCandidate);
          setSelectedAiScanMeta(null);
          setIndianDetailOrigin("food_history_detail");
          setIndianDetailBackSubTab(null);
          navigateToScreen("indian_detail", { returnTo: "food_history_detail" });
        }}
        onDeleteRecord={async (item) => {
          if (item.recordKind === "scan") {
            await handleDeleteScanItem(item.rawId ?? item.clientRequestId);
          } else {
            await handleDeleteDiaryEntry(item.rawId);
          }
          setSelectedHistoryRecord(null);
        }}
        onBack={handleGoBack}
      />
    );
  }

  if (screen === "history") {
    return (
      <HistoryAndDiaryScreen
        theme={theme}
        userSession={userSession}
        diaryEntries={diaryEntries}
        waterEntries={allWaterEntries}
        weightEntries={weightData?.entries || []}
        savedGoals={savedGoals}
        selectedDate={dashboardDate}
        onChangeDate={(newDate) => {
          setDashboardDate(newDate);
          refreshTrackerData(userSession, newDate);
        }}
        scanHistory={scanHistory}
        favoriteFoods={favoriteFoods}
        customFoods={customFoods}
        loading={trackerLoading}
        errorMsg={trackerError}
        onBack={goHome}
        onOpenAuth={() => openAuth("Sign in to sync your nutrition history across devices.", "history")}
        onOpenManualEntry={(f, opts) => openManualEntry(f, opts)}
        onRefresh={() => refreshTrackerData(userSession, dashboardDate)}
        onUpdateDiaryEntry={handleUpdateDiaryEntry}
        onDeleteDiaryEntry={handleDeleteDiaryEntry}
        onSaveGoals={handleSaveGoals}
        onAddWater={handleAddWater}
        onDeleteWater={handleDeleteWater}
        onOpenWaterWeight={(t) => openWaterWeight(t)}
        onOpenReports={(p) => openReports(p || "weekly")}
        onDeleteScanItem={handleDeleteScanItem}
        onAddFavoriteToDiary={handleAddFavoriteToDiary}
        onToggleFavorite={handleToggleFavorite}
        onRemoveFavorite={async (favId) => {
          const uid = userSession?.user?.id || null;
          const { snapshot } = await toggleLocalFavoriteRecord({}, true, favId, uid);
          applyTrackingSnapshot(snapshot, userSession?.user?.profile || {}, dashboardDate, reportPeriod);
          if (userSession?.access_token && typeof favId === "number") {
            try {
              await removeFavoriteFood(userSession.access_token, favId);
              await refreshTrackerData(userSession, dashboardDate);
            } catch {
              // Local removal already applied
            }
          }
        }}
        onAddCustomFoodToDiary={handleAddCustomFoodToDiary}
        onUpdateCustomFood={async (fid, updates) => {
          const uid = userSession?.user?.id || null;
          const snap = await updateLocalCustomFoodRecord(fid, updates, uid);
          applyTrackingSnapshot(snap, userSession?.user?.profile || {}, dashboardDate, reportPeriod);
          if (userSession?.access_token && typeof fid === "number") {
            try {
              await editCustomFood(userSession.access_token, fid, updates);
              await refreshTrackerData(userSession, dashboardDate);
            } catch {
              // Local update preserved
            }
          }
        }}
        onDeleteCustomFood={async (fid) => {
          const uid = userSession?.user?.id || null;
          const snap = await deleteLocalCustomFoodRecord(fid, uid);
          applyTrackingSnapshot(snap, userSession?.user?.profile || {}, dashboardDate, reportPeriod);
          if (userSession?.access_token && typeof fid === "number") {
            try {
              await deleteCustomFood(userSession.access_token, fid);
              await refreshTrackerData(userSession, dashboardDate);
            } catch {
              // Local delete preserved
            }
          }
        }}
        onOpenDashboard={() => navigateToScreen("dashboard", { returnTo: "history" })}
        onOpenFullHistory={() => navigateToScreen("food_history", { returnTo: "history" })}
        initialSubTab={historyInitialSubTab}
        subTabNonce={historySubTabNonce}
        focusMeal={historyFocusMeal}
        backLabel={getScreenBackLabel("history", resolveCurrentBackOrigin("history"))}
        onBack={handleGoBack}
        onOpenFoodDetails={(foodItem, sourceSubTab = "diary") => {
          setSelectedIndianFood(foodItem);
          setSelectedAiScanMeta(null);
          setIndianDetailOrigin("history");
          setIndianDetailBackSubTab(sourceSubTab || "diary");
          navigateToScreen("indian_detail", { returnTo: "history" });
        }}
        onNavigateTab={navigatePrimaryTab}
      />
    );
  }

  if (screen === "dashboard") {
    return (
      <DashboardScreen
        theme={theme}
        userSession={userSession}
        selectedDate={dashboardDate}
        onChangeDate={(newDate) => {
          setDashboardDate(newDate);
          refreshTrackerData(userSession, newDate);
        }}
        summary={dashboardSummary}
        loading={trackerLoading}
        errorMsg={trackerError}
        onRefresh={() => refreshTrackerData(userSession, dashboardDate)}
        backLabel={getScreenBackLabel("dashboard", resolveCurrentBackOrigin("dashboard"))}
        onBack={handleGoBack}
        onOpenAuth={() => openAuth("Sign in to sync daily calories, macros, and weekly trends.", "dashboard")}
        onOpenManualEntry={() => openManualEntry(null, { returnTo: "dashboard" })}
        onOpenDiary={() => openDailyNutrition({ subTab: "diary", returnTo: "dashboard" })}
        onOpenWaterWeight={(t) => openWaterWeight(t, "dashboard")}
        onOpenReports={() => openReports("weekly", "dashboard")}
      />
    );
  }

  if (screen === "water_weight") {
    return (
      <WaterWeightScreen
        theme={theme}
        userSession={userSession}
        selectedDate={dashboardDate}
        onChangeDate={(newDate) => {
          setDashboardDate(newDate);
          refreshTrackerData(userSession, newDate);
        }}
        initialSubTab={waterWeightTab}
        waterData={waterData}
        weightData={weightData}
        loading={trackerLoading}
        backLabel={getScreenBackLabel("water_weight", resolveCurrentBackOrigin("water_weight"))}
        onBack={handleGoBack}
        onOpenAuth={() => openAuth("Sign in to sync daily water intake and body weight.", "water_weight")}
        onRefresh={() => refreshTrackerData(userSession, dashboardDate)}
        onAddWater={handleAddWater}
        onUpdateWater={handleUpdateWater}
        onDeleteWater={handleDeleteWater}
        onUpdateWaterGoal={async (goalMl) => {
          await handleSaveGoals({ ...savedGoals, water_ml: goalMl });
        }}
        onAddWeight={handleAddWeight}
        onUpdateWeight={handleUpdateWeight}
        onDeleteWeight={handleDeleteWeight}
      />
    );
  }

  if (screen === "reports") {
    return (
      <ReportsScreen
        theme={theme}
        userSession={userSession}
        period={reportPeriod}
        endDate={reportEndDate}
        diaryEntries={diaryEntries}
        goals={savedGoals}
        onChangePeriod={(p) => {
          setReportPeriod(p);
          loadReport(p, userSession, reportEndDate);
        }}
        onChangeEndDate={(nextIso) => {
          setReportEndDate(nextIso);
          loadReport(reportPeriod, userSession, nextIso);
        }}
        report={reportData}
        loading={reportLoading}
        errorMsg={reportError}
        backLabel={getScreenBackLabel("reports", resolveCurrentBackOrigin("reports"))}
        onBack={handleGoBack}
        onOpenAuth={() => openAuth("Sign in to view weekly and monthly nutrition reports.", "reports")}
        onRefresh={() => loadReport(reportPeriod, userSession, reportEndDate)}
        onNavigateTab={navigatePrimaryTab}
      />
    );
  }

  if (screen === "nova_guide") {
    return (
      <NovaGuideScreen
        theme={theme}
        backLabel={getScreenBackLabel("nova_guide", resolveCurrentBackOrigin("nova_guide"))}
        onBack={handleGoBack}
      />
    );
  }

  if (screen === "food_recognition") {
    return (
      <FoodRecognitionScreen
        theme={theme}
        backLabel={getScreenBackLabel("food_recognition", resolveCurrentBackOrigin("food_recognition"))}
        onBack={handleGoBack}
        onSwitchToBarcode={() =>
          openScanner({
            returnTo: screenReturnMap.food_recognition || "home"
          })
        }
        onNavigateTab={navigatePrimaryTab}
        onRecordAiScan={handleRecordAiFoodScan}
        onContinueToNutrition={(food, aiMeta = null) => {
          setSelectedIndianFood(food);
          setSelectedAiScanMeta(aiMeta || null);
          setIndianDetailOrigin("food_recognition");
          setIndianDetailBackSubTab(null);
          setScreenReturnMap((prev) => ({ ...prev, indian_detail: "food_recognition" }));
          setScreen("indian_detail");
        }}
        onOpenIndianSearch={(q) => {
          const query = q || "";
          setIndianQuery(query);
          navigateToScreen("indian_search", { returnTo: "food_recognition" });
          runIndianSearch({ q: query });
        }}
        onOpenManualEntry={(dishName) =>
          openManualEntry(null, {
            returnTo: "food_recognition",
            initialTab: "custom",
            prefillCustomDraft: {
              customKind: "food",
              customName: dishName || ""
            }
          })
        }
      />
    );
  }

  const resetIndianFilters = () => {
    setIndianQuery("");
    setIndianRegion("All");
    setIndianDietary("");
    setIndianRecordType("");
    runIndianSearch({ q: "", region: "All", dietaryType: "", recordType: "" });
  };

  if (screen === "indian_detail" && selectedIndianFood) {
    const favMatch = favoriteFoods.find(
      (f) =>
        f.food_key === `indian_db:${selectedIndianFood.id || selectedIndianFood.code || selectedIndianFood.name.toLowerCase()}` ||
        f.food_key === selectedIndianFood.id ||
        (selectedIndianFood.customFoodId && f.food_key === `custom_food:${String(selectedIndianFood.name || "").toLowerCase()}|${String(selectedIndianFood.brand || "").toLowerCase()}`)
    );
    const resolvedIndianOrigin = resolveCurrentBackOrigin("indian_detail");
    const indianBackLabel =
      indianDetailOrigin === "history" && indianDetailBackSubTab === "favorites"
        ? "← Favorites"
        : indianDetailOrigin === "history" && indianDetailBackSubTab === "custom"
        ? "← Custom Foods"
        : getScreenBackLabel("indian_detail", resolvedIndianOrigin);
    const indianDraftKey = `i:${selectedIndianFood.id || selectedIndianFood.code || selectedIndianFood.name || ""}`;
    return (
      <FoodDetailsScreen
        theme={theme}
        mode="indian"
        indianFood={selectedIndianFood}
        aiRecognitionMeta={indianDetailOrigin === "food_recognition" ? selectedAiScanMeta : null}
        userSession={userSession}
        isFavorited={Boolean(favMatch)}
        favoriteRecordId={favMatch?.id ?? null}
        onToggleFavorite={handleToggleFavorite}
        backLabel={indianBackLabel}
        savedDraft={foodDetailsDraftsRef.current[indianDraftKey] || null}
        onDraftChange={(draft) => {
          foodDetailsDraftsRef.current[indianDraftKey] = draft;
        }}
        onBack={handleGoBack}
        onBackHome={goHome}
        onGoToDailyNutrition={(targetDate, savedMeal) =>
          openDailyNutrition({
            subTab: "diary",
            dateKey: targetDate || dashboardDate,
            focusMeal: savedMeal || null,
            returnTo: "home"
          })
        }
        onScanAnotherFood={() => {
          openFoodRecognition();
        }}
        onOpenManualFood={() =>
          openManualEntry(null, {
            returnTo: "indian_detail",
            initialTab: "custom",
            prefillCustomDraft: {
              customKind: "food",
              entryMode: "per_100",
              customName: selectedIndianFood.name || "",
              customCategory: selectedIndianFood.category || "",
              customKcal: selectedIndianFood.kcal !== null && selectedIndianFood.kcal !== undefined ? String(selectedIndianFood.kcal) : "",
              customProtein: selectedIndianFood.protein !== null && selectedIndianFood.protein !== undefined ? String(selectedIndianFood.protein) : "",
              customCarbs: selectedIndianFood.carbs !== null && selectedIndianFood.carbs !== undefined ? String(selectedIndianFood.carbs) : "",
              customFat: selectedIndianFood.fat !== null && selectedIndianFood.fat !== undefined ? String(selectedIndianFood.fat) : "",
              customFiber: selectedIndianFood.fiber !== null && selectedIndianFood.fiber !== undefined ? String(selectedIndianFood.fiber) : "",
              customSugars:
                selectedIndianFood.sugars !== null && selectedIndianFood.sugars !== undefined
                  ? String(selectedIndianFood.sugars)
                  : selectedIndianFood.freeSugar !== null && selectedIndianFood.freeSugar !== undefined
                  ? String(selectedIndianFood.freeSugar)
                  : "",
              customSatFat: selectedIndianFood.satFat !== null && selectedIndianFood.satFat !== undefined ? String(selectedIndianFood.satFat) : "",
              customSodium: selectedIndianFood.sodiumMg !== null && selectedIndianFood.sodiumMg !== undefined ? String(selectedIndianFood.sodiumMg) : ""
            }
          })
        }
        onSaveDiaryEntry={handleSaveFoodDetailsToDiary}
        onRequireAuth={(msg) => openAuth(msg, "indian_detail")}
      />
    );
  }

  if (screen === "indian_search") {
    return (
      <SafeAreaView style={[styles.safe, { backgroundColor: theme.bg }]}>
        <StatusBar backgroundColor={theme.bg} barStyle={theme.statusBarStyle} />
        <View style={{ flex: 1, backgroundColor: theme.bg }}>
          <View style={[styles.topBar, { borderBottomWidth: 1, borderBottomColor: theme.border, backgroundColor: theme.surface, marginBottom: 10 }]}>
            <TouchableOpacity onPress={handleGoBack} style={{ minHeight: 40, justifyContent: "center" }}>
              <Text style={[styles.topBarBack, { color: theme.primary }]}>
                {getScreenBackLabel("indian_search", resolveCurrentBackOrigin("indian_search"))}
              </Text>
            </TouchableOpacity>
            <View style={{ alignItems: "center" }}>
              <Text style={[styles.topBarTitle, { color: theme.text }]}>Search Food</Text>
              <Text style={{ color: theme.textMuted, fontSize: 11, fontWeight: "600" }}>
                Indian Food DB ({getUnifiedOfflineFoodsCount().toLocaleString()}+)
              </Text>
            </View>
            <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
              <TouchableOpacity
                onPress={() => openDailyNutrition({ subTab: "favorites", returnTo: "indian_search" })}
                style={{
                  backgroundColor: theme.surfaceMuted,
                  paddingHorizontal: 9,
                  paddingVertical: 5,
                  borderRadius: 999
                }}
              >
                <Text style={{ color: theme.primary, fontSize: 11.5, fontWeight: "800" }}>★ Favs</Text>
              </TouchableOpacity>
              <View style={[styles.sourceBadge, { backgroundColor: theme.primarySoft }]}>
                <Text style={[styles.sourceBadgeText, { color: theme.primary }]}>
                  {indianSource === "server" ? "Server" : "Offline"}
                </Text>
              </View>
            </View>
          </View>

          <View style={{ paddingHorizontal: horizontalPadding, maxWidth: 600, width: "100%", alignSelf: "center" }}>
            {/* STITCH FOCUSED SEARCH INPUT */}
            <View
              style={[
                styles.searchBarRow,
                {
                  backgroundColor: theme.inputBg,
                  borderWidth: 1.5,
                  borderColor: indianSearchFocused ? theme.primary : theme.borderStrong,
                  borderRadius: 14,
                  paddingHorizontal: 12,
                  minHeight: 48
                }
              ]}
            >
              <Text style={{ color: indianSearchFocused ? theme.primary : theme.textMuted, fontSize: 17, fontWeight: "800", marginRight: 8 }}>
                ⌕
              </Text>
              <TextInput
                ref={indianSearchInputRef}
                style={{
                  flex: 1,
                  fontSize: 15,
                  color: theme.text,
                  paddingVertical: 10
                }}
                placeholder="Search dhokla, dosa, paneer, dal..."
                placeholderTextColor={theme.textMuted}
                value={indianQuery}
                onFocus={() => setIndianSearchFocused(true)}
                onBlur={() => setIndianSearchFocused(false)}
                onChangeText={(text) => {
                  setIndianQuery(text);
                  runIndianSearch({ q: text });
                }}
                returnKeyType="search"
                onSubmitEditing={() => {
                  if (indianQuery.trim()) {
                    setRecentSearchTerms((prev) => buildRecentSearchTerms(prev, indianQuery));
                  }
                  runIndianSearch();
                }}
              />
              {indianQuery !== "" && (
                <TouchableOpacity
                  style={{ padding: 6 }}
                  onPress={() => {
                    setIndianQuery("");
                    runIndianSearch({ q: "" });
                  }}
                >
                  <Text style={{ color: theme.textMuted, fontSize: 15, fontWeight: "700" }}>✕</Text>
                </TouchableOpacity>
              )}
            </View>

            {/* RECENT SEARCHES (REAL SESSION QUERIES ONLY) */}
            {recentSearchTerms.length > 0 && (
              <View style={{ marginBottom: 8 }}>
                <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 4 }}>
                  <Text style={{ color: theme.textMuted, fontSize: 11, fontWeight: "800", letterSpacing: 0.4 }}>RECENT SEARCHES</Text>
                  <TouchableOpacity onPress={() => setRecentSearchTerms([])}>
                    <Text style={{ color: theme.primary, fontSize: 11.5, fontWeight: "700" }}>Clear</Text>
                  </TouchableOpacity>
                </View>
                <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6 }}>
                  {recentSearchTerms.map((term) => (
                    <TouchableOpacity
                      key={term}
                      onPress={() => {
                        setIndianQuery(term);
                        runIndianSearch({ q: term });
                      }}
                      style={{
                        paddingHorizontal: 10,
                        paddingVertical: 5,
                        borderRadius: 999,
                        backgroundColor: theme.surface,
                        borderWidth: 1,
                        borderColor: theme.border
                      }}
                    >
                      <Text style={{ color: theme.textSecondary, fontSize: 12, fontWeight: "700" }}>↺ {term}</Text>
                    </TouchableOpacity>
                  ))}
                </ScrollView>
              </View>
            )}

            {/* REGION CHIPS */}
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              style={{ marginBottom: 10 }}
              contentContainerStyle={{ gap: 8 }}
            >
              {INDIAN_REGIONS.map((reg) => {
                const active = indianRegion === reg;
                return (
                  <TouchableOpacity
                    key={reg}
                    style={[
                      styles.filterChip,
                      {
                        backgroundColor: active ? theme.primary : theme.surface,
                        borderColor: active ? theme.primary : theme.border
                      }
                    ]}
                    onPress={() => {
                      setIndianRegion(reg);
                      runIndianSearch({ region: reg });
                    }}
                  >
                    <Text
                      style={[
                        styles.filterChipText,
                        { color: active ? theme.primaryText : theme.textSecondary }
                      ]}
                    >
                      {reg}
                    </Text>
                  </TouchableOpacity>
                );
              })}
            </ScrollView>

            {/* DIETARY & TYPE FILTERS */}
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              style={{ marginBottom: 10 }}
              contentContainerStyle={{ gap: 8 }}
            >
              {DIETARY_FILTERS.map((df) => {
                const active = indianDietary === df.key;
                return (
                  <TouchableOpacity
                    key={`diet-${df.key || "all"}`}
                    style={[
                      styles.filterChipSmall,
                      {
                        backgroundColor: active ? theme.primary : theme.surface,
                        borderColor: active ? theme.primary : theme.border
                      }
                    ]}
                    onPress={() => {
                      setIndianDietary(df.key);
                      runIndianSearch({ dietaryType: df.key });
                    }}
                  >
                    <Text
                      style={[
                        styles.filterChipText,
                        { color: active ? theme.primaryText : theme.textSecondary }
                      ]}
                    >
                      {df.label}
                    </Text>
                  </TouchableOpacity>
                );
              })}

              {RECORD_TYPE_FILTERS.filter((rf) => rf.key !== "").map((rf) => {
                const active = indianRecordType === rf.key;
                return (
                  <TouchableOpacity
                    key={`type-${rf.key}`}
                    style={[
                      styles.filterChipSmall,
                      {
                        backgroundColor: active ? theme.primary : theme.surface,
                        borderColor: active ? theme.primary : theme.border
                      }
                    ]}
                    onPress={() => {
                      const next = active ? "" : rf.key;
                      setIndianRecordType(next);
                      runIndianSearch({ recordType: next });
                    }}
                  >
                    <Text
                      style={[
                        styles.filterChipText,
                        { color: active ? theme.primaryText : theme.textSecondary }
                      ]}
                    >
                      {rf.label}
                    </Text>
                  </TouchableOpacity>
                );
              })}
            </ScrollView>

            {/* STATUS BAR */}
            <View style={styles.searchMetaRow}>
              <Text style={[TABULAR_NUMS, { color: theme.textMuted, fontSize: 12, fontWeight: "700" }]}>
                {isSearchingIndian
                  ? "Searching..."
                  : `${indianTotal} matching foods${indianResults.length < indianTotal ? ` (showing ${indianResults.length})` : ""}`}
              </Text>
              {indianSource === "offline" && (
                <TouchableOpacity onPress={() => runIndianSearch()}>
                  <Text style={{ color: theme.primary, fontSize: 12, fontWeight: "800" }}>
                    Retry Server
                  </Text>
                </TouchableOpacity>
              )}
            </View>
          </View>

          <ScrollView
            showsVerticalScrollIndicator={false}
            keyboardShouldPersistTaps="handled"
            contentContainerStyle={{
              paddingHorizontal: horizontalPadding,
              paddingBottom: 24,
              maxWidth: 600,
              width: "100%",
              alignSelf: "center"
            }}
          >
            {indianFallbackNote !== "" && (
              <View style={[styles.offlineBanner, { backgroundColor: theme.warningBg, borderColor: theme.borderStrong }]}>
                <Text style={[styles.offlineBannerText, { color: theme.warning }]}>
                  Offline mode: searching {getUnifiedOfflineFoodsCount().toLocaleString()} Indian foods, packaged products &amp; recipes locally ({getBackendConnectionDiagnostics().configuredBaseUrl} unreachable: {indianFallbackNote}).
                </Text>
              </View>
            )}

            {isSearchingIndian && indianResults.length === 0 ? (
              <View style={[styles.emptySearchCard, { backgroundColor: theme.surface, borderColor: theme.border }]}>
                <ActivityIndicator size="small" color={theme.primary} />
                <Text style={[styles.emptySearchText, { color: theme.textSecondary }]}>Loading Indian foods...</Text>
              </View>
            ) : indianResults.length === 0 ? (
              <View style={[styles.emptySearchCard, { backgroundColor: theme.surface, borderColor: theme.border }]}>
                <Text style={{ fontSize: 34 }}>🍲</Text>
                <Text style={[styles.emptySearchTitle, { color: theme.text }]}>No matching foods found</Text>
                <Text style={[styles.emptySearchText, { color: theme.textSecondary }]}>
                  Try another spelling, reset filters, or add this food manually.
                </Text>
                <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 10, justifyContent: "center" }}>
                  <TouchableOpacity style={[styles.resetFilterBtn, { backgroundColor: theme.primary }]} onPress={resetIndianFilters}>
                    <Text style={{ color: theme.primaryText, fontWeight: "700", fontSize: 13 }}>
                      Reset Filters
                    </Text>
                  </TouchableOpacity>
                  <TouchableOpacity
                    style={[styles.resetFilterBtn, { backgroundColor: theme.surfaceMuted, borderWidth: 1, borderColor: theme.borderStrong }]}
                    onPress={() =>
                      openManualEntry(null, {
                        initialTab: "custom",
                        prefillCustomDraft: {
                          customKind: "food",
                          customName: indianQuery.trim()
                        }
                      })
                    }
                  >
                    <Text style={{ color: theme.text, fontWeight: "700", fontSize: 13 }}>
                      + Add Food Manually
                    </Text>
                  </TouchableOpacity>
                </View>
              </View>
            ) : (
              indianResults.map((food) => {
                const basisLabel = food.basis === "per_100ml" ? "100ml" : "100g";
                const dietColor =
                  food.dietaryType === "vegetarian"
                    ? "#168653"
                    : food.dietaryType === "non_vegetarian"
                    ? "#C93B3B"
                    : food.dietaryType === "eggetarian"
                    ? "#D48806"
                    : MUTED;
                return (
                  <TouchableOpacity
                    key={food.id}
                    activeOpacity={0.88}
                    style={[styles.foodResultCard, { backgroundColor: theme.surface, borderColor: theme.border }]}
                    onPress={() => {
                      if (indianQuery.trim()) {
                        setRecentSearchTerms((prev) => buildRecentSearchTerms(prev, indianQuery));
                      }
                      setSelectedIndianFood(food);
                      setSelectedAiScanMeta(null);
                      setIndianDetailOrigin("indian_search");
                      setIndianDetailBackSubTab(null);
                      navigateToScreen("indian_detail", { returnTo: "indian_search" });
                    }}
                  >
                    <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "flex-start", gap: 8 }}>
                      <View style={{ flex: 1 }}>
                        <View style={{ flexDirection: "row", alignItems: "center", flexWrap: "wrap", gap: 6, marginBottom: 4 }}>
                          <View
                            style={[
                              styles.typeTagPill,
                              food.recordType === "packaged_product"
                                ? { backgroundColor: theme.infoBg }
                                : { backgroundColor: theme.primarySoft }
                            ]}
                          >
                            <Text
                              style={[
                                styles.typeTagText,
                                food.recordType === "packaged_product"
                                  ? { color: theme.info }
                                  : { color: theme.primary }
                              ]}
                            >
                              {formatRecordTypeLabel(food.recordType)}
                            </Text>
                          </View>
                          {food.duplicateVariantsCount > 1 && (
                            <View style={[styles.dupVariantPill, { backgroundColor: theme.surfaceMuted }]}>
                              <Text style={[styles.dupVariantText, { color: theme.textSecondary }]}>
                                {food.duplicateVariantsCount} variants grouped
                              </Text>
                            </View>
                          )}
                        </View>
                        <Text style={[styles.foodResultName, { color: theme.text }]}>{food.name}</Text>
                        <Text style={[styles.foodResultMeta, { color: theme.textSecondary }]}>
                          {food.region} • {food.category}
                          {food.brand ? ` • Brand: ${food.brand}` : ""}
                          {food.barcode ? ` • #${food.barcode}` : ""}
                        </Text>
                      </View>

                      <View style={{ alignItems: "flex-end", gap: 4 }}>
                        <View style={[styles.dietPillLight, { backgroundColor: theme.surfaceMuted }]}>
                          <View style={[styles.dietDot, { backgroundColor: dietColor }]} />
                          <Text style={{ color: theme.text, fontSize: 10, fontWeight: "700" }}>
                            {formatDietaryLabel(food.dietaryType)}
                          </Text>
                        </View>
                        {food.isCalculatedEstimate || food.dataQuality === "calculated_recipe_estimate" ? (
                          <View style={[styles.reviewPill, { backgroundColor: theme.warningBg }]}>
                            <Text style={[styles.reviewPillText, { color: theme.warning }]}>Recipe Estimate</Text>
                          </View>
                        ) : food.nutritionStatus === "needs_review" || food.nutritionStatus === "needs_verification" ? (
                          <View style={[styles.reviewPill, { backgroundColor: theme.warningBg }]}>
                            <Text style={[styles.reviewPillText, { color: theme.warning }]}>Needs Review</Text>
                          </View>
                        ) : food.nutritionStatus === "unverified" ? (
                          <View style={[styles.unverifiedPill, { backgroundColor: theme.dangerBg }]}>
                            <Text style={[styles.unverifiedPillText, { color: theme.danger }]}>Unverified</Text>
                          </View>
                        ) : null}
                      </View>
                    </View>

                    {/* STITCH NUTRITION PREVIEW STRIP */}
                    <View
                      style={{
                        flexDirection: "row",
                        alignItems: "center",
                        justifyContent: "space-between",
                        marginTop: 10,
                        paddingTop: 10,
                        borderTopWidth: 1,
                        borderTopColor: theme.border,
                        gap: 8
                      }}
                    >
                      <View>
                        <Text style={[TABULAR_NUMS, { color: theme.primary, fontSize: 16, fontWeight: "900" }]}>
                          {food.kcal !== null ? `${formatNutritionValue(food.kcal, 0)} kcal` : "kcal N/A"}
                        </Text>
                        <Text style={{ color: theme.textMuted, fontSize: 11, fontWeight: "600" }}>per {basisLabel}</Text>
                      </View>

                      <View style={{ flexDirection: "row", gap: 8, alignItems: "center", flex: 1, justifyContent: "flex-end" }}>
                        {[
                          { lbl: "P", val: food.protein, col: theme.proteinColor },
                          { lbl: "C", val: food.carbs, col: theme.carbsColor },
                          { lbl: "F", val: food.fat, col: theme.fatColor }
                        ].map((m) => (
                          <View
                            key={m.lbl}
                            style={{
                              backgroundColor: theme.surfaceContainerLow || theme.surfaceMuted,
                              borderRadius: 8,
                              paddingHorizontal: 7,
                              paddingVertical: 4,
                              alignItems: "center"
                            }}
                          >
                            <Text style={[TABULAR_NUMS, { color: theme.text, fontSize: 11.5, fontWeight: "800" }]}>
                              {m.lbl}: {m.val !== null ? `${formatNutritionValue(m.val, 1)}g` : "—"}
                            </Text>
                          </View>
                        ))}
                        <Text style={{ color: theme.primary, fontSize: 12, fontWeight: "900" }}>→</Text>
                      </View>
                    </View>
                  </TouchableOpacity>
                );
              })
            )}
          </ScrollView>

          <BottomNavBar theme={theme}>
            <BottomNavTab theme={theme} onPress={() => navigatePrimaryTab("home")} icon="⌂">Home</BottomNavTab>
            <BottomNavTab theme={theme} onPress={() => navigatePrimaryTab("scan")} icon="▣">Scan</BottomNavTab>
            <BottomNavTab
              theme={theme}
              onPress={() => navigatePrimaryTab("history")}
              renderIcon={({ color, strokeWidth }) => (
                <DailyNutritionClockIcon color={color} size={22} strokeWidth={strokeWidth} />
              )}
            >Daily Nutrition</BottomNavTab>
            <BottomNavTab theme={theme} onPress={() => navigatePrimaryTab("profile")}>Profile</BottomNavTab>
          </BottomNavBar>
        </View>
      </SafeAreaView>
    );
  }

  if (screen === "product" && selectedProduct) {
    const product = selectedProduct.product || {};
    const favMatch = favoriteFoods.find(
      (f) => f.food_key === `open_food_facts:${selectedProduct.barcode}`
    );
    const productDraftKey = `p:${selectedProduct.scanId}:${selectedProduct.barcode}`;
    return (
      <FoodDetailsScreen
        theme={theme}
        mode="product"
        scannedProduct={selectedProduct}
        userSession={userSession}
        isFavorited={Boolean(favMatch)}
        favoriteRecordId={favMatch?.id ?? null}
        onToggleFavorite={handleToggleFavorite}
        backLabel={getScreenBackLabel("product", resolveCurrentBackOrigin("product"))}
        savedDraft={foodDetailsDraftsRef.current[productDraftKey] || null}
        onDraftChange={(draft) => {
          foodDetailsDraftsRef.current[productDraftKey] = draft;
        }}
        onBack={handleGoBack}
        onBackHome={goHome}
        onGoToDailyNutrition={(targetDate, savedMeal) =>
          openDailyNutrition({
            subTab: "diary",
            dateKey: targetDate || dashboardDate,
            focusMeal: savedMeal || null,
            returnTo: "home"
          })
        }
        onRetryScan={handleRetryProductFromAnalysis}
        onRetryAi={handleRetryAiPrediction}
        isRetryingAi={isRetryingAi}
        onOpenScanner={() => openScanner({ returnTo: screenReturnMap.scanner || "home", preserveReturn: true })}
        onOpenManualProduct={() =>
          openManualEntry(null, {
            initialTab: "custom",
            prefillCustomDraft: {
              customKind: "packaged_product",
              customName: (product.product_name || "").trim(),
              customBrand: (product.brands || "").trim(),
              customBarcode: selectedProduct.barcode,
              customCategory: "Packaged Food"
            }
          })
        }
        onSaveDiaryEntry={handleSaveFoodDetailsToDiary}
        onRequireAuth={(msg) => openAuth(msg, "product")}
      />
    );
  }

  if (screen === "scanner") {
    const switchToAiFoodScan = () => {
      resetScannerState({ clearSelectedProduct: true });
      setScreen("food_recognition");
    };
    const hasBarcodePreviewBounds =
      barcodeCameraMountReady && barcodePreviewBounds.width > 0 && barcodePreviewBounds.height > 0;
    const barcodeFrameRect = computeBarcodeCameraFrameRect(
      barcodePreviewBounds.width,
      barcodePreviewBounds.height
    );

    return (
      <SafeAreaView style={{ flex: 1, backgroundColor: theme.heroCard || "#123828" }}>
        <StatusBar backgroundColor={theme.heroCard || "#123828"} barStyle="light-content" />

        <UnifiedScannerHeader
          theme={theme}
          activeMode="barcode"
          leftLabel={getScreenBackLabel("scanner", resolveCurrentBackOrigin("scanner"))}
          onBack={handleGoBack}
          rightLabel={sessionScanCount > 0 ? `${sessionScanCount} scanned` : "Tips"}
          onRight={() =>
            Alert.alert(
              "Barcode Scanning Tips",
              "Hold your phone 10–15 cm above the barcode in bright lighting. If the barcode is damaged or unlisted, tap Enter Barcode Manually."
            )
          }
          onSelectAiScan={switchToAiFoodScan}
          onSelectBarcodeScan={() => {}}
        />

        <View
          onLayout={(event) => {
            const nextW = Math.round(event?.nativeEvent?.layout?.width || 0);
            const nextH = Math.round(event?.nativeEvent?.layout?.height || 0);
            if (
              nextW > 0 &&
              nextH > 0 &&
              (nextW !== barcodePreviewBounds.width || nextH !== barcodePreviewBounds.height)
            ) {
              setBarcodePreviewBounds({ width: nextW, height: nextH });
            }
          }}
          style={{
            flex: 1,
            marginHorizontal: 16,
            borderRadius: 18,
            overflow: "hidden",
            borderWidth: 1,
            borderColor: "rgba(255,255,255,0.16)",
            backgroundColor: "#0B1E15",
            position: "relative"
          }}
          collapsable={false}
        >
          {hasBarcodePreviewBounds ? (
            <CameraView
              key={`barcode-cam-${scannerSessionKey}`}
              style={{
                position: "absolute",
                top: 0,
                left: 0,
                width: barcodePreviewBounds.width,
                height: barcodePreviewBounds.height
              }}
              facing="back"
              barcodeScannerSettings={{
                barcodeTypes: ["ean13", "ean8", "upc_a", "upc_e"]
              }}
              onMountError={(event) => {
                setCameraError(event?.message || "Camera preview failed to start.");
              }}
              onBarcodeScanned={
                scanned || isFetchingProduct || lookupError || cameraError
                  ? undefined
                  : handleBarcodeScanned
              }
            />
          ) : null}

          {!isFetchingProduct && !lookupError && !cameraError && hasBarcodePreviewBounds && (
            <View
              pointerEvents="none"
              collapsable={false}
              style={{
                position: "absolute",
                top: 0,
                left: 0,
                width: barcodePreviewBounds.width,
                height: barcodePreviewBounds.height,
                zIndex: 2,
                elevation: 2,
                overflow: "hidden",
                backgroundColor: "transparent"
              }}
            >
              <View
                style={{
                  position: "absolute",
                  left: barcodeFrameRect.x,
                  top: barcodeFrameRect.y,
                  width: barcodeFrameRect.width,
                  height: barcodeFrameRect.height,
                  borderRadius: 14,
                  borderWidth: 1,
                  borderColor: "rgba(212, 242, 223, 0.48)",
                  backgroundColor: "transparent"
                }}
              >
                <View style={{ position: "absolute", top: -2, left: -2, width: 22, height: 22, borderTopWidth: 3, borderLeftWidth: 3, borderColor: "#6EE7B7", borderTopLeftRadius: 8 }} />
                <View style={{ position: "absolute", top: -2, right: -2, width: 22, height: 22, borderTopWidth: 3, borderRightWidth: 3, borderColor: "#6EE7B7", borderTopRightRadius: 8 }} />
                <View style={{ position: "absolute", bottom: -2, left: -2, width: 22, height: 22, borderBottomWidth: 3, borderLeftWidth: 3, borderColor: "#6EE7B7", borderBottomLeftRadius: 8 }} />
                <View style={{ position: "absolute", bottom: -2, right: -2, width: 22, height: 22, borderBottomWidth: 3, borderRightWidth: 3, borderColor: "#6EE7B7", borderBottomRightRadius: 8 }} />
                <View
                  style={{
                    position: "absolute",
                    left: barcodeFrameRect.scanLineInset,
                    right: barcodeFrameRect.scanLineInset,
                    top: barcodeFrameRect.scanLineTop,
                    height: 2,
                    borderRadius: 2,
                    backgroundColor: "#34D399",
                    opacity: 0.92
                  }}
                />
              </View>

              <View
                style={{
                  position: "absolute",
                  left: 16,
                  right: 16,
                  top: barcodeFrameRect.pillTop,
                  alignItems: "center"
                }}
              >
                <View
                  style={{
                    paddingHorizontal: 14,
                    paddingVertical: 7,
                    borderRadius: 999,
                    backgroundColor: "rgba(18, 56, 40, 0.92)",
                    borderWidth: 1,
                    borderColor: "rgba(255,255,255,0.18)"
                  }}
                >
                  <Text style={{ color: "#FFFFFF", fontSize: 12.5, fontWeight: "700", textAlign: "center" }}>
                    Place the product barcode inside the frame
                  </Text>
                </View>
              </View>
            </View>
          )}

          {isFetchingProduct && (
            <View style={styles.scannerOverlay}>
              <ActivityIndicator size="large" color="#55E69A" />
              <Text style={styles.overlayTitle}>Fetching product details...</Text>
              <Text style={styles.overlaySubtitle}>
                Checking Open Food Facts & NutriScan AI
              </Text>
            </View>
          )}

          {lookupError && !isFetchingProduct && (
            <View style={styles.scannerOverlay}>
              <View style={[styles.errorModalCard, { backgroundColor: theme.surface, borderWidth: 1, borderColor: theme.border }]}>
                <Text style={[styles.errorModalTitle, { color: theme.text }]}>Lookup Failed</Text>
                <Text style={[styles.errorModalBarcode, { color: theme.primary }]}>
                  Barcode: {lookupError.barcode}
                </Text>
                <Text style={[styles.errorModalMessage, { color: theme.textSecondary }]}>
                  {lookupError.message}
                </Text>

                <TouchableOpacity
                  style={[styles.errorPrimaryBtn, { backgroundColor: theme.primary }]}
                  onPress={handleRetryLookup}
                >
                  <Text style={[styles.errorPrimaryBtnText, { color: theme.primaryText }]}>Retry Lookup</Text>
                </TouchableOpacity>

                <TouchableOpacity
                  style={[styles.errorSecondaryBtn, { backgroundColor: theme.surfaceMuted }]}
                  onPress={() => {
                    const code = lookupError.barcode;
                    resetScannerState();
                    openManualEntry(null, {
                      initialTab: "custom",
                      prefillCustomDraft: {
                        customKind: "packaged_product",
                        customBarcode: code,
                        customCategory: "Packaged Food"
                      }
                    });
                  }}
                >
                  <Text style={[styles.errorSecondaryBtnText, { color: theme.text }]}>Add Product Manually</Text>
                </TouchableOpacity>

                <TouchableOpacity
                  style={styles.errorLinkBtn}
                  onPress={handleRetryScanCamera}
                >
                  <Text style={[styles.errorLinkBtnText, { color: theme.textSecondary }]}>Scan Another Barcode</Text>
                </TouchableOpacity>

                <TouchableOpacity
                  style={styles.errorLinkBtn}
                  onPress={goHome}
                >
                  <Text style={[styles.errorLinkBtnText, { color: theme.textMuted }]}>Back to Home</Text>
                </TouchableOpacity>
              </View>
            </View>
          )}

          {cameraError !== "" && (
            <View style={styles.scannerOverlay}>
              <View style={[styles.errorModalCard, { backgroundColor: theme.surface, borderWidth: 1, borderColor: theme.border }]}>
                <Text style={[styles.errorModalTitle, { color: theme.text }]}>Camera Unavailable</Text>
                <Text style={[styles.errorModalMessage, { color: theme.textSecondary }]}>{cameraError}</Text>
                <TouchableOpacity
                  style={[styles.errorPrimaryBtn, { backgroundColor: theme.primary }]}
                  onPress={handleRetryScanCamera}
                >
                  <Text style={[styles.errorPrimaryBtnText, { color: theme.primaryText }]}>Retry</Text>
                </TouchableOpacity>
                <TouchableOpacity
                  style={styles.errorLinkBtn}
                  onPress={goHome}
                >
                  <Text style={[styles.errorLinkBtnText, { color: theme.textMuted }]}>Back to Home</Text>
                </TouchableOpacity>
              </View>
            </View>
          )}
        </View>

        <View style={{ paddingHorizontal: 16, paddingTop: 10, paddingBottom: 10 }}>
          <TouchableOpacity
            activeOpacity={0.85}
            onPress={() => {
              resetScannerState();
              openManualEntry(null, {
                initialTab: "custom",
                prefillCustomDraft: {
                  customKind: "packaged_product",
                  customCategory: "Packaged Food"
                }
              });
            }}
            style={{
              minHeight: 48,
              borderRadius: 12,
              backgroundColor: theme.heroCardSubtle || "#1D4D39",
              borderWidth: 1,
              borderColor: "rgba(255,255,255,0.22)",
              alignItems: "center",
              justifyContent: "center",
              paddingHorizontal: 16
            }}
          >
            <Text style={{ color: "#FFFFFF", fontSize: 14.5, fontWeight: "800" }}>
              ⌨  Enter Barcode Manually
            </Text>
          </TouchableOpacity>
        </View>

        <BottomNavBar theme={theme}>
          <BottomNavTab theme={theme} onPress={() => navigatePrimaryTab("home")} icon="⌂">Home</BottomNavTab>
          <BottomNavTab theme={theme} active onPress={() => navigatePrimaryTab("scan")} icon="▣">Scan</BottomNavTab>
          <BottomNavTab
            theme={theme}
            onPress={() => navigatePrimaryTab("history")}
            renderIcon={({ color, strokeWidth }) => (
              <DailyNutritionClockIcon color={color} size={22} strokeWidth={strokeWidth} />
            )}
          >Daily Nutrition</BottomNavTab>
          <BottomNavTab theme={theme} onPress={() => navigatePrimaryTab("profile")}>Profile</BottomNavTab>
        </BottomNavBar>
      </SafeAreaView>
    );
  }

  const userName = userSession?.user?.full_name || "";
  const userInitials = buildUserInitials(userSession);
  const todayIntake = Math.round(dashboardSummary?.totals?.calories_kcal || 0);
  const todayGoal = Math.round(dashboardSummary?.goals?.calories_kcal || savedGoals?.calories_kcal || DEFAULT_NUTRITION_GOALS.calories_kcal);
  const todayRemainingKcal = Math.max(0, todayGoal - todayIntake);
  const todayExceededKcal = Math.max(0, todayIntake - todayGoal);
  const todayPct = Math.min(100, Math.max(0, Math.round(dashboardSummary?.progress?.calories_pct || (todayIntake / Math.max(1, todayGoal)) * 100)));
  const todayFiber = dashboardSummary?.totals?.fiber_g ?? 0;
  const fiberGoal = dashboardSummary?.goals?.fiber_g || savedGoals?.fiber_g || DEFAULT_NUTRITION_GOALS.fiber_g;
  const fiberPct = Math.min(100, Math.max(0, Math.round((Number(todayFiber) / Math.max(1, Number(fiberGoal))) * 100)));
  const waterGoal = Math.round(waterData?.goal_ml || savedGoals?.water_ml || DEFAULT_NUTRITION_GOALS.water_ml);
  const waterConsumed = Math.round(waterData?.total_ml || 0);
  const waterBarPct = Math.min(100, Math.max(0, Math.round((waterConsumed / Math.max(1, waterGoal)) * 100)));
  const recentEntries = (dashboardSummary?.recent_entries || diaryEntries || []).slice(0, 3);

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: theme.bg }]}>
      <StatusBar backgroundColor={theme.bg} barStyle={theme.statusBarStyle} />

      <View style={[styles.container, { backgroundColor: theme.bg }]}>
        <ScrollView
          showsVerticalScrollIndicator={false}
          contentContainerStyle={[
            styles.scroll,
            { paddingHorizontal: horizontalPadding }
          ]}
        >
          {/* COMPACT STITCH HEADER */}
          <View style={styles.header}>
            <NutriScanLogo theme={theme} size={38} />

            <View style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
              <TouchableOpacity
                accessibilityLabel="Toggle theme"
                style={[styles.profileButton, { backgroundColor: theme.surface, borderColor: theme.border, width: 40, height: 40 }]}
                onPress={toggleTheme}
              >
                <Text style={{ fontSize: 15 }}>{themeMode === "dark" ? "☀️" : "🌙"}</Text>
              </TouchableOpacity>

              <TouchableOpacity
                accessibilityLabel="Open Settings"
                style={[styles.profileButton, { backgroundColor: theme.surface, borderColor: theme.border, width: 40, height: 40 }]}
                onPress={() => navigateToScreen("settings", { returnTo: "home" })}
              >
                <SettingsGearIcon size={20} color={theme.text} />
              </TouchableOpacity>

              <TouchableOpacity
                accessibilityLabel="Open Profile"
                style={[styles.profileButton, { backgroundColor: theme.primarySoft, borderColor: theme.borderStrong }]}
                onPress={() => navigateToScreen("profile", { returnTo: "home" })}
              >
                <Text style={[styles.profileIcon, { color: theme.primary }]}>{userInitials}</Text>
              </TouchableOpacity>
            </View>
          </View>

          {/* GREETING & DATE */}
          <View style={{ marginBottom: 12 }}>
            <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
              <Text style={{ color: theme.primary, fontSize: 11.5, fontWeight: "800", letterSpacing: 0.5 }}>
                {userName ? `WELCOME BACK, ${userName.toUpperCase()}` : "WELCOME TO NUTRISCAN"}
              </Text>
              <Text style={{ color: theme.textMuted, fontSize: 11.5, fontWeight: "700" }}>
                {formatFriendlyDate(todayIsoDate())}
              </Text>
            </View>
            <Text style={{ color: theme.text, fontSize: compact ? 22 : 24, fontWeight: "900", letterSpacing: -0.4, marginTop: 4 }}>
              Eat better.{" "}
              <Text style={{ color: theme.primary }}>Live healthier.</Text>
            </Text>
          </View>

          {/* PROMINENT SEARCH FOOD BAR (STITCH) */}
          <TouchableOpacity
            activeOpacity={0.85}
            onPress={() => openIndianSearch({ autoFocus: true })}
            accessibilityRole="search"
            accessibilityLabel="Search Indian foods or custom foods"
            style={{
              flexDirection: "row",
              alignItems: "center",
              justifyContent: "space-between",
              minHeight: 50,
              backgroundColor: theme.surface,
              borderRadius: 16,
              borderWidth: 1.5,
              borderColor: theme.borderStrong,
              paddingHorizontal: 14,
              paddingVertical: 10,
              marginBottom: 16
            }}
          >
            <View style={{ flexDirection: "row", alignItems: "center", flex: 1, gap: 10 }}>
              <Text style={{ color: theme.primary, fontSize: 18, fontWeight: "800" }}>⌕</Text>
              <Text style={{ color: theme.textMuted, fontSize: 13.5, fontWeight: "600", flex: 1 }} numberOfLines={1}>
                Search dhokla, dal, paneer, foods...
              </Text>
            </View>
            <View style={{ backgroundColor: theme.primarySoft, paddingHorizontal: 8, paddingVertical: 4, borderRadius: 999 }}>
              <Text style={{ color: theme.primary, fontSize: 11, fontWeight: "800" }}>8,768+</Text>
            </View>
          </TouchableOpacity>

          {/* TODAY'S NUTRITION HERO CARD (STITCH FOREST THEME + PURE-RN RING) */}
          <TouchableOpacity
            activeOpacity={0.92}
            onPress={() => openDailyNutrition({ subTab: "diary", returnTo: "home" })}
            style={{
              backgroundColor: theme.heroCard,
              borderRadius: 20,
              padding: 18,
              marginBottom: 16,
              borderWidth: 1,
              borderColor: "rgba(255,255,255,0.10)"
            }}
          >
            <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
              <Text style={{ color: "#9CE0BE", fontSize: 11, fontWeight: "800", letterSpacing: 0.7 }}>
                TODAY&apos;S NUTRITION
              </Text>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 12 }}>
                <TouchableOpacity onPress={() => navigateToScreen("dashboard", { returnTo: "home" })} hitSlop={{ top: 8, bottom: 8, left: 6, right: 6 }}>
                  <Text style={{ color: "#CBE7D6", fontSize: 12, fontWeight: "700" }}>Today Summary →</Text>
                </TouchableOpacity>
                <Text style={{ color: "#6EE7B7", fontSize: 12.5, fontWeight: "800" }}>Daily Nutrition →</Text>
              </View>
            </View>

            <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginTop: 12, gap: 12 }}>
              <View style={{ flex: 1 }}>
                <Text style={[TABULAR_NUMS, { color: "#FFFFFF", fontSize: compact ? 25 : 28, fontWeight: "900", letterSpacing: -0.5 }]}>
                  {todayIntake}
                  <Text style={{ color: "#A7CDB9", fontSize: 14, fontWeight: "700" }}> / {todayGoal} kcal</Text>
                </Text>
                <Text
                  style={[
                    TABULAR_NUMS,
                    {
                      color: todayExceededKcal > 0 ? "#FCD34D" : "#9CE0BE",
                      fontSize: 13,
                      fontWeight: "800",
                      marginTop: 4
                    }
                  ]}
                >
                  {todayExceededKcal > 0
                    ? `+${todayExceededKcal} kcal over target`
                    : `${todayRemainingKcal} kcal remaining`}
                </Text>
                <Text style={{ color: "#8DB8A2", fontSize: 11.5, fontWeight: "600", marginTop: 2 }}>
                  {!userSession ? "Local offline tracking" : "Synced nutrition log"}
                </Text>
              </View>

              <CalorieProgressRing
                consumed={todayIntake}
                goal={todayGoal}
                size={88}
                strokeWidth={8}
                trackColor="rgba(255,255,255,0.16)"
                progressColor="#34D399"
                exceededColor="#F87171"
              />
            </View>

            <View style={{ height: 6, borderRadius: 999, backgroundColor: "rgba(255,255,255,0.14)", overflow: "hidden", marginTop: 14 }}>
              <View
                style={{
                  height: "100%",
                  width: `${todayPct}%`,
                  backgroundColor: todayExceededKcal > 0 ? "#FBBF24" : "#34D399",
                  borderRadius: 999
                }}
              />
            </View>

            {/* P / C / F MACRO MINI PROGRESS TILES */}
            <View style={{ flexDirection: "row", gap: 8, marginTop: 14 }}>
              {[
                ["Protein", dashboardSummary?.totals?.protein_g || 0, dashboardSummary?.goals?.protein_g || savedGoals?.protein_g || DEFAULT_NUTRITION_GOALS.protein_g, theme.proteinColor],
                ["Carbs", dashboardSummary?.totals?.carbs_g || 0, dashboardSummary?.goals?.carbs_g || savedGoals?.carbs_g || DEFAULT_NUTRITION_GOALS.carbs_g, theme.carbsColor],
                ["Fat", dashboardSummary?.totals?.fat_g || 0, dashboardSummary?.goals?.fat_g || savedGoals?.fat_g || DEFAULT_NUTRITION_GOALS.fat_g, theme.fatColor]
              ].map(([lbl, cur, gol, col]) => {
                const pct = Math.min(100, Math.max(0, Math.round((Number(cur) / Math.max(1, Number(gol))) * 100)));
                return (
                  <View
                    key={lbl}
                    style={{
                      flex: 1,
                      backgroundColor: "rgba(255,255,255,0.08)",
                      borderRadius: 12,
                      paddingHorizontal: 9,
                      paddingVertical: 8
                    }}
                  >
                    <Text style={{ color: "#CBE7D6", fontSize: 11, fontWeight: "700" }}>{lbl}</Text>
                    <Text style={[TABULAR_NUMS, { color: "#FFFFFF", fontSize: 12, fontWeight: "800", marginTop: 2 }]}>
                      {Math.round(cur)}/{Math.round(gol)}g
                    </Text>
                    <View style={{ height: 4, borderRadius: 999, backgroundColor: "rgba(255,255,255,0.16)", overflow: "hidden", marginTop: 5 }}>
                      <View style={{ height: "100%", width: `${pct}%`, backgroundColor: col, borderRadius: 999 }} />
                    </View>
                  </View>
                );
              })}
            </View>

            {/* COMPACT FIBRE ROW */}
            <View
              style={{
                marginTop: 10,
                backgroundColor: "rgba(255,255,255,0.06)",
                borderRadius: 10,
                paddingHorizontal: 10,
                paddingVertical: 7
              }}
            >
              <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
                <Text style={{ color: "#CBE7D6", fontSize: 11.5, fontWeight: "700" }}>Fibre</Text>
                <Text style={[TABULAR_NUMS, { color: "#FFFFFF", fontSize: 11.5, fontWeight: "800" }]}>
                  {Math.round(todayFiber)} / {Math.round(fiberGoal)} g
                </Text>
              </View>
              <View style={{ height: 4, borderRadius: 999, backgroundColor: "rgba(255,255,255,0.14)", overflow: "hidden", marginTop: 4 }}>
                <View style={{ height: "100%", width: `${fiberPct}%`, backgroundColor: theme.fiberColor, borderRadius: 999 }} />
              </View>
            </View>
          </TouchableOpacity>

          {/* SCANNER LAUNCHER CARD */}
          <View
            style={{
              backgroundColor: theme.surface,
              borderColor: theme.border,
              borderWidth: 1,
              borderRadius: 20,
              padding: 16,
              marginBottom: 16
            }}
          >
            <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
              <Text style={{ color: theme.primary, fontSize: 11, fontWeight: "800", letterSpacing: 0.6 }}>
                UNIFIED FOOD SCANNER
              </Text>
              <Text style={{ color: theme.textMuted, fontSize: 11.5, fontWeight: "700" }}>ONNX AI + Barcode</Text>
            </View>

            <Text style={{ color: theme.text, fontSize: 18, fontWeight: "900", marginBottom: 4 }}>
              What&apos;s inside your food?
            </Text>
            <Text style={{ color: theme.textSecondary, fontSize: 13, lineHeight: 18, marginBottom: 12 }}>
              Scan a dish with on-device AI or check packaged barcode NOVA &amp; nutrition details.
            </Text>

            <View style={{ flexDirection: "row", gap: 10 }}>
              <TouchableOpacity
                style={{
                  flex: 1,
                  minHeight: 48,
                  backgroundColor: theme.primary,
                  borderRadius: 12,
                  paddingHorizontal: 12,
                  paddingVertical: 10,
                  justifyContent: "center"
                }}
                onPress={openFoodRecognition}
                activeOpacity={0.85}
              >
                <Text style={{ color: theme.primaryText, fontSize: 13.5, fontWeight: "800" }}>
                  📷  Food Scan
                </Text>
              </TouchableOpacity>

              <TouchableOpacity
                style={{
                  flex: 1,
                  minHeight: 48,
                  backgroundColor: theme.primarySoft,
                  borderColor: theme.borderStrong,
                  borderWidth: 1,
                  borderRadius: 12,
                  paddingHorizontal: 12,
                  paddingVertical: 10,
                  justifyContent: "center"
                }}
                onPress={openScanner}
                activeOpacity={0.85}
              >
                <Text style={{ color: theme.primary, fontSize: 13.5, fontWeight: "800" }}>
                  ⊕  Scan a Product
                </Text>
              </TouchableOpacity>
            </View>
          </View>

          {/* QUICK ACTIONS */}
          <View style={styles.sectionHeader}>
            <Text style={[styles.sectionTitle, { color: theme.text }]}>Quick Actions</Text>
            <Text style={[styles.sectionSub, { color: theme.textMuted }]}>YOUR TOOLS</Text>
          </View>

          <View style={styles.actionGrid}>
            <TouchableOpacity
              style={[styles.actionCard, { backgroundColor: theme.surface, borderColor: theme.border }]}
              onPress={() => openIndianSearch({ autoFocus: true })}
            >
              <View style={[styles.actionIcon, { backgroundColor: theme.primarySoft }]}>
                <Text style={[styles.iconText, { color: theme.primary }]}>⌕</Text>
              </View>
              <Text style={[styles.actionTitle, { color: theme.text }]}>Search Food</Text>
              <Text style={[styles.actionDescription, { color: theme.textSecondary }]}>8,768 Indian foods</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={[styles.actionCard, { backgroundColor: theme.surface, borderColor: theme.border }]}
              onPress={() => openManualEntry(null)}
            >
              <View style={[styles.actionIcon, { backgroundColor: theme.warningBg }]}>
                <Text style={[styles.iconText, { color: theme.warning }]}>✎</Text>
              </View>
              <Text style={[styles.actionTitle, { color: theme.text }]}>Manual Entry</Text>
              <Text style={[styles.actionDescription, { color: theme.textSecondary }]}>Log meal or custom</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={[styles.actionCard, { backgroundColor: theme.surface, borderColor: theme.border }]}
              onPress={() => openWaterWeight("water")}
            >
              <View style={[styles.actionIcon, { backgroundColor: theme.waterBg }]}>
                <Text style={[styles.iconText, { color: theme.waterColor }]}>💧</Text>
              </View>
              <Text style={[styles.actionTitle, { color: theme.text }]}>Water &amp; Weight</Text>
              <Text style={[TABULAR_NUMS, styles.actionDescription, { color: theme.textSecondary }]}>
                {waterConsumed}/{waterGoal} ml
              </Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={[styles.actionCard, { backgroundColor: theme.surface, borderColor: theme.border }]}
              onPress={() => openDailyNutrition({ subTab: "diary", returnTo: "home" })}
            >
              <View style={[styles.actionIcon, { backgroundColor: theme.surfaceMuted }]}>
                <Text style={[styles.iconText, { color: theme.text }]}>▤</Text>
              </View>
              <Text style={[styles.actionTitle, { color: theme.text }]}>Daily Nutrition</Text>
              <Text style={[styles.actionDescription, { color: theme.textSecondary }]}>Meals, favs &amp; scans</Text>
            </TouchableOpacity>
          </View>

          {/* COMPACT WATER INTAKE PREVIEW */}
          <TouchableOpacity
            activeOpacity={0.88}
            onPress={() => openWaterWeight("water")}
            style={{
              backgroundColor: theme.surface,
              borderColor: theme.border,
              borderWidth: 1,
              borderRadius: 18,
              padding: 15,
              marginBottom: 16
            }}
          >
            <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
              <Text style={{ color: theme.text, fontSize: 15, fontWeight: "800" }}>💧 Water Intake</Text>
              <Text style={[TABULAR_NUMS, { color: theme.waterColor, fontSize: 13.5, fontWeight: "800" }]}>
                {waterConsumed} / {waterGoal} ml
              </Text>
            </View>
            <View style={{ height: 6, borderRadius: 999, backgroundColor: theme.surfaceMuted, overflow: "hidden", marginTop: 8 }}>
              <View style={{ height: "100%", width: `${waterBarPct}%`, backgroundColor: theme.waterColor, borderRadius: 999 }} />
            </View>
          </TouchableOpacity>

          {/* RECENT FOOD ACTIVITY */}
          <View style={styles.sectionHeader}>
            <Text style={[styles.sectionTitle, { color: theme.text }]}>Recent Food Activity</Text>
            <View style={{ flexDirection: "row", alignItems: "center", gap: 12 }}>
              <TouchableOpacity onPress={() => navigateToScreen("food_history", { returnTo: "home" })}>
                <Text style={{ color: theme.textSecondary, fontSize: 12.5, fontWeight: "800" }}>All History →</Text>
              </TouchableOpacity>
              <TouchableOpacity onPress={() => openReports("weekly", "home")}>
                <Text style={{ color: theme.primary, fontSize: 12.5, fontWeight: "800" }}>Reports →</Text>
              </TouchableOpacity>
            </View>
          </View>

          <View style={{ backgroundColor: theme.surface, borderColor: theme.border, borderWidth: 1, borderRadius: 18, padding: 15, marginBottom: 16 }}>
            {recentEntries.length === 0 ? (
              <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
                <Text style={{ color: theme.textSecondary, fontSize: 13, flex: 1 }}>
                  No meals logged yet today. Add your first meal to start tracking calories and macros.
                </Text>
                <TouchableOpacity
                  onPress={() => openManualEntry(null)}
                  style={{ backgroundColor: theme.primarySoft, paddingHorizontal: 11, paddingVertical: 8, borderRadius: 10 }}
                >
                  <Text style={{ color: theme.primary, fontSize: 12.5, fontWeight: "800" }}>+ Log Meal</Text>
                </TouchableOpacity>
              </View>
            ) : (
              recentEntries.map((rec, idx, arr) => (
                <TouchableOpacity
                  key={rec.id || idx}
                  onPress={() => setScreen("history")}
                  style={{
                    flexDirection: "row",
                    justifyContent: "space-between",
                    alignItems: "center",
                    paddingVertical: 9,
                    borderBottomWidth: idx === arr.length - 1 ? 0 : 1,
                    borderBottomColor: theme.border
                  }}
                >
                  <View
                    style={{
                      width: 36,
                      height: 36,
                      borderRadius: 10,
                      backgroundColor: theme.primarySoft,
                      alignItems: "center",
                      justifyContent: "center",
                      marginRight: 10
                    }}
                  >
                    <Text style={{ color: theme.primary, fontSize: 14, fontWeight: "900" }}>
                      {String(rec.food_name || "F").trim().charAt(0).toUpperCase() || "F"}
                    </Text>
                  </View>
                  <View style={{ flex: 1, paddingRight: 10 }}>
                    <Text style={{ color: theme.text, fontSize: 14, fontWeight: "700" }} numberOfLines={1}>
                      {rec.food_name}
                    </Text>
                    <Text style={{ color: theme.textMuted, fontSize: 11.5 }} numberOfLines={1}>
                      {formatRecentEntrySubtitle(rec)}
                    </Text>
                  </View>
                  <Text style={[TABULAR_NUMS, { color: theme.primary, fontSize: 13.5, fontWeight: "800" }]}>
                    {rec.calories_kcal !== null && rec.calories_kcal !== undefined ? `${Math.round(rec.calories_kcal)} kcal` : "—"}
                  </Text>
                </TouchableOpacity>
              ))
            )}
          </View>

          {/* NOVA INFO */}
          <View style={styles.sectionHeader}>
            <Text style={[styles.sectionTitle, { color: theme.text }]}>Know your food</Text>
            <Text style={[styles.sectionSub, { color: theme.textMuted }]}>NOVA GUIDE</Text>
          </View>

          <View style={[styles.infoCard, { backgroundColor: theme.surface, borderColor: theme.border }]}>
            <View style={[styles.infoIcon, { backgroundColor: theme.primarySoft }]}>
              <Text style={{ fontSize: 25 }}>🌿</Text>
            </View>
            <View style={{ flex: 1 }}>
              <Text style={[styles.infoTitle, { color: theme.text }]}>Understand food processing</Text>
              <Text style={[styles.infoDescription, { color: theme.textSecondary }]}>
                Discover the four NOVA food processing groups and understand what they mean.
              </Text>
              <TouchableOpacity onPress={() => navigateToScreen("nova_guide", { returnTo: "home" })}>
                <Text style={[styles.learnMore, { color: theme.primary }]}>Explore NOVA guide →</Text>
              </TouchableOpacity>
            </View>
          </View>

          {/* FOOTER */}
          <Text style={[styles.footer, { color: theme.textMuted }]}>
            NUTRISCAN AI  •  SMARTER CHOICES, HEALTHIER LIFE
          </Text>
        </ScrollView>

        {/* BOTTOM NAVIGATION */}
        <BottomNavBar theme={theme}>
          <BottomNavTab theme={theme} active onPress={() => navigatePrimaryTab("home")} icon="⌂">Home</BottomNavTab>
          <BottomNavTab theme={theme} onPress={() => navigatePrimaryTab("scan")} icon="▣">Scan</BottomNavTab>
          <BottomNavTab
            theme={theme}
            onPress={() => navigatePrimaryTab("history")}
            renderIcon={({ color, strokeWidth }) => (
              <DailyNutritionClockIcon color={color} size={22} strokeWidth={strokeWidth} />
            )}
          >Daily Nutrition</BottomNavTab>
          <BottomNavTab theme={theme} onPress={() => navigatePrimaryTab("profile")}>Profile</BottomNavTab>
        </BottomNavBar>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: {
    flex: 1,
    backgroundColor: BG
  },
  container: {
    flex: 1,
    backgroundColor: BG
  },
  scroll: {
    paddingHorizontal: 18,
    paddingTop: 12,
    paddingBottom: 35,
    width: "100%",
    alignSelf: "center",
    maxWidth: 600
  },
  topBar: {
    paddingHorizontal: 20,
    paddingVertical: 16,
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center"
  },
  topBarBack: {
    color: GREEN,
    fontSize: 16,
    fontWeight: "bold"
  },
  topBarTitle: {
    fontSize: 19,
    fontWeight: "bold",
    color: DARK
  },
  topBarAction: {
    color: GREEN,
    fontSize: 14,
    fontWeight: "700"
  },
  noticeBanner: {
    backgroundColor: "#FFF6E6",
    borderRadius: 16,
    padding: 14,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: "#F2D7A6",
    flexDirection: "row",
    alignItems: "center",
    gap: 12
  },
  noticeTitle: {
    color: "#7A4E0B",
    fontSize: 14,
    fontWeight: "800"
  },
  noticeText: {
    color: "#8E6320",
    fontSize: 12,
    marginTop: 2
  },
  noticeRetryBtn: {
    backgroundColor: "#7A4E0B",
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 10
  },
  noticeRetryText: {
    color: "white",
    fontSize: 12,
    fontWeight: "700"
  },
  productImageCard: {
    backgroundColor: "white",
    borderRadius: 22,
    padding: 12,
    marginBottom: 20,
    height: 220,
    justifyContent: "center",
    alignItems: "center",
    borderWidth: 1,
    borderColor: BORDER,
    overflow: "hidden"
  },
  imageLoadingOverlay: {
    position: "absolute",
    top: 12,
    right: 12,
    backgroundColor: "rgba(255,255,255,0.9)",
    borderRadius: 12,
    padding: 6
  },
  productDetailsCard: {
    backgroundColor: DARK,
    borderRadius: 22,
    padding: 22,
    marginBottom: 20
  },
  productTitle: {
    color: "white",
    fontSize: 25,
    fontWeight: "bold",
    marginTop: 12
  },
  aiCard: {
    backgroundColor: "#E5F4EA",
    borderRadius: 20,
    padding: 20,
    marginBottom: 20
  },
  aiNovaValue: {
    color: GREEN,
    fontSize: 35,
    fontWeight: "900",
    marginTop: 10
  },
  aiRetryBtn: {
    backgroundColor: GREEN,
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 10
  },
  aiRetryText: {
    color: "white",
    fontSize: 12,
    fontWeight: "700"
  },
  nutritionHeaderRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 14
  },
  nutritionSectionTitle: {
    color: DARK,
    fontSize: 20,
    fontWeight: "bold"
  },
  nutritionCountBadge: {
    color: GREEN,
    fontSize: 12,
    fontWeight: "700",
    backgroundColor: "#E5F4EA",
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 10
  },
  emptyNutritionCard: {
    backgroundColor: "white",
    borderRadius: 16,
    padding: 16,
    marginBottom: 14,
    borderWidth: 1,
    borderColor: BORDER
  },
  emptyNutritionTitle: {
    color: DARK,
    fontSize: 14,
    fontWeight: "700"
  },
  emptyNutritionText: {
    color: MUTED,
    fontSize: 12,
    marginTop: 4,
    lineHeight: 18
  },
  nutritionGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between"
  },
  nutritionCard: {
    width: "48%",
    backgroundColor: "white",
    borderRadius: 17,
    padding: 18,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: BORDER
  },
  nutritionValue: {
    color: DARK,
    fontSize: 22,
    fontWeight: "bold",
    marginTop: 8
  },
  nutritionValueMissing: {
    fontSize: 15,
    color: MUTED,
    fontWeight: "600"
  },
  nutritionUnit: {
    color: GREEN,
    fontSize: 12,
    marginTop: 4
  },
  nutritionUnitMissing: {
    color: "#A4B3AA"
  },
  ingredientsCard: {
    backgroundColor: "white",
    borderRadius: 18,
    padding: 18,
    marginTop: 8,
    borderWidth: 1,
    borderColor: BORDER
  },
  ingredientsText: {
    color: "#668073",
    fontSize: 13,
    lineHeight: 21,
    marginTop: 10
  },
  scanAgainBtn: {
    backgroundColor: GREEN,
    borderRadius: 15,
    padding: 17,
    alignItems: "center",
    marginTop: 22
  },
  scannerHeader: {
    padding: 20,
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center"
  },
  cameraContainer: {
    flex: 1,
    margin: 16,
    borderRadius: 24,
    overflow: "hidden"
  },
  scanFrame: {
    position: "absolute",
    top: "38%",
    left: "8%",
    right: "8%",
    height: 150,
    borderWidth: 2,
    borderColor: "#55E69A",
    borderRadius: 18,
    justifyContent: "center",
    alignItems: "center"
  },
  scanFrameLabel: {
    color: "white",
    backgroundColor: GREEN,
    padding: 8,
    borderRadius: 8,
    fontWeight: "bold"
  },
  scannerOverlay: {
    ...StyleSheet.absoluteFillObject,
    backgroundColor: "rgba(16, 37, 27, 0.85)",
    justifyContent: "center",
    alignItems: "center",
    padding: 24
  },
  overlayTitle: {
    color: "white",
    fontSize: 17,
    fontWeight: "bold",
    marginTop: 16
  },
  overlaySubtitle: {
    color: "#B9D1C2",
    fontSize: 13,
    marginTop: 6,
    textAlign: "center"
  },
  errorModalCard: {
    width: "100%",
    maxWidth: 340,
    backgroundColor: "white",
    borderRadius: 22,
    padding: 22,
    alignItems: "center"
  },
  errorModalTitle: {
    color: DARK,
    fontSize: 19,
    fontWeight: "800"
  },
  errorModalBarcode: {
    color: GREEN,
    fontSize: 12,
    fontWeight: "700",
    marginTop: 6
  },
  errorModalMessage: {
    color: "#5B6D63",
    fontSize: 13,
    textAlign: "center",
    lineHeight: 20,
    marginTop: 10,
    marginBottom: 18
  },
  errorPrimaryBtn: {
    width: "100%",
    backgroundColor: GREEN,
    borderRadius: 12,
    paddingVertical: 13,
    alignItems: "center",
    marginBottom: 10
  },
  errorPrimaryBtnText: {
    color: "white",
    fontSize: 14,
    fontWeight: "700"
  },
  errorSecondaryBtn: {
    width: "100%",
    backgroundColor: "#E8F4ED",
    borderRadius: 12,
    paddingVertical: 13,
    alignItems: "center",
    marginBottom: 8
  },
  errorSecondaryBtnText: {
    color: DARK,
    fontSize: 14,
    fontWeight: "700"
  },
  errorLinkBtn: {
    paddingVertical: 6
  },
  errorLinkBtnText: {
    color: MUTED,
    fontSize: 13,
    fontWeight: "600"
  },
  header: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 22
  },
  brand: {
    fontSize: 29,
    fontWeight: "900",
    color: DARK,
    letterSpacing: -1
  },
  brandGreen: {
    color: GREEN
  },
  tagline: {
    fontSize: 9,
    color: MUTED,
    letterSpacing: 1.5,
    marginTop: 4,
    fontWeight: "700"
  },
  profileButton: {
    width: 46,
    height: 46,
    borderRadius: 16,
    backgroundColor: "#E4F1E9",
    justifyContent: "center",
    alignItems: "center"
  },
  profileIcon: {
    fontSize: 15,
    fontWeight: "800",
    color: GREEN
  },
  greeting: {
    marginBottom: 25
  },
  greetingSmall: {
    color: GREEN,
    fontSize: 11,
    fontWeight: "800",
    letterSpacing: 1.5
  },
  greetingTitle: {
    fontSize: 34,
    fontWeight: "900",
    color: DARK,
    lineHeight: 40,
    marginTop: 10,
    letterSpacing: -1
  },
  greetingGreen: {
    color: GREEN
  },
  greetingDescription: {
    fontSize: 14,
    color: MUTED,
    lineHeight: 22,
    marginTop: 10
  },
  scanCard: {
    backgroundColor: DARK,
    borderRadius: 25,
    padding: 20,
    marginBottom: 30,
    overflow: "hidden"
  },
  scanTop: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center"
  },
  scanLabel: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#2D5542",
    borderRadius: 20,
    paddingHorizontal: 11,
    paddingVertical: 7
  },
  liveDot: {
    width: 7,
    height: 7,
    borderRadius: 5,
    backgroundColor: "#7EE0A8",
    marginRight: 7
  },
  scanLabelText: {
    color: "#D5F5E1",
    fontSize: 9,
    fontWeight: "800",
    letterSpacing: 1
  },
  scanSymbol: {
    fontSize: 35,
    color: "#8BCBA5"
  },
  scanTitle: {
    fontSize: 27,
    fontWeight: "900",
    color: "#FFFFFF",
    lineHeight: 35,
    marginTop: 15
  },
  scanDescription: {
    color: "#C3D4CA",
    fontSize: 13,
    lineHeight: 20,
    marginTop: 10
  },
  scanButton: {
    backgroundColor: "#FFFFFF",
    borderRadius: 13,
    padding: 16,
    marginTop: 22,
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center"
  },
  scanButtonText: {
    color: DARK,
    fontSize: 14,
    fontWeight: "800"
  },
  scanArrow: {
    color: GREEN,
    fontSize: 21,
    fontWeight: "bold"
  },
  sectionHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 15
  },
  sectionTitle: {
    color: DARK,
    fontSize: 20,
    fontWeight: "800",
    letterSpacing: -0.4
  },
  sectionSub: {
    color: MUTED,
    fontSize: 9,
    fontWeight: "800",
    letterSpacing: 1
  },
  actionGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
    marginBottom: 20
  },
  actionCard: {
    width: "48%",
    backgroundColor: "#FFFFFF",
    borderRadius: 19,
    padding: 17,
    marginBottom: 13,
    borderWidth: 1,
    borderColor: BORDER
  },
  actionIcon: {
    width: 43,
    height: 43,
    borderRadius: 14,
    justifyContent: "center",
    alignItems: "center",
    marginBottom: 15
  },
  iconText: {
    fontSize: 26,
    color: DARK
  },
  actionTitle: {
    color: DARK,
    fontSize: 14,
    fontWeight: "800"
  },
  actionDescription: {
    color: MUTED,
    fontSize: 11,
    marginTop: 5
  },
  infoCard: {
    backgroundColor: "#E9F3EC",
    borderRadius: 19,
    padding: 17,
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 13
  },
  infoIcon: {
    width: 45,
    height: 45,
    borderRadius: 14,
    backgroundColor: "#D6EADB",
    justifyContent: "center",
    alignItems: "center"
  },
  infoTitle: {
    color: DARK,
    fontWeight: "800",
    fontSize: 14
  },
  infoDescription: {
    color: "#668073",
    fontSize: 12,
    lineHeight: 19,
    marginTop: 6
  },
  learnMore: {
    color: GREEN,
    fontSize: 12,
    fontWeight: "800",
    marginTop: 10
  },
  footer: {
    color: "#9AA9A0",
    fontSize: 9,
    textAlign: "center",
    letterSpacing: 1,
    marginTop: 27,
    marginBottom: 10
  },
  bottomNav: {
    height: 65,
    backgroundColor: "#FFFFFF",
    borderTopWidth: 1,
    borderTopColor: "#E9EFEB",
    flexDirection: "row",
    justifyContent: "space-around",
    alignItems: "center",
    paddingBottom: 4
  },
  navItem: {
    alignItems: "center",
    justifyContent: "center",
    flex: 1
  },
  navIcon: {
    color: MUTED,
    fontSize: 22
  },
  navActiveIcon: {
    color: GREEN,
    fontSize: 23,
    fontWeight: "bold"
  },
  navText: {
    fontSize: 10,
    color: MUTED,
    marginTop: 3
  },
  navActiveText: {
    fontSize: 10,
    color: GREEN,
    fontWeight: "800",
    marginTop: 3
  },
  sourceBadge: {
    backgroundColor: "#E5F4EA",
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 10
  },
  sourceBadgeText: {
    color: GREEN,
    fontSize: 11,
    fontWeight: "800"
  },
  searchBarRow: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "white",
    borderRadius: 15,
    borderWidth: 1,
    borderColor: BORDER,
    paddingHorizontal: 14,
    marginBottom: 10
  },
  searchInput: {
    flex: 1,
    height: 46,
    fontSize: 14,
    color: DARK
  },
  searchClearBtn: {
    paddingLeft: 10,
    paddingVertical: 8
  },
  filterChip: {
    backgroundColor: "white",
    borderWidth: 1,
    borderColor: BORDER,
    borderRadius: 18,
    paddingHorizontal: 13,
    paddingVertical: 7
  },
  filterChipSmall: {
    backgroundColor: "white",
    borderWidth: 1,
    borderColor: BORDER,
    borderRadius: 14,
    paddingHorizontal: 11,
    paddingVertical: 5
  },
  filterChipActive: {
    backgroundColor: GREEN,
    borderColor: GREEN
  },
  filterChipText: {
    color: DARK,
    fontSize: 12,
    fontWeight: "700"
  },
  filterChipTextActive: {
    color: "white"
  },
  searchMetaRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 10
  },
  offlineBanner: {
    backgroundColor: "#E9F3EC",
    borderRadius: 12,
    padding: 10,
    marginBottom: 12
  },
  offlineBannerText: {
    color: DARK,
    fontSize: 11,
    fontWeight: "600"
  },
  emptySearchCard: {
    backgroundColor: "white",
    borderRadius: 18,
    padding: 26,
    alignItems: "center",
    borderWidth: 1,
    borderColor: BORDER,
    marginTop: 12
  },
  emptySearchTitle: {
    color: DARK,
    fontSize: 16,
    fontWeight: "800",
    marginTop: 10
  },
  emptySearchText: {
    color: MUTED,
    fontSize: 12,
    textAlign: "center",
    marginTop: 6
  },
  resetFilterBtn: {
    backgroundColor: GREEN,
    borderRadius: 12,
    paddingHorizontal: 16,
    paddingVertical: 10,
    marginTop: 14
  },
  foodResultCard: {
    backgroundColor: "white",
    borderRadius: 17,
    padding: 15,
    marginBottom: 11,
    borderWidth: 1,
    borderColor: BORDER
  },
  foodResultName: {
    color: DARK,
    fontSize: 15,
    fontWeight: "800"
  },
  foodResultMeta: {
    color: MUTED,
    fontSize: 11,
    marginTop: 4
  },
  dietPillLight: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#F2F6F3",
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 10,
    gap: 5
  },
  dietPillDark: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#2D5542",
    paddingHorizontal: 9,
    paddingVertical: 4,
    borderRadius: 10,
    gap: 5
  },
  dietDot: {
    width: 7,
    height: 7,
    borderRadius: 4
  },
  reviewPill: {
    backgroundColor: "#FFF3D9",
    paddingHorizontal: 7,
    paddingVertical: 2,
    borderRadius: 8
  },
  reviewPillText: {
    color: "#8E5B0B",
    fontSize: 10,
    fontWeight: "700"
  },
  foodResultMacros: {
    marginTop: 10,
    paddingTop: 10,
    borderTopWidth: 1,
    borderTopColor: "#F0F4F1",
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    flexWrap: "wrap",
    gap: 6
  },
  foodKcalText: {
    color: GREEN,
    fontSize: 13,
    fontWeight: "800"
  },
  foodMacroSummary: {
    color: DARK,
    fontSize: 12,
    fontWeight: "600"
  },
  statusBadgeBase: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 10
  },
  statusBadgeVerified: {
    backgroundColor: "#E5F4EA"
  },
  statusBadgeUnverified: {
    backgroundColor: "#EEF2F0"
  },
  statusBadgeReview: {
    backgroundColor: "#FFF3D9"
  },
  statusBadgeTextBase: {
    fontSize: 12,
    fontWeight: "700"
  },
  statusBadgeTextVerified: {
    color: GREEN
  },
  statusBadgeTextUnverified: {
    color: "#5C6D64"
  },
  statusBadgeTextReview: {
    color: "#8E5B0B"
  },
  nutritionCardFlagged: {
    backgroundColor: "#FFFBF2",
    borderColor: "#E6B966"
  },
  nutritionValueFlagged: {
    color: "#8E5B0B"
  },
  nutritionUnitFlagged: {
    color: "#9A6914"
  },
  cardWarningText: {
    color: "#8E5B0B",
    fontSize: 10,
    fontWeight: "700",
    marginTop: 6
  },
  typeTagPill: {
    paddingHorizontal: 7,
    paddingVertical: 2,
    borderRadius: 6
  },
  typeTagTraditional: {
    backgroundColor: "#E8F4ED"
  },
  typeTagPackaged: {
    backgroundColor: "#EAF0F8"
  },
  typeTagText: {
    fontSize: 10,
    fontWeight: "700"
  },
  typeTagTextTraditional: {
    color: GREEN
  },
  typeTagTextPackaged: {
    color: "#2C5282"
  },
  dupVariantPill: {
    backgroundColor: "#F2F4F3",
    paddingHorizontal: 7,
    paddingVertical: 2,
    borderRadius: 6
  },
  dupVariantText: {
    color: "#5E6E66",
    fontSize: 10,
    fontWeight: "600"
  },
  unverifiedPill: {
    backgroundColor: "#EEF2F0",
    paddingHorizontal: 7,
    paddingVertical: 2,
    borderRadius: 8
  },
  unverifiedPillText: {
    color: "#5C6D64",
    fontSize: 10,
    fontWeight: "700"
  }
});

class NutriScanErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, message: "" };
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      message: String(error?.message || "Unexpected rendering error.")
    };
  }

  componentDidCatch(error) {
    if (typeof console?.error === "function") {
      console.error("[NutriScan ErrorBoundary]", String(error?.message || error));
    }
  }

  render() {
    if (this.state.hasError) {
      return (
        <SafeAreaView style={{ flex: 1, backgroundColor: BG, justifyContent: "center", padding: 24 }}>
          <View style={{ backgroundColor: "#FFFFFF", borderRadius: 20, padding: 22, borderWidth: 1, borderColor: BORDER }}>
            <Text style={{ color: DARK, fontSize: 19, fontWeight: "900", marginBottom: 8 }}>
              Something went wrong
            </Text>
            <Text style={{ color: "#4B6357", fontSize: 13.5, lineHeight: 20, marginBottom: 18 }}>
              NutriScan paused cleanly to prevent an unexpected close. Tap below to return to the Home screen.
            </Text>
            <TouchableOpacity
              onPress={() => {
                this.setState({ hasError: false, message: "" });
                this.props.onRecoverHome?.();
              }}
              style={{ backgroundColor: GREEN, borderRadius: 12, paddingVertical: 13, alignItems: "center" }}
            >
              <Text style={{ color: "#FFFFFF", fontSize: 14.5, fontWeight: "800" }}>Return to Home</Text>
            </TouchableOpacity>
          </View>
        </SafeAreaView>
      );
    }
    return this.props.children;
  }
}

export default function App() {
  const [recoveryKey, setRecoveryKey] = useState(0);
  return (
    <SafeAreaProvider>
      <NutriScanErrorBoundary onRecoverHome={() => setRecoveryKey((k) => k + 1)}>
        <NutriScanContent key={`nutriscan-root-${recoveryKey}`} />
      </NutriScanErrorBoundary>
    </SafeAreaProvider>
  );
}
