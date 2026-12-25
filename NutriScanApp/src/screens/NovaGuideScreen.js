import React from "react";
import { ScrollView, StatusBar, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { SPACING, TYPOGRAPHY, getNovaVisualTokens } from "../theme/designSystem.js";
import { AppCard, DisclaimerNote, StatusBadge, TopNavBar } from "../components/UiPrimitives.js";

const NOVA_GROUPS = [
  {
    groupNumber: 1,
    group: "NOVA 1",
    title: "Minimally Processed",
    tone: "nova1",
    examples: "Whole dals, fresh vegetables, fruits, plain milk, eggs, rice, oats, whole spices.",
    desc: "Natural foods altered only by cleaning, drying, milling, cooling, or pasteurization with no added sugar, oil, or salt."
  },
  {
    groupNumber: 2,
    group: "NOVA 2",
    title: "Culinary Ingredients",
    tone: "nova2",
    examples: "Ghee, cold-pressed oils, butter, jaggery, cane sugar, sea salt.",
    desc: "Ingredients extracted directly from Group 1 foods for cooking and seasoning home meals."
  },
  {
    groupNumber: 3,
    group: "NOVA 3",
    title: "Processed Foods",
    tone: "nova3",
    examples: "Paneer, plain curd/pickle, roasted salted nuts, freshly baked bread, canned legumes.",
    desc: "Simple Group 1 + Group 2 combinations made with traditional preservation like fermentation or brining."
  },
  {
    groupNumber: 4,
    group: "NOVA 4",
    title: "Ultra-Processed",
    tone: "nova4",
    examples: "Packaged biscuits, instant noodles, soft drinks, flavored chips, extruded snacks.",
    desc: "Industrial formulations containing emulsifiers, flavor enhancers, invert syrups, maltodextrin, or cosmetic additives."
  }
];

export default function NovaGuideScreen({ theme, backLabel = "← Back", onBack }) {
  const unavailVisual = getNovaVisualTokens(theme, null);

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: theme.bg }}>
      <StatusBar backgroundColor={theme.bg} barStyle={theme.statusBarStyle} />
      <TopNavBar theme={theme} title="NOVA Processing Guide" leftLabel={backLabel || "← Back"} onLeft={onBack} />
      <ScrollView
        contentContainerStyle={{
          padding: SPACING.lg,
          maxWidth: 600,
          width: "100%",
          alignSelf: "center",
          paddingBottom: 40
        }}
      >
        {/* STITCH DISPLAY HIERARCHY BANNER */}
        <AppCard theme={theme} style={{ backgroundColor: theme.heroCard, borderColor: theme.heroCard, marginBottom: SPACING.md }}>
          <Text style={[TYPOGRAPHY.micro, { color: "#A7D7BE" }]}>DISPLAY HIERARCHY</Text>
          <Text style={[TYPOGRAPHY.title, { color: "#FFFFFF", marginTop: 4 }]}>
            Understanding Food Processing Levels
          </Text>
          <Text style={[TYPOGRAPHY.body, { color: "#D5EADF", marginTop: 4 }]}>
            The human-readable classification is always shown more prominently than the NOVA number. NutriScan runs the original NOVA classifier independently of nutrition tables.
          </Text>
        </AppCard>

        {NOVA_GROUPS.map((item) => {
          const visual = getNovaVisualTokens(theme, item.groupNumber);
          return (
            <AppCard key={item.group} theme={theme} style={{ marginBottom: SPACING.md }}>
              <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 8, gap: 10 }}>
                <View style={{ flexDirection: "row", alignItems: "center", gap: 10, flex: 1 }}>
                  <View
                    style={{
                      width: 12,
                      height: 12,
                      borderRadius: 6,
                      backgroundColor: visual.dot
                    }}
                  />
                  <Text style={[TYPOGRAPHY.title, { color: theme.text, flex: 1 }]}>{item.title}</Text>
                </View>
                <StatusBadge theme={theme} label={item.group} tone={item.tone} />
              </View>
              <Text style={[TYPOGRAPHY.body, { color: theme.textSecondary }]}>{item.desc}</Text>
              <Text style={{ color: theme.primary, fontSize: 12.5, fontWeight: "700", marginTop: 8 }}>
                Examples: {item.examples}
              </Text>
            </AppCard>
          );
        })}

        {/* STITCH CLASSIFICATION UNAVAILABLE REFERENCE STATE */}
        <AppCard
          theme={theme}
          style={{
            backgroundColor: theme.surfaceContainerLow || theme.surfaceMuted,
            marginBottom: SPACING.xs
          }}
        >
          <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
            <View style={{ flexDirection: "row", alignItems: "center", gap: 10, flex: 1 }}>
              <View
                style={{
                  width: 12,
                  height: 12,
                  borderRadius: 6,
                  backgroundColor: unavailVisual.dot
                }}
              />
              <View style={{ flex: 1 }}>
                <Text style={[TYPOGRAPHY.title, { color: theme.text }]}>Classification Unavailable</Text>
                <Text style={[TYPOGRAPHY.caption, { color: theme.textSecondary, marginTop: 2 }]}>
                  Shown honestly when ingredient or NOVA prediction data is missing.
                </Text>
              </View>
            </View>
            <StatusBadge theme={theme} label="NOVA —" tone="nova_unavailable" />
          </View>
        </AppCard>

        <DisclaimerNote
          theme={theme}
          text="NOVA classification describes industrial processing extent, not complete dietary quality or medical suitability."
        />
      </ScrollView>
    </SafeAreaView>
  );
}
