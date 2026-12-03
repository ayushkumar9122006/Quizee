"""
JEE Main syllabus — subjects, chapters and keyword hints.

The chapter list follows the NTA JEE Main syllabus (2024 onwards), split
the way coaching institutes usually split it so that weakness analysis is
specific enough to act on (e.g. "Ray Optics" rather than just "Optics").

Every chapter name here is the canonical value stored in Question.chapter.
The keyword lists power the offline fallback tagger used when no AI key is
configured (and as a sanity check on AI output).
"""
from __future__ import annotations

import re
from typing import Optional

SUBJECTS = ["Physics", "Chemistry", "Mathematics"]

# subject -> [(chapter, [keywords...])]
SYLLABUS: dict[str, list[tuple[str, list[str]]]] = {
    "Physics": [
        ("Units and Measurements", ["dimension", "dimensional", "significant figure", "least count", "vernier", "screw gauge", "unit of", "error in", "percentage error"]),
        ("Kinematics", ["velocity", "acceleration", "projectile", "displacement", "relative velocity", "river", "rain", "uniformly accelerated", "trajectory", "range of"]),
        ("Laws of Motion", ["newton", "friction", "tension", "pulley", "inclined plane", "pseudo force", "free body", "coefficient of friction", "banking", "centripetal"]),
        ("Work, Energy and Power", ["work done", "kinetic energy", "potential energy", "power", "conservative force", "spring constant", "work-energy", "vertical circle"]),
        ("Centre of Mass and Collisions", ["centre of mass", "center of mass", "collision", "elastic", "inelastic", "coefficient of restitution", "impulse", "linear momentum"]),
        ("Rotational Motion", ["torque", "moment of inertia", "angular momentum", "rolling", "angular velocity", "radius of gyration", "rigid body", "rotational"]),
        ("Gravitation", ["gravitation", "gravitational", "satellite", "escape velocity", "orbital", "kepler", "planet", "acceleration due to gravity"]),
        ("Mechanical Properties of Solids", ["young's modulus", "youngs modulus", "stress", "strain", "bulk modulus", "shear modulus", "elastic limit", "poisson"]),
        ("Fluid Mechanics", ["viscosity", "bernoulli", "surface tension", "capillary", "buoyancy", "terminal velocity", "pascal", "stokes", "archimedes", "fluid"]),
        ("Thermal Properties of Matter", ["thermal expansion", "calorimetry", "specific heat", "latent heat", "conduction", "radiation", "stefan", "wien", "newton's law of cooling", "thermal conductivity"]),
        ("Thermodynamics", ["first law of thermodynamics", "adiabatic", "isothermal", "carnot", "heat engine", "entropy", "refrigerator", "isobaric", "isochoric", "efficiency of engine"]),
        ("Kinetic Theory of Gases", ["kinetic theory", "rms speed", "mean free path", "degrees of freedom", "equipartition", "ideal gas", "root mean square"]),
        ("Oscillations", ["simple harmonic", "shm", "oscillation", "time period of pendulum", "spring-mass", "amplitude", "damped"]),
        ("Waves and Sound", ["wave", "sound", "doppler", "beats", "standing wave", "resonance", "organ pipe", "string vibrat", "frequency of"]),
        ("Electrostatics", ["electric field", "electric potential", "coulomb", "gauss", "charge", "dipole", "equipotential", "electric flux"]),
        ("Capacitors", ["capacitor", "capacitance", "dielectric", "parallel plate"]),
        ("Current Electricity", ["resistance", "resistor", "ohm", "kirchhoff", "wheatstone", "potentiometer", "meter bridge", "emf", "internal resistance", "drift velocity", "current"]),
        ("Magnetic Effects of Current", ["magnetic field", "biot", "ampere", "solenoid", "lorentz force", "cyclotron", "galvanometer", "toroid"]),
        ("Magnetism and Matter", ["bar magnet", "magnetic moment", "diamagnetic", "paramagnetic", "ferromagnetic", "susceptibility", "hysteresis", "earth's magnetic"]),
        ("Electromagnetic Induction", ["faraday", "lenz", "induced emf", "self inductance", "mutual inductance", "eddy current", "motional emf", "magnetic flux"]),
        ("Alternating Current", ["alternating current", "lcr", "impedance", "reactance", "resonant frequency", "power factor", "transformer", "rms value", "ac circuit"]),
        ("Electromagnetic Waves", ["electromagnetic wave", "displacement current", "em wave", "electromagnetic spectrum"]),
        ("Ray Optics", ["lens", "mirror", "refraction", "refractive index", "prism", "total internal reflection", "focal length", "telescope", "microscope", "magnification"]),
        ("Wave Optics", ["interference", "diffraction", "young's double slit", "ydse", "fringe", "polarisation", "polarization", "huygens", "brewster", "malus"]),
        ("Dual Nature of Matter and Radiation", ["photoelectric", "work function", "de broglie", "stopping potential", "threshold frequency", "photon"]),
        ("Atoms", ["bohr", "hydrogen atom", "spectral series", "rydberg", "rutherford", "lyman", "balmer", "energy level"]),
        ("Nuclei", ["nucleus", "nuclear", "radioactive", "half life", "half-life", "binding energy", "mass defect", "fission", "fusion", "decay constant"]),
        ("Semiconductors and Electronic Devices", ["semiconductor", "diode", "p-n junction", "pn junction", "transistor", "logic gate", "zener", "rectifier", "nand", "nor gate"]),
        ("Experimental Skills", ["experiment", "least count of", "measured using", "vernier calipers", "spherometer"]),
    ],
    "Chemistry": [
        ("Some Basic Concepts of Chemistry", ["mole", "molar mass", "stoichiometry", "limiting reagent", "empirical formula", "molarity", "molality", "avogadro", "percentage composition"]),
        ("Atomic Structure", ["quantum number", "orbital", "electronic configuration", "aufbau", "hund", "pauli", "heisenberg", "de broglie wavelength", "bohr model", "nodes"]),
        ("Chemical Bonding and Molecular Structure", ["hybridisation", "hybridization", "vsepr", "bond order", "molecular orbital", "dipole moment", "bond angle", "hydrogen bond", "lone pair", "shape of"]),
        ("Chemical Thermodynamics", ["enthalpy", "entropy", "gibbs", "hess", "bond enthalpy", "spontaneous", "internal energy", "heat of"]),
        ("Solutions", ["raoult", "colligative", "osmotic pressure", "elevation in boiling", "depression in freezing", "van't hoff", "vant hoff", "henry's law", "vapour pressure"]),
        ("Chemical Equilibrium", ["equilibrium constant", "le chatelier", "kp", "kc", "reaction quotient", "degree of dissociation"]),
        ("Ionic Equilibrium", ["ph", "buffer", "solubility product", "ksp", "hydrolysis", "common ion", "acid dissociation", "pka", "indicator"]),
        ("Redox Reactions", ["oxidation number", "oxidation state", "redox", "balancing", "disproportionation", "n-factor", "equivalent weight"]),
        ("Electrochemistry", ["electrode potential", "nernst", "galvanic", "electrolysis", "faraday's law", "conductance", "conductivity", "kohlrausch", "emf of cell", "cell potential"]),
        ("Chemical Kinetics", ["rate constant", "order of reaction", "half life", "half-life", "arrhenius", "activation energy", "rate law", "first order", "zero order", "molecularity", "rate of reaction", "plot of rate", "catalyst", "rate law", "integrated rate", "rate of disappearance", "pseudo first"]),
        ("Classification of Elements and Periodicity", ["periodic", "ionisation enthalpy", "ionization energy", "electron gain", "electronegativity", "atomic radius", "ionic radius", "periodicity"]),
        ("p-Block Elements", ["p-block", "nitrogen family", "oxygen family", "halogen", "noble gas", "boron", "carbon family", "interhalogen", "oxoacid", "xenon", "ozone"]),
        ("d- and f-Block Elements", ["d-block", "f-block", "transition metal", "lanthanoid", "actinoid", "lanthanide", "kmno4", "k2cr2o7", "dichromate", "permanganate"]),
        ("Coordination Compounds", ["coordination", "ligand", "crystal field", "werner", "chelate", "complex", "isomerism in complexes", "denticity", "cfse", "iupac name of complex"]),
        ("Purification and Characterisation of Organic Compounds", ["chromatography", "distillation", "crystallisation", "lassaigne", "kjeldahl", "dumas", "carius", "estimation of"]),
        ("General Organic Chemistry", ["inductive effect", "resonance", "hyperconjugation", "carbocation", "carbanion", "free radical", "nucleophile", "electrophile", "iupac name", "isomerism", "stereoisomer", "acidity order", "basicity order", "goc", "reactive species", "reaction intermediate", "e or z", "e/z", "r or s", "chirality", "optical isomer", "nucleophilicity", "stability of", "tautomer", "mesomeric"]),
        ("Hydrocarbons", ["alkane", "alkene", "alkyne", "benzene", "aromatic", "markovnikov", "ozonolysis", "friedel", "wurtz", "conformation"]),
        ("Haloalkanes and Haloarenes", ["haloalkane", "haloarene", "alkyl halide", "sn1", "sn2", "aryl halide", "elimination", "e1", "e2", "grignard"]),
        ("Alcohols, Phenols and Ethers", ["alcohol", "phenol", "ether", "lucas", "williamson", "reimer", "kolbe", "dehydration of"]),
        ("Aldehydes, Ketones and Carboxylic Acids", ["aldehyde", "ketone", "carboxylic", "aldol", "cannizzaro", "tollens", "fehling", "hvz", "carbonyl", "ester", "clemmensen", "wolff"]),
        ("Amines and Nitrogen Compounds", ["amine", "diazonium", "hoffmann", "hofmann", "gabriel", "aniline", "nitro", "coupling reaction", "carbylamine", "hinsberg"]),
        ("Biomolecules", ["carbohydrate", "glucose", "protein", "amino acid", "vitamin", "nucleic acid", "dna", "rna", "enzyme", "peptide"]),
        ("Principles of Practical Chemistry", ["salt analysis", "titration", "detection of", "functional group test", "preparation of", "qualitative analysis"]),
    ],
    "Mathematics": [
        ("Sets, Relations and Functions", ["set", "relation", "function", "domain", "range of the function", "one-one", "onto", "bijective", "equivalence relation", "composite function"]),
        ("Complex Numbers", ["complex number", "argand", "modulus", "argument", "iota", "conjugate", "cube root of unity", "de moivre"]),
        ("Quadratic Equations", ["quadratic", "roots", "discriminant", "sum of roots", "product of roots", "nature of roots"]),
        ("Matrices and Determinants", ["matrix", "matrices", "determinant", "adjoint", "inverse of", "singular", "cramer", "transpose", "symmetric matrix"]),
        ("Permutations and Combinations", ["permutation", "combination", "arrangement", "ways", "selected", "committee", "distribution of"]),
        ("Binomial Theorem", ["binomial", "coefficient of", "expansion", "general term", "middle term"]),
        ("Sequences and Series", ["arithmetic progression", "geometric progression", "a.p.", "g.p.", "harmonic", "sum of the series", "sum of n terms", "a.m.", "g.m."]),
        ("Limits, Continuity and Differentiability", ["limit", "continuity", "continuous", "differentiable", "differentiability", "l'hospital", "lim"]),
        ("Differentiation", ["derivative", "differentiate", "dy/dx", "chain rule", "implicit differentiation", "parametric"]),
        ("Application of Derivatives", ["maxima", "minima", "tangent", "normal", "increasing", "decreasing", "rate of change", "monotonic", "rolle", "mean value theorem"]),
        ("Indefinite Integration", ["indefinite integral", "integrate", "antiderivative", "integration by parts", "∫ "]),
        ("Definite Integration", ["definite integral", "∫_", "limits of integration", "properties of definite", "leibniz"]),
        ("Area Under Curves", ["area bounded", "area enclosed", "area under", "area of the region"]),
        ("Differential Equations", ["differential equation", "order and degree", "integrating factor", "variable separable", "homogeneous differential"]),
        ("Straight Lines", ["straight line", "slope", "intercept", "angle between lines", "distance of point from line", "concurrent", "collinear"]),
        ("Circles", ["circle", "radius", "chord", "tangent to the circle", "family of circles", "orthogonal"]),
        ("Conic Sections", ["parabola", "ellipse", "hyperbola", "eccentricity", "focus", "directrix", "latus rectum", "conic"]),
        ("Three Dimensional Geometry", ["direction cosine", "direction ratio", "plane", "skew lines", "3d", "line in space", "shortest distance between"]),
        ("Vector Algebra", ["vector", "dot product", "cross product", "scalar triple", "unit vector", "projection of"]),
        ("Statistics", ["mean", "median", "mode", "variance", "standard deviation", "mean deviation"]),
        ("Probability", ["probability", "bayes", "random variable", "binomial distribution", "independent events", "conditional probability", "die", "dice", "coin"]),
        ("Trigonometry", ["sin", "cos", "tan", "trigonometric", "inverse trigonometric", "height and distance", "sin⁻¹", "tan⁻¹", "general solution"]),
    ],
}

