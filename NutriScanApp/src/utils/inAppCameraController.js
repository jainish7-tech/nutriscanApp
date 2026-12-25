/**
 * Stage 2.49.5 — Pure controller helpers for in-app CameraView food capture.
 *
 * Isolates permission checks, synchronous capture locking, asset normalization,
 * and privacy-safe Metro telemetry so every path is unit-testable in Node
 * without requiring native UI rendering.
 */

export function normalizeCapturedPhotoAsset(photo) {
  if (!photo || typeof photo !== "object") {
    throw new Error("Camera did not return a captured photo.");
  }
  const uri = typeof photo.uri === "string" ? photo.uri.trim() : "";
  if (!uri) {
    throw new Error("Captured camera photo is missing a local URI.");
  }
  const width = Number.isFinite(Number(photo.width)) && Number(photo.width) > 0 ? Number(photo.width) : null;
  const height = Number.isFinite(Number(photo.height)) && Number(photo.height) > 0 ? Number(photo.height) : null;
  const format = typeof photo.format === "string" ? photo.format.toLowerCase() : "";
  const mimeType = format === "png" ? "image/png" : "image/jpeg";

  return {
    uri,
    width,
    height,
    mimeType
  };
}

/**
 * Checks/requests camera permission and emits privacy-safe CAMERA_PERMISSION telemetry.
 */
export async function requestInAppCameraPermission({
  currentPermission = null,
  requestPermissionFn,
  scanId = null,
  onDiagnostic = null
} = {}) {
  let perm = currentPermission;
  if (!perm?.granted && typeof requestPermissionFn === "function") {
    perm = await requestPermissionFn();
  }

  const granted = Boolean(perm?.granted);
  const status = String(perm?.status || (granted ? "granted" : "denied"));
  const canAskAgain = perm?.canAskAgain !== false;

  if (typeof onDiagnostic === "function") {
    onDiagnostic("CAMERA_PERMISSION", {
      scanId,
      granted,
      status,
      canAskAgain,
      source: "in_app_camera"
    });
  }

  return { granted, status, canAskAgain };
}

/**
 * Executes a single serialized `CameraView.takePictureAsync` capture with strict ref lock,
 * zero bridge base64/exif transfer, and privacy-safe CAPTURE_START / CAPTURE_COMPLETE telemetry.
 */
export async function executeInAppCameraCapture({
  cameraRef,
  captureLockRef,
  isCameraReady = true,
  scanId = null,
  onDiagnostic = null
} = {}) {
  const lock = captureLockRef || { current: false };
  if (lock.current) {
    return { captured: false, blocked: true, reason: "capture_locked", asset: null };
  }
  if (!isCameraReady) {
    return { captured: false, blocked: true, reason: "camera_not_ready", asset: null };
  }
  const cam = cameraRef?.current;
  if (!cam || typeof cam.takePictureAsync !== "function") {
    throw new Error("In-app camera preview is not ready yet.");
  }

  lock.current = true;
  if (typeof onDiagnostic === "function") {
    onDiagnostic("CAPTURE_START", { scanId, source: "in_app_camera" });
  }

  try {
    const rawPhoto = await cam.takePictureAsync({
      quality: 1,
      base64: false,
      exif: false,
      shutterSound: false
    });
    const asset = normalizeCapturedPhotoAsset(rawPhoto);

    if (typeof onDiagnostic === "function") {
      onDiagnostic("CAPTURE_COMPLETE", {
        scanId,
        width: asset.width,
        height: asset.height,
        source: "in_app_camera"
      });
    }

    return { captured: true, blocked: false, reason: "ok", asset };
  } finally {
    lock.current = false;
  }
}

/**
 * Computes responsive square guide-frame dimensions from measured preview bounds
 * so the green scanning box stays centered and unobstructed across Android phone sizes.
 */
