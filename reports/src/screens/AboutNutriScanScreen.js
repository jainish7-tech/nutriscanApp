import React from "react";
import { ScrollView, StatusBar, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import NutriScanLogo from "../components/NutriScanLogo.js";
import { RADII, SPACING, TYPOGRAPHY } from "../theme/designSystem.js";
import {
  AppCard,
  DisclaimerNote,
  SecondaryButton,
  StatusBadge,
  TopNavBar
} from "../components/UiPrimitives.js";

export default function AboutNutriScanScreen({
  theme,
  onOpenNovaGuide,
  onBack
}) {
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: theme.bg }}>
      <StatusBar backgroundColor={theme.bg} barStyle={theme.statusBarStyle} />
      <TopNavBar theme={theme} title="About NutriScan" leftLabel="← Settings" onLeft={onBack} />

      <ScrollView
        showsVerticalScrollIndicator={false}
        contentContainerStyle={{
          padding: SPACING.lg,
          maxWidth: 620,
          width: "100%",
          alignSelf: "center",
          paddingBottom: 42
        }}
      >
        <AppCard theme={theme} style={{ alignItems: "center", paddingVertical: SPACING.xl, marginBottom: SPACING.md }}>
          <NutriScanLogo theme={theme} size={56} showWordmark />
          <View style={{ flexDirection: "row", gap: 8, marginTop: SPACING.md }}>
            <StatusBadge theme={theme} label="Version 1.0.0" tone="success" />
            <StatusBadge theme={theme} label="Android Dev Build" tone="info" />
          </View>
        </AppCard>

        <AppCard theme={theme} style={{ marginBottom: SPACING.md }}>
          <Text style={[TYPOGRAPHY.title, { color: theme.text, marginBottom: SPACING.sm }]}>
            Food Intelligence &amp; Data Sources
          </Text>
          {[
            ["AI Dish Recognition", "On-device MobileNetV3-Large ONNX (15 Indian dish classes) with blur & confidence safety guards."],
            ["Indian Food Database", "1,014 Core ANUVAAD INDB 2024.11 records + 7,754 PackSense India records + verified/calculated recognition extensions (8,773 offline records)."],
            ["Packaged Products", "Open Food Facts v3 barcode lookup + rule-aligned NOVA 1–4 food processing classification."],
            ["Nutrition Tracking", "Offline-first daily diary, goals, hydration, weight tracking, and active-day weekly/monthly trend analytics."]
          ].map(([title, desc], idx, arr) => (
            <View
              key={title}
              style={{
                paddingVertical: 10,
                borderBottomWidth: idx === arr.length - 1 ? 0 : 1,
                borderBottomColor: theme.border
              }}
            >
              <Text style={{ color: theme.text, fontSize: 14, fontWeight: "700" }}>{title}</Text>
              <Text style={{ color: theme.textSecondary, fontSize: 12.5, lineHeight: 18, marginTop: 2 }}>{desc}</Text>
            </View>
          ))}
        </AppCard>

        {onOpenNovaGuide && (
          <SecondaryButton
            theme={theme}
            label="Explore NOVA Processing Guide →"
            onPress={onOpenNovaGuide}
            style={{ marginBottom: SPACING.sm }}
          />
        )}

        <DisclaimerNote
          theme={theme}
          text="NutriScan is built for personal nutrition awareness and educational food label understanding. It does not provide medical advice or clinical diagnosis."
        />
      </ScrollView>
    </SafeAreaView>
  );
}