# Extra phrases seen in JEE papers (multi-word phrases score double)
_EXTRA_KEYWORDS: dict[str, dict[str, list[str]]] = {
    "Physics": {
        "Ray Optics": ["ray of light", "equilateral prism", "angle of deviation", "minimum deviation", "biconvex", "concave", "convex", "compound microscope"],
        "Mechanical Properties of Solids": ["modulus of rigidity", "rigidity", "breaking stress", "elongation", "steel wire"],
        "Gravitation": ["earth's surface", "below the earth", "above the earth", "radius of the earth", "change in g"],
        "Semiconductors and Electronic Devices": ["logic circuit", "input combination", "and gate", "or gate", "not gate"],
        "Alternating Current": ["a.c. source", "ac source", "angular frequency"],
        "Electromagnetic Induction": ["inductance", "inductor"],
        "Current Electricity": ["terminals", "battery", "potential difference across"],
        "Experimental Skills": ["zero error", "vernier scale", "main scale"],
        "Kinematics": ["dropped from", "above the ground", "thrown up", "thrown vertically", "free fall", "freely falling", "horizontal range", "time of flight", "maximum height", "swims", "shortest time", "shortest path"],
        "Centre of Mass and Collisions": ["collides", "head-on", "head on", "recoil", "explodes", "bullet", "fraction of kinetic energy"],
        "Rotational Motion": ["rolls", "without slipping", "rolling", "disc", "ring", "flywheel", "angular acceleration"],
        "Thermodynamics": ["work done by the gas", "adiabatic expansion", "isothermal expansion", "pv diagram", "p-v diagram", "cyclic process", "first law"],
        "Laws of Motion": ["blocks", "string", "rough", "minimum force", "lift", "elevator"],
        "Work, Energy and Power": ["motor", "lifts", "work done by the spring", "spring force", "work-energy theorem"],
        "Electromagnetic Waves": ["electromagnetic", "em spectrum", "microwave", "x-ray", "gamma ray", "infrared", "ultraviolet"],
        "Wave Optics": ["single slit", "double slit", "central maximum", "coherent"],
        "Magnetic Effects of Current": ["circular loop", "current carrying", "moving coil"],
        "Oscillations": ["harmonic motion", "simple pendulum", "spring constant k is attached"],
        "Fluid Mechanics": ["glycerine", "pipe", "liquid", "density of the liquid", "floats"],
        "Thermal Properties of Matter": ["joined in series", "temperature of the junction", "black body", "heat flow"],
        "Atoms": ["hydrogen spectrum", "ionisation energy of hydrogen", "excited state"],
        "Nuclei": ["nucleon", "mass number", "alpha decay", "beta decay"],
    },
    "Chemistry": {
        "Ionic Equilibrium": ["sparingly soluble", "solubility", "ph of", "acidic medium"],
        "Chemical Bonding and Molecular Structure": ["hybridized", "hybridised", "sp³d", "sp3d", "sp³", "lone pair"],
        "Amines and Nitrogen Compounds": ["isocyanide", "cyanide", "aromatic amine", "nh₂"],
        "Alcohols, Phenols and Ethers": ["pcc", "nitrophenol", "o-nitrophenol", "p-nitrophenol", "dehydration"],
        "Principles of Practical Chemistry": ["primary standard", "titrimetric", "phenolphthalein"],
        "Coordination Compounds": ["metal carbonyl", "carbonyls", "eg orbital", "t2g"],
        "Chemical Equilibrium": ["pressure equilibrium constant", "kp and kc", "relation between kp"],
        "p-Block Elements": ["phosphorus", "phosphoric", "metaphosphoric", "p-o-p", "sulphur", "sulfur", "chlorine", "nitrogen oxide", "silicon", "silicate", "borax", "diborane", "aluminium"],
        "Coordination Compounds": ["octahedral complex", "tetrahedral complex", "square planar", "strong field", "weak field", "spectrochemical"],
        "Principles of Practical Chemistry": ["titration of", "indicator used", "end point", "oxalic acid against"],
        "Haloalkanes and Haloarenes": ["alkyl halide", "sn2 reaction", "sn1 reaction", "halide"],
        "Alcohols, Phenols and Ethers": ["salicylaldehyde", "reimer-tiemann", "lucas test", "chcl3 and naoh"],
        "Aldehydes, Ketones and Carboxylic Acids": ["iodoform", "silver mirror", "benzaldehyde", "concentrated naoh", "acetaldehyde", "acetone"],
        "Amines and Nitrogen Compounds": ["nano2", "nitrous acid", "hinsberg's reagent", "benzenediazonium"],
        "Biomolecules": ["scurvy", "deficiency", "fructose", "sucrose", "starch", "cellulose", "nucleotide"],
        "Hydrocarbons": ["propene", "butene", "ethyne", "peroxide effect", "anti-markovnikov"],
        "Chemical Thermodynamics": ["delta h", "delta s", "gibbs energy", "free energy"],
        "Solutions": ["freezing point", "boiling point", "molal", "positive deviation", "negative deviation", "azeotrope"],
        "Some Basic Concepts of Chemistry": ["empirical formula", "molecular formula", "moles of", "grams of"],
        "Chemical Kinetics": ["order of reaction", "rate doubles", "rate of a reaction"],
        "Electrochemistry": ["faradays", "faraday", "deposit", "molar conductivity", "limiting molar"],
    },
    "Mathematics": {
        "Matrices and Determinants": ["system of linear equations", "infinitely many solutions", "consistent", "adj("],
        "Straight Lines": ["orthocentre", "orthocenter", "centroid", "equilateral triangle", "vertex p"],
        "Three Dimensional Geometry": ["distance of the point", "point of intersection of the lines", "lines r", "from the line"],
        "Definite Integration": ["value of the integral", "∫0", "∫π"],
        "Sequences and Series": ["∑", "sum of the first", "terms of an a.p.", "in gp", "in ap", "in a.p.", "in g.p.", "common ratio", "common difference", "the ap", "the gp", "arithmetic mean", "geometric mean"],
        "Matrices and Determinants": ["system of equations", "no solution", "unique solution", "adj(a)", "|a|", "2x2 matrix", "3x3 matrix"],
        "Application of Derivatives": ["maximum value of", "minimum value of", "greatest value", "least value", "equation of the tangent", "equation of the normal", "point of inflection"],
        "Indefinite Integration": ["integral of", "∫ e^x", "dx is", "+ c"],
        "Definite Integration": ["from 0 to", "definite integral of", "integral from"],
        "Straight Lines": ["equation of the line", "perpendicular to", "parallel to the line", "line passing through"],
        "Circles": ["centre (", "touching the x-axis", "touching the y-axis"],
        "Probability": ["at least", "heads", "tails", "defective", "drawn at random", "two dice", "dice are thrown"],
        "Complex Numbers": ["|z", "z lies on", "cube root of unity", "w is a cube root", "ω"],
        "Quadratic Equations": ["roots of", "x^2 -", "x² -"],
        "Statistics": ["mean deviation", "variance of", "the data"],
        "Differential Equations": ["dy/dx +", "solution of the differential"],
        "Differentiation": ["x^x", "second derivative", "d2y/dx2"],
    },
}
for _subj, _chs in _EXTRA_KEYWORDS.items():
    for _i, (_ch, _kws) in enumerate(SYLLABUS[_subj]):
        if _chs.get(_ch):
            SYLLABUS[_subj][_i] = (_ch, _kws + [k for k in _chs[_ch] if k not in _kws])

