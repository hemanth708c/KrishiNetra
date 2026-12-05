"""Curated agricultural recommendations knowledge base, separate from ML inference.

Contains only verified preventive, crop-management, and monitoring guidance.
Never invents pesticide product names, chemical dosages, or spray schedules.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

PRELIMINARY_DISCLAIMER = (
    "AI screening results are preliminary decision-support only and are not a substitute "
    "for field inspection by a qualified agronomist or Krishi Vigyan Kendra (KVK) expert."
)


@dataclass(frozen=True)
class RecommendationEntry:
    """Curated management guidance for a known crop and disease condition."""

    summary: str
    preventive_practices: tuple[str, ...]
    crop_management: tuple[str, ...]
    monitoring: tuple[str, ...]
    expert_consultation: str


@dataclass(frozen=True)
class RecommendationOutput:
    """Structured recommendation result returned alongside predictions."""

    available: bool
    guidance_level: Literal["curated", "general_precautionary"]
    summary: str
    preventive_practices: tuple[str, ...]
    crop_management: tuple[str, ...]
    monitoring: tuple[str, ...]
    expert_consultation: str
    disclaimer: str


_CURATED_KB: dict[tuple[str, str], RecommendationEntry] = {
    ("tomato", "healthy"): RecommendationEntry(
        summary="No disease symptoms were flagged on the submitted tomato leaf sample.",
        preventive_practices=(
            "Maintain recommended plant spacing to preserve canopy airflow.",
            "Avoid overhead irrigation late in the day to limit prolonged leaf wetness.",
        ),
        crop_management=(
            "Continue balanced nutrition and regular removal of weeds around the crop.",
            "Sanitize pruning tools between plots to avoid mechanical pathogen spread.",
        ),
        monitoring=(
            "Inspect lower and middle leaves weekly for early spots, curling, or wilting.",
        ),
        expert_consultation=(
            "If field symptoms persist despite a healthy screen, consult your local KVK."
        ),
    ),
    ("tomato", "early_blight"): RecommendationEntry(
        summary=(
            "Preliminary screening indicates possible tomato early blight; verify lesions "
            "before taking targeted intervention."
        ),
        preventive_practices=(
            "Practice crop rotation away from solanaceous crops in subsequent seasons.",
            "Use clean, disease-free seed or transplants and remove post-harvest crop debris.",
        ),
        crop_management=(
            (
                "Prune heavily affected lower leaves carefully and dispose of them away from "
                "the field."
            ),
            "Prefer drip or furrow irrigation at the root zone rather than overhead wetting.",
        ),
        monitoring=(
            "Monitor older leaves for concentric ring lesions, especially after warm humid spells.",
        ),
        expert_consultation=(
            "Consult a local agricultural extension officer or KVK before selecting any "
            "registered crop-protection input or dosage."
        ),
    ),
    ("tomato", "late_blight"): RecommendationEntry(
        summary=(
            "Preliminary screening indicates possible tomato late blight, which can spread "
            "rapidly during cool, wet weather."
        ),
        preventive_practices=(
            "Improve drainage and avoid dense planting that traps moisture in the canopy.",
            "Destroy volunteer tomato or potato plants near the field that harbour inoculum.",
        ),
        crop_management=(
            "Isolate or remove severely infected plant parts promptly without shaking spores "
            "across healthy rows.",
            "Schedule irrigation during morning hours so foliage dries quickly.",
        ),
        monitoring=(
            "Inspect fields daily during cool, cloudy, or rainy periods for water-soaked lesions.",
        ),
        expert_consultation=(
            "Seek immediate verification from an agronomist or local horticulture officer for "
            "region-approved management steps."
        ),
    ),
    ("tomato", "leaf_mold"): RecommendationEntry(
        summary="Preliminary screening indicates possible tomato leaf mold.",
        preventive_practices=(
            "Increase ventilation in protected cultivation or polyhouses to lower humidity.",
            "Select locally recommended tolerant cultivars in future plantings.",
        ),
        crop_management=(
            "Remove lower senescent leaves carefully to improve air circulation.",
            "Avoid leaf wetting during irrigation.",
        ),
        monitoring=("Check leaf undersides for olive-green velvety patches during humid weather.",),
        expert_consultation=(
            "Contact your local extension office if symptoms spread across upper foliage."
        ),
    ),
    ("maize", "healthy"): RecommendationEntry(
        summary="No disease symptoms were flagged on the submitted maize leaf sample.",
        preventive_practices=(
            "Maintain recommended row spacing and timely weed control.",
            "Rotate maize with non-cereal crops where feasible to reduce residue-borne inoculum.",
        ),
        crop_management=("Ensure adequate drainage during heavy rainfall to prevent root stress.",),
        monitoring=(
            "Scout representative plants across the plot weekly for foliar streaks or lesions.",
        ),
        expert_consultation=(
            "Consult a local agricultural officer if crop vigour declines unexpectedly."
        ),
    ),
    ("maize", "northern_leaf_blight"): RecommendationEntry(
        summary="Preliminary screening indicates possible maize northern leaf blight.",
        preventive_practices=(
            "Incorporate or manage infected crop residue after harvest and rotate with non-hosts.",
            "Consider locally recommended resistant maize hybrids for the next sowing.",
        ),
        crop_management=(
            "Avoid excessive nitrogen application and maintain balanced potassium nutrition.",
        ),
        monitoring=("Check middle and upper leaves before silking for long cigar-shaped lesions.",),
        expert_consultation=(
            "Consult a KVK or university extension specialist to confirm diagnosis and local "
            "threshold-based action."
        ),
    ),
    ("maize", "common_rust"): RecommendationEntry(
        summary="Preliminary screening indicates possible maize common rust.",
        preventive_practices=("Prefer locally adapted tolerant hybrids and timely sowing.",),
        crop_management=("Maintain balanced crop nutrition and avoid unnecessary field stress.",),
        monitoring=(
            "Inspect both leaf surfaces for small cinnamon-brown pustules during cool, humid "
            "conditions.",
        ),
        expert_consultation=(
            "Verify severity and economic threshold with an agricultural officer before any "
            "chemical intervention."
        ),
    ),
    ("maize", "cercospora_leaf_spot_gray_leaf_spot"): RecommendationEntry(
        summary="Preliminary screening indicates possible maize gray leaf spot (Cercospora).",
        preventive_practices=(
            "Rotate maize with non-host crops and manage infected surface residue after harvest.",
            "Select locally recommended tolerant maize hybrids in high-humidity regions.",
        ),
        crop_management=(
            "Maintain recommended plant spacing to improve airflow and reduce prolonged dew.",
        ),
        monitoring=(
            "Scout lower leaves for rectangular, vein-limited tan-to-gray lesions during warm, "
            "humid weather.",
        ),
        expert_consultation=(
            "Consult a KVK or extension agronomist to confirm diagnosis and threshold-based "
            "management."
        ),
    ),
    ("apple", "apple_scab"): RecommendationEntry(
        summary="Preliminary screening indicates possible apple scab.",
        preventive_practices=(
            "Collect and destroy fallen leaves after autumn leaf drop to reduce overwintering "
            "inoculum.",
            "Prune trees to open the canopy for faster foliage drying after rain.",
        ),
        crop_management=("Avoid overhead orchard irrigation that prolongs leaf wetness.",),
        monitoring=(
            "Inspect young leaves and fruitlets during cool, wet spring periods for olive-green "
            "velvety spots.",
        ),
        expert_consultation=(
            "Consult a horticulture extension specialist or KVK for orchard-specific "
            "management guidance."
        ),
    ),
    ("apple", "black_rot"): RecommendationEntry(
        summary="Preliminary screening indicates possible apple black rot (frogeye leaf spot).",
        preventive_practices=(
            "Prune out dead wood, cankers, and mummified fruit during dormancy.",
            "Remove infected prunings from the orchard floor promptly.",
        ),
        crop_management=("Maintain balanced tree nutrition and avoid mechanical bark injury.",),
        monitoring=(
            "Check leaves for purple-bordered tan lesions and inspect bark for sunken cankers.",
        ),
        expert_consultation=(
            "Contact a local horticulture officer if branch cankers or fruit rot appear."
        ),
    ),
    ("apple", "cedar_apple_rust"): RecommendationEntry(
        summary="Preliminary screening indicates possible cedar-apple rust.",
        preventive_practices=(
            "Where feasible, remove nearby alternate juniper/cedar hosts or galls before spring "
            "spore release.",
            "Plant locally recommended rust-tolerant apple cultivars.",
        ),
        crop_management=("Maintain good canopy airflow through annual pruning.",),
        monitoring=("Watch upper leaf surfaces in spring for bright yellow-orange spots.",),
        expert_consultation=(
            "Consult a horticulture extension specialist for regional orchard advisories."
        ),
    ),
    ("cherry", "powdery_mildew"): RecommendationEntry(
        summary="Preliminary screening indicates possible cherry powdery mildew.",
        preventive_practices=(
            "Prune dense shoots to improve sunlight penetration and air circulation.",
            "Avoid excessive late-season nitrogen fertilization that promotes succulent growth.",
        ),
        crop_management=(
            "Remove heavily mildewed shoot tips during dry weather and dispose of them safely.",
        ),
        monitoring=(
            "Inspect young terminal leaves and leaf undersides for white powdery patches.",
        ),
        expert_consultation=(
            "Consult a local horticulture officer or KVK before choosing any registered input."
        ),
    ),
    ("grape", "black_rot"): RecommendationEntry(
        summary="Preliminary screening indicates possible grape black rot.",
        preventive_practices=(
            "Remove mummified berries and infected tendrils during dormant pruning.",
            "Train and prune vines to keep the fruiting zone well ventilated.",
        ),
        crop_management=("Manage weeds under the trellis to reduce canopy humidity.",),
        monitoring=(
            "Inspect leaves and young clusters after warm rains for reddish-brown circular "
            "lesions with dark borders.",
        ),
        expert_consultation=(
            "Contact a viticulture extension officer or KVK for stage-appropriate advice."
        ),
    ),
    ("grape", "esca_black_measles"): RecommendationEntry(
        summary="Preliminary screening indicates possible grapevine Esca (black measles).",
        preventive_practices=(
            "Make clean pruning cuts during dry weather and protect large pruning wounds.",
            "Sanitize pruning tools between vines showing trunk-disease symptoms.",
        ),
        crop_management=(
            "Reduce vine water and heat stress through balanced irrigation and soil care.",
        ),
        monitoring=(
            "Flag vines showing interveinal tiger-stripe leaf discoloration for follow-up "
            "inspection.",
        ),
        expert_consultation=(
            "Consult a viticulture specialist for trunk-disease assessment and vine-renewal "
            "options."
        ),
    ),
    ("grape", "leaf_blight_isariopsis_leaf_spot"): RecommendationEntry(
        summary="Preliminary screening indicates possible grape Isariopsis leaf blight.",
        preventive_practices=(
            "Prune canopies for airflow and remove fallen infected leaves after harvest.",
        ),
        crop_management=("Avoid overhead wetting and maintain balanced vine nutrition.",),
        monitoring=("Check mature leaves for irregular dark-brown necrotic blotches.",),
        expert_consultation=(
            "Consult a local horticulture officer if premature defoliation threatens berry "
            "ripening."
        ),
    ),
    ("orange", "huanglongbing_citrus_greening"): RecommendationEntry(
        summary=(
            "Preliminary screening indicates possible citrus Huanglongbing (citrus greening); "
            "prompt expert verification is essential."
        ),
        preventive_practices=(
            "Always plant certified disease-free nursery budwood and seedlings.",
            "Monitor and manage psyllid vector populations using locally approved IPM practices.",
        ),
        crop_management=(
            "Do not propagate budwood from symptomatic trees; isolate suspect trees for testing.",
        ),
        monitoring=(
            "Inspect foliage for asymmetrical blotchy mottling and check young flushes for "
            "Asian citrus psyllids.",
        ),
        expert_consultation=(
            "Report suspected Huanglongbing immediately to a citrus specialist or KVK for "
            "laboratory confirmation."
        ),
    ),
    ("peach", "bacterial_spot"): RecommendationEntry(
        summary="Preliminary screening indicates possible peach bacterial spot.",
        preventive_practices=(
            "Use disease-free nursery stock and avoid planting in exposed, wind-whipped sites.",
            "Prefer locally adapted tolerant peach cultivars.",
        ),
        crop_management=("Maintain balanced orchard nutrition and avoid excessive nitrogen.",),
        monitoring=(
            "Check leaves after warm, windy rains for angular water-soaked spots that drop out "
            "leaving shot-holes.",
        ),
        expert_consultation=(
            "Consult a horticulture extension officer for orchard-specific bactericide or IPM "
            "advisories."
        ),
    ),
    ("bell_pepper", "bacterial_spot"): RecommendationEntry(
        summary="Preliminary screening indicates possible bell pepper bacterial spot.",
        preventive_practices=(
            "Use certified pathogen-free seed or healthy transplants and rotate away from "
            "solanaceous crops.",
            "Avoid working in the field when foliage is wet.",
        ),
        crop_management=(
            "Use drip irrigation instead of overhead sprinklers and remove heavily infected "
            "debris.",
        ),
        monitoring=(
            "Inspect leaves for small water-soaked spots turning dark brown with yellow halos.",
        ),
        expert_consultation=(
            "Consult a local KVK or vegetable specialist before applying any crop-protection "
            "product."
        ),
    ),
    ("potato", "early_blight"): RecommendationEntry(
        summary="Preliminary screening indicates possible potato early blight.",
        preventive_practices=(
            "Rotate potatoes with non-solanaceous crops and use healthy certified seed tubers.",
            "Destroy post-harvest haulms and volunteer plants.",
        ),
        crop_management=(
            "Maintain adequate nitrogen and potassium nutrition to reduce premature leaf "
            "senescence.",
        ),
        monitoring=(
            "Scout lower leaves for dark concentric target-like rings during warm, humid spells.",
        ),
        expert_consultation=(
            "Consult an agricultural officer or KVK for threshold-based local management."
        ),
    ),
    ("potato", "late_blight"): RecommendationEntry(
        summary=(
            "Preliminary screening indicates possible potato late blight, which spreads rapidly "
            "in cool, wet weather."
        ),
        preventive_practices=(
            "Use certified disease-free seed tubers and destroy cull piles and volunteer plants.",
            "Ensure good ridge hilling and field drainage.",
        ),
        crop_management=(
            "Avoid overhead irrigation during cool, humid periods and isolate severely affected "
            "patches.",
        ),
        monitoring=(
            "Inspect foliage daily in cool, cloudy, or rainy weather for water-soaked lesions "
            "with pale undersides.",
        ),
        expert_consultation=(
            "Seek immediate verification from a local agronomist or KVK for urgent regional "
            "advisories."
        ),
    ),
    ("squash", "powdery_mildew"): RecommendationEntry(
        summary="Preliminary screening indicates possible squash powdery mildew.",
        preventive_practices=(
            "Plant locally adapted tolerant varieties and maintain adequate plant spacing.",
            "Remove post-harvest cucurbit crop residue promptly.",
        ),
        crop_management=("Water at the root zone in the morning and avoid excess nitrogen.",),
        monitoring=("Inspect older shaded leaves on both surfaces for white powdery spots.",),
        expert_consultation=(
            "Consult a local vegetable extension officer or KVK if mildew spreads onto young "
            "foliage."
        ),
    ),
    ("strawberry", "leaf_scorch"): RecommendationEntry(
        summary="Preliminary screening indicates possible strawberry leaf scorch.",
        preventive_practices=(
            "Start with certified disease-free runners and remove old infected leaves at "
            "renovation.",
            "Avoid dense beds that retain prolonged moisture.",
        ),
        crop_management=("Use drip irrigation and mulch beds to reduce soil splash onto leaves.",),
        monitoring=(
            "Check leaves for small irregular purplish blotches that coalesce into scorched "
            "margins.",
        ),
        expert_consultation=(
            "Consult a horticulture extension specialist for cultivar and bed-management advice."
        ),
    ),
    ("tomato", "bacterial_spot"): RecommendationEntry(
        summary="Preliminary screening indicates possible tomato bacterial spot.",
        preventive_practices=(
            "Use clean certified seed/transplants and rotate away from tomato and pepper.",
            "Avoid handling or pruning plants when foliage is wet.",
        ),
        crop_management=(
            "Switch to root-zone irrigation and sanitize stakes and tools between crops.",
        ),
        monitoring=("Inspect leaves and stems for small dark water-soaked spots after warm rain.",),
        expert_consultation=(
            "Consult a local KVK or extension officer for validated bacterial-disease guidance."
        ),
    ),
    ("tomato", "septoria_leaf_spot"): RecommendationEntry(
        summary="Preliminary screening indicates possible tomato Septoria leaf spot.",
        preventive_practices=(
            "Rotate away from solanaceous crops and remove infected crop residue after harvest.",
            "Mulch soil around plants to minimize rain splash onto lower leaves.",
        ),
        crop_management=(
            "Prune heavily spotted lower leaves carefully and stake plants for airflow.",
        ),
        monitoring=(
            "Check lower leaves after fruit set for small circular spots with dark borders and "
            "gray centers.",
        ),
        expert_consultation=(
            "Consult a local extension officer or KVK if defoliation progresses upward."
        ),
    ),
    ("tomato", "spider_mites_two_spotted_spider_mite"): RecommendationEntry(
        summary=(
            "Preliminary screening indicates possible two-spotted spider mite (pest) "
            "infestation on tomato."
        ),
        preventive_practices=(
            "Conserve natural predatory mites and avoid unnecessary broad-spectrum sprays that "
            "flare mite populations.",
            "Keep field borders free of dusty weeds that harbour mites.",
        ),
        crop_management=(
            "Avoid plant drought stress and isolate heavily webbed leaves carefully.",
        ),
        monitoring=(
            "Inspect leaf undersides with a hand lens for tiny mites, fine webbing, and yellow "
            "stippling during hot, dry weather.",
        ),
        expert_consultation=(
            "Consult a KVK or entomology specialist for threshold-based integrated pest "
            "management (IPM)."
        ),
    ),
    ("tomato", "target_spot"): RecommendationEntry(
        summary="Preliminary screening indicates possible tomato target spot.",
        preventive_practices=(
            "Maintain wide row spacing and prune lower suckers to improve canopy airflow.",
            "Rotate crops and remove infected plant debris after harvest.",
        ),
        crop_management=(
            "Avoid overhead irrigation and maintain balanced potassium/calcium nutrition.",
        ),
        monitoring=("Scout inner canopy leaves for brown zonate lesions with yellow margins.",),
        expert_consultation=(
            "Consult a local agronomist or KVK for confirmation and region-approved control."
        ),
    ),
    ("tomato", "tomato_yellow_leaf_curl_virus"): RecommendationEntry(
        summary=(
            "Preliminary screening indicates possible Tomato Yellow Leaf Curl Virus (TYLCV); "
            "verify whitefly vector activity."
        ),
        preventive_practices=(
            "Use virus-free seedlings raised under insect-proof netting and plant tolerant "
            "hybrids where available.",
            "Control weed hosts around the nursery and main field.",
        ),
        crop_management=(
            "Rogue out severely infected young plants carefully to reduce virus spread by "
            "whiteflies.",
        ),
        monitoring=(
            "Monitor young leaves for upward curling and yellowing, and check leaf undersides for "
            "whiteflies.",
        ),
        expert_consultation=(
            "Consult a KVK or plant virologist for vector-management and cultivar advisories."
        ),
    ),
    ("tomato", "tomato_mosaic_virus"): RecommendationEntry(
        summary=(
            "Preliminary screening indicates possible Tomato Mosaic Virus (ToMV); strict "
            "sanitation is critical."
        ),
        preventive_practices=(
            "Use certified clean seed/transplants and wash hands and tools thoroughly before "
            "handling plants.",
            "Avoid tobacco use near tomato nurseries and fields.",
        ),
        crop_management=(
            "Isolate or remove symptomatic plants carefully without brushing against healthy rows.",
        ),
        monitoring=(
            "Inspect young leaves for light-and-dark green mottling or fern-like distortion.",
        ),
        expert_consultation=(
            "Consult a local extension officer or KVK to confirm viral symptoms and sanitation "
            "steps."
        ),
    ),
}

for _healthy_crop in (
    "apple",
    "bell_pepper",
    "blueberry",
    "cherry",
    "grape",
    "orange",
    "peach",
    "potato",
    "raspberry",
    "soybean",
    "squash",
    "strawberry",
):
    _CURATED_KB.setdefault(
        (_healthy_crop, "healthy"),
        RecommendationEntry(
            summary=(
                f"No disease symptoms were flagged on the submitted {_healthy_crop} leaf sample."
            ),
            preventive_practices=(
                "Maintain recommended spacing, balanced nutrition, and clean field hygiene.",
                "Remove weeds and post-harvest debris that can harbour pathogens or pests.",
            ),
            crop_management=(
                "Use root-zone irrigation where feasible and sanitize pruning tools between plots.",
            ),
            monitoring=(
                "Scout representative leaves weekly for early spots, discoloration, or "
                "pest activity."
            ),
            expert_consultation=(
                "If field symptoms persist despite a healthy screen, consult your local KVK."
            ),
        ),
    )


def get_recommendations(
    *,
    crop_code: str,
    predicted_disease: str | None,
    is_uncertain: bool,
) -> RecommendationOutput:
    """Look up curated guidance for (crop_code, predicted_disease) or return safe fallback."""
    normalized_crop = crop_code.strip().casefold()
    if is_uncertain or predicted_disease is None:
        return RecommendationOutput(
            available=False,
            guidance_level="general_precautionary",
            summary=(
                "The model confidence was below the configured threshold, so disease-specific "
                "guidance was not issued."
            ),
            preventive_practices=(
                "Retake a sharp, well-lit close-up photograph of a single affected leaf against "
                "a plain background.",
                "Avoid moving infected plant material across healthy plots while awaiting review.",
            ),
            crop_management=(
                "Keep basic field hygiene: avoid overhead evening watering and control weeds.",
            ),
            monitoring=(
                "Continue observing affected plants over the next 24–48 hours for lesion spread.",
            ),
            expert_consultation=(
                "Share the photograph and field observations with a local agronomist or KVK "
                "expert for an authoritative diagnosis."
            ),
            disclaimer=PRELIMINARY_DISCLAIMER,
        )

    normalized_disease = predicted_disease.strip().casefold()
    entry = _CURATED_KB.get((normalized_crop, normalized_disease))
    if entry is not None:
        return RecommendationOutput(
            available=True,
            guidance_level="curated",
            summary=entry.summary,
            preventive_practices=entry.preventive_practices,
            crop_management=entry.crop_management,
            monitoring=entry.monitoring,
            expert_consultation=entry.expert_consultation,
            disclaimer=PRELIMINARY_DISCLAIMER,
        )

    return RecommendationOutput(
        available=False,
        guidance_level="general_precautionary",
        summary=(
            f"No curated knowledge-base entry is currently available for "
            f"'{normalized_disease}' on '{normalized_crop}'."
        ),
        preventive_practices=(
            "Isolate visibly affected plant parts where practical and sanitize handling tools.",
            "Avoid excess canopy moisture and maintain good field drainage.",
        ),
        crop_management=(
            "Follow standard integrated pest and disease management (IPM) hygiene for the crop.",
        ),
        monitoring=("Document symptom progression across multiple plants and leaves.",),
        expert_consultation=(
            "Consult a qualified agronomist or KVK specialist for validated local guidance "
            "before applying any treatment."
        ),
        disclaimer=PRELIMINARY_DISCLAIMER,
    )