export function computeCameraGuideBoxSize(previewWidth, previewHeight) {
  const w = Number(previewWidth) || 0;
  const h = Number(previewHeight) || 0;
  if (w <= 0 || h <= 0) return 260;
  const candidate = Math.min(Math.round(w * 0.76), Math.round(h * 0.64), 320);
  if (Math.min(w, h) < 180) {
    return Math.max(1, Math.min(Math.round(w), Math.round(h), candidate));
  }
  return Math.max(180, candidate);
}

/**
 * Computes the exact horizontally and vertically centered square guide rectangle
 * inside the measured CameraView bounds.
 */
export function computeCenteredGuideRect(previewWidth, previewHeight) {
  const w = Math.max(0, Math.round(Number(previewWidth) || 0));
  const h = Math.max(0, Math.round(Number(previewHeight) || 0));
  if (w <= 0 || h <= 0) {
    return { x: 0, y: 0, width: 0, height: 0 };
  }
  const side = computeCameraGuideBoxSize(w, h);
  const x = Math.round((w - side) / 2);
  const y = Math.round((h - side) / 2);
  return { x, y, width: side, height: side };
}

/**
 * Translates a guide rectangle inside CameraView (`previewWidth` x `previewHeight`,
 * Android CameraX `PreviewView` default `FILL_CENTER` / `cover`) into the oriented
 * captured image's pixel coordinate system (`imageWidth` x `imageHeight`).
 * Returns `null` if valid exact mapping cannot be established.
 */
export function mapGuideRectToImageCrop({
  previewWidth,
  previewHeight,
  guideRect,
  imageWidth,
  imageHeight,
  scaleMode = "cover"
} = {}) {
  const vw = Number(previewWidth);
  const vh = Number(previewHeight);
  const iw = Number(imageWidth);
  const ih = Number(imageHeight);
  if (!guideRect || typeof guideRect !== "object") return null;

  const gx = Number(guideRect.x);
  const gy = Number(guideRect.y);
  const gw = Number(guideRect.width);
  const gh = Number(guideRect.height);

  if (
    !Number.isFinite(vw) || vw <= 0 ||
    !Number.isFinite(vh) || vh <= 0 ||
    !Number.isFinite(iw) || iw <= 0 ||
    !Number.isFinite(ih) || ih <= 0 ||
    !Number.isFinite(gx) ||
    !Number.isFinite(gy) ||
    !Number.isFinite(gw) || gw <= 0 ||
    !Number.isFinite(gh) || gh <= 0
  ) {
    return null;
  }

  // ExpoCameraView without `ratio` uses PreviewView.ScaleType.FILL_CENTER ("cover");
  // "contain" corresponds to FIT_CENTER if ever needed.
  const scale =
    scaleMode === "contain"
      ? Math.min(vw / iw, vh / ih)
      : Math.max(vw / iw, vh / ih);

  if (!Number.isFinite(scale) || scale <= 0) return null;

  const offsetX = (vw - iw * scale) / 2;
  const offsetY = (vh - ih * scale) / 2;

  const rawLeft = (gx - offsetX) / scale;
  const rawTop = (gy - offsetY) / scale;
  const rawWidth = gw / scale;
  const rawHeight = gh / scale;

  const originX = Math.max(0, Math.min(iw - 1, Math.round(rawLeft)));
  const originY = Math.max(0, Math.min(ih - 1, Math.round(rawTop)));
  const maxW = iw - originX;
  const maxH = ih - originY;

  let width = Math.max(1, Math.min(maxW, Math.round(rawWidth)));
  let height = Math.max(1, Math.min(maxH, Math.round(rawHeight)));

  // Preserve exact 1:1 square crop when the guide rectangle is square.
  if (Math.abs(gw - gh) <= 1) {
    const sqSide = Math.max(1, Math.min(width, height, maxW, maxH));
    width = sqSide;
    height = sqSide;
  }

  return {
    originX,
    originY,
    width,
    height,
    imageWidth: iw,
    imageHeight: ih,
    leftFrac: originX / iw,
    topFrac: originY / ih,
    widthFrac: width / iw,
    heightFrac: height / ih,
    previewWidth: vw,
    previewHeight: vh,
    previewScale: scale,
    scaleMode
  };
}