# Words that appear in many chapters count half, so one generic hit can't outvote the topic
_GENERIC = {"mole", "set", "function", "relation", "power", "wave", "charge", "complex", "ways", "selected", "mean",
            "velocity", "displacement", "radius", "roots", "focus", "plane", "resonance", "elastic", "emf",
            "balancing", "periodic", "indicator", "ph", "orbital", "increasing", "decreasing", "tangent", "normal"}

_ALL_CHAPTERS: dict[str, str] = {
    ch.lower(): subj for subj, items in SYLLABUS.items() for ch, _ in items
}
_CANONICAL: dict[str, str] = {ch.lower(): ch for items in SYLLABUS.values() for ch, _ in items}


def syllabus_payload() -> list[dict]:
    """JSON-friendly syllabus for the frontend dropdowns."""
    return [
        {"subject": subj, "chapters": [ch for ch, _ in items]}
        for subj, items in SYLLABUS.items()
    ]


def canonical_chapter(name: Optional[str]) -> Optional[str]:
    """Return the canonical spelling of a chapter name, or None if unknown."""
    if not name:
        return None
    return _CANONICAL.get(str(name).strip().lower())


def subject_of_chapter(chapter: Optional[str]) -> Optional[str]:
    if not chapter:
        return None
    return _ALL_CHAPTERS.get(str(chapter).strip().lower())


