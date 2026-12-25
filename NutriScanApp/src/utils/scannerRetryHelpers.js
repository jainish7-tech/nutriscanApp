/**
 * Pure state-transition and permission helpers for Barcode Scanner Retry flows.
 */

export function buildResetScannerState() {
  return {
    scanned: false,
    isFetchingProduct: false,
    lookupError: null,
    cameraError: "",
    scanLock: false
  };
}

export function canAttemptBarcodeRetry({ barcode = "", isFetchingProduct = false, isLookupInFlight = false } = {}) {
  return Boolean(String(barcode || "").trim()) && !isFetchingProduct && !isLookupInFlight;
}

export async function resolveCameraRetryOutcome({ permission = null, requestPermissionFn = null } = {}) {
  if (permission?.granted) {
    return { granted: true, error: "" };
  }
  if (typeof requestPermissionFn !== "function") {
    return {
      granted: false,
      error: "Camera permission is required to scan barcodes. Please allow camera access and tap Retry."
    };
  }
  try {
    const result = await requestPermissionFn();
    if (result?.granted) {
      return { granted: true, error: "" };
    }
    return {
      granted: false,
      error: "Camera permission is required to scan barcodes. Please allow camera access and tap Retry."
    };
  } catch (err) {
    return {
      granted: false,
      error: err?.message || "Unable to access the camera right now. Please tap Retry."
    };
  }
}
