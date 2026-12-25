import React, { useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  AppState,
  Image,
  Linking,
  Platform,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  TouchableOpacity,
  View
} from "react-native";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { SafeAreaView } from "react-native-safe-area-context";
import * as ImagePicker from "expo-image-picker";
import { CameraView, useCameraPermissions } from "expo-camera";

import {
  AppCard,
  ErrorBanner,
  PrimaryButton,
  SecondaryButton,
  StatusBadge,
  TopNavBar,
  UnifiedScannerHeader
} from "../components/UiPrimitives.js";
import BottomNavBar, { BottomNavTab, DailyNutritionClockIcon } from "../components/BottomNavBar.js";
import { RADII, SPACING, TABULAR_NUMS, TYPOGRAPHY } from "../theme/designSystem.js";
import {
  AI_PREVIEW_MULTIPLIERS,
  computeAiCameraFrameRect,
  resolveInlineAiCameraMountState,
  scaleAiFoodPreview
} from "../utils/group2UiHelpers.js";
import { MODEL_CLASSES } from "../utils/foodImagePreprocess.js";
import { getRecommendedSearchQueryForClass } from "../utils/foodClassNutritionMap.v1.js";
import { formatNutritionValue } from "../utils/productHelpers.js";
import { formatNutritionStatusLabel, formatRecordTypeLabel } from "../utils/indianFoodSearch.js";
import { calculateScaledNutrition } from "../utils/nutritionCalculator.js";
import {
  attachGuideCropMetadataToAsset,
  computeCameraMountDelayMs,
  computeFoodPreviewFrameStyle,
  executeInAppCameraCapture,
  recordCameraSessionUnmounted,
  requestInAppCameraPermission
} from "../utils/inAppCameraController.js";
import InAppFoodCameraModal from "../components/InAppFoodCameraModal.js";
import {
  cleanupTempImageFile,
  nextFoodScanId,
  recognizeFoodFromImageAsset,
  recordFoodScanDiagnostic,
  releaseFoodRecognitionSessionIfIdle,
  resolveNutritionForFoodClass
} from "../services/foodRecognitionService.js";

/**
 * Stage 2.45 On-Device Indian Food Recognition Screen (MobileNetV3-Large ONNX).
 * Completely independent from packaged-product NOVA classification.
 */
const PENDING_PHOTO_FLOW_KEY = "nutriscan.pending_photo_flow.v1";