_SUBJECT_PATTERNS = [
    ("Physics", re.compile(r"\bphy(s|sics)?\b", re.IGNORECASE)),
    ("Chemistry", re.compile(r"\bchem(istry)?\b", re.IGNORECASE)),
    ("Mathematics", re.compile(r"\bmath(s|ematics)?\b", re.IGNORECASE)),
]


def normalize_subject(value: Optional[str]) -> Optional[str]:
    """Map 'phy', 'PHYSICS', 'Maths' etc. to a canonical subject name."""
    if not value:
        return None
    v = str(value).strip()
    for subj in SUBJECTS:
        if v.lower() == subj.lower():
            return subj
    for subj, pat in _SUBJECT_PATTERNS:
        if pat.search(v):
            return subj
    return None


def infer_subject(*hints: Optional[str]) -> Optional[str]:
    """First canonical subject recognisable in any of the hints (subject, section name...)."""
    for h in hints:
        s = normalize_subject(h)
        if s:
            return s
    return None


# Phrases that settle the chapter on their own (count 3×): a question that says "electromagnetic
# wave" is about EM waves even though it also says "magnetic field".
_STRONG = {
    "electromagnetic wave", "displacement current", "moment of inertia", "angular momentum", "without slipping",
    "coefficient of restitution", "head-on", "escape velocity", "orbital speed", "young's modulus", "terminal velocity",
    "bernoulli", "carnot", "adiabatic", "isothermal", "rms speed", "simple harmonic", "doppler", "beats", "gauss",
    "capacitance", "wheatstone", "kirchhoff", "biot", "bar magnet", "induced emf", "lenz", "lcr", "impedance",
    "focal length", "minimum deviation", "fringe width", "double slit", "single slit", "work function",
    "stopping potential", "photoelectric", "balmer", "lyman", "half-life", "half life", "radioactive", "binding energy",
    "logic gate", "nand", "dimensional formula", "percentage error", "least count",
    "molarity", "empirical formula", "quantum number", "radial node", "hybridisation", "hybridization", "bond order",
    "molecular orbital", "gibbs", "raoult", "freezing point", "boiling point", "osmotic pressure", "kp and kc",
    "solubility product", "oxidation number", "nernst", "kohlrausch", "electrolysis", "rate constant",
    "order of reaction", "activation energy", "first order", "ionisation enthalpy", "interhalogen", "lanthanoid",
    "crystal field", "kjeldahl", "carbocation", "optical isomerism", "chiral", "markovnikov", "ozonolysis", "sn2",
    "sn1", "reimer", "lucas", "iodoform", "tollens", "cannizzaro", "diazonium", "hinsberg", "vitamin", "glucose",
    "titration",
    "cube root of unity", "argand", "discriminant", "determinant", "adjoint", "adj(", "no two", "coefficient of x",
    "middle term", "expansion of", "common ratio", "common difference", "lim", "differentiable", "dy/dx",
    "maximum value", "minimum value", "equation of the tangent", "integrating factor", "differential equation",
    "definite integral", "area bounded", "eccentricity", "latus rectum", "skew lines", "direction ratios",
    "unit vectors", "variance", "mean deviation", "bayes", "probability", "general solution", "tan^-1", "tan⁻¹",
    "system of equations", "domain of", "relation r",
}

