/**
 * NutriScan Unified Design System (Phase 4.1)
 * Provides cohesive Light (default) & Dark color tokens, typography scale, spacing, and shadows.
 */

export const SPACING = {
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 22,
  xxl: 28
};

export const RADII = {
  sm: 8,
  md: 12,
  lg: 18,
  xl: 22,
  pill: 999
};

export const TABULAR_NUMS = {
  fontVariant: ["tabular-nums"]
};

export const TYPOGRAPHY = {
  hero: { fontSize: 28, fontWeight: "800", letterSpacing: -0.5 },
  h1: { fontSize: 22, fontWeight: "800", letterSpacing: -0.3 },
  h2: { fontSize: 18, fontWeight: "700" },
  title: { fontSize: 16, fontWeight: "700" },
  body: { fontSize: 14, fontWeight: "500", lineHeight: 20 },
  caption: { fontSize: 12, fontWeight: "600" },
  micro: { fontSize: 11, fontWeight: "700", letterSpacing: 0.6 },
  mono: { fontSize: 13, fontWeight: "600", fontVariant: ["tabular-nums"] }
};

export const LIGHT_THEME = {
  mode: "light",
  statusBarStyle: "dark-content",
  bg: "#F4F8F5",
  surface: "#FFFFFF",
  surfaceElevated: "#FFFFFF",
  surfaceContainerLow: "#F8FCF8",
  surfaceMuted: "#EAF2EC",
  heroCard: "#123828",
  heroCardSubtle: "#1D4D39",
  primary: "#15804E",
  primarySoft: "#E6F4EC",
  primaryText: "#FFFFFF",
  text: "#122B20",
  textSecondary: "#4B6357",
  textMuted: "#748B7F",
  border: "#DCE7DF",
  borderStrong: "#C5D8CB",
  success: "#15804E",
  successBg: "#E5F5EC",
  warning: "#A66308",
  warningBg: "#FFF4DF",
  amberText: "#B45309",
  amberBg: "#FEF3C7",
  danger: "#C53030",
  dangerBg: "#FEECEC",
  info: "#2563EB",
  infoBg: "#EBF2FF",
  proteinColor: "#15804E",
  carbsColor: "#2563EB",
  fatColor: "#D97706",
  fiberColor: "#009080",
  waterColor: "#0284C7",
  waterBg: "#E0F2FE",
  nova1: "#15804E",
  nova1Bg: "#E5F5EC",
  nova2: "#B45309",
  nova2Bg: "#FEF3C7",
  nova3: "#E07000",
  nova3Bg: "#FFEDD5",
  nova4: "#C53030",
  nova4Bg: "#FEECEC",
  novaUnavailable: "#4B6357",
  novaUnavailableBg: "#EAF2EC",
  tabBar: "#FFFFFF",
  inputBg: "#F9FCFA"
};

export const DARK_THEME = {
  mode: "dark",
  statusBarStyle: "light-content",
  bg: "#0D1712",
  surface: "#15231C",
  surfaceElevated: "#1B2D24",
  surfaceContainerLow: "#14241D",
  surfaceMuted: "#20362B",
  heroCard: "#0F2B1E",
  heroCardSubtle: "#193E2D",
  primary: "#34D399",
  primarySoft: "#163B2B",
  primaryText: "#062317",
  text: "#ECF6F0",
  textSecondary: "#B4C9BD",
  textMuted: "#7F998B",
  border: "#253D31",
  borderStrong: "#355645",
  success: "#34D399",
  successBg: "#15392A",
  warning: "#FBBF24",
  warningBg: "#3A2C10",
  amberText: "#FBBF24",
  amberBg: "#3A2C10",
  danger: "#F87171",
  dangerBg: "#3F1A1A",
  info: "#60A5FA",
  infoBg: "#172A45",
  proteinColor: "#34D399",
  carbsColor: "#60A5FA",
  fatColor: "#FBBF24",
  fiberColor: "#2DD4BF",
  waterColor: "#38BDF8",
  waterBg: "#122B3D",
  nova1: "#34D399",
  nova1Bg: "#15392A",
  nova2: "#FBBF24",
  nova2Bg: "#3A2C10",
  nova3: "#FB923C",
  nova3Bg: "#3E220D",
  nova4: "#F87171",
  nova4Bg: "#3F1A1A",
  novaUnavailable: "#B4C9BD",
  novaUnavailableBg: "#20362B",
  tabBar: "#121E18",
  inputBg: "#101C16"
};

export function getNovaVisualTokens(theme, novaGroup) {
  const t = theme || LIGHT_THEME;
  switch (Number(novaGroup)) {
    case 1:
      return { fg: t.nova1 || t.success, bg: t.nova1Bg || t.successBg, dot: t.nova1 || t.success };
    case 2:
      return { fg: t.nova2 || t.warning, bg: t.nova2Bg || t.warningBg, dot: t.nova2 || t.warning };
    case 3:
      return { fg: t.nova3 || t.fatColor, bg: t.nova3Bg || t.warningBg, dot: t.nova3 || t.fatColor };
    case 4:
      return { fg: t.nova4 || t.danger, bg: t.nova4Bg || t.dangerBg, dot: t.nova4 || t.danger };
    default:
      return {
        fg: t.novaUnavailable || t.textSecondary,
        bg: t.novaUnavailableBg || t.surfaceMuted,
        dot: t.novaUnavailable || t.textMuted
      };
  }
}

export function cardShadowStyle(theme) {
  if (theme?.mode === "dark") {
    return { shadowOpacity: 0, elevation: 0 };
  }
  return {
    shadowColor: "#10281E",
    shadowOpacity: 0.05,
    shadowRadius: 8,
    shadowOffset: { width: 0, height: 3 },
    elevation: 2
  };
}

export function buildInputStyle(theme, extra = {}) {
  return {
    backgroundColor: theme.inputBg,
    borderWidth: 1,
    borderColor: theme.borderStrong,
    borderRadius: RADII.md,
    minHeight: 48,
    paddingHorizontal: SPACING.md,
    paddingVertical: 10,
    color: theme.text,
    fontSize: 14.5,
    ...extra
  };
}

export function getTheme(mode = "light") {
  return mode === "dark" ? DARK_THEME : LIGHT_THEME;
}
