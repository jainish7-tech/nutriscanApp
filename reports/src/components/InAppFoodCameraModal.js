import React, { useContext, useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  BackHandler,
  Platform,
  StatusBar,
  StyleSheet,
  Text,
  TouchableOpacity,
  View
} from "react-native";
import { SafeAreaInsetsContext } from "react-native-safe-area-context";
import { CameraView } from "expo-camera";

import {
  attachGuideCropMetadataToAsset,
  computeCameraMountDelayMs,
  computeCenteredGuideRect,
  executeInAppCameraCapture,
  recordCameraSessionUnmounted
} from "../utils/inAppCameraController.js";
import { RADII, SPACING, TYPOGRAPHY } from "../theme/designSystem.js";

/**
 * Stage 2.49.6 In-App Camera Capture View (`expo-camera` CameraView).
 *
 * Renders full-screen inside the main Activity window (using real safe-area insets
 * and measured `onLayout` bounds) so Android CameraX `PreviewView` fills 100% of
 * the middle viewport behind a transparent green dish-framing overlay.
 */
export default function InAppFoodCameraModal({
  visible = false,
  theme,
  scanId = null,
  permissionGranted = false,
  canAskAgain = true,
  onRequestPermission,
  onCaptureComplete,
  onCancel,
  onUseSystemCamera,
  onOpenGallery,
  onDiagnostic
}) {
  const cameraRef = useRef(null);
  const captureLockRef = useRef(false);
  const mountLoggedRef = useRef(false);
  const mountedRef = useRef(true);
  const [cameraReady, setCameraReady] = useState(false);
  const [modalCameraMountReady, setModalCameraMountReady] = useState(false);
  const [cameraSessionKey, setCameraSessionKey] = useState(0);
  const [capturing, setCapturing] = useState(false);
  const [mountError, setMountError] = useState("");
  const [previewBounds, setPreviewBounds] = useState({ width: 0, height: 0 });

  const safeInsets = useContext(SafeAreaInsetsContext) || {
    top: Platform.OS === "android" ? StatusBar.currentHeight || 0 : 0,
    bottom: 0,
    left: 0,
    right: 0
  };

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      captureLockRef.current = false;
      if (mountLoggedRef.current) {
        mountLoggedRef.current = false;
        recordCameraSessionUnmounted();
      }
    };
  }, []);

  useEffect(() => {
    if (visible && permissionGranted && !mountError) {
      if (!mountLoggedRef.current) {
        mountLoggedRef.current = true;
        setCameraReady(false);
        setMountError("");
        onDiagnostic?.("CAMERA_MOUNT", { scanId, facing: "back", source: "in_app_camera" });
      }
      const delayMs = computeCameraMountDelayMs({ minDelayMs: 180 });
      const timer = setTimeout(() => {
        if (mountedRef.current) {
          setModalCameraMountReady(true);
        }
      }, delayMs);
      return () => {
        clearTimeout(timer);
        if (mountedRef.current) {
          setModalCameraMountReady(false);
          setCameraReady(false);
        }
        recordCameraSessionUnmounted();
      };
    }
    setModalCameraMountReady(false);
    if (!visible && mountLoggedRef.current) {
      mountLoggedRef.current = false;
      recordCameraSessionUnmounted();
      setCameraReady(false);
      setCapturing(false);
      setPreviewBounds({ width: 0, height: 0 });
      captureLockRef.current = false;
    }
    return undefined;
  }, [visible, permissionGranted, scanId, mountError]);

  const handleClose = (reason = "cancelled") => {
    if (capturing) return;
    if (mountLoggedRef.current) {
      mountLoggedRef.current = false;
      recordCameraSessionUnmounted();
      onDiagnostic?.("CAMERA_UNMOUNT", { scanId, reason, source: "in_app_camera" });
    }
    setModalCameraMountReady(false);
    setCameraReady(false);
    setMountError("");
    setPreviewBounds({ width: 0, height: 0 });
    onCancel?.();
  };

  useEffect(() => {
    if (!visible || typeof BackHandler?.addEventListener !== "function") {
      return undefined;
    }
    const sub = BackHandler.addEventListener("hardwareBackPress", () => {
      handleClose("back_button");
      return true;
    });
    return () => sub?.remove?.();
  }, [visible, capturing, scanId]);

  const handleTakePhoto = async () => {
    if (capturing || captureLockRef.current || !cameraReady || mountError) return;
    setCapturing(true);
    setMountError("");
    try {
      const outcome = await executeInAppCameraCapture({
        cameraRef,
        captureLockRef,
        isCameraReady: cameraReady,
        scanId,
        onDiagnostic
      });
      if (outcome.captured && outcome.asset) {
        const framedAsset = attachGuideCropMetadataToAsset(outcome.asset, previewBounds);
        mountLoggedRef.current = false;
        recordCameraSessionUnmounted();
        onDiagnostic?.("CAMERA_UNMOUNT", { scanId, reason: "captured", source: "in_app_camera" });
        onCaptureComplete?.(framedAsset);
      }
    } catch (err) {
      if (mountedRef.current) {
        setMountError(err?.message || "Failed to capture dish photo. Please try again.");
      }
    } finally {
      if (mountedRef.current) {
        setCapturing(false);
      }
    }
  };

  if (!visible) {
    return null;
  }

  const hasMeasuredPreview = previewBounds.width > 0 && previewBounds.height > 0;
  const hasPreviewBounds = hasMeasuredPreview && modalCameraMountReady && !mountError;
  const guideRect = computeCenteredGuideRect(previewBounds.width, previewBounds.height);
  const topInset = Math.max(Number(safeInsets.top) || 0, Platform.OS === "android" ? StatusBar.currentHeight || 0 : 0);
  const bottomInset = Math.max(Number(safeInsets.bottom) || 0, 14);
  const leftInset = Number(safeInsets.left) || 0;
  const rightInset = Number(safeInsets.right) || 0;

  return (
    <View style={[styles.container, { backgroundColor: "#0B1F16" }]}>
      <StatusBar backgroundColor="#0E281C" barStyle="light-content" />

      <View
        style={[
          styles.header,
          {
            paddingTop: topInset + 8,
            paddingLeft: Math.max(SPACING.md, leftInset + 12),
            paddingRight: Math.max(SPACING.md, rightInset + 12)
          }
        ]}
      >
        <View style={styles.headerSideLeft}>
          <TouchableOpacity
            onPress={() => handleClose("cancelled")}
            disabled={capturing}
            style={styles.headerAction}
            hitSlop={{ top: 10, bottom: 10, left: 10, right: 12 }}
          >
            <Text style={styles.headerBtnText}>← Cancel</Text>
          </TouchableOpacity>
        </View>

        <View style={styles.headerCenter}>
          <Text style={styles.headerTitle} numberOfLines={1}>
            Capture Dish
          </Text>
        </View>

        <View style={styles.headerSideRight}>
          <View
            style={[
              styles.readyPill,
              cameraReady ? styles.readyPillActive : styles.readyPillPending
            ]}
          >
            <View
              style={[
                styles.readyDot,
                { backgroundColor: cameraReady ? "#34D399" : "#9BB3A6" }
              ]}
            />
            <Text style={[styles.readyBadge, { color: cameraReady ? "#86EFAC" : "#C5D4CC" }]}>
              {permissionGranted ? (cameraReady ? "Ready" : "Starting…") : "Permission"}
            </Text>
          </View>
        </View>
      </View>

      {!permissionGranted ? (
        <View style={styles.centerCardWrap}>
          <View
            style={[
              styles.card,
              {
                backgroundColor: theme?.surface || "#13261E",
                borderColor: theme?.border || "#2B4638"
              }
            ]}
          >
            <Text style={[TYPOGRAPHY.h2, { color: theme?.text || "#FFFFFF", marginBottom: SPACING.xs }]}>
              Camera Permission Required
            </Text>
            <Text style={[TYPOGRAPHY.body, { color: theme?.textSecondary || "#C5D4CC", marginBottom: SPACING.lg }]}>
              Allow camera access to capture dish photos directly inside NutriScan, or pick a photo from your gallery.
            </Text>
            {canAskAgain && typeof onRequestPermission === "function" ? (
              <TouchableOpacity
                onPress={onRequestPermission}
                style={[styles.primaryAction, { backgroundColor: theme?.primary || "#15804E" }]}
              >
                <Text style={styles.primaryActionText}>Allow Camera</Text>
              </TouchableOpacity>
            ) : null}
            <TouchableOpacity
              onPress={() => {
                handleClose("switch_gallery");
                onOpenGallery?.();
              }}
              style={[styles.secondaryAction, { borderColor: theme?.border || "#3A5A4A" }]}
            >
              <Text style={[styles.secondaryActionText, { color: theme?.text || "#FFFFFF" }]}>
                Choose From Gallery
              </Text>
            </TouchableOpacity>
          </View>
        </View>
      ) : (
        <>
          <View
            style={styles.previewWrap}
            onLayout={(event) => {
              const nextW = Math.round(event?.nativeEvent?.layout?.width || 0);
              const nextH = Math.round(event?.nativeEvent?.layout?.height || 0);
              if (
                nextW > 0 &&
                nextH > 0 &&
                (nextW !== previewBounds.width || nextH !== previewBounds.height)
              ) {
                setPreviewBounds({ width: nextW, height: nextH });
              }
            }}
          >
            {hasPreviewBounds ? (
              <CameraView
                key={`modal-ai-cam-${scanId || 0}-${cameraSessionKey}`}
                ref={cameraRef}
                style={[
                  styles.camera,
                  {
                    width: previewBounds.width,
                    height: previewBounds.height
                  }
                ]}
                facing="back"
                onCameraReady={() => {
                  if (mountedRef.current) {
                    setCameraReady(true);
                    setMountError("");
                  }
                }}
                onMountError={(ev) => {
                  if (mountedRef.current) {
                    setCameraReady(false);
                    setCameraSessionKey((k) => k + 1);
                    setMountError(ev?.message || "Could not start in-app camera preview.");
                  }
                }}
              />
            ) : null}

            {!mountError && hasMeasuredPreview && (
              <View pointerEvents="none" style={styles.guideOverlay}>
                <View
                  style={[
                    styles.guideBox,
                    {
                      left: guideRect.x,
                      top: guideRect.y,
                      width: guideRect.width,
                      height: guideRect.height
                    }
                  ]}
                >
                  <View style={styles.guidePill}>
                    <Text style={styles.guideText}>CENTER DISH IN FRAME</Text>
                  </View>
                </View>
              </View>
            )}

            {capturing && (
              <View style={styles.loadingOverlay}>
                <ActivityIndicator size="large" color="#55E69A" />
                <Text style={styles.loadingText}>Capturing photo…</Text>
              </View>
            )}

            {Boolean(mountError) && !capturing && (
              <View style={styles.loadingOverlay}>
                <View
                  style={[
                    styles.card,
                    {
                      backgroundColor: theme?.surface || "#13261E",
                      borderColor: theme?.border || "#2B4638"
                    }
                  ]}
                >
                  <Text style={[TYPOGRAPHY.title, { color: theme?.text || "#FFFFFF", marginBottom: 6 }]}>
                    Camera Notice
                  </Text>
                  <Text
                    style={[
                      TYPOGRAPHY.caption,
                      { color: theme?.textSecondary || "#C5D4CC", marginBottom: SPACING.md }
                    ]}
                  >
                    {mountError}
                  </Text>
                  {typeof onUseSystemCamera === "function" && (
                    <TouchableOpacity
                      onPress={() => {
                        handleClose("system_fallback");
                        onUseSystemCamera();
                      }}
                      style={[styles.primaryAction, { backgroundColor: theme?.primary || "#15804E" }]}
                    >
                      <Text style={styles.primaryActionText}>Try System Camera</Text>
                    </TouchableOpacity>
                  )}
                  <TouchableOpacity
                    onPress={() => handleClose("error_cancel")}
                    style={[styles.secondaryAction, { borderColor: theme?.border || "#3A5A4A" }]}
                  >
                    <Text style={[styles.secondaryActionText, { color: theme?.text || "#FFFFFF" }]}>Close</Text>
                  </TouchableOpacity>
                </View>
              </View>
            )}
          </View>

          <View
            style={[
              styles.footer,
              {
                paddingBottom: bottomInset + 6,
                paddingLeft: Math.max(SPACING.lg, leftInset + 16),
                paddingRight: Math.max(SPACING.lg, rightInset + 16)
              }
            ]}
          >
            <View style={styles.footerSideLeft}>
              <TouchableOpacity
                onPress={() => handleClose("cancelled")}
                disabled={capturing}
                style={styles.footerSideBtn}
                hitSlop={{ top: 10, bottom: 10, left: 10, right: 10 }}
              >
                <Text style={styles.footerSideText}>Cancel</Text>
              </TouchableOpacity>
            </View>

            <View style={styles.footerCenter}>
              <TouchableOpacity
                onPress={handleTakePhoto}
                disabled={!cameraReady || capturing || Boolean(mountError)}
                activeOpacity={0.85}
                style={[
                  styles.shutterOuter,
                  { opacity: !cameraReady || capturing || mountError ? 0.45 : 1 }
                ]}
              >
                <View style={styles.shutterInner}>
                  {capturing ? (
                    <ActivityIndicator size="small" color="#FFFFFF" />
                  ) : (
                    <Text style={styles.shutterLabel}>SNAP</Text>
                  )}
                </View>
              </TouchableOpacity>
            </View>

            <View style={styles.footerSideRight}>
              <TouchableOpacity
                onPress={() => {
                  handleClose("switch_gallery");
                  onOpenGallery?.();
                }}
                disabled={capturing}
                style={styles.footerSideBtn}
                hitSlop={{ top: 10, bottom: 10, left: 10, right: 10 }}
              >
                <Text style={styles.footerSideText}>Gallery</Text>
              </TouchableOpacity>
            </View>
          </View>
        </>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    width: "100%",
    height: "100%"
  },
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingBottom: 12,
    backgroundColor: "#0E281C",
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: "rgba(52, 211, 153, 0.18)"
  },
  headerSideLeft: {
    flex: 1,
    alignItems: "flex-start"
  },
  headerCenter: {
    flex: 1.3,
    alignItems: "center",
    justifyContent: "center"
  },
  headerSideRight: {
    flex: 1,
    alignItems: "flex-end"
  },
  headerAction: {
    paddingVertical: 6,
    paddingHorizontal: 4
  },
  headerBtnText: {
    color: "#E8F6EE",
    fontSize: 15.5,
    fontWeight: "600"
  },
  headerTitle: {
    color: "#FFFFFF",
    fontSize: 17.5,
    fontWeight: "700",
    letterSpacing: 0.2
  },
  readyPill: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: 9,
    paddingVertical: 4,
    borderRadius: RADII.pill,
    borderWidth: 1
  },
  readyPillActive: {
    backgroundColor: "rgba(21, 128, 78, 0.34)",
    borderColor: "rgba(52, 211, 153, 0.45)"
  },
  readyPillPending: {
    backgroundColor: "rgba(255, 255, 255, 0.08)",
    borderColor: "rgba(197, 212, 204, 0.25)"
  },
  readyDot: {
    width: 6,
    height: 6,
    borderRadius: 3,
    marginRight: 5
  },
  readyBadge: {
    fontSize: 11.5,
    fontWeight: "700"
  },
  previewWrap: {
    flex: 1,
    width: "100%",
    position: "relative",
    overflow: "hidden",
    backgroundColor: "#08140E"
  },
  camera: {
    position: "absolute",
    top: 0,
    left: 0
  },
  guideOverlay: {
    ...StyleSheet.absoluteFillObject,
    zIndex: 2,
    elevation: 2,
    backgroundColor: "transparent"
  },
  guideBox: {
    backgroundColor: "transparent",
    position: "absolute",
    borderWidth: 2.5,
    borderColor: "rgba(52, 211, 153, 0.92)",
    borderRadius: 22,
    alignItems: "center",
    justifyContent: "flex-end",
    paddingBottom: 14
  },
  guidePill: {
    position: "absolute",
    bottom: 14,
    alignSelf: "center",
    backgroundColor: "rgba(11, 31, 22, 0.68)",
    borderWidth: 1,
    borderColor: "rgba(52, 211, 153, 0.38)",
    paddingHorizontal: 12,
    paddingVertical: 5,
    borderRadius: RADII.pill
  },
  guideText: {
    color: "#ECFFF5",
    fontSize: 11.5,
    fontWeight: "700",
    letterSpacing: 0.85
  },
  loadingOverlay: {
    ...StyleSheet.absoluteFillObject,
    zIndex: 4,
    backgroundColor: "rgba(8, 18, 13, 0.76)",
    alignItems: "center",
    justifyContent: "center",
    padding: SPACING.lg
  },
  loadingText: {
    color: "#FFFFFF",
    fontSize: 15,
    fontWeight: "600",
    marginTop: SPACING.sm
  },
  centerCardWrap: {
    flex: 1,
    justifyContent: "center",
    padding: SPACING.lg,
    backgroundColor: "#0B1F16"
  },
  card: {
    width: "100%",
    maxWidth: 420,
    alignSelf: "center",
    borderRadius: RADII.lg,
    borderWidth: 1,
    padding: SPACING.lg
  },
  primaryAction: {
    paddingVertical: 13,
    borderRadius: RADII.md,
    alignItems: "center",
    marginBottom: SPACING.sm
  },
  primaryActionText: {
    color: "#FFFFFF",
    fontSize: 15,
    fontWeight: "700"
  },
  secondaryAction: {
    paddingVertical: 12,
    borderRadius: RADII.md,
    borderWidth: 1,
    alignItems: "center"
  },
  secondaryActionText: {
    fontSize: 14,
    fontWeight: "600"
  },
  footer: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingTop: 14,
    backgroundColor: "#0E281C",
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: "rgba(52, 211, 153, 0.18)"
  },
  footerSideLeft: {
    flex: 1,
    alignItems: "flex-start"
  },
  footerCenter: {
    alignItems: "center",
    justifyContent: "center"
  },
  footerSideRight: {
    flex: 1,
    alignItems: "flex-end"
  },
  footerSideBtn: {
    paddingVertical: 10,
    paddingHorizontal: 14,
    borderRadius: RADII.pill,
    backgroundColor: "rgba(255, 255, 255, 0.08)",
    borderWidth: 1,
    borderColor: "rgba(197, 212, 204, 0.22)"
  },
  footerSideText: {
    color: "#E8F6EE",
    fontSize: 14,
    fontWeight: "600"
  },
  shutterOuter: {
    width: 78,
    height: 78,
    borderRadius: 39,
    borderWidth: 3.5,
    borderColor: "#E8FFF3",
    backgroundColor: "rgba(21, 128, 78, 0.24)",
    alignItems: "center",
    justifyContent: "center"
  },
  shutterInner: {
    width: 62,
    height: 62,
    borderRadius: 31,
    backgroundColor: "#15804E",
    alignItems: "center",
    justifyContent: "center"
  },
  shutterLabel: {
    color: "#FFFFFF",
    fontSize: 12.5,
    fontWeight: "800",
    letterSpacing: 0.75
  }
});