# Formula-shaped evidence (chemical formulas, notation) → chapter
_PATTERNS: list[tuple[str, str, re.Pattern, float]] = [
    ("Chemistry", "Coordination Compounds", re.compile(r"\[[A-Z][a-z]?\((?:NH3|H2O|CN|CO|en|NH₃|H₂O)\)|\[[A-Z][a-z]?(?:\(|Cl|F|Br)\w*\]"), 3.0),
    ("Mathematics", "Indefinite Integration", re.compile(r"(?:∫|integral of)(?!.*\bfrom\b)(?!.*\bto\b)[^\n]*\bdx\b", re.IGNORECASE), 2.0),
    ("Mathematics", "Definite Integration", re.compile(r"(?:∫|integral)[^\n]*\bfrom\b[^\n]*\bto\b", re.IGNORECASE), 3.0),
    ("Mathematics", "Limits, Continuity and Differentiability", re.compile(r"\blim\s*(?:x|_|\()", re.IGNORECASE), 3.0),
    ("Physics", "Current Electricity", re.compile(r"\d\s*(?:ohm|Ω)\b.*\b(?:series|parallel)\b|\b(?:series|parallel)\b.*\d\s*(?:ohm|Ω)", re.IGNORECASE), 3.0),
]


def _kw_hit(kw: str, blob: str) -> bool:
    """Keyword at a word start (so 'current' ≠ 'concurrent', 'sin' ≠ 'using'); plurals / endings allowed for long words."""
    if len(kw) <= 4 or not kw[-1].isalpha():
        return re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z])", blob) is not None
    return re.search(rf"(?<![a-z0-9]){re.escape(kw)}", blob) is not None


