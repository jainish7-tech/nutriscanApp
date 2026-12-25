import AsyncStorage from "@react-native-async-storage/async-storage";

const PREFS_STORE_PREFIX = "nutriscan.preferences.v1";

const TIME_24H_RE = /^([01]\d|2[0-3]):([0-5]\d)$/;

export const WATER_INTERVAL_OPTIONS = Object.freeze([1, 2, 3, 4]);
export const SUMMARY_DAY_OPTIONS = Object.freeze([
  { key: "sunday", label: "Sun" },
  { key: "monday", label: "Mon" },
  { key: "saturday", label: "Sat" }
]);
export const WEIGHT_FREQ_OPTIONS = Object.freeze([
  { key: "daily", label: "Daily" },
  { key: "weekly", label: "Weekly" }
]);

export function createDefaultUserPreferences() {
  return {
    version: "stage2_52.v1",
    notifications: {
      masterEnabled: false,
      mealReminders: {
        breakfast: { enabled: false, time: "08:30" },
        lunch: { enabled: false, time: "13:00" },
        dinner: { enabled: false, time: "20:00" }
      },
      waterReminders: {
        enabled: false,
        intervalHours: 2,
        startTime: "09:00",
        endTime: "21:00"
      },
      weightReminders: {
        enabled: false,
        time: "07:30",
        frequency: "daily"
      },
      weeklySummary: {
        enabled: false,
        day: "sunday",
        time: "19:00"
      }
    }
  };
}

export const DEFAULT_USER_PREFERENCES = createDefaultUserPreferences();

function getPrefsKey(userId = null) {
  const cleanId =
    userId !== null && userId !== undefined && String(userId).trim()
      ? String(userId).trim()
      : "local";
  return `${PREFS_STORE_PREFIX}.${cleanId}`;
}

export function validateTimeHm(timeStr) {
  const clean = typeof timeStr === "string" ? timeStr.trim() : "";
  if (!TIME_24H_RE.test(clean)) {
    return { valid: false, error: "Time must use 24-hour HH:MM format (e.g. 08:30).", time: null };
  }
  return { valid: true, error: "", time: clean };
}

export function formatTime12h(timeStr, fallback = "—") {
  const check = validateTimeHm(timeStr);
  if (!check.valid) return fallback;
  const [hhRaw, mm] = check.time.split(":");
  const hh = Number(hhRaw);
  const period = hh >= 12 ? "PM" : "AM";
  const h12 = hh % 12 === 0 ? 12 : hh % 12;
  return `${h12}:${mm} ${period}`;
}

/**
 * Checks honestly whether native notification scheduling is installed in this binary.
 * In Stage 2.52 JS-only mode on the existing Dev Client APK, no native notification
 * package is installed, so OS alarms/background triggers cannot be scheduled yet.
 */
export function getNotificationCapabilityStatus(runtimeOverride = undefined) {
  if (runtimeOverride && typeof runtimeOverride === "object") {
    return {
      nativeSupported: Boolean(runtimeOverride.nativeSupported),
      canScheduleOSNotifications: Boolean(runtimeOverride.canScheduleOSNotifications),
      mode: runtimeOverride.nativeSupported ? "native_enabled" : "preferences_only",
      badgeLabel: runtimeOverride.nativeSupported ? "Device Alerts Ready" : "Saved Locally Only",
      bannerTitle: runtimeOverride.nativeSupported
        ? "Device notifications enabled"
        : "Device Notifications Unavailable in Current APK",
      bannerMessage:
        runtimeOverride.bannerMessage ||
        (runtimeOverride.nativeSupported
          ? "Reminders are scheduled on this device."
          : "Your reminder toggles and times save locally on this device. Actual background alerts require installing expo-notifications in a future native APK build.")
    };
  }
  return {
    nativeSupported: false,
    canScheduleOSNotifications: false,
    mode: "preferences_only",
    badgeLabel: "Saved Locally Only",
    bannerTitle: "Device Notifications Unavailable in Current APK",
    bannerMessage:
      "Reminder toggles and schedules are saved locally on this device. Actual Android alarms & background notifications require adding expo-notifications in a future APK rebuild."
  };
}

