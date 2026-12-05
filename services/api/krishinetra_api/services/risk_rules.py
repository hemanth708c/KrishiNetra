"""Configurable environmental disease-suitability rules with documented sources.

Rules assess environmental suitability ONLY. Favorable weather alone never confirms
that a crop disease is present in the field, and is distinct from AI image screening.

Scientific boundary:
- Open-Meteo supplies ambient temperature, ambient relative humidity, and precipitation.
- Ambient relative humidity is used strictly as a macro-weather environmental proxy,
  NOT as a substitute for measured leaf-wetness duration.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DiseaseEnvironmentalRule:
    """Conservative environmental suitability bounds for a crop disease."""

    crop_code: str
    disease_name: str
    temp_min_c: float
    temp_max_c: float
    high_humidity_min_percent: float
    moderate_humidity_min_percent: float
    rain_increases_risk: bool
    source: str
    limitations: str


UNSUPPORTED_DISEASE_REASONS: dict[tuple[str, str], str] = {
    ("grape", "esca_black_measles"): (
        "Esca (black measles) is a chronic fungal trunk/vascular complex driven by pruning "
        "wounds and multi-year wood decay rather than short-term ambient weather thresholds."
    ),
    ("orange", "huanglongbing_citrus_greening"): (
        "Huanglongbing (citrus greening) is a systemic bacterial disease vectored by the Asian "
        "citrus psyllid; weather rules alone cannot assess vector or nursery-stock risk."
    ),
    ("tomato", "tomato_yellow_leaf_curl_virus"): (
        "Tomato yellow leaf curl virus is a whitefly-vectored begomovirus whose risk depends on "
        "Bemisia tabaci vector pressure and inoculum rather than direct weather thresholds."
    ),
    ("tomato", "tomato_mosaic_virus"): (
        "Tomato mosaic virus is mechanically and seed-transmitted and is largely independent of "
        "short-term ambient temperature, humidity, or rainfall thresholds."
    ),
}


ENVIRONMENTAL_RISK_RULES: dict[tuple[str, str], DiseaseEnvironmentalRule] = {
    ("tomato", "late_blight"): DiseaseEnvironmentalRule(
        crop_code="tomato",
        disease_name="late_blight",
        temp_min_c=10.0,
        temp_max_c=24.0,
        high_humidity_min_percent=85.0,
        moderate_humidity_min_percent=75.0,
        rain_increases_risk=True,
        source="Standard plant pathology guidelines for Phytophthora infestans (cool, humid, wet).",
        limitations=(
            "Assesses ambient macro-weather only; polyhouse microclimate, leaf wetness duration, "
            "cultivar resistance, and inoculum presence are not measured."
        ),
    ),
    ("tomato", "early_blight"): DiseaseEnvironmentalRule(
        crop_code="tomato",
        disease_name="early_blight",
        temp_min_c=24.0,
        temp_max_c=29.0,
        high_humidity_min_percent=80.0,
        moderate_humidity_min_percent=70.0,
        rain_increases_risk=True,
        source=("Plant pathology guidelines for Alternaria solani (warm, humid, wet foliage)."),
        limitations=(
            "Does not measure overhead irrigation, plant nutrition stress, or crop residue "
            "inoculum."
        ),
    ),
    ("tomato", "leaf_mold"): DiseaseEnvironmentalRule(
        crop_code="tomato",
        disease_name="leaf_mold",
        temp_min_c=20.0,
        temp_max_c=26.0,
        high_humidity_min_percent=85.0,
        moderate_humidity_min_percent=75.0,
        rain_increases_risk=False,
        source=(
            "Standard protected-cultivation pathology range for Passalora fulva (high humidity)."
        ),
        limitations=(
            "Ambient weather may underestimate humidity inside enclosed polyhouses or greenhouses."
        ),
    ),
    ("maize", "northern_leaf_blight"): DiseaseEnvironmentalRule(
        crop_code="maize",
        disease_name="northern_leaf_blight",
        temp_min_c=18.0,
        temp_max_c=27.0,
        high_humidity_min_percent=80.0,
        moderate_humidity_min_percent=70.0,
        rain_increases_risk=True,
        source=(
            "Standard extension pathology range for Exserohilum turcicum "
            "(moderate temperatures and high humidity)."
        ),
        limitations=(
            "Does not measure dew duration, hybrid resistance rating, or prior season residue."
        ),
    ),
    ("maize", "common_rust"): DiseaseEnvironmentalRule(
        crop_code="maize",
        disease_name="common_rust",
        temp_min_c=16.0,
        temp_max_c=23.0,
        high_humidity_min_percent=80.0,
        moderate_humidity_min_percent=70.0,
        rain_increases_risk=False,
        source=(
            "Standard extension pathology range for Puccinia sorghi "
            "(cool-to-moderate temperatures and high humidity)."
        ),
        limitations=(
            "Spore dispersal from distant fields and hybrid susceptibility are not observed."
        ),
    ),
    ("apple", "apple_scab"): DiseaseEnvironmentalRule(
        crop_code="apple",
        disease_name="apple_scab",
        temp_min_c=10.0,
        temp_max_c=24.0,
        high_humidity_min_percent=90.0,
        moderate_humidity_min_percent=75.0,
        rain_increases_risk=True,
        source=(
            "ICAR Indian Journal of Agricultural Sciences: 'Relevance of Mills infection periods "
            "to apple scab (Venturia inaequalis) prediction and rescheduling' "
            "(https://epubs.icar.org.in/index.php/IJAgS/article/view/26355); OMAFRA "
            "(https://cropprotectionhub.omafra.gov.on.ca/supporting-information/apples/apple-notes/"
            "relationship-of-temperature-and-moisture-to-apple-scab-infection)."
        ),
        limitations=(
            "Environmental proxy only: Mills infection periods require continuous leaf-wetness "
            "hours (6-21 h depending on temperature), which Open-Meteo ambient RH does not "
            "measure. Applicable mainly to Indian temperate Himalayan orchards (J&K, HP)."
        ),
    ),
    ("apple", "black_rot"): DiseaseEnvironmentalRule(
        crop_code="apple",
        disease_name="black_rot",
        temp_min_c=20.0,
        temp_max_c=28.0,
        high_humidity_min_percent=85.0,
        moderate_humidity_min_percent=75.0,
        rain_increases_risk=True,
        source=(
            "Penn State Extension: 'Pome Fruit Disease - Black Rot and Frogeye Leaf Spot' "
            "(https://extension.psu.edu/pome-fruit-disease-black-rot-and-frogeye-leaf-spot); "
            "Extension Foundation: 'Black Rot of Apple' "
            "(https://apples.extension.org/black-rot-of-apple/)."
        ),
        limitations=(
            "Environmental proxy only: Diplodia seriata (Botryosphaeria obtusa) requires 4.5-9 h "
            "surface wetness and overwintering mummies/cankers; ambient RH is not leaf wetness."
        ),
    ),
    ("apple", "cedar_apple_rust"): DiseaseEnvironmentalRule(
        crop_code="apple",
        disease_name="cedar_apple_rust",
        temp_min_c=10.0,
        temp_max_c=24.0,
        high_humidity_min_percent=85.0,
        moderate_humidity_min_percent=75.0,
        rain_increases_risk=True,
        source=(
            "Cornell University IPM 444: 'Cedar-Apple Rust' "
            "(https://courses.cit.cornell.edu/ipm444/lec-notes/extra/"
            "pest-mgmt-cedar-apple-rust.pdf); "
            "University of Illinois Extension "
            "(https://web.extension.illinois.edu/shrubselector/detail_problem.cfm?PathogenID=1)."
        ),
        limitations=(
            "Regional & host caveat: Gymnosporangium juniperi-virginianae is primarily North "
            "American and strictly requires alternate Juniperus hosts within 2-5 miles plus 4-6+ h "
            "leaf wetness. Relevance in Indian orchards is limited to areas with Juniperus hosts."
        ),
    ),
    ("bell_pepper", "bacterial_spot"): DiseaseEnvironmentalRule(
        crop_code="bell_pepper",
        disease_name="bacterial_spot",
        temp_min_c=24.0,
        temp_max_c=30.0,
        high_humidity_min_percent=85.0,
        moderate_humidity_min_percent=75.0,
        rain_increases_risk=True,
        source=(
            "NC State Extension: 'Bacterial Spot of Pepper and Tomato' "
            "(https://content.ces.ncsu.edu/bacterial-spot-of-pepper-and-tomato)."
        ),
        limitations=(
            "Environmental proxy only: Xanthomonas spp. require free water films and rain splash "
            "for stomatal entry; ambient RH does not measure leaf wetness or polyhouse humidity."
        ),
    ),
    ("cherry", "powdery_mildew"): DiseaseEnvironmentalRule(
        crop_code="cherry",
        disease_name="powdery_mildew",
        temp_min_c=20.0,
        temp_max_c=30.0,
        high_humidity_min_percent=85.0,
        moderate_humidity_min_percent=70.0,
        rain_increases_risk=False,
        source=(
            "Penn State Extension: 'Powdery Mildew' "
            "(https://extension.psu.edu/powdery-mildew); ICAR Indian Journal of Agricultural "
            "Sciences (https://epubs.icar.org.in/index.php/IJAgS/article/view/155432)."
        ),
        limitations=(
            "Environmental proxy only: Podosphaera clandestina favours warm, high-RH nights "
            "without heavy rain (rain washes spores off leaves); canopy RH may differ from ambient."
        ),
    ),
    ("grape", "black_rot"): DiseaseEnvironmentalRule(
        crop_code="grape",
        disease_name="black_rot",
        temp_min_c=21.0,
        temp_max_c=27.0,
        high_humidity_min_percent=85.0,
        moderate_humidity_min_percent=75.0,
        rain_increases_risk=True,
        source=(
            "University of Kentucky Plant Pathology (Spotts, 1977): 'Midwest Grape Production "
            "Guide B-919' "
            "(https://plantpathology.mgcafe.uky.edu/files/mw_grape_productn_b919.pdf); "
            "UMass Extension: 'Grape IPM - Black Rot' "
            "(https://www.umass.edu/agriculture-food-environment/fruit/fact-sheets/grape-ipm-black-rot)."
        ),
        limitations=(
            "Environmental proxy only: Guignardia bidwellii requires 6-24 h continuous leaf "
            "wetness and susceptible berry stages (pre-bloom to 6 weeks post-bloom); ambient RH "
            "does not measure leaf wetness."
        ),
    ),
    ("grape", "leaf_blight_isariopsis_leaf_spot"): DiseaseEnvironmentalRule(
        crop_code="grape",
        disease_name="leaf_blight_isariopsis_leaf_spot",
        temp_min_c=20.0,
        temp_max_c=30.0,
        high_humidity_min_percent=85.0,
        moderate_humidity_min_percent=75.0,
        rain_increases_risk=True,
        source=(
            "ICAR-NRCG Pune: 'Weather Based Grape Advisory' (2023) "
            "(https://www.nrcgrapes.in/archives-Weekly%20Advisory/"
            "Weather%20Advisory%2031-08-2023_06-09-2023.htm); "
            "ICDP / Park et al. (2014) "
            "(https://publications.icdp.ro/publicatii/lucrari%202014/10.%20Park%20Korea.pdf)."
        ),
        limitations=(
            "Environmental proxy only: Pseudocercospora vitis (Isariopsis clavispora) thrives in "
            "warm, humid Indian viticulture; ambient RH does not measure canopy leaf wetness."
        ),
    ),
    ("maize", "cercospora_leaf_spot_gray_leaf_spot"): DiseaseEnvironmentalRule(
        crop_code="maize",
        disease_name="cercospora_leaf_spot_gray_leaf_spot",
        temp_min_c=20.0,
        temp_max_c=30.0,
        high_humidity_min_percent=90.0,
        moderate_humidity_min_percent=80.0,
        rain_increases_risk=True,
        source=(
            "Purdue University Extension: 'Gray Leaf Spot of Corn (BP-56)' "
            "(https://www.extension.purdue.edu/extmedia/BP/BP-56.pdf)."
        ),
        limitations=(
            "Environmental proxy only: Cercospora zeae-maydis requires 12-13+ h continuous leaf "
            "wetness/dew and residue inoculum, which ambient RH and rain cannot directly verify."
        ),
    ),
    ("peach", "bacterial_spot"): DiseaseEnvironmentalRule(
        crop_code="peach",
        disease_name="bacterial_spot",
        temp_min_c=24.0,
        temp_max_c=29.0,
        high_humidity_min_percent=85.0,
        moderate_humidity_min_percent=75.0,
        rain_increases_risk=True,
        source=(
            "APS Journals (Phytopathology): 'Xanthomonas arboricola pv. pruni' "
            "(https://apsjournals.apsnet.org/doi/10.1094/PHYTO-09-24-0298-R); "
            "PubMed Central (https://pmc.ncbi.nlm.nih.gov/articles/PMC5841804/)."
        ),
        limitations=(
            "Environmental proxy only: Xanthomonas arboricola pv. pruni requires 5-10+ h leaf "
            "wetness for infection; ambient RH does not measure leaf-wetness duration."
        ),
    ),
    ("potato", "early_blight"): DiseaseEnvironmentalRule(
        crop_code="potato",
        disease_name="early_blight",
        temp_min_c=24.0,
        temp_max_c=29.0,
        high_humidity_min_percent=80.0,
        moderate_humidity_min_percent=70.0,
        rain_increases_risk=True,
        source=(
            "ICAR Potato Journal / Indian potato pathology advisories for Alternaria solani "
            "(https://epubs.icar.org.in/index.php/PotatoJ/article/view/41808)."
        ),
        limitations=(
            "Environmental proxy only: Does not measure crop age, nutrient stress, dew cycles, or "
            "soil/residue inoculum."
        ),
    ),
    ("potato", "late_blight"): DiseaseEnvironmentalRule(
        crop_code="potato",
        disease_name="late_blight",
        temp_min_c=10.0,
        temp_max_c=24.0,
        high_humidity_min_percent=85.0,
        moderate_humidity_min_percent=75.0,
        rain_increases_risk=True,
        source=(
            "ICAR-CPRI / Potato Journal: 'LATE BLIGHT DISEASE OF POTATO AND ITS MANAGEMENT' "
            "(https://epubs.icar.org.in/index.php/PotatoJ/article/view/41808)."
        ),
        limitations=(
            "Environmental proxy only: Phytophthora infestans epidemics in Indian plains/hills "
            "depend on prolonged fog, dew, or >18 h leaf wetness not measured by ambient RH."
        ),
    ),
    ("squash", "powdery_mildew"): DiseaseEnvironmentalRule(
        crop_code="squash",
        disease_name="powdery_mildew",
        temp_min_c=20.0,
        temp_max_c=30.0,
        high_humidity_min_percent=85.0,
        moderate_humidity_min_percent=70.0,
        rain_increases_risk=False,
        source=(
            "ICAR Indian Journal of Agricultural Sciences: 'Identification of novel source of "
            "resistance to powdery mildew in bottle gourd' "
            "(https://epubs.icar.org.in/index.php/IJAgS/article/view/155432); "
            "Penn State Extension (https://extension.psu.edu/powdery-mildew)."
        ),
        limitations=(
            "Environmental proxy only: Podosphaera xanthii is favoured by warm, humid nights "
            "without heavy rain (rain washes conidia); canopy microclimate is not measured."
        ),
    ),
    ("strawberry", "leaf_scorch"): DiseaseEnvironmentalRule(
        crop_code="strawberry",
        disease_name="leaf_scorch",
        temp_min_c=20.0,
        temp_max_c=25.0,
        high_humidity_min_percent=85.0,
        moderate_humidity_min_percent=75.0,
        rain_increases_risk=True,
        source=(
            "OMAFRA Ontario Crop IPM: 'Strawberries - Leaf Scorch' "
            "(https://cropipm.omafra.gov.on.ca/en-ca/crops/strawberries/diseases/"
            "9e74cfc8-9d58-4ad3-9d76-17192507efb7); UC IPM "
            "(https://ipm.ucanr.edu/home-and-landscape/leaf-scorch-of-strawberries/)."
        ),
        limitations=(
            "Environmental proxy only: Diplocarpon earliana requires 12-24+ h continuous free "
            "moisture on leaves; ambient RH does not measure leaf-wetness duration."
        ),
    ),
    ("tomato", "bacterial_spot"): DiseaseEnvironmentalRule(
        crop_code="tomato",
        disease_name="bacterial_spot",
        temp_min_c=24.0,
        temp_max_c=30.0,
        high_humidity_min_percent=85.0,
        moderate_humidity_min_percent=75.0,
        rain_increases_risk=True,
        source=(
            "NC State Extension: 'Bacterial Spot of Pepper and Tomato' "
            "(https://content.ces.ncsu.edu/bacterial-spot-of-pepper-and-tomato)."
        ),
        limitations=(
            "Environmental proxy only: Xanthomonas spp. depend on rain splash and free water "
            "films; ambient RH does not measure leaf wetness or seed/transplant inoculum."
        ),
    ),
    ("tomato", "septoria_leaf_spot"): DiseaseEnvironmentalRule(
        crop_code="tomato",
        disease_name="septoria_leaf_spot",
        temp_min_c=15.0,
        temp_max_c=27.0,
        high_humidity_min_percent=90.0,
        moderate_humidity_min_percent=80.0,
        rain_increases_risk=True,
        source=(
            "UW-Madison Vegetable Pathology: 'Tomato Septoria Leaf Spot' "
            "(https://vegpath.plantpath.wisc.edu/diseases/tomato-septoria-leaf-spot/)."
        ),
        limitations=(
            "Environmental proxy only: Septoria lycopersici requires free water droplets and "
            "rain splash from lower debris; ambient RH does not measure leaf-wetness duration."
        ),
    ),
    ("tomato", "target_spot"): DiseaseEnvironmentalRule(
        crop_code="tomato",
        disease_name="target_spot",
        temp_min_c=20.0,
        temp_max_c=32.0,
        high_humidity_min_percent=90.0,
        moderate_humidity_min_percent=80.0,
        rain_increases_risk=True,
        source=(
            "UF/IFAS Extension: 'PP351' (https://ask.ifas.ufl.edu/publication/pp351); "
            "NC State Extension "
            "(https://rootcausereports.ces.ncsu.edu/library/"
            "ebcb4f30-fa04-4316-8c06-13586ce69095/); "
            "Auburn University ETD (https://etd.auburn.edu/handle/10415/6011)."
        ),
        limitations=(
            "Environmental proxy only: Corynespora cassiicola requires prolonged 16-44+ h "
            "continuous leaf wetness; ambient RH and rainfall cannot confirm wetness hours."
        ),
    ),
}


def get_supported_crop_diseases() -> dict[str, tuple[str, ...]]:
    """Return sorted crop codes mapped to their supported environmental disease keys."""
    grouped: dict[str, list[str]] = {}
    for crop_code, disease_name in ENVIRONMENTAL_RISK_RULES:
        grouped.setdefault(crop_code, []).append(disease_name)
    return {crop: tuple(diseases) for crop, diseases in sorted(grouped.items())}