def keyword_scores(text: str, subject: Optional[str] = None) -> list[tuple[float, str, str]]:
    """[(score, subject, chapter)] best first, for every chapter with any evidence."""
    raw = text or ""
    blob = f" {raw.lower()} "
    if len(blob.strip()) < 3:
        return []
    subjects = [subject] if subject in SYLLABUS else SUBJECTS
    out = []
    for subj in subjects:
        for chapter, kws in SYLLABUS[subj]:
            score = 0.0
            for kw in kws:
                kw_l = kw.lower()
                if not _kw_hit(kw_l, blob):
                    continue
                w = 0.5 if kw_l in _GENERIC else (2.0 if " " in kw_l else 1.0)
                if kw_l in _STRONG:
                    w = 3.0
                score += w
            for p_subj, p_ch, pat, w in _PATTERNS:
                if p_subj == subj and p_ch == chapter and pat.search(raw):
                    score += w
            if score:
                out.append((score, subj, chapter))
    out.sort(key=lambda x: -x[0])
    return out


def keyword_suggest(text: str, subject: Optional[str] = None) -> Optional[tuple[str, str, float]]:
    """
    Offline chapter guess from keywords.
    Returns (subject, chapter, confidence 0-1) or None when nothing matches.
    """
    ranked = keyword_scores(text, subject)
    if not ranked:
        return None
    best = ranked[0]
    second = ranked[1][0] if len(ranked) > 1 else 0
    score, subj, chapter = best
    margin = score - second
    confidence = min(0.85, 0.35 + 0.1 * score + 0.1 * margin)
    return subj, chapter, round(confidence, 2)


