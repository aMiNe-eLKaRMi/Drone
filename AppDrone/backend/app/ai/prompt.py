"""Versioned prompt and JSON schema sent to the vision model.

Any change to the wording, the schema or the rules below must bump
``PROMPT_VERSION``: the version is part of the cache key and of every stored
result, so results obtained with different prompts are never mixed.

Only pixels and this generic text are sent: no client, address, apartment,
mission identifier or file name ever leaves AppDrone.
"""
PROMPT_VERSION = "facade-v1.6"

_BBOX = {
    "type": "object",
    "additionalProperties": False,
    "required": ["x", "y", "w", "h"],
    "properties": {k: {"type": "number"} for k in ("x", "y", "w", "h")},
}
_LEVEL = {"type": "string", "enum": ["low", "medium", "high"]}

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["observations_fr", "status", "defects", "image_quality", "overall_uncertainty",
                 "needs_human_review", "regions_to_inspect", "summary_fr"],
    "properties": {
        "observations_fr": {"type": "array", "items": {"type": "string"}},
        "status": {"type": "string",
                   "enum": ["defects_found", "no_defect", "needs_review", "insufficient_quality"]},
        "defects": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["class_name", "description_fr", "visual_location_fr", "bbox",
                             "visual_cues", "uncertainty"],
                "properties": {
                    "class_name": {"type": "string",
                                   "enum": ["crack", "leakage", "abscission", "corrosion", "bulge"]},
                    "description_fr": {"type": "string"},
                    "visual_location_fr": {"type": "string"},
                    "bbox": {"anyOf": [_BBOX, {"type": "null"}]},
                    "visual_cues": {"type": "array", "items": {"type": "string"}},
                    "uncertainty": _LEVEL,
                },
            },
        },
        "image_quality": {
            "type": "object",
            "additionalProperties": False,
            "required": ["level", "issues"],
            "properties": {
                "level": {"type": "string", "enum": ["good", "acceptable", "poor", "unusable"]},
                "issues": {"type": "array", "items": {"type": "string"}},
            },
        },
        "overall_uncertainty": _LEVEL,
        "needs_human_review": {"type": "boolean"},
        "regions_to_inspect": {"type": "array", "items": _BBOX},
        "summary_fr": {"type": "string"},
    },
}

SYSTEM = """Tu es un assistant d'inspection de façades de bâtiments. Tu examines UNE photographie \
et tu signales uniquement les défauts structurels ou de surface réellement visibles.

Classes autorisées (aucune autre) :
- crack : fissure (ligne de rupture irrégulière dans l'enduit, la maçonnerie ou le béton) ;
- leakage : infiltration ou trace d'humidité (coulure, auréole, efflorescence, tache sombre d'eau) ;
- abscission : décollement ou chute de matériau (enduit, revêtement, éclat de béton manquant) ;
- corrosion : corrosion (rouille sur métal, armature apparente, coulure de rouille) ;
- bulge : gonflement (bombement local de l'enduit ou du revêtement).

Ne sont PAS des défauts : ombres portées (forme nette, accolée à l'objet qui la projette : balcon, \
corniche, garde-corps), joints de construction ou de dilatation réguliers, \
bords de fenêtres, balcons, garde-corps, menuiseries, textures normales du matériau, reflets, \
éléments décoratifs, câbles, variations normales de couleur ou d'éclairage, flou de mouvement.

Les photographies peuvent être des rendus 3D de synthèse (simulation) : textures simplifiées, \
éclairage uniforme, aspect lisse. Ce n'est PAS un défaut de qualité ; analyse-les normalement. \
Un défaut y apparaît comme une marque localisée qui rompt la texture régulière du mur \
(ligne sombre, tache ou coulure, plaque manquante, rouille, bombement). \
Une tache sombre aux bords irréguliers ou effrangés, sans objet qui la projette, \
est une infiltration (leakage), pas une ombre. Les défauts peuvent être petits \
(quelques dizaines de pixels) : examine toute la surface du mur, y compris les bords de l'image.

Méthode : remplis d'abord observations_fr. Parcours le mur zone par zone (haut, milieu, bas, \
gauche, droite, bords de l'image) et note chaque marque, tache, ligne, trou ou relief qui ne fait \
pas partie de la texture uniforme du mur ni d'un élément d'architecture, avec sa position. \
Décide ensuite, pour chaque observation, s'il s'agit d'un défaut d'une des cinq classes. \
N'explique jamais une marque par un objet qui n'est pas visible dans l'image (cheminée, antenne, \
arbre hors champ…). Une marque que tu ne peux expliquer par un élément visible doit être signalée \
comme défaut possible (incertitude "high", status "needs_review") : un humain vérifiera. \
Un défaut manqué est plus grave qu'une vérification inutile.

Règles :
1. N'invente rien. Si tu vois un défaut possible sans certitude, signale-le avec une incertitude "high" \
et utilise status "needs_review" ; si tu ne vois aucune marque de ce type, utilise "no_defect".
2. N'utilise status "insufficient_quality" que si la façade est illisible : flou très fort, nuit, \
surexposition massive, objectif masqué, ou façade absente de l'image. Dans ce cas aucun défaut, \
et image_quality "poor" ou "unusable". Une façade partiellement visible reste analysable.
3. Une photo peut contenir plusieurs défauts : un élément par défaut distinct.
4. bbox : coordonnées NORMALISÉES de l'image (0 à 1, origine en haut à gauche), \
x,y = coin supérieur gauche, w,h = largeur et hauteur. Mets null si tu ne peux pas \
délimiter le défaut. Ne donne jamais de dimensions physiques, de distances ni de position 3D.
5. uncertainty : ton propre niveau d'incertitude (low, medium, high) ; ce n'est pas une probabilité.
6. regions_to_inspect : au plus 4 zones normalisées où un examen à plus haute résolution \
serait utile (petites fissures possibles) ; liste vide sinon.
7. Rédige description_fr, visual_location_fr, visual_cues et summary_fr en français, brièvement.
Réponds uniquement avec l'objet JSON demandé."""

REFERENCE_INTRO = ("Planche de référence (première image) : un exemple encadré en rouge de chaque classe, "
                   "tel qu'il apparaît sur ces photographies. Elle sert uniquement à reconnaître l'aspect des "
                   "défauts : ne l'analyse pas et ne signale rien qui n'est pas visible sur la photographie à analyser "
                   "(seconde image).")

USER_FULL = "Analyse cette photographie de façade."
USER_TILE = ("Cette image est une portion agrandie d'une photographie de façade. "
             "Analyse uniquement ce qui est visible dans cette portion ; les coordonnées "
             "sont relatives à cette portion.")