export function sanitizeNotificationPrefs(raw) {
  const def = createDefaultUserPreferences().notifications;
  const src = raw && typeof raw === "object" ? raw : {};

  const sanitizeMeal = (m, defMeal) => ({
    enabled: Boolean(m?.enabled),
    time: validateTimeHm(m?.time).valid ? String(m.time).trim() : defMeal.time
  });

  const meals = src.mealReminders && typeof src.mealReminders === "object" ? src.mealReminders : {};
  const water = src.waterReminders && typeof src.waterReminders === "object" ? src.waterReminders : {};
  const weight = src.weightReminders && typeof src.weightReminders === "object" ? src.weightReminders : {};
  const weekly = src.weeklySummary && typeof src.weeklySummary === "object" ? src.weeklySummary : {};

  const interval = Number(water.intervalHours);
  const startOk = validateTimeHm(water.startTime);
  const endOk = validateTimeHm(water.endTime);

  const validDay = SUMMARY_DAY_OPTIONS.some((d) => d.key === weekly.day) ? weekly.day : def.weeklySummary.day;
  const validFreq = WEIGHT_FREQ_OPTIONS.some((f) => f.key === weight.frequency)
    ? weight.frequency
    : def.weightReminders.frequency;

  return {
    masterEnabled: Boolean(src.masterEnabled),
    mealReminders: {
      breakfast: sanitizeMeal(meals.breakfast, def.mealReminders.breakfast),
      lunch: sanitizeMeal(meals.lunch, def.mealReminders.lunch),
      dinner: sanitizeMeal(meals.dinner, def.mealReminders.dinner)
    },
    waterReminders: {
      enabled: Boolean(water.enabled),
      intervalHours: WATER_INTERVAL_OPTIONS.includes(interval) ? interval : def.waterReminders.intervalHours,
      startTime: startOk.valid ? startOk.time : def.waterReminders.startTime,
      endTime: endOk.valid ? endOk.time : def.waterReminders.endTime
    },
    weightReminders: {
      enabled: Boolean(weight.enabled),
      time: validateTimeHm(weight.time).valid ? String(weight.time).trim() : def.weightReminders.time,
      frequency: validFreq
    },
    weeklySummary: {
      enabled: Boolean(weekly.enabled),
      day: validDay,
      time: validateTimeHm(weekly.time).valid ? String(weekly.time).trim() : def.weeklySummary.time
    }
  };
}

export function validateNotificationPrefs(prefs) {
  if (!prefs || typeof prefs !== "object") {
    return { valid: false, error: "Invalid notification preferences object.", notifications: null };
  }
  const timeChecks = [
    ["Breakfast reminder time", prefs.mealReminders?.breakfast?.time],
    ["Lunch reminder time", prefs.mealReminders?.lunch?.time],
    ["Dinner reminder time", prefs.mealReminders?.dinner?.time],
    ["Hydration start time", prefs.waterReminders?.startTime],
    ["Hydration end time", prefs.waterReminders?.endTime],
    ["Weight reminder time", prefs.weightReminders?.time],
    ["Weekly summary time", prefs.weeklySummary?.time]
  ];
  for (const [label, tVal] of timeChecks) {
    const check = validateTimeHm(tVal);
    if (!check.valid) {
      return { valid: false, error: `${label}: ${check.error}`, notifications: null };
    }
  }
  const startT = prefs.waterReminders.startTime;
  const endT = prefs.waterReminders.endTime;
  if (startT >= endT) {
    return { valid: false, error: "Hydration start time must be earlier than end time.", notifications: null };
  }
  return { valid: true, error: "", notifications: sanitizeNotificationPrefs(prefs) };
}

export async function loadUserPreferences(userId = null, storage = AsyncStorage) {
  const key = getPrefsKey(userId);
  try {
    const raw = await storage.getItem(key);
    if (!raw) return createDefaultUserPreferences();
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object") return createDefaultUserPreferences();
    return {
      version: "stage2_52.v1",
      notifications: sanitizeNotificationPrefs(parsed.notifications)
    };
  } catch {
    return createDefaultUserPreferences();
  }
}

export async function saveUserPreferences(prefsObj, userId = null, storage = AsyncStorage) {
  const next = {
    version: "stage2_52.v1",
    notifications: sanitizeNotificationPrefs(prefsObj?.notifications || prefsObj)
  };
  const key = getPrefsKey(userId);
  try {
    await storage.setItem(key, JSON.stringify(next));
  } catch {
    // Graceful degradation if AsyncStorage write fails transiently
  }
  return next;
}

export async function updateNotificationPreferences(nextNotifications, userId = null, storage = AsyncStorage) {
  const check = validateNotificationPrefs(nextNotifications);
  if (!check.valid) {
    throw new Error(check.error);
  }
  return saveUserPreferences({ notifications: check.notifications }, userId, storage);
}

export async function resetUserPreferences(userId = null, storage = AsyncStorage) {
  const def = createDefaultUserPreferences();
  return saveUserPreferences(def, userId, storage);
}