# ── Chapter names printed in a PDF ("Chapter: Motion in a Plane") → syllabus chapter ──
_ALIASES = {
    "Physics": {
        "units and dimensions": "Units and Measurements", "dimensions": "Units and Measurements",
        "units dimensions and errors": "Units and Measurements", "errors and measurements": "Units and Measurements",
        "units and errors": "Units and Measurements", "errors": "Units and Measurements", "error analysis": "Units and Measurements",
        "motion in a straight line": "Kinematics", "motion in one dimension": "Kinematics",
        "motion in a plane": "Kinematics", "motion in two dimensions": "Kinematics", "projectile motion": "Kinematics",
        "relative motion": "Kinematics", "circular motion": "Kinematics",
        "newtons laws of motion": "Laws of Motion", "nlm": "Laws of Motion", "friction": "Laws of Motion",
        "work energy power": "Work, Energy and Power", "work power energy": "Work, Energy and Power",
        "system of particles": "Centre of Mass and Collisions", "centre of mass": "Centre of Mass and Collisions",
        "center of mass": "Centre of Mass and Collisions", "collisions": "Centre of Mass and Collisions",
        "system of particles and rotational motion": "Rotational Motion", "rigid body dynamics": "Rotational Motion",
        "elasticity": "Mechanical Properties of Solids", "properties of solids": "Mechanical Properties of Solids",
        "mechanical properties of fluids": "Fluid Mechanics", "fluids": "Fluid Mechanics",
        "surface tension": "Fluid Mechanics", "viscosity": "Fluid Mechanics",
        "heat": "Thermal Properties of Matter", "calorimetry": "Thermal Properties of Matter",
        "heat transfer": "Thermal Properties of Matter", "kinetic theory": "Kinetic Theory of Gases", "ktg": "Kinetic Theory of Gases",
        "shm": "Oscillations", "simple harmonic motion": "Oscillations", "waves": "Waves and Sound", "sound": "Waves and Sound",
        "electric charges and fields": "Electrostatics", "electrostatic potential": "Electrostatics",
        "electrostatic potential and capacitance": "Capacitors", "capacitance": "Capacitors",
        "moving charges and magnetism": "Magnetic Effects of Current", "magnetic effect of current": "Magnetic Effects of Current",
        "magnetism": "Magnetism and Matter", "emi": "Electromagnetic Induction", "ac": "Alternating Current",
        "em waves": "Electromagnetic Waves", "optics": "Ray Optics", "ray optics and optical instruments": "Ray Optics",
        "modern physics": "Dual Nature of Matter and Radiation", "photoelectric effect": "Dual Nature of Matter and Radiation",
        "dual nature of radiation and matter": "Dual Nature of Matter and Radiation",
        "atomic physics": "Atoms", "nuclear physics": "Nuclei", "semiconductors": "Semiconductors and Electronic Devices",
        "semiconductor electronics": "Semiconductors and Electronic Devices", "electronic devices": "Semiconductors and Electronic Devices",
    },
    "Chemistry": {
        "mole concept": "Some Basic Concepts of Chemistry", "stoichiometry": "Some Basic Concepts of Chemistry",
        "basic concepts of chemistry": "Some Basic Concepts of Chemistry", "chemical bonding": "Chemical Bonding and Molecular Structure",
        "thermodynamics": "Chemical Thermodynamics", "thermochemistry": "Chemical Thermodynamics",
        "solution": "Solutions", "liquid solutions": "Solutions", "equilibrium": "Chemical Equilibrium",
        "redox": "Redox Reactions", "kinetics": "Chemical Kinetics",
        "periodic table": "Classification of Elements and Periodicity", "periodic properties": "Classification of Elements and Periodicity",
        "periodicity": "Classification of Elements and Periodicity",
        "p block": "p-Block Elements", "d block": "d- and f-Block Elements", "d and f block": "d- and f-Block Elements",
        "coordination chemistry": "Coordination Compounds", "goc": "General Organic Chemistry",
        "organic chemistry some basic principles and techniques": "General Organic Chemistry",
        "practical organic chemistry": "Purification and Characterisation of Organic Compounds",
        "alcohols phenols ethers": "Alcohols, Phenols and Ethers", "carbonyl compounds": "Aldehydes, Ketones and Carboxylic Acids",
        "aldehydes and ketones": "Aldehydes, Ketones and Carboxylic Acids", "amines": "Amines and Nitrogen Compounds",
        "organic compounds containing nitrogen": "Amines and Nitrogen Compounds",
        "practical chemistry": "Principles of Practical Chemistry", "salt analysis": "Principles of Practical Chemistry",
    },
    "Mathematics": {
        "sets": "Sets, Relations and Functions", "relations and functions": "Sets, Relations and Functions",
        "functions": "Sets, Relations and Functions", "complex number": "Complex Numbers",
        "quadratic equation": "Quadratic Equations", "matrices": "Matrices and Determinants", "determinants": "Matrices and Determinants",
        "permutation and combination": "Permutations and Combinations", "p and c": "Permutations and Combinations",
        "sequence and series": "Sequences and Series", "progressions": "Sequences and Series",
        "limits": "Limits, Continuity and Differentiability", "continuity": "Limits, Continuity and Differentiability",
        "continuity and differentiability": "Limits, Continuity and Differentiability",
        "limits and derivatives": "Limits, Continuity and Differentiability",
        "aod": "Application of Derivatives", "applications of derivatives": "Application of Derivatives",
        "integration": "Indefinite Integration", "indefinite integrals": "Indefinite Integration",
        "definite integrals": "Definite Integration", "area under curve": "Area Under Curves", "area under the curve": "Area Under Curves",
        "application of integrals": "Area Under Curves", "straight line": "Straight Lines", "circle": "Circles",
        "parabola": "Conic Sections", "ellipse": "Conic Sections", "hyperbola": "Conic Sections",
        "3d geometry": "Three Dimensional Geometry", "vectors": "Vector Algebra", "vector": "Vector Algebra",
        "trigonometric functions": "Trigonometry", "trigonometric equations": "Trigonometry",
        "inverse trigonometric functions": "Trigonometry", "properties of triangles": "Trigonometry",
        "statistics and probability": "Statistics", "mathematical reasoning": "Sets, Relations and Functions",
    },
}