/**
 * Attaches guide-frame & image-space crop coordinates to a captured asset when
 * both measured preview bounds and image dimensions are available.
 */
export function attachGuideCropMetadataToAsset(asset, previewBounds) {
  if (!asset || typeof asset !== "object") return asset;
  const vw = Number(previewBounds?.width);
  const vh = Number(previewBounds?.height);
  if (!Number.isFinite(vw) || vw <= 0 || !Number.isFinite(vh) || vh <= 0) {
    return asset;
  }
  const guideRect = computeCenteredGuideRect(vw, vh);
  const guideCropRect = mapGuideRectToImageCrop({
    previewWidth: vw,
    previewHeight: vh,
    guideRect,
    imageWidth: asset.width,
    imageHeight: asset.height,
    scaleMode: "cover"
  });
  return {
    ...asset,
    previewBounds: { width: vw, height: vh },
    guideRect,
    guideCropRect
  };
}

/**
 * Computes responsive preview wrapper style for FoodRecognitionScreen so portrait
 * (including tall 1080x2400 screenshots), landscape, and square images all render
 * centered across full card width without left-pinning, stretching, or cover-cropping.
 */
export function computeFoodPreviewFrameStyle(
  imageWidth,
  imageHeight,
  { portraitHeight = 320, maxHeight = 360 } = {}
) {
  const w = Number(imageWidth);
  const h = Number(imageHeight);
  if (!Number.isFinite(w) || w <= 0 || !Number.isFinite(h) || h <= 0) {
    return {
      width: "100%",
      height: portraitHeight,
      alignItems: "center",
      justifyContent: "center"
    };
  }
  const ratio = w / h;
  if (ratio < 0.95) {
    // Tall/portrait images use a full-width bounded height container with inner contain centering
    // so React Native Yoga never shrinks container width to the left side when clamping maxHeight.
    return {
      width: "100%",
      height: portraitHeight,
      alignItems: "center",
      justifyContent: "center"
    };
  }
  return {
    width: "100%",
    aspectRatio: Math.min(2.4, ratio),
    maxHeight,
    alignSelf: "center",
    alignItems: "center",
    justifyContent: "center"
  };
}

export const CAMERA_TEARDOWN_COOLDOWN_MS = 240;

let lastCameraUnmountAtMs = 0;

/**
 * Records when any active Expo CameraView (AI inline, modal capture, or Barcode)
 * tears down so the next CameraView waits until Android CameraX finishes unbinding.
 */
export function recordCameraSessionUnmounted(nowMs = Date.now()) {
  const safeNow = Number.isFinite(Number(nowMs)) ? Number(nowMs) : Date.now();
  if (safeNow > lastCameraUnmountAtMs) {
    lastCameraUnmountAtMs = safeNow;
  }
  return lastCameraUnmountAtMs;
}

/**
 * Computes how long the next CameraView should wait before mounting so back-to-back
 * Home <-> AI Scan, Barcode <-> AI Scan, or inline <-> modal switches never overlap.
 */
export function computeCameraMountDelayMs({
  minDelayMs = 180,
  cooldownMs = CAMERA_TEARDOWN_COOLDOWN_MS,
  nowMs = Date.now()
} = {}) {
  const safeMin = Math.max(0, Number(minDelayMs) || 0);
  const safeCooldown = Math.max(0, Number(cooldownMs) || 0);
  const safeNow = Number.isFinite(Number(nowMs)) ? Number(nowMs) : Date.now();
  if (lastCameraUnmountAtMs <= 0) {
    return safeMin;
  }
  const elapsed = Math.max(0, safeNow - lastCameraUnmountAtMs);
  const remaining = Math.max(0, safeCooldown - elapsed);
  return Math.max(safeMin, remaining);
}

export function resetCameraSessionCooldownForTests() {
  lastCameraUnmountAtMs = 0;
}
