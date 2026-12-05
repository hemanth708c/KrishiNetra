export interface CropCondition {
  label: string;
  kind: "disease" | "pest" | "healthy";
}

export interface CropGuide {
  about: string;
  growingConditions: string;
  soil: string;
  water: string;
  sunlight: string;
  duration: string;
  commonConditions: CropCondition[];
  preventionTips: string[];
  sourceNote: string;
}

/**
 * Farmer-friendly guides for all 14 verified KrishiNetra crops.
 * Disease and pest entries align with KAGGLE_38_CLASS_MAPPING.
 * General agronomic guidance follows ICAR / KVK & FAO extension summaries.
 */
export const CROP_GUIDES: Record<string, CropGuide> = {
  apple: {
    about:
      "Apple is a cool-climate fruit tree grown for crisp table fruit. Healthy foliage is essential for fruit size and storage quality.",
    growingConditions:
      "Cool temperate climates with a distinct winter chill period and mild summers.",
    soil: "Deep, fertile, well-drained loamy soil; avoid waterlogged or heavy clay ground.",
    water: "Regular moisture during flowering and fruit growth; avoid standing water near roots.",
    sunlight: "Full sunlight for good fruit colour and canopy drying.",
    duration: "Perennial tree crop; seasonal harvest timing varies by cultivar and elevation.",
    commonConditions: [
      { label: "Apple Scab", kind: "disease" },
      { label: "Black Rot", kind: "disease" },
      { label: "Cedar Apple Rust", kind: "disease" },
    ],
    preventionTips: [
      "Collect and remove fallen leaves after leaf drop to reduce overwintering spores.",
      "Prune branches each year so air and sunlight reach the inner canopy.",
      "Remove mummified fruit and dead wood from the orchard.",
      "Water at the root zone instead of wetting leaves.",
    ],
    sourceNote: "ICAR / FAO orchard management summaries & KrishiNetra 38-class mapping.",
  },
  bell_pepper: {
    about:
      "Bell pepper (capsicum) is a high-value vegetable grown in open fields and polyhouses. Clean leaves and steady moisture keep fruit firm.",
    growingConditions:
      "Mild, warm growing weather without frost or extreme heat stress.",
    soil: "Well-drained sandy loam or loam rich in organic matter.",
    water: "Steady, moderate watering at the roots; avoid both drought stress and waterlogging.",
    sunlight: "Full sun in open fields, or bright filtered light in hot-weather polyhouses.",
    duration: "Information not verified yet (varies between open-field and protected cultivation).",
    commonConditions: [{ label: "Bacterial Spot", kind: "disease" }],
    preventionTips: [
      "Use clean, disease-free seeds or healthy nursery seedlings.",
      "Rotate away from tomato, potato, and chilli in the next season.",
      "Avoid working in the field when leaves are wet.",
      "Use drip irrigation and clear away infected plant debris.",
    ],
    sourceNote: "ICAR-IIHR / KVK vegetable guidance & KrishiNetra 38-class mapping.",
  },
  blueberry: {
    about:
      "Blueberry is a perennial berry shrub valued for fresh fruit. It depends on acidic, airy soil and gentle moisture.",
    growingConditions:
      "Cool to mild climates with adequate winter chill depending on the variety.",
    soil: "Well-drained, loose, acidic soil rich in organic mulch; avoid alkaline soils.",
    water: "Consistent shallow root-zone moisture without waterlogging.",
    sunlight: "Full sunlight for best flowering and berry ripening.",
    duration: "Perennial shrub; harvest window varies by climate and variety.",
    commonConditions: [{ label: "Healthy foliage monitoring", kind: "healthy" }],
    preventionTips: [
      "Maintain organic mulch around the root zone to conserve moisture.",
      "Ensure raised beds or sloped drainage in heavy rainfall areas.",
      "Prune old or crowded canes to keep airflow open.",
      "Inspect leaves weekly for early spots or nutrient stress.",
    ],
    sourceNote: "FAO / extension berry cultivation summaries & KrishiNetra 38-class mapping.",
  },
  cherry: {
    about:
      "Cherry is a temperate stone-fruit tree grown for fresh sweet or sour fruit. Dry canopy airflow helps protect leaves and blossoms.",
    growingConditions:
      "Cool temperate climates with winter chilling and dry weather near harvest.",
    soil: "Deep, well-drained sandy loam or loam; cherries do not tolerate wet roots.",
    water: "Moderate irrigation during dry spells; avoid overwatering near ripening.",
    sunlight: "Full sunlight.",
    duration: "Perennial tree crop; harvest season varies by cultivar and region.",
    commonConditions: [{ label: "Powdery Mildew", kind: "disease" }],
    preventionTips: [
      "Prune dense shoots to let sunlight and air dry the canopy quickly.",
      "Avoid excess late-season nitrogen fertilizer that creates soft shoots.",
      "Remove heavily mildewed shoot tips during dry weather.",
      "Check young leaves and leaf undersides regularly.",
    ],
    sourceNote: "FAO / temperate orchard extension summaries & KrishiNetra 38-class mapping.",
  },
  grape: {
    about:
      "Grape is a perennial climbing vine grown for fresh table fruit, raisins, or juice. Trellis airflow is key to preventing fungal spread.",
    growingConditions:
      "Warm, sunny, relatively dry climates during ripening; sensitive to prolonged rain.",
    soil: "Deep, well-drained loamy or sandy-loam soil.",
    water: "Controlled drip irrigation matched to growth stages; avoid waterlogging.",
    sunlight: "Full sunlight on the fruiting canopy.",
    duration: "Perennial vine; pruning-to-harvest cycle varies by region.",
    commonConditions: [
      { label: "Black Rot", kind: "disease" },
      { label: "Esca (Black Measles)", kind: "disease" },
      { label: "Leaf Blight (Isariopsis Leaf Spot)", kind: "disease" },
    ],
    preventionTips: [
      "Train and prune vines to keep the fruiting zone airy and sunlit.",
      "Remove mummified berries and infected prunings from the vineyard.",
      "Make clean pruning cuts in dry weather and sanitize tools between vines.",
      "Control weeds under the trellis to reduce canopy humidity.",
    ],
    sourceNote: "ICAR-NRCG / KVK viticulture summaries & KrishiNetra 38-class mapping.",
  },
  maize: {
    about:
      "Maize (corn) is a fast-growing cereal crop used for grain, green cobs, and fodder. Healthy upper leaves power cob filling.",
    growingConditions:
      "Warm weather with adequate moisture during flowering and grain filling.",
    soil: "Fertile, well-drained loamy soil; sensitive to standing water.",
    water: "Critical moisture needed at knee-high, tasselling, and cob-filling stages.",
    sunlight: "Full sunlight throughout the growing season.",
    duration: "Typically a seasonal field crop; exact days depend on the hybrid and season.",
    commonConditions: [
      { label: "Cercospora Leaf Spot (Gray Leaf Spot)", kind: "disease" },
      { label: "Common Rust", kind: "disease" },
      { label: "Northern Leaf Blight", kind: "disease" },
    ],
    preventionTips: [
      "Rotate maize with pulses or other non-cereal crops where possible.",
      "Manage infected crop residue after harvest.",
      "Choose locally recommended tolerant hybrids.",
      "Maintain proper plant spacing and avoid excess nitrogen.",
    ],
    sourceNote: "ICAR-IIMR / KVK maize advisories & KrishiNetra 38-class mapping.",
  },
  orange: {
    about:
      "Orange is a perennial citrus tree prized for juice and fresh fruit. Protecting young flushes from psyllid insects is vital.",
    growingConditions:
      "Subtropical to tropical climates with mild winters and warm summers.",
    soil: "Deep, well-drained loam or sandy loam free from hardpan and waterlogging.",
    water: "Regular root-zone irrigation during dry months; avoid trunk-collar wetness.",
    sunlight: "Full sunlight.",
    duration: "Perennial orchard tree; flowering-to-harvest varies by cultivar.",
    commonConditions: [{ label: "Huanglongbing (Citrus Greening)", kind: "disease" }],
    preventionTips: [
      "Plant only certified disease-free nursery saplings.",
      "Never take budwood or grafts from trees with blotchy yellow leaves.",
      "Scout young shoots for citrus psyllid insects that spread greening.",
      "Consult a KVK or citrus specialist promptly if greening is suspected.",
    ],
    sourceNote: "ICAR-CCRI / FAO citrus health summaries & KrishiNetra 38-class mapping.",
  },
  peach: {
    about:
      "Peach is a temperate stone-fruit tree grown for soft, sweet fruit. Good air movement and clean nursery stock keep leaves healthy.",
    growingConditions:
      "Mild temperate climates with winter chill and warm, sunny ripening.",
    soil: "Light, well-drained sandy loam; avoid heavy wet soils.",
    water: "Steady irrigation during fruit swell; avoid overhead wetting.",
    sunlight: "Full sunlight.",
    duration: "Perennial tree crop; harvest window varies by cultivar.",
    commonConditions: [{ label: "Bacterial Spot", kind: "disease" }],
    preventionTips: [
      "Start orchards with certified healthy nursery trees.",
      "Avoid exposed, wind-whipped sites where blowing sand damages leaves.",
      "Prune for an open canopy so foliage dries quickly after rain.",
      "Keep nutrition balanced and avoid excessive nitrogen.",
    ],
    sourceNote: "FAO / stone-fruit extension guidance & KrishiNetra 38-class mapping.",
  },
  potato: {
    about:
      "Potato is a major tuber crop grown in cool-to-mild seasons. Cool, damp weather can trigger fast-spreading leaf blights.",
    growingConditions:
      "Cool to moderate temperatures; tubers form best when nights are cool.",
    soil: "Loose, well-drained sandy loam or loam for easy hilling and tuber growth.",
    water: "Even soil moisture without waterlogging; avoid evening overhead irrigation.",
    sunlight: "Full sunlight.",
    duration: "Typically a short-to-medium seasonal crop; varies by variety.",
    commonConditions: [
      { label: "Early Blight", kind: "disease" },
      { label: "Late Blight", kind: "disease" },
    ],
    preventionTips: [
      "Plant certified disease-free seed tubers.",
      "Hill ridges well and ensure field drainage during rain.",
      "Destroy volunteer potato plants and cull piles near the field.",
      "Inspect leaves daily during cool, cloudy, or rainy weather.",
    ],
    sourceNote: "ICAR-CPRI / KVK potato advisories & KrishiNetra 38-class mapping.",
  },
  raspberry: {
    about:
      "Raspberry is a cane-berry shrub grown for delicate fresh fruit. Good cane spacing and drainage keep roots and leaves healthy.",
    growingConditions:
      "Cool to mild climates without extreme summer heat.",
    soil: "Well-drained, fertile loam rich in organic matter; sensitive to wet roots.",
    water: "Regular drip irrigation at the base without wetting canes.",
    sunlight: "Full sunlight for strong canes and sweet berries.",
    duration: "Perennial cane crop; fruiting depends on summer- or autumn-bearing type.",
    commonConditions: [{ label: "Healthy foliage monitoring", kind: "healthy" }],
    preventionTips: [
      "Remove old fruited canes after harvest to improve airflow.",
      "Plant on raised beds if soil drains slowly.",
      "Keep rows weed-free and well spaced.",
      "Check leaves weekly for early spots or mite damage.",
    ],
    sourceNote: "FAO / berry extension summaries & KrishiNetra 38-class mapping.",
  },
  soybean: {
    about:
      "Soybean is a protein- and oil-rich legume crop that also enriches soil nitrogen. Good drainage prevents root and leaf stress.",
    growingConditions:
      "Warm rainy-season or irrigated climates with moderate humidity.",
    soil: "Well-drained loam or clay-loam with neutral to slightly acidic pH.",
    water: "Adequate moisture during flowering and pod filling; avoid standing water.",
    sunlight: "Full sunlight.",
    duration: "Seasonal field crop; maturity varies by cultivar and latitude.",
    commonConditions: [{ label: "Healthy foliage monitoring", kind: "healthy" }],
    preventionTips: [
      "Use clean, viable seed and rotate with cereal crops like maize.",
      "Ensure good surface drainage during heavy monsoon rains.",
      "Keep fields weed-free during early crop establishment.",
      "Scout leaves regularly for spots, yellowing, or insect feeding.",
    ],
    sourceNote: "ICAR-IISR / KVK soybean summaries & KrishiNetra 38-class mapping.",
  },
  squash: {
    about:
      "Squash (pumpkin and summer squash) is a fast-growing cucurbit vine. Shaded lower leaves should be watched for powdery mildew.",
    growingConditions:
      "Warm, frost-free growing seasons.",
    soil: "Fertile, well-drained sandy loam or loam enriched with compost.",
    water: "Deep root-zone watering; avoid wetting the foliage late in the day.",
    sunlight: "Full sunlight.",
    duration: "Information not verified yet (summer and winter squash types differ widely).",
    commonConditions: [{ label: "Powdery Mildew", kind: "disease" }],
    preventionTips: [
      "Give vines enough spacing so air flows through the canopy.",
      "Water at the soil base in the morning rather than overhead.",
      "Remove old cucurbit crop residue promptly after harvest.",
      "Check shaded lower leaves early for white powdery spots.",
    ],
    sourceNote: "ICAR / KVK cucurbit guidance & KrishiNetra 38-class mapping.",
  },
  strawberry: {
    about:
      "Strawberry is a low-growing berry crop sensitive to soil splash and damp crowns. Mulched raised beds protect both leaves and fruit.",
    growingConditions:
      "Cool to mild sunny weather; excessive heat slows flowering.",
    soil: "Well-drained sandy loam rich in organic matter on raised beds.",
    water: "Frequent, light drip irrigation without splashing soil onto leaves.",
    sunlight: "Full sunlight.",
    duration: "Information not verified yet (varies by planting system and cultivar).",
    commonConditions: [{ label: "Leaf Scorch", kind: "disease" }],
    preventionTips: [
      "Start with certified disease-free runners.",
      "Mulch beds with clean straw or plastic to reduce soil splash.",
      "Avoid dense plantings that trap moisture around leaves.",
      "Remove old infected leaves after harvest.",
    ],
    sourceNote: "ICAR / FAO strawberry care summaries & KrishiNetra 38-class mapping.",
  },
  tomato: {
    about:
      "Tomato is a widely grown vegetable crop sensitive to leaf blights, viral vectors, and mites. Staking and clean seedlings prevent most losses.",
    growingConditions:
      "Warm, sunny weather with moderate humidity; cool wet spells favour late blight.",
    soil: "Well-drained loamy soil rich in organic matter.",
    water: "Consistent drip or furrow watering at the roots; avoid wetting foliage.",
    sunlight: "Full sunlight.",
    duration: "Seasonal crop; harvest timing depends on determinate or indeterminate type.",
    commonConditions: [
      { label: "Bacterial Spot", kind: "disease" },
      { label: "Early Blight", kind: "disease" },
      { label: "Late Blight", kind: "disease" },
      { label: "Leaf Mold", kind: "disease" },
      { label: "Septoria Leaf Spot", kind: "disease" },
      { label: "Target Spot", kind: "disease" },
      { label: "Tomato Yellow Leaf Curl Virus", kind: "disease" },
      { label: "Tomato Mosaic Virus", kind: "disease" },
      { label: "Two-spotted Spider Mite", kind: "pest" },
    ],
    preventionTips: [
      "Raise or buy healthy seedlings protected from whiteflies and thrips.",
      "Stake plants, mulch the soil, and prune crowded lower leaves for airflow.",
      "Rotate away from tomato, potato, and brinjal each season.",
      "Wash hands and sanitize tools before handling healthy plants.",
    ],
    sourceNote: "ICAR-IIHR / KVK tomato IPM advisories & KrishiNetra 38-class mapping.",
  },
};