def _norm_name(s: str) -> str:
    s = str(s or "").lower().replace("&", " and ").replace("’", "'")
    s = re.sub(r"'s\b", "s", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def match_chapter(name: Optional[str], subject: Optional[str] = None) -> Optional[tuple[str, str]]:
    """'Motion in a Plane' / 'Thermodynamics' (+ subject) → (subject, syllabus chapter); None if unsure."""
    import difflib
    n = _norm_name(name)
    if len(n) < 2:
        return None
    subj = normalize_subject(subject)
    order = [subj] + [s for s in SUBJECTS if s != subj] if subj else list(SUBJECTS)
    for s in order:                                     # exact or alias, own subject first
        for ch, _ in SYLLABUS[s]:
            if _norm_name(ch) == n:
                return s, ch
        if n in _ALIASES[s]:
            return s, _ALIASES[s][n]
    for s in order:                                     # one name contains the other
        best = None
        for ch, _ in SYLLABUS[s]:
            c = _norm_name(ch)
            if len(n) >= 4 and (n in c or c in n):
                if best is None or len(c) > len(_norm_name(best)):
                    best = ch
        if best:
            return s, best
    for s in order:                                     # spelling slips
        names = {_norm_name(ch): ch for ch, _ in SYLLABUS[s]}
        names.update({k: v for k, v in _ALIASES[s].items()})
        hit = difflib.get_close_matches(n, list(names), n=1, cutoff=0.82)
        if hit:
            return s, names[hit[0]]
    return None
