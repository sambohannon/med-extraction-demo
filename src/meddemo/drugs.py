"""Curated RxNorm table: single source of truth for case specs and normalisation."""

# rxnorm code -> (generic, dose, brand, canonical frequency)
DRUGS: dict[str, tuple[str, str, str, str]] = {
    "314076": ("lisinopril", "10 mg", "Zestril", "once daily"),
    "310798": ("hydrochlorothiazide", "25 mg", "Microzide", "once daily"),
    "860975": ("metformin ER", "500 mg", "Glucophage XR", "once daily"),
    "308136": ("amlodipine", "2.5 mg", "Norvasc", "once daily"),
    "314231": ("simvastatin", "10 mg", "Zocor", "at bedtime"),
    "312961": ("simvastatin", "20 mg", "Zocor", "at bedtime"),
    "309362": ("clopidogrel", "75 mg", "Plavix", "once daily"),
    "312938": ("sertraline", "100 mg", "Zoloft", "once daily"),
    "705129": ("nitroglycerin", "0.4 mg", "Nitrolingual", "as needed"),
    "745752": ("albuterol", "90 mcg", "ProAir", "every 6 hours as needed"),
    "2123111": ("albuterol", "90 mcg", "ProAir", "every 6 hours as needed"),
    "895996": ("fluticasone", "44 mcg", "Flovent", "twice daily"),
    "866412": ("metoprolol succinate ER", "100 mg", "Toprol XL", "once daily"),
    "866924": ("metoprolol tartrate", "25 mg", "Lopressor", "twice daily"),
    "835603": ("tramadol", "50 mg", "Ultram", "every 6 hours as needed"),
    "849574": ("naproxen", "220 mg", "Aleve", "twice daily as needed"),
    "198440": ("acetaminophen", "500 mg", "Tylenol", "every 6 hours as needed"),
    "206905": ("ibuprofen", "400 mg", "Motrin", "every 8 hours as needed"),
}