export default function FoodRecognitionScreen({
  theme,
  backLabel = "",
  onBack,
  onSwitchToBarcode,
  onNavigateTab,
  onContinueToNutrition,
  onRecordAiScan,
  onOpenManualEntry,
  onOpenIndianSearch
}) {
  const [selectedImage, setSelectedImage] = useState(null);
  const [imagePreviewError, setImagePreviewError] = useState(false);
  const [sourceKind, setSourceKind] = useState("");
  const [pickerActive, setPickerActive] = useState(false);
  const [inAppCameraOpen, setInAppCameraOpen] = useState(false);
  const [cameraPermission, requestCameraPermission, getCameraPermission] = useCameraPermissions();
  const [analyzing, setAnalyzing] = useState(false);
  const [resolvingNutrition, setResolvingNutrition] = useState(false);
  const [nutritionPreview, setNutritionPreview] = useState({ loading: false, resolution: null, classKey: "" });
  const [result, setResult] = useState(null);
  const [manualClassKey, setManualClassKey] = useState("");
  const [previewMultiplier, setPreviewMultiplier] = useState(1);
  const [errorMsg, setErrorMsg] = useState("");
  const scanLockRef = useRef(false);
  const inlineCaptureLockRef = useRef(false);
  const inlineCameraRef = useRef(null);
  const autoPermissionRequestedRef = useRef(false);
  const getCameraPermissionRef = useRef(getCameraPermission);
  getCameraPermissionRef.current = getCameraPermission;
  const previewLookupSeqRef = useRef(0);
  const activePreviewUriRef = useRef(null);
  const activeOriginalUriRef = useRef(null);
  const activeCameraScanIdRef = useRef(null);
  const lastScanContextRef = useRef(null);
  const mountedRef = useRef(true);
  const [appIsForeground, setAppIsForeground] = useState(true);
  const [inlineCameraHandoffReady, setInlineCameraHandoffReady] = useState(false);
  const [inlineCameraReady, setInlineCameraReady] = useState(false);
  const [inlineCameraSessionKey, setInlineCameraSessionKey] = useState(0);
  const [inlineMountError, setInlineMountError] = useState("");
  const [capturingInline, setCapturingInline] = useState(false);
  const [inlinePreviewBounds, setInlinePreviewBounds] = useState({ width: 0, height: 0 });
  const isIdleScannerView = !result && !analyzing && !selectedImage && !errorMsg;
  const hasInlinePreviewBounds = inlinePreviewBounds.width > 0 && inlinePreviewBounds.height > 0;
  const aiFrameRect = computeAiCameraFrameRect(inlinePreviewBounds.width, inlinePreviewBounds.height);
  const shouldMountInlineCamera = resolveInlineAiCameraMountState({
    isIdleScannerView,
    appIsForeground,
    permissionGranted: Boolean(cameraPermission?.granted),
    inAppCameraOpen,
    pickerActive,
    handoffReady: inlineCameraHandoffReady,
    inlineMountError
  });
  const shouldMountInlineCameraRef = useRef(false);
  shouldMountInlineCameraRef.current = Boolean(shouldMountInlineCamera && hasInlinePreviewBounds);

  const activeClassKey = manualClassKey || (result?.isConfirmed ? result.topPrediction.classKey : "");
  const activeClassObj = MODEL_CLASSES.find((c) => c.key === activeClassKey) || null;

  useEffect(() => {
    setPreviewMultiplier(1);
    if (!result || analyzing || !activeClassKey) {
      setNutritionPreview({ loading: false, resolution: null, classKey: "" });
      return;
    }
    const reqId = ++previewLookupSeqRef.current;
    setNutritionPreview((prev) => ({ ...prev, loading: true, classKey: activeClassKey }));
    resolveNutritionForFoodClass(activeClassKey)
      .then((res) => {
        if (!mountedRef.current || previewLookupSeqRef.current !== reqId) return;
        setNutritionPreview({ loading: false, resolution: res, classKey: activeClassKey });
      })
      .catch(() => {
        if (!mountedRef.current || previewLookupSeqRef.current !== reqId) return;
        setNutritionPreview({ loading: false, resolution: null, classKey: activeClassKey });
      });
  }, [result, analyzing, activeClassKey]);

  const clearPendingPhotoFlow = async () => {
    try {
      await AsyncStorage.removeItem(PENDING_PHOTO_FLOW_KEY);
    } catch {
      // Ignore storage cleanup errors safely
    }
  };

  const replaceActivePreviewUri = async (nextUri, rawSourceUri = null, preserveOriginalUri = null) => {
    const prevUri = activePreviewUriRef.current;
    const prevOrig = activeOriginalUriRef.current;
    activePreviewUriRef.current = nextUri || null;
    activeOriginalUriRef.current = preserveOriginalUri || null;
    if (
      rawSourceUri &&
      rawSourceUri !== nextUri &&
      rawSourceUri !== prevUri &&
      rawSourceUri !== preserveOriginalUri
    ) {
      await cleanupTempImageFile(rawSourceUri);
    }
    if (prevUri && prevUri !== nextUri && prevUri !== preserveOriginalUri) {
      await cleanupTempImageFile(prevUri);
    }
    if (prevOrig && prevOrig !== preserveOriginalUri && prevOrig !== nextUri) {
      await cleanupTempImageFile(prevOrig);
    }
  };

  const processAsset = async (asset, kind, scanId = nextFoodScanId()) => {
    if (!mountedRef.current) return;
    setImagePreviewError(false);
    setErrorMsg("");
    setAnalyzing(true);
    try {
      const pred = await recognizeFoodFromImageAsset(asset, {
        keepPreviewFile: true,
        scanId
      });
      if (!mountedRef.current) {
        if (pred?.previewAsset?.uri) await cleanupTempImageFile(pred.previewAsset.uri);
        if (asset?.uri) await cleanupTempImageFile(asset.uri);
        return;
      }

      const isGuideCropped = Boolean(pred?.previewAsset?.guideCropped);
      const nextUri = pred?.previewAsset?.uri || asset.uri;
      const originalUri =
        isGuideCropped && pred?.originalAsset?.uri && pred.originalAsset.uri !== nextUri
          ? pred.originalAsset.uri
          : null;
      const sanitizedPreview = {
        uri: nextUri,
        width: isGuideCropped
          ? Number(pred?.previewAsset?.width) || Number(pred?.previewAsset?.cropRect?.width) || null
          : Number(asset?.width) || Number(pred?.previewAsset?.width) || null,
        height: isGuideCropped
          ? Number(pred?.previewAsset?.height) || Number(pred?.previewAsset?.cropRect?.height) || null
          : Number(asset?.height) || Number(pred?.previewAsset?.height) || null,
        originalUri,
        originalWidth: Number(asset?.width) || Number(pred?.originalAsset?.width) || null,
        originalHeight: Number(asset?.height) || Number(pred?.originalAsset?.height) || null,
        cropWidth: pred?.previewAsset?.cropRect?.width || null,
        cropHeight: pred?.previewAsset?.cropRect?.height || null,
        guideCropped: isGuideCropped,
        isDownscaledPreview: Boolean(pred?.previewAsset?.uri)
      };

      await replaceActivePreviewUri(nextUri, asset?.uri, originalUri);
      if (!mountedRef.current) {
        if (nextUri) await cleanupTempImageFile(nextUri);
        if (originalUri && originalUri !== nextUri) await cleanupTempImageFile(originalUri);
        activePreviewUriRef.current = null;
        activeOriginalUriRef.current = null;
        return;
      }
      setSelectedImage(sanitizedPreview);
      setSourceKind(kind);
      setResult(pred);
      setManualClassKey("");

      recordFoodScanDiagnostic("SCAN_END", {
        scanId,
        kind,
        width: sanitizedPreview.width,
        height: sanitizedPreview.height,
        guideCropped: isGuideCropped,
        topClass: pred?.topPrediction?.classKey,
        confidencePct: pred?.topPrediction?.confidencePct ?? null,
        confirmed: Boolean(pred?.isConfirmed)
      });

      const aiScanClientRequestId = pred?.topPrediction?.classKey
        ? `ai-scan-${Date.now()}-${scanId}-${pred.topPrediction.classKey}`
        : null;
      lastScanContextRef.current = aiScanClientRequestId
        ? {
            scanId,
            clientRequestId: aiScanClientRequestId,
            classKey: pred.topPrediction.classKey,
            displayName: pred.topPrediction.displayName,
            confidencePct: pred.topPrediction.confidencePct ?? null
          }
        : null;

      if (onRecordAiScan && pred?.topPrediction?.classKey) {
        (async () => {
          let nutritionFood = null;
          if (pred.isConfirmed) {
            try {
              const res = await resolveNutritionForFoodClass(pred.topPrediction.classKey);
              if (res?.found && res?.food) {
                nutritionFood = res.food;
              }
            } catch {
              // Keep scan record even if nutrition resolution is unavailable
            }
          }
          onRecordAiScan({
            scanId,
            clientRequestId: aiScanClientRequestId,
            kind,
            prediction: pred,
            nutritionFood
          });
        })();
      }
    } catch (err) {
      if (asset?.uri && asset.uri !== activePreviewUriRef.current) {
        await cleanupTempImageFile(asset.uri);
      }
      recordFoodScanDiagnostic("SCAN_ERROR", {
        scanId,
        kind,
        error: String(err?.message || "Recognition error"),
        stack: String(err?.stack || "").slice(0, 300)
      });
      if (mountedRef.current) {
        setSelectedImage(null);
        replaceActivePreviewUri(null).catch(() => {});
        setResult(null);
        setManualClassKey("");
        setErrorMsg(
          err?.message ||
            "On-device food recognition failed. Ensure this app is running in an EAS Development/Preview Android build with ONNX Runtime Mobile linked."
        );
      }
    } finally {
      if (mountedRef.current) {
        setAnalyzing(false);
      }
    }
  };

  useEffect(() => {
    mountedRef.current = true;
    const appStateSub =
      typeof AppState?.addEventListener === "function"
        ? AppState.addEventListener("change", (nextState) => {
            if (mountedRef.current) {
              setAppIsForeground(nextState === "active");
              if (nextState !== "active") {
                if (shouldMountInlineCameraRef.current) {
                  recordCameraSessionUnmounted();
                }
                setInlineCameraHandoffReady(false);
                setInlineCameraReady(false);
              } else if (typeof getCameraPermissionRef.current === "function") {
                Promise.resolve(getCameraPermissionRef.current()).catch(() => {});
              }
            }
            recordFoodScanDiagnostic("APPSTATE", { appState: nextState });
          })
        : null;

    if (Platform.OS === "android" && typeof ImagePicker.getPendingResultAsync === "function") {
      (async () => {
        if (scanLockRef.current) return;
        scanLockRef.current = true;
        try {
          const pending = await ImagePicker.getPendingResultAsync();
          await clearPendingPhotoFlow();
          if (!mountedRef.current || !pending || pending.canceled || !Array.isArray(pending.assets) || !pending.assets[0]) {
            return;
          }
          const scanId = nextFoodScanId();
          recordFoodScanDiagnostic("PENDING_RECOVERY", {
            scanId,
            width: pending.assets[0].width || null,
            height: pending.assets[0].height || null,
            fileSize: pending.assets[0].fileSize || null
          });
          await processAsset(pending.assets[0], "camera", scanId);
        } catch (err) {
          await clearPendingPhotoFlow();
          recordFoodScanDiagnostic("PENDING_RECOVERY_ERROR", {
            error: String(err?.message || "Pending recovery failed")
          });
          if (mountedRef.current) {
            setErrorMsg(err?.message || "Could not recover photo after camera returned.");
          }
        } finally {
          scanLockRef.current = false;
        }
      })();
    }

    return () => {
      mountedRef.current = false;
      appStateSub?.remove?.();
      activeCameraScanIdRef.current = null;
      inlineCameraRef.current = null;
      inlineCaptureLockRef.current = false;
      if (shouldMountInlineCameraRef.current) {
        shouldMountInlineCameraRef.current = false;
        recordCameraSessionUnmounted();
      }
      const stalePreview = activePreviewUriRef.current;
      const staleOriginal = activeOriginalUriRef.current;
      activePreviewUriRef.current = null;
      activeOriginalUriRef.current = null;
      if (stalePreview) {
        cleanupTempImageFile(stalePreview).catch(() => {});
      }
      if (staleOriginal && staleOriginal !== stalePreview) {
        cleanupTempImageFile(staleOriginal).catch(() => {});
      }
      releaseFoodRecognitionSessionIfIdle({ reason: "screen_unmount" }).catch(() => {});
    };
  }, []);

  useEffect(() => {
    if (
      !isIdleScannerView ||
      !appIsForeground ||
      inAppCameraOpen ||
      pickerActive ||
      !cameraPermission?.granted ||
      Boolean(inlineMountError)
    ) {
      if (shouldMountInlineCameraRef.current) {
        recordCameraSessionUnmounted();
      }
      setInlineCameraHandoffReady(false);
      setInlineCameraReady(false);
      return undefined;
    }
    const delayMs = computeCameraMountDelayMs({ minDelayMs: 180 });
    const timer = setTimeout(() => {
      if (mountedRef.current) {
        setInlineCameraHandoffReady(true);
      }
    }, delayMs);
    return () => {
      clearTimeout(timer);
      if (shouldMountInlineCameraRef.current) {
        recordCameraSessionUnmounted();
      }
      setInlineCameraHandoffReady(false);
      setInlineCameraReady(false);
    };
  }, [
    isIdleScannerView,
    appIsForeground,
    inAppCameraOpen,
    pickerActive,
    cameraPermission?.granted,
    inlineMountError,
    inlineCameraSessionKey
  ]);

  useEffect(() => {
    if (
      !isIdleScannerView ||
      !appIsForeground ||
      inAppCameraOpen ||
      pickerActive ||
      !cameraPermission ||
      cameraPermission.granted ||
      cameraPermission.canAskAgain === false ||
      autoPermissionRequestedRef.current
    ) {
      return;
    }
    autoPermissionRequestedRef.current = true;
    requestInAppCameraPermission({
      currentPermission: cameraPermission,
      requestPermissionFn: requestCameraPermission,
      scanId: null,
      onDiagnostic: recordFoodScanDiagnostic
    }).catch(() => {});
  }, [
    isIdleScannerView,
    appIsForeground,
    inAppCameraOpen,
    pickerActive,
    cameraPermission?.granted,
    cameraPermission?.canAskAgain
  ]);

  const handleOpenInAppCamera = async () => {
    if (scanLockRef.current || analyzing || pickerActive || inAppCameraOpen || capturingInline) return;
    scanLockRef.current = true;
    const scanId = nextFoodScanId();
    activeCameraScanIdRef.current = scanId;
    setErrorMsg("");

    // Primary path: capture directly from the active live inline AI camera preview when ready
    if (
      isIdleScannerView &&
      shouldMountInlineCamera &&
      inlineCameraReady &&
      inlineCameraRef.current &&
      !inlineMountError &&
      cameraPermission?.granted
    ) {
      setCapturingInline(true);
      recordFoodScanDiagnostic("SCAN_START", { scanId, kind: "camera", source: "inline_ai_camera" });
      try {
        const outcome = await executeInAppCameraCapture({
          cameraRef: inlineCameraRef,
          captureLockRef: inlineCaptureLockRef,
          isCameraReady: inlineCameraReady,
          scanId,
          onDiagnostic: recordFoodScanDiagnostic
        });
        if (outcome.captured && outcome.asset && mountedRef.current) {
          const framedAsset = attachGuideCropMetadataToAsset(outcome.asset, inlinePreviewBounds);
          activeCameraScanIdRef.current = null;
          setCapturingInline(false);
          recordFoodScanDiagnostic("RECOGNITION_HANDOFF", {
            scanId,
            kind: "camera",
            source: "inline_ai_camera",
            width: framedAsset?.width || null,
            height: framedAsset?.height || null
          });
          await processAsset(framedAsset, "camera", scanId);
          return;
        }
      } catch (err) {
        recordFoodScanDiagnostic("CAMERA_ERROR", {
          scanId,
          kind: "camera",
          source: "inline_ai_camera",
          error: String(err?.message || "Inline camera capture failed")
        });
        if (mountedRef.current) {
          setInlineCameraReady(false);
          setInlineMountError(err?.message || "Could not capture from live preview. Tap Retry or Take Photo.");
        }
      } finally {
        if (mountedRef.current) {
          setCapturingInline(false);
        }
        scanLockRef.current = false;
      }
      return;
    }

    if (
      isIdleScannerView &&
      appIsForeground &&
      cameraPermission?.granted &&
      !inlineMountError &&
      !inlineCameraReady
    ) {
      activeCameraScanIdRef.current = null;
      scanLockRef.current = false;
      recordFoodScanDiagnostic("CAMERA_WARMING_WAIT", { scanId, kind: "camera", source: "inline_ai_camera" });
      return;
    }

    if (shouldMountInlineCameraRef.current) {
      recordCameraSessionUnmounted();
      setInlineCameraHandoffReady(false);
      setInlineCameraReady(false);
    }

    recordFoodScanDiagnostic("SCAN_START", { scanId, kind: "camera", source: "in_app_camera" });
    try {
      await requestInAppCameraPermission({
        currentPermission: cameraPermission,
        requestPermissionFn: requestCameraPermission,
        scanId,
        onDiagnostic: recordFoodScanDiagnostic
      });
      if (!mountedRef.current) return;
      setInAppCameraOpen(true);
    } catch (err) {
      activeCameraScanIdRef.current = null;
      recordFoodScanDiagnostic("CAMERA_ERROR", {
        scanId,
        kind: "camera",
        source: "in_app_camera",
        error: String(err?.message || "In-app camera permission check failed")
      });
      if (mountedRef.current) {
        setErrorMsg(err?.message || "Could not open in-app camera.");
      }
    } finally {
      scanLockRef.current = false;
    }
  };

  const handleRequestCameraPermissionFromModal = async () => {
    const scanId = activeCameraScanIdRef.current;
    return requestInAppCameraPermission({
      currentPermission: cameraPermission,
      requestPermissionFn: requestCameraPermission,
      scanId,
      onDiagnostic: recordFoodScanDiagnostic
    });
  };

  const handleInAppPhotoCaptured = async (asset) => {
    if (scanLockRef.current || analyzing) return;
    scanLockRef.current = true;
    const scanId = activeCameraScanIdRef.current || nextFoodScanId();
    activeCameraScanIdRef.current = null;
    if (mountedRef.current) {
      setInAppCameraOpen(false);
    }
    try {
      recordFoodScanDiagnostic("RECOGNITION_HANDOFF", {
        scanId,
        kind: "camera",
        source: "in_app_camera",
        width: asset?.width || null,
        height: asset?.height || null
      });
      await processAsset(asset, "camera", scanId);
    } finally {
      scanLockRef.current = false;
    }
  };

  const handleCancelInAppCamera = () => {
    const scanId = activeCameraScanIdRef.current;
    activeCameraScanIdRef.current = null;
    setInAppCameraOpen(false);
    recordFoodScanDiagnostic("PICKER_CANCELLED", {
      scanId,
      kind: "camera",
      source: "in_app_camera"
    });
  };

  const handleSystemCameraFallback = async () => {
    if (scanLockRef.current || analyzing || pickerActive) return;
    scanLockRef.current = true;
    const scanId = nextFoodScanId();
    setErrorMsg("");
    recordFoodScanDiagnostic("SCAN_START", { scanId, kind: "camera", source: "system_camera_fallback" });
    try {
      const perm = await ImagePicker.requestCameraPermissionsAsync();
      if (!perm?.granted) {
        Alert.alert("Camera permission required", "Allow camera access to photograph an Indian dish.");
        return;
      }
      await releaseFoodRecognitionSessionIfIdle({ reason: "external_system_camera", scanId });
      setPickerActive(true);
      await AsyncStorage.setItem(PENDING_PHOTO_FLOW_KEY, "food_recognition").catch(() => {});
      const pick = await ImagePicker.launchCameraAsync({
        mediaTypes: ["images"],
        quality: 1,
        allowsEditing: false
      });
      await clearPendingPhotoFlow();
      if (!mountedRef.current) return;
      setPickerActive(false);

      if (!pick || pick.canceled || !Array.isArray(pick.assets) || !pick.assets[0]) {
        recordFoodScanDiagnostic("PICKER_CANCELLED", { scanId, kind: "camera" });
        return;
      }
      recordFoodScanDiagnostic("PICKER_RETURNED", {
        scanId,
        kind: "camera",
        width: pick.assets[0].width || null,
        height: pick.assets[0].height || null,
        fileSize: pick.assets[0].fileSize || null
      });
      await processAsset(pick.assets[0], "camera", scanId);
    } catch (err) {
      await clearPendingPhotoFlow();
      recordFoodScanDiagnostic("PICKER_ERROR", {
        scanId,
        kind: "camera",
        error: String(err?.message || "Camera error")
      });
      if (mountedRef.current) {
        setPickerActive(false);
        setErrorMsg(err?.message || "Could not open camera or read captured photo.");
      }
    } finally {
      if (mountedRef.current) {
        setPickerActive(false);
      }
      scanLockRef.current = false;
    }
  };

  const handlePickGallery = async () => {
    if (scanLockRef.current || analyzing || pickerActive) return;
    scanLockRef.current = true;
    const scanId = nextFoodScanId();
    setErrorMsg("");
    recordFoodScanDiagnostic("SCAN_START", { scanId, kind: "gallery" });
    try {
      const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
      if (!perm?.granted) {
        Alert.alert("Gallery permission required", "Allow photo library access to choose a food image.");
        return;
      }
      await releaseFoodRecognitionSessionIfIdle({ reason: "external_gallery", scanId });
      setPickerActive(true);
      await AsyncStorage.setItem(PENDING_PHOTO_FLOW_KEY, "food_recognition").catch(() => {});
      const pick = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: ["images"],
        quality: 1,
        allowsEditing: false
      });
      await clearPendingPhotoFlow();
      if (!mountedRef.current) return;
      setPickerActive(false);

      if (!pick || pick.canceled || !Array.isArray(pick.assets) || !pick.assets[0]) {
        recordFoodScanDiagnostic("PICKER_CANCELLED", { scanId, kind: "gallery" });
        return;
      }
      recordFoodScanDiagnostic("PICKER_RETURNED", {
        scanId,
        kind: "gallery",
        width: pick.assets[0].width || null,
        height: pick.assets[0].height || null,
        fileSize: pick.assets[0].fileSize || null
      });
      await processAsset(pick.assets[0], "gallery", scanId);
    } catch (err) {
      await clearPendingPhotoFlow();
      recordFoodScanDiagnostic("PICKER_ERROR", {
        scanId,
        kind: "gallery",
        error: String(err?.message || "Gallery error")
      });
      if (mountedRef.current) {
        setPickerActive(false);
        setErrorMsg(err?.message || "Could not open gallery or read selected image.");
      }
    } finally {
      if (mountedRef.current) {
        setPickerActive(false);
      }
      scanLockRef.current = false;
    }
  };

  const handleContinue = async () => {
    if (!activeClassObj) return;
    setResolvingNutrition(true);
    setErrorMsg("");
    try {
      const match =
        nutritionPreview?.classKey === activeClassObj.key && nutritionPreview?.resolution
          ? nutritionPreview.resolution
          : await resolveNutritionForFoodClass(activeClassObj.key);
      if (match.found && match.food) {
        onContinueToNutrition(match.food, {
          recognizedClass: activeClassObj,
          prediction: result,
          resolution: match,
          imageUri: selectedImage?.uri || null,
          scanClientRequestId: lastScanContextRef.current?.clientRequestId || null,
          confidencePct: result?.topPrediction?.confidencePct ?? null
        });
      } else {
        const recommendedQuery =
          match.recommendedSearchQuery ||
          getRecommendedSearchQueryForClass(activeClassObj.key, activeClassObj.searchQueries[0]);
        const servingHint = match.extensionRecord?.servingDescription
          ? `\n\nTypical reference serving: ${match.extensionRecord.servingDescription}`
          : "";
        const detailMessage =
          (match.message ||
            `"${activeClassObj.displayName}" was not found in the local offline core dataset. You can search the full server database or log custom nutrition.`) +
          servingHint;
        Alert.alert(
          `${activeClassObj.displayName} — Manual Selection Required`,
          detailMessage,
          [
            {
              text: "Search DB",
              onPress: () => onOpenIndianSearch(recommendedQuery)
            },
            {
              text: "Add Manually",
              onPress: () => onOpenManualEntry(activeClassObj.displayName)
            }
          ]
        );
      }
    } catch (err) {
      setErrorMsg(err?.message || "Could not look up nutrition details.");
    } finally {
      setResolvingNutrition(false);
    }
  };

  if (inAppCameraOpen) {
    return (
      <InAppFoodCameraModal
        visible={inAppCameraOpen}
        theme={theme}
        scanId={activeCameraScanIdRef.current}
        permissionGranted={Boolean(cameraPermission?.granted)}
        canAskAgain={cameraPermission?.canAskAgain !== false}
        onRequestPermission={handleRequestCameraPermissionFromModal}
        onCaptureComplete={handleInAppPhotoCaptured}
        onCancel={handleCancelInAppCamera}
        onUseSystemCamera={() => {
          activeCameraScanIdRef.current = null;
          setInAppCameraOpen(false);
          handleSystemCameraFallback();
        }}
        onOpenGallery={() => {
          activeCameraScanIdRef.current = null;
          setInAppCameraOpen(false);
          handlePickGallery();
        }}
        onDiagnostic={recordFoodScanDiagnostic}
      />
    );
  }

  const clearCurrentScan = () => {
    replaceActivePreviewUri(null).catch(() => {});
    lastScanContextRef.current = null;
    setSelectedImage(null);
    setResult(null);
    setManualClassKey("");
    setPreviewMultiplier(1);
    setErrorMsg("");
  };

  const prepareNavigationExit = () => {
    activeCameraScanIdRef.current = null;
    if (shouldMountInlineCameraRef.current) {
      shouldMountInlineCameraRef.current = false;
      recordCameraSessionUnmounted();
    }
    setInlineCameraHandoffReady(false);
    setInlineCameraReady(false);
    setInAppCameraOpen(false);
    scanLockRef.current = false;
  };

  const handleBackNavigation = () => {
    prepareNavigationExit();
    onBack?.();
  };

  const handleTabNavigation = (tab) => {
    prepareNavigationExit();
    onNavigateTab?.(tab);
  };

  const handleSwitchModeToBarcode = () => {
    prepareNavigationExit();
    onSwitchToBarcode?.();
  };

  if (isIdleScannerView) {
    return (
      <SafeAreaView style={{ flex: 1, backgroundColor: theme.heroCard || "#123828" }}>
        <StatusBar
          backgroundColor={theme.heroCard || "#123828"}
          barStyle="light-content"
        />

        <UnifiedScannerHeader
          theme={theme}
          activeMode="ai"
          leftLabel={backLabel || "← Home"}
          onBack={handleBackNavigation}
          rightLabel="Tips"
          onRight={() =>
            Alert.alert(
              "AI Food Scanning Tips",
              "Center a single Indian dish inside the guide box in bright light. Recognizes 15 supported dishes offline."
            )
          }
          onSelectAiScan={() => {}}
          onSelectBarcodeScan={handleSwitchModeToBarcode}
          showModeTabs={typeof onSwitchToBarcode === "function"}
        />

        <View
          onLayout={(event) => {
            const nextW = Math.round(event?.nativeEvent?.layout?.width || 0);
            const nextH = Math.round(event?.nativeEvent?.layout?.height || 0);
            if (
              nextW > 0 &&
              nextH > 0 &&
              (nextW !== inlinePreviewBounds.width || nextH !== inlinePreviewBounds.height)
            ) {
              setInlinePreviewBounds({ width: nextW, height: nextH });
            }
          }}
          collapsable={false}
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
        >
          {shouldMountInlineCamera && hasInlinePreviewBounds ? (
            <CameraView
              ref={inlineCameraRef}
              key={`inline-ai-cam-${inlineCameraSessionKey}`}
              style={{
                position: "absolute",
                top: 0,
                left: 0,
                width: inlinePreviewBounds.width,
                height: inlinePreviewBounds.height
              }}
              facing="back"
              onCameraReady={() => {
                if (mountedRef.current) {
                  setInlineCameraReady(true);
                  setInlineMountError("");
                }
              }}
              onMountError={(ev) => {
                if (mountedRef.current) {
                  setInlineCameraReady(false);
                  setInlineCameraSessionKey((k) => k + 1);
                  setInlineMountError(ev?.message || "Could not start live food preview.");
                }
              }}
            />
          ) : null}

          {hasInlinePreviewBounds && cameraPermission?.granted && !inlineMountError ? (
            <View
              pointerEvents="none"
              collapsable={false}
              style={{
                position: "absolute",
                top: 0,
                left: 0,
                width: inlinePreviewBounds.width,
                height: inlinePreviewBounds.height,
                zIndex: 2,
                elevation: 2,
                overflow: "hidden",
                backgroundColor: "transparent"
              }}
            >
              <View
                style={{
                  position: "absolute",
                  left: aiFrameRect.x,
                  top: aiFrameRect.y,
                  width: aiFrameRect.width,
                  height: aiFrameRect.height,
                  borderRadius: 14,
                  borderWidth: 1,
                  borderColor: "rgba(212, 242, 223, 0.44)",
                  backgroundColor: "transparent"
                }}
              >
                <View style={{ position: "absolute", top: -2, left: -2, width: aiFrameRect.cornerSize, height: aiFrameRect.cornerSize, borderTopWidth: 3, borderLeftWidth: 3, borderColor: "#6EE7B7", borderTopLeftRadius: 8 }} />
                <View style={{ position: "absolute", top: -2, right: -2, width: aiFrameRect.cornerSize, height: aiFrameRect.cornerSize, borderTopWidth: 3, borderRightWidth: 3, borderColor: "#6EE7B7", borderTopRightRadius: 8 }} />
                <View style={{ position: "absolute", bottom: -2, left: -2, width: aiFrameRect.cornerSize, height: aiFrameRect.cornerSize, borderBottomWidth: 3, borderLeftWidth: 3, borderColor: "#6EE7B7", borderBottomLeftRadius: 8 }} />
                <View style={{ position: "absolute", bottom: -2, right: -2, width: aiFrameRect.cornerSize, height: aiFrameRect.cornerSize, borderBottomWidth: 3, borderRightWidth: 3, borderColor: "#6EE7B7", borderBottomRightRadius: 8 }} />
              </View>

              <View
                style={{
                  position: "absolute",
                  left: 16,
                  right: 16,
                  top: aiFrameRect.pillTop,
                  alignItems: "center"
                }}
              >
                <View
                  style={{
                    maxWidth: aiFrameRect.instructionMaxWidth,
                    backgroundColor: "rgba(18, 56, 40, 0.84)",
                    borderWidth: 1,
                    borderColor: "rgba(255,255,255,0.20)",
                    paddingHorizontal: 14,
                    paddingVertical: 7,
                    borderRadius: RADII.pill
                  }}
                >
                  <Text style={{ color: "#FFFFFF", fontSize: 12.5, fontWeight: "800", textAlign: "center" }}>
                    {capturingInline ? "Capturing dish photo…" : "Place your food inside the frame"}
                  </Text>
                </View>

                <View
                  style={{
                    maxWidth: aiFrameRect.instructionMaxWidth,
                    marginTop: 6,
                    backgroundColor: "rgba(11, 31, 22, 0.62)",
                    paddingHorizontal: 10,
                    paddingVertical: 4,
                    borderRadius: RADII.pill
                  }}
                >
                  <Text
                    style={[
                      TYPOGRAPHY.caption,
                      {
                        color: "#F0FDF4",
                        textAlign: "center",
                        lineHeight: 16
                      }
                    ]}
                  >
                    Center a single Indian dish in bright lighting.
                  </Text>
                </View>
              </View>
            </View>
          ) : null}

          {!cameraPermission?.granted && (
            <View
              style={{
                ...StyleSheet.absoluteFillObject,
                zIndex: 3,
                elevation: 3,
                backgroundColor: "rgba(11, 31, 22, 0.84)",
                alignItems: "center",
                justifyContent: "center",
                paddingHorizontal: 22,
                gap: 8
              }}
            >
              <Text style={{ color: "#FFFFFF", fontSize: 15, fontWeight: "800", textAlign: "center" }}>
                Camera Permission Needed
              </Text>
              <Text style={{ color: "#CBE7D6", fontSize: 12.5, textAlign: "center", lineHeight: 18 }}>
                {cameraPermission?.canAskAgain !== false
                  ? "Allow camera access for live food preview, or use Gallery below."
                  : "Camera permission denied. Enable camera access in Android Settings or pick from Gallery."}
              </Text>
              {cameraPermission?.canAskAgain !== false ? (
                <TouchableOpacity
                  onPress={() =>
                    requestInAppCameraPermission({
                      currentPermission: cameraPermission,
                      requestPermissionFn: requestCameraPermission,
                      scanId: null,
                      onDiagnostic: recordFoodScanDiagnostic
                    }).catch(() => {})
                  }
                  style={{
                    marginTop: 4,
                    backgroundColor: theme.primary,
                    paddingHorizontal: 18,
                    paddingVertical: 9,
                    borderRadius: RADII.pill
                  }}
                >
                  <Text style={{ color: "#FFFFFF", fontSize: 13, fontWeight: "800" }}>Allow Camera</Text>
                </TouchableOpacity>
              ) : (
                <View style={{ flexDirection: "row", gap: 8, marginTop: 4 }}>
                  <TouchableOpacity
                    onPress={() => Linking.openSettings?.().catch(() => {})}
                    style={{
                      backgroundColor: theme.primary,
                      paddingHorizontal: 14,
                      paddingVertical: 9,
                      borderRadius: RADII.pill
                    }}
                  >
                    <Text style={{ color: "#FFFFFF", fontSize: 12.5, fontWeight: "800" }}>Open Settings</Text>
                  </TouchableOpacity>
                  <TouchableOpacity
                    onPress={() => Promise.resolve(getCameraPermissionRef.current?.()).catch(() => {})}
                    style={{
                      backgroundColor: "rgba(255,255,255,0.14)",
                      paddingHorizontal: 14,
                      paddingVertical: 9,
                      borderRadius: RADII.pill
                    }}
                  >
                    <Text style={{ color: "#FFFFFF", fontSize: 12.5, fontWeight: "800" }}>Retry Check</Text>
                  </TouchableOpacity>
                </View>
              )}
            </View>
          )}

          {cameraPermission?.granted && Boolean(inlineMountError) && (
            <View
              style={{
                ...StyleSheet.absoluteFillObject,
                zIndex: 3,
                elevation: 3,
                backgroundColor: "rgba(11, 31, 22, 0.86)",
                alignItems: "center",
                justifyContent: "center",
                paddingHorizontal: 22,
                gap: 8
              }}
            >
              <Text style={{ color: "#FFFFFF", fontSize: 15, fontWeight: "800", textAlign: "center" }}>
                Camera Preview Unavailable
              </Text>
              <Text style={{ color: "#CBE7D6", fontSize: 12.5, textAlign: "center", lineHeight: 18 }}>
                {inlineMountError}
              </Text>
              <TouchableOpacity
                onPress={() => {
                  setInlineMountError("");
                  setInlineCameraReady(false);
                  setInlineCameraHandoffReady(false);
                  setInlineCameraSessionKey((k) => k + 1);
                  Promise.resolve(getCameraPermissionRef.current?.()).catch(() => {});
                }}
                style={{
                  marginTop: 4,
                  backgroundColor: theme.primary,
                  paddingHorizontal: 18,
                  paddingVertical: 9,
                  borderRadius: RADII.pill
                }}
              >
                <Text style={{ color: "#FFFFFF", fontSize: 13, fontWeight: "800" }}>Retry Camera</Text>
              </TouchableOpacity>
            </View>
          )}
        </View>

        <View style={{ paddingHorizontal: 16, paddingTop: 10, paddingBottom: 10, flexDirection: "row", gap: 10 }}>
          <PrimaryButton
            theme={theme}
            label="📷 Take Photo"
            onPress={handleOpenInAppCamera}
            disabled={analyzing || pickerActive || inAppCameraOpen || capturingInline}
            style={{ flex: 1, minHeight: 48 }}
          />
          <TouchableOpacity
            activeOpacity={0.85}
            onPress={handlePickGallery}
            disabled={analyzing || pickerActive || inAppCameraOpen || capturingInline}
            style={{
              flex: 1,
              minHeight: 48,
              borderRadius: RADII.md,
              borderWidth: 1,
              borderColor: "rgba(255,255,255,0.24)",
              backgroundColor: theme.heroCardSubtle || "#1D4D39",
              alignItems: "center",
              justifyContent: "center",
              paddingHorizontal: 12,
              opacity: analyzing || pickerActive || inAppCameraOpen ? 0.55 : 1
            }}
          >
            <Text style={{ color: "#FFFFFF", fontSize: 14.5, fontWeight: "800" }}>🖼 Gallery</Text>
          </TouchableOpacity>
        </View>

        {typeof onNavigateTab === "function" && (
          <BottomNavBar theme={theme}>
            <BottomNavTab theme={theme} onPress={() => handleTabNavigation("home")} icon="⌂">Home</BottomNavTab>
            <BottomNavTab theme={theme} active onPress={() => {}} icon="▣">Scan</BottomNavTab>
            <BottomNavTab
              theme={theme}
              onPress={() => handleTabNavigation("history")}
              renderIcon={({ color, strokeWidth }) => (
                <DailyNutritionClockIcon color={color} size={22} strokeWidth={strokeWidth} />
              )}
            >Daily Nutrition</BottomNavTab>
            <BottomNavTab theme={theme} onPress={() => handleTabNavigation("profile")}>Profile</BottomNavTab>
          </BottomNavBar>
        )}
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: theme.bg }}>
      <StatusBar backgroundColor={theme.bg} barStyle={theme.statusBarStyle} />

      <TopNavBar
        theme={theme}
        title={analyzing ? "Analyzing Dish" : result ? "Food Recognition Result" : "Recognize Dish"}
        leftLabel={selectedImage ? (backLabel || "← Exit") : (backLabel || "← Back")}
        onLeft={handleBackNavigation}
        rightLabel={selectedImage ? "← Camera" : undefined}
        onRight={selectedImage ? clearCurrentScan : undefined}
      />

      <ScrollView
        style={{ flex: 1, backgroundColor: theme.bg }}
        contentContainerStyle={{
          padding: SPACING.lg,
          maxWidth: 620,
          width: "100%",
          alignSelf: "center",
          paddingBottom: 40
        }}
      >
        {!analyzing && (
          <AppCard theme={theme} style={{ marginBottom: SPACING.md, padding: SPACING.md }}>
            <View style={{ flexDirection: "row", gap: SPACING.sm }}>
              <PrimaryButton
                theme={theme}
                label="📷 Retake Photo"
                onPress={handleOpenInAppCamera}
                disabled={analyzing || pickerActive || inAppCameraOpen}
                style={{ flex: 1 }}
              />
              <SecondaryButton
                theme={theme}
                label="🖼 Gallery"
                onPress={handlePickGallery}
                disabled={analyzing || pickerActive || inAppCameraOpen}
                style={{ flex: 1 }}
              />
            </View>
          </AppCard>
        )}

        <ErrorBanner theme={theme} message={errorMsg} />

        {Boolean(errorMsg) && !analyzing && !result && (
          <AppCard theme={theme} style={{ marginBottom: SPACING.lg }}>
            <Text style={[TYPOGRAPHY.title, { color: theme.text, marginBottom: SPACING.xs }]}>
              Continue Manually Instead
            </Text>
            <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary, marginBottom: SPACING.sm }]}>
              You can search the Indian Food Database or log a dish manually even if photo scanning fails.
            </Text>
            <View style={{ gap: SPACING.sm }}>
              <SecondaryButton
                theme={theme}
                label="Search Full Indian Food Database"
                onPress={() => onOpenIndianSearch("")}
              />
              <SecondaryButton
                theme={theme}
                label="Enter Dish Manually"
                onPress={() => onOpenManualEntry("")}
              />
            </View>
          </AppCard>
        )}

        {selectedImage && !pickerActive && !analyzing && (
          <AppCard theme={theme} style={{ marginBottom: SPACING.lg, padding: SPACING.md }}>
            {!imagePreviewError ? (
              <View
                style={[
                  computeFoodPreviewFrameStyle(selectedImage.width, selectedImage.height),
                  {
                    borderRadius: RADII.md,
                    backgroundColor: theme.surfaceMuted,
                    overflow: "hidden"
                  }
                ]}
              >
                <Image
                  key={selectedImage.uri}
                  source={{ uri: selectedImage.uri }}
                  style={{ width: "100%", height: "100%" }}
                  resizeMode="contain"
                  resizeMethod="resize"
                  fadeDuration={0}
                  onError={() => setImagePreviewError(true)}
                />
              </View>
            ) : (
              <View
                style={{
                  width: "100%",
                  height: 120,
                  borderRadius: RADII.md,
                  backgroundColor: theme.surfaceMuted,
                  alignItems: "center",
                  justifyContent: "center"
                }}
              >
                <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary }]}>
                  Image preview unavailable on device
                </Text>
              </View>
            )}
            <View style={{ flexDirection: "row", justifyContent: "space-between", marginTop: SPACING.sm }}>
              <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary }]}>
                Source:{" "}
                {sourceKind === "camera"
                  ? selectedImage.guideCropped
                    ? "Camera Guide Frame"
                    : "Camera Capture"
                  : "Gallery Upload"}
              </Text>
              {selectedImage.width && selectedImage.height ? (
                <Text style={[TYPOGRAPHY.caption, { color: theme.textMuted }]}>
                  {selectedImage.guideCropped && selectedImage.originalWidth && selectedImage.originalHeight
                    ? `Guide ${selectedImage.width}×${selectedImage.height} · Raw ${selectedImage.originalWidth}×${selectedImage.originalHeight}`
                    : `${selectedImage.width} × ${selectedImage.height} px`}
                </Text>
              ) : null}
            </View>
          </AppCard>
        )}

        {analyzing && (
          <AppCard theme={theme} style={{ alignItems: "center", paddingVertical: SPACING.xl, marginBottom: SPACING.lg }}>
            <ActivityIndicator size="large" color={theme.primary} />
            <Text style={[TYPOGRAPHY.title, { color: theme.text, marginTop: SPACING.md }]}>
              Analyzing dish locally...
            </Text>
            <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary, marginTop: SPACING.xs }]}>
              Running MobileNetV3-Large ONNX inference (no network needed)
            </Text>
          </AppCard>
        )}

        {result && !analyzing && (
          <>
            {result.warnings.length > 0 && (
              <AppCard
                theme={theme}
                style={{
                  marginBottom: SPACING.lg,
                  backgroundColor: theme.warningBg,
                  borderColor: theme.borderStrong
                }}
              >
                <Text style={[TYPOGRAPHY.title, { color: theme.warning, marginBottom: 4 }]}>
                  {result.isConfirmed ? "Quality Notice" : "Unconfirmed / Low-Confidence Prediction"}
                </Text>
                {result.warnings.map((w, idx) => (
                  <Text key={idx} style={[TYPOGRAPHY.body, { color: theme.text, marginTop: 2 }]}>
                    • {w}
                  </Text>
                ))}
              </AppCard>
            )}

            <AppCard theme={theme} style={{ marginBottom: SPACING.lg }}>
              <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted }]}>TOP PREDICTION</Text>
                <StatusBadge
                  theme={theme}
                  label={result.isConfirmed ? "High Confidence" : "Needs Manual Confirm"}
                  tone={result.isConfirmed ? "success" : "warning"}
                />
              </View>

              <Text style={[TYPOGRAPHY.hero, { color: theme.text, marginTop: SPACING.xs }]}>
                {result.topPrediction.displayName}
              </Text>
              <Text style={[TYPOGRAPHY.h2, TABULAR_NUMS, { color: theme.primary, marginTop: 2 }]}>
                {result.topPrediction.confidencePct.toFixed(1)}% confidence
              </Text>

              <Text style={[TYPOGRAPHY.caption, TABULAR_NUMS, { color: theme.textMuted, marginTop: SPACING.xs }]}>
                {result.timings.loadedFromCache ? "Cached session" : `Loaded in ${result.timings.modelLoadTimeMs} ms`} •
                Preprocess {result.timings.preprocessTimeMs} ms • Infer {result.timings.inferenceTimeMs} ms
              </Text>

              <View style={{ marginTop: SPACING.lg, gap: SPACING.sm }}>
                <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted }]}>TOP 3 CANDIDATES</Text>
                {result.top3.map((cand, rankIdx) => (
                  <TouchableOpacity
                    key={cand.classKey}
                    onPress={() => {
                      setManualClassKey(cand.classKey);
                      setPreviewMultiplier(1);
                    }}
                    style={{
                      padding: SPACING.sm,
                      borderRadius: RADII.md,
                      borderWidth: 1,
                      borderColor: activeClassKey === cand.classKey ? theme.primary : theme.border,
                      backgroundColor: activeClassKey === cand.classKey ? theme.primarySoft : theme.surfaceMuted
                    }}
                  >
                    <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
                      <Text style={[TYPOGRAPHY.title, { color: theme.text }]}>
                        #{rankIdx + 1} {cand.displayName}
                      </Text>
                      <Text style={[TYPOGRAPHY.title, TABULAR_NUMS, { color: theme.primary }]}>
                        {cand.confidencePct.toFixed(1)}%
                      </Text>
                    </View>
                    <View
                      style={{
                        height: 6,
                        borderRadius: RADII.pill,
                        backgroundColor: theme.surface,
                        overflow: "hidden",
                        marginTop: 6
                      }}
                    >
                      <View
                        style={{
                          height: "100%",
                          width: `${Math.min(100, Math.max(2, cand.confidencePct))}%`,
                          backgroundColor: activeClassKey === cand.classKey ? theme.primary : theme.textMuted
                        }}
                      />
                    </View>
                  </TouchableOpacity>
                ))}
              </View>
            </AppCard>

            <AppCard theme={theme} style={{ marginBottom: SPACING.lg }}>
              <Text style={[TYPOGRAPHY.title, { color: theme.text, marginBottom: SPACING.xs }]}>
                {result.isConfirmed ? "Or Choose Correct Dish Manually" : "Select the Correct Dish Manually"}
              </Text>
              <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary, marginBottom: SPACING.sm }]}>
                Tap any of the 15 supported dishes to override the prediction:
              </Text>
              <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
                {MODEL_CLASSES.map((cls) => {
                  const selected = activeClassKey === cls.key;
                  return (
                    <TouchableOpacity
                      key={cls.key}
                      onPress={() => setManualClassKey(cls.key)}
                      style={{
                        paddingHorizontal: 11,
                        paddingVertical: 7,
                        borderRadius: RADII.pill,
                        borderWidth: 1,
                        borderColor: selected ? theme.primary : theme.border,
                        backgroundColor: selected ? theme.primary : theme.surfaceMuted
                      }}
                    >
                      <Text
                        style={{
                          fontSize: 12.5,
                          fontWeight: "700",
                          color: selected ? theme.primaryText : theme.text
                        }}
                      >
                        {cls.displayName}
                      </Text>
                    </TouchableOpacity>
                  );
                })}
              </View>
            </AppCard>

            {activeClassObj && (
              <AppCard theme={theme} style={{ marginBottom: SPACING.lg }}>
                <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 8, gap: 8 }}>
                  <View>
                    <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted }]}>AUTO NUTRITION LOOKUP</Text>
                    <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary }]}>Nutrition Summary</Text>
                  </View>
                  {nutritionPreview.loading ? (
                    <ActivityIndicator size="small" color={theme.primary} />
                  ) : nutritionPreview.resolution?.food ? (
                    <StatusBadge
                      theme={theme}
                      label={formatNutritionStatusLabel(
                        nutritionPreview.resolution.food.nutritionStatus,
                        nutritionPreview.resolution.food.dataQuality
                      )}
                      tone={
                        nutritionPreview.resolution.food.nutritionStatus === "verified" &&
                        !nutritionPreview.resolution.isCalculatedEstimate
                          ? "success"
                          : "warning"
                      }
                    />
                  ) : (
                    <StatusBadge theme={theme} label="Manual Entry" tone="warning" />
                  )}
                </View>

                {nutritionPreview.resolution?.food ? (() => {
                  const pf = nutritionPreview.resolution.food;
                  const scaledPreview = scaleAiFoodPreview(pf, previewMultiplier);
                  const totals = scaledPreview?.totals || {};
                  const heroKcal =
                    totals.calories_kcal !== null && totals.calories_kcal !== undefined
                      ? `${formatNutritionValue(totals.calories_kcal, 0)} kcal`
                      : "kcal N/A";

                  return (
                    <>
                      <Text style={[TYPOGRAPHY.title, { color: theme.text }]}>{pf.name}</Text>
                      <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary, marginTop: 2, marginBottom: SPACING.md }]}>
                        {pf.source} • {formatRecordTypeLabel(pf.recordType)}
                      </Text>

                      {/* Serving Preview Multiplier Pills */}
                      <Text style={[TYPOGRAPHY.micro, { color: theme.textMuted, marginBottom: 6 }]}>
                        SERVING PREVIEW MULTIPLIER
                      </Text>
                      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 6, marginBottom: SPACING.md }}>
                        {AI_PREVIEW_MULTIPLIERS.map((opt) => {
                          const active = previewMultiplier === opt.multiplier;
                          return (
                            <TouchableOpacity
                              key={opt.key}
                              onPress={() => setPreviewMultiplier(opt.multiplier)}
                              style={{
                                minHeight: 34,
                                paddingHorizontal: 11,
                                paddingVertical: 6,
                                borderRadius: RADII.pill,
                                borderWidth: 1,
                                borderColor: active ? theme.primary : theme.border,
                                backgroundColor: active ? theme.primarySoft : theme.surfaceContainerLow || theme.surfaceMuted,
                                justifyContent: "center"
                              }}
                            >
                              <Text
                                style={[
                                  TABULAR_NUMS,
                                  {
                                    fontSize: 12,
                                    fontWeight: "800",
                                    color: active ? theme.primary : theme.textSecondary
                                  }
                                ]}
                              >
                                {opt.shortLabel}
                              </Text>
                            </TouchableOpacity>
                          );
                        })}
                      </View>

                      {/* Stitch Forest Calorie Hero Card */}
                      <View
                        style={{
                          backgroundColor: theme.heroCard || "#123828",
                          borderRadius: RADII.lg,
                          padding: SPACING.md,
                          flexDirection: "row",
                          justifyContent: "space-between",
                          alignItems: "center",
                          gap: 10,
                          marginBottom: SPACING.md
                        }}
                      >
                        <View style={{ flex: 1 }}>
                          <Text style={{ color: "#9CE0BE", fontSize: 11.5, fontWeight: "800", letterSpacing: 0.5 }}>
                            CALORIES
                          </Text>
                          <Text style={{ color: "#CBE7D6", fontSize: 12, marginTop: 2 }}>
                            {scaledPreview?.servingNote || "100 g reference"}
                          </Text>
                        </View>
                        <Text style={[TABULAR_NUMS, { color: "#FFFFFF", fontSize: 22, fontWeight: "900" }]}>
                          {heroKcal}
                        </Text>
                      </View>

                      {/* 4 Macro Tiles (Protein, Carbs, Fat, Fibre) */}
                      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
                        {[
                          { label: "Protein", value: totals.protein_g, color: theme.proteinColor },
                          { label: "Carbs", value: totals.carbs_g, color: theme.carbsColor },
                          { label: "Fat", value: totals.fat_g, color: theme.fatColor },
                          { label: "Fibre", value: totals.fiber_g, color: theme.fiberColor }
                        ].map((m) => (
                          <View
                            key={m.label}
                            style={{
                              width: "48%",
                              flexGrow: 1,
                              backgroundColor: theme.surfaceContainerLow || theme.surfaceMuted,
                              borderRadius: RADII.md,
                              borderWidth: 1,
                              borderColor: theme.border,
                              padding: SPACING.sm
                            }}
                          >
                            <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
                              <Text style={{ color: theme.textSecondary, fontSize: 12, fontWeight: "700" }}>{m.label}</Text>
                              <View style={{ width: 8, height: 8, borderRadius: 99, backgroundColor: m.color }} />
                            </View>
                            <Text style={[TABULAR_NUMS, { color: theme.text, fontSize: 16, fontWeight: "900", marginTop: 4 }]}>
                              {m.value !== null && m.value !== undefined ? `${formatNutritionValue(m.value, 1)} g` : "—"}
                            </Text>
                          </View>
                        ))}
                      </View>

                      {nutritionPreview.resolution.isCalculatedEstimate ||
                      pf.nutritionStatus !== "verified" ? (
                        <Text style={[TYPOGRAPHY.caption, { color: theme.warning, marginTop: SPACING.sm, fontWeight: "600" }]}>
                          {nutritionPreview.resolution.isCalculatedEstimate
                            ? "Calculated recipe estimate (needs verification). Continue to adjust serving or customize manually."
                            : "Flagged/partial database match. Review details or customize values on the next screen."}
                        </Text>
                      ) : null}
                    </>
                  );
                })() : nutritionPreview.loading ? (
                  <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary }]}>
                    Resolving unified Indian food database match...
                  </Text>
                ) : (
                  <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary }]}>
                    Nutrition details are unavailable for this match. Continue to search the unified database or enter nutrition manually.
                  </Text>
                )}
              </AppCard>
            )}

            <PrimaryButton
              theme={theme}
              label={
                activeClassObj
                  ? `Continue to ${activeClassObj.displayName} Nutrition →`
                  : "Select a Dish Above to Continue"
              }
              disabled={!activeClassObj || resolvingNutrition}
              loading={resolvingNutrition}
              onPress={handleContinue}
              style={{ marginBottom: SPACING.sm }}
            />

            <SecondaryButton
              theme={theme}
              label="Search Full Indian Food Database"
              onPress={() =>
                onOpenIndianSearch(
                  activeClassObj
                    ? getRecommendedSearchQueryForClass(activeClassObj.key, activeClassObj.searchQueries[0])
                    : ""
                )
              }
              style={{ marginBottom: SPACING.sm }}
            />

            {activeClassObj && (
              <SecondaryButton
                theme={theme}
                label={`✎ Enter ${activeClassObj.displayName} Manually Instead`}
                onPress={() => onOpenManualEntry(activeClassObj.displayName)}
              />
            )}
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}
