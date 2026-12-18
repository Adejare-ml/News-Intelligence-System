"""Give a sector to the Companies rows the extractor left as "General".

Industry was hard-coded "General" on every company until the extractor
started returning one, so most of the Companies tab still says "General".
Reading those names shows that many of them are not companies at all: the
same column collects regulators ("CBN", "NAFDAC"), legislatures, parties and
unions, universities, people, places, naira amounts and headline fragments
("IMF urges Nigeria"). Counting all of them as unclassified companies
overstates the gap, and counting them in a sector would be wrong.

``classify(name)`` sorts a name into one of five kinds, and gives a sector
for the first:

- ``company``: a business, with a sector inferred from a curated list of
  known Nigerian firms or from words in its name ("Wema Bank" -> Banking),
  or with no sector when only its legal form ("... Limited") says it is one.
- ``public``: government, regulators, courts, legislatures, the armed forces
  and international public bodies.
- ``civil``: parties, unions, trade and professional associations,
  charities, movements, sports clubs, universities and schools.
- ``not_entity``: naira amounts, headline fragments, events, projects,
  places, well-known people and other text that is not an organisation.
- ``unresolved``: nothing in the name, or the lists below, says what it is
  (most often an unfamiliar brand or acronym). These stay "General".

Only the name is read, and only rules that rarely misfire are used: an
unknown name stays unresolved rather than guessed. The result feeds the
sector rollup (analytics.sector_summary); it is never written back to the
sheet, so the extractor's own Industry, when it has one, always wins.
"""
import re
from typing import Optional, Tuple

COMPANY, PUBLIC, CIVIL, NOT_ENTITY, UNRESOLVED = "company", "public", "civil", "not_entity", "unresolved"

# Sector names match what the extractor already writes, so inferred and
# extracted rows land in the same sector.
BANKING, FINTECH, INSURANCE, INVESTMENT = "Banking", "Fintech", "Insurance", "Investment"
OIL_GAS, POWER, AVIATION, TELECOMS = "Oil & Gas", "Power", "Aviation", "Telecoms"
TECH, MEDIA, HEALTH, MANUFACTURING = "Technology", "Media", "Healthcare", "Manufacturing"
CONSTRUCTION, TRANSPORT, HOSPITALITY, CONGLOMERATE = "Construction", "Logistics", "Hospitality", "Conglomerate"
PROFESSIONAL, MINING, EXCHANGE = "Professional Services", "Mining", "Financial Markets"

# Known businesses, by folded name (see _fold). Checked before any rule, so
# "FCMB Group" is a bank, not a conglomerate.
KNOWN = {
    # Banks
    "abbey bank": BANKING, "alpha morgan bank": BANKING, "alert microfinance bank": BANKING,
    "bank of america": BANKING, "coronation merchant bank": BANKING, "ecobank group": BANKING,
    "fcmb group": BANKING, "first bank of nigeria": BANKING, "firstholdco": BANKING,
    "globus bank": BANKING, "gtco": BANKING, "hdbank": BANKING, "heritage bank": BANKING,
    "lotus bank": BANKING, "seabank": BANKING, "stanbic ibtc": BANKING, "stanbic ibtc bank": BANKING,
    "standard bank group": BANKING, "sterling bank": BANKING, "uba": BANKING, "wema bank": BANKING,
    "bmo": BANKING,
    # Fintech and payments
    "busha business": FINTECH, "opay digital services": FINTECH, "palmpay": FINTECH,
    "payaza": FINTECH, "quidax": FINTECH, "tether": FINTECH, "chams holding company": FINTECH,
    # Insurance
    "aig": INSURANCE, "lasaco assurance": INSURANCE, "nigeria reinsurance": INSURANCE,
    # Investment and capital
    "22 plus invest": INVESTMENT, "afc capital partners": INVESTMENT, "africa prudential": INVESTMENT,
    "africa50": INVESTMENT, "british international investment": INVESTMENT,
    "cdc group now british international investment": INVESTMENT, "gutsche family investments": INVESTMENT,
    "iron capital": INVESTMENT, "jonahcapital": INVESTMENT, "mdu capital": INVESTMENT,
    "meristem trustees": INVESTMENT, "odu a investment": INVESTMENT, "softbank": INVESTMENT,
    "united capital": INVESTMENT, "renewable asset management company": INVESTMENT,
    "ismalob global investment": INVESTMENT,
    # Exchanges and market infrastructure
    "the nigerian exchange": EXCHANGE, "london stock exchange": EXCHANGE, "ftse russell": EXCHANGE,
    "lagos commodities and futures exchange": EXCHANGE, "cscs": EXCHANGE, "nasd": EXCHANGE,
    # Oil and gas
    "aradel": OIL_GAS, "chevron": OIL_GAS, "dangote petroleum": OIL_GAS,
    "the dangote petroleum refinery": OIL_GAS, "nlng": OIL_GAS, "nnpc l": OIL_GAS,
    "nigerian national petroleum company nnpc": OIL_GAS,
    "the nigerian national petroleum company": OIL_GAS, "seplat": OIL_GAS,
    "london seplat energy": OIL_GAS, "seepco": OIL_GAS, "shell uk": OIL_GAS,
    "totalenergies ep nigeria": OIL_GAS, 
    "tantita": OIL_GAS, "broron": OIL_GAS, "process industrial developments p id": OIL_GAS, "sepnu jv": OIL_GAS, "xenergi": OIL_GAS,
    # Power
    "eko electricity distribution company": POWER, "kaduna electricity distribution company": POWER,
    "electricity distribution companies": POWER, "gencos": POWER, "transcorp power": POWER,
    "transafam power": POWER, "nigerias shoreline power company": POWER, "ndphc": POWER,
    "elektron energy": POWER, "all on": POWER, "energise africa": POWER, "tcn": POWER,
    # Aviation
    "air maroc": AVIATION, "boeing": AVIATION, "dana air": AVIATION, "embraer": AVIATION,
    "gateway air": AVIATION, "rwandair": AVIATION, "valuejet": AVIATION,
    # Telecoms
    "ihs towers": TELECOMS, "ntel": TELECOMS, "starlink": TELECOMS, "lebara nigeria": TELECOMS,
    "huawei": TELECOMS,
    # Technology
    "alveo technologies": TECH, "alveo": TECH, "cursor": TECH, "e terra technologies": TECH,
    "facebook nigeria": TECH, "fireflies ai": TECH, "hackerbella": TECH, "lawpavilion": TECH,
    "nucleus software": TECH, "openai": TECH, "saviynt": TECH, "spacex": TECH,
    "spacetrade technologies": TECH, "space trade": TECH, "aradel": OIL_GAS, "tiktok": TECH, "x corp": TECH, "ibotta": TECH,
    "kdt ibotta holdings": TECH, "rillet": TECH, "pronalytics": TECH, "terra industries": TECH,
    "techregard": TECH, "cybernetics": TECH,
    # Media
    "arise news television": MEDIA, "cnbc": MEDIA, "euromoney": MEDIA, "kaduna media corporation": MEDIA,
    "newsday": MEDIA, "prnigeria": MEDIA, "prnigeria publisher": MEDIA, "abuja guardian": MEDIA,
    "punch healthwise": MEDIA, "punch sports extra": MEDIA, "punch sports extr": MEDIA, "sporty tv": MEDIA,
    "first daily national": MEDIA, "wcb wasafi": MEDIA, "the guardian": MEDIA, "sky sport italia": MEDIA, "kolo magazine": MEDIA, "learn africa": MEDIA,
    # Health
    "drugstoc": HEALTH, "mecure": HEALTH, "wellington clinics": HEALTH,
    "advanced histopathology laboratory": HEALTH,
    # Manufacturing and consumer goods
    "bua cement": MANUFACTURING, "cadbury nigeria": MANUFACTURING, "champion breweries": MANUFACTURING,
    "cutix": MANUFACTURING, "enjoybev": MANUFACTURING, "guinness nigeria": MANUFACTURING,
    "nigerian enamelware": MANUFACTURING, "okin biscuits": MANUFACTURING, "premium steel": MANUFACTURING, "chi": MANUFACTURING,
    # Construction and property
    "julius berger": CONSTRUCTION, "china civil engineering construction corporation": CONSTRUCTION,
    "sujimoto group": CONSTRUCTION, "sinomach": CONSTRUCTION,
    # Transport and logistics
    "abc transport": TRANSPORT, "apapa bulk terminal": TRANSPORT, "sifax group": TRANSPORT,
    "apm": TRANSPORT,
    # Hospitality
    "transcorp hotels": HOSPITALITY, "ikoyi club": HOSPITALITY, "obudu ranch": HOSPITALITY,
    # Conglomerates
    "bua group": CONGLOMERATE, "chagoury group": CONGLOMERATE, "caverton group": CONGLOMERATE,
    "tropical general investments tgi group": CONGLOMERATE, "uac nigeria": CONGLOMERATE,
    "oida group": CONGLOMERATE,
    # Professional services
    "pension fund administrators pfas": INVESTMENT,
    "phillips consulting": PROFESSIONAL, "avante consultants and advisors": PROFESSIONAL,
    "kina advisory": PROFESSIONAL, "tetra tech": PROFESSIONAL, "keys": PROFESSIONAL,
}

# Public bodies known by acronym or short name. A bare acronym is otherwise
# unresolved: "BOA" could be anything.
KNOWN_PUBLIC = {
    "amcon", "bcda", "boi", "bank of industry", "bpp", "budget office", "cac", "cbn", "central bank of nigeria",
    "dmo", "efcc", "faac", "faan", "fccpc", "fct", "fg", "fgn", "frsc", "icpc", "igp", "inec", "itf",
    "jamb", "lasepa", "laserc", "lasg", "lastma", "lirs", "kw irs", "naa", "nafdac", "nahcon", "naicom",
    "naptip", "nbc", "nbs", "nbte", "ncaa", "ncc", "nde", "ndic", "ndlea", "nema", "nepa", "nesrea",
    "nidcom", "nimasa", "nimc", "nipss", "nis", "nitda", "niwa", "njc", "notap", "npa", "nphcda", "nrs",
    "nscdc", "nsib", "nuc", "nysc", "oagf", "ohcsf", "rea", "rural electrification agency", "sec",
    "son", "trcn", "ubec", "waec", "world bank", "imf", "un", "undp", "eu", "eib", "fao", "fatf",
    "afcfta", "paris club", "cedeao", "neiti", "eiti", "osopadec", "nedc", "sedc", "ndpc", "nilds",
    "nigeria customs", "civil defence corps", "supreme court", "appeal court", "senate", "national assembly",
    "nigerian army", "naf", "coas", "cjn", "sgf", "ssg", "hos", "pfipc", "ncf", "nicare",
    "the african export import bank afreximbank", "the european investment bank", "commonwealth",
    "luth", "lg", "nhrc", "nia", "npc", "ncee", "unga", "us house", "anambra airport", "ibom science park",
    "mining marshals", "edo specialist hospital",
    "agf", "ag", "consul general", "bayelsa council", "nabte", "nsc", "women affairs", "credicorp",
    "the extractive industries transparency initiative", "the extractive industries transparency initiati",
    "the maritime fund", "edo house", "enugu nma",
}

KNOWN_CIVIL = {
    "asuu", "nlc", "nuj", "nurtw", "nma", "nba", "neca", "nesg", "nigerian economic summit group",
    "pengassan", "petroan", "ipman", "budgit", "cjid", "wscij", "huriwa", "rulaac", "apc", "pdp", "adc",
    "sdp", "cipm", "citn", "cipsmn", "pcn", "niqs", "cepi", "rotary", "rotary club", "naccima",
    "world energy council nigeria", "uniben", "unical", "unilag", "unn", "ui", "unisa", "mapoly",
    "apc nwc", "apc group", "acamb", "cis", "cppe", "csj", "cso", "ipac cross river", "ipra", "mfm",
    "miyetti allah kauta kore", "miyetti allah kautal hore", "yoruba ronu", "northern group",
    "stakeholders advocate national unit", "the concerned citizens of ghana", "nieee", "koladaisi",
    "byu pathway", "fce ekiadolor", "stellar community fund", "iwemi academic platform", "educare",
}

# Places and well-known people the extractor sometimes files as companies.
# Neither is a business, so both count as "not an organisation".
NOT_ORGANISATIONS = {
    "abuja", "akwa ibom", "asaba", "burkina faso", "cameroon", "cross rivers", "delta", "drc", "edo",
    "enugu", "freetown", "ikorodu", "kano", "kano enugu", "niger", "niger delta", "nigeria", "ondo",
    "sierra leone", "southeast", "yobe", "lagos", "aliko dangote", "atiku", "femi gbajabiamila",
    "gbajabiamila", "obasanjo", "okonjo iweala", "oshiomhole", "otedola", "shettima", "sowore", "tinubu",
    "trump", "wike", "makinde", "uzodimma", "otti", "mbah", "akeredolu", "lagos abeokuta expressway",
    "lagos ibadan expressway", "premium motor", "bakassi deep seaport",
    # More places, roads and peoples.
    "abule eko ijede", "akwete", "bende", "eke awka", "nigeria benin", "nigeria cameroon waterway", "urhobo",
    "united arab emirates mumbai", "s africa", "obazagbon community", "ikorodus sabo market", "oko hostel",
    "fire station", "produce estate",
    # People: politicians, officials, executives, athletes and writers named
    # in coverage. Bare surnames are included only where the coverage
    # around them is about that person.
    "a j brown", "abdulfatai", "adekunle gold", "ademola oshodi", "adeola akinremi", "aguiyi ironsi",
    "ajayi", "ajuwon", "akangbe", "akin fadeyi", "akor adams", "amechi", "aremu", "ayibiowu",
    "badejo okusanya", "bello bodejo", "bergmans", "chinda", "dattijo", "dele sobowale", "deschamps",
    "ejimakor", "ezeafulukwe", "kayinsola ajayi", "kazeem akintunde", "komaiya", "kwame nkrumah",
    "lokpobiri", "mauro icardi", "monguno", "nafisat bello", "natasha", "ndigwe", "nkiruka",
    "nkiruka aimienoho", "nwabuikwu", "obanikoro", "obeahon ohiwerei", "odumegwu", "olayinka", "oloyede",
    "olukoya", "omeiza ajayi", "onoh", "onyesoh", "oruche precious", "osigwe", "osinuga oriola", "osoba",
    "oyebamiji", "oyedele", "oyema", "oyetola", "pinheiro", "udeme akpan", "yilwatda", "new pm burnham",
    "elizabeth osayande ifunanya", "ovia alex adedipe", "precious enaike tolu folorunsho", "oriire",
    # Events, programmes, exams, titles, laws and topics.
    "agm", "gm", "group executive", "san", "mbbs", "wassce", "tvet", "ng cares", "eoi", "gni", "ppp",
    "pan africanism", "artemis accords", "bundibugyo ebola", "climatetech", "commercial buses",
    "digital connectivity", "digital frontier", "digital future through project bridge",
    "financial ecosystem", "development programs", "target growth", "image resizing tool", "nigerians",
    "road safety bill", "visa fraud investigation", "u s forfeiture", "pro bowl", "world cu",
    "team nigeria", "team nigerias", "commonwealth fencing champs", "lagos 2026 commonwealth",
    "uba business series", "bonga sw", "bonga deepwater project", "utm flng",
    "vi plant operator", "abuja former group general", "heads of state of", "the nigeria security",
    "the 2026 extractive industries transparency initiative validation exercise",
    "nba election", "pdp leadership suit", "nnpcl affairs", "nigerian indicted",
    "inec the guardian nigeria news", "cameroon strengthen border cooperation",
    "zulum for disability rights bill", "my infrastructural development in kaduna state",
    "ekiti monthly igr", "top legal institutions", "the sundiata post model",
    "the industry institution divide", "first african ohse professor", "first black chair",
    "first meaningful revenue driver", "400bn airtime credit market", "nigeria de maroc",
    "agentes de la guardia civil", "la guardia civil", "la mesure était", "la mesure etait", "montgomery sa",
    "egbo lists infrastructure security", "medicine dentistry", "maharashtra india business",
    "irabor dickson agwai diri", "irabor dickson others", "akpabio oshiomhole", "ex lagos",
}

# Football clubs and other sports bodies: organisations, but not Nigerian
# businesses, so they leave the rollup with the other non-business bodies.
SPORTS = {
    "ajax", "celtic", "sevilla", "galatasaray", "bursaspor", "trabzonspor", "frosinone",
    "eintracht frankfurt", "nottingham forest", "the philadelphia eagles", "philadelphia eagles",
    "inter", "wolv", "roma femmenile", "caf", "kicker",
}

_AMOUNT = re.compile(r"^(?:n|\$|₦)\s?\d[\d.,]*\s*(?:k|m|b|bn|tn|trn|million|billion|trillion)?\b", re.I)
_SUFFIX = re.compile(r"\b(?:plc|ltd|limited|inc|llc|nig|nigeria limited)\b\.?$", re.I)
_ARCHIVES = re.compile(r"\s+archives$", re.I)

# Word rules, checked in order on the folded name. Each pattern is anchored
# on whole words so "Bank" in "Africas Best Bank" (an award) is caught by
# the event rule first.
_NOT_ENTITY_RULES = [
    r"\b(?:best|award|awards|summit|forum 20\d\d|roundtable|symposium|games|championship|league|clinic 20\d\d|cup)\b",
    r"\b(?:urges|warns|tells|lauds|secures|declares|join forces|lacks|upholds|frees|queries|climb|gains|means for|"
    r"redefining|affirms|dominates|agency report|product|coverage|economy|fast rising)\b",
    r"^(?:expand|license|financing|tackle|build) ",
    r"\b(?:project|pipeline)$",
    r"\b(?:meet|inside|beyond|between|across|how|quest for|implementation|policy reform|weekly review)\b",
    r"^(?:the )?(?:fx|vat|pms|esg|ai|gbv|mpr|mpc|igr|pia|petroleum industry act|digital|micro|group|bank|fintech|terminal|council|court|house|assembly|parliament|borders|commuters|cooperatives|wager|cartoon|mischief|mfb)$",
]
_PUBLIC_RULES = [
    r"\b(?:government|govt|ministry|state house|house of (?:representatives|assembly|lords)|assembly|senate|"
    r"judiciary|judicial|court|tribunal|police|army|navy|air force|customs|immigration|corps|command|"
    r"commission|authority|agency|regulatory|inspector general|comptroller|presidential|presidency|"
    r"federal|local government|council area|lga|ministry|budget office|registry|internal revenue|"
    r"electoral committee|state government|economic community|african union|united nations|general assembly|"
    r"intergovernmental|central bank|national (?:assembly|council|petroleum investment|oil spill|electric power))\b",
    r"^(?:the )?(?:\w+ )?state$",
]
_CIVIL_RULES = [
    r"\b(?:party|congress|movement|union|association|associations|society|forum|foundation|coalition|"
    r"network|club|institute|chartered|campaign|ngo|committee|group warns|youths|diaspora|church|mosque|"
    r"cooperative|chambers of commerce|council of managing directors|organisation|organization)\b",
    r"\b(?:university|universities|school|college|polytechnic|academy|teaching hospital|"
    r"federal college|business school|examinations)\b",
]
_SECTOR_RULES = [
    (r"\b(?:microfinance|mfb|merchant bank|bank)\b", BANKING),
    (r"\b(?:fintech|payments?|stablecoin|crypto)\b", FINTECH),
    (r"\b(?:insurance|assurance|reinsurance)\b", INSURANCE),
    (r"\b(?:petroleum|refinery|oil|gas|lng|pipeline|energies)\b", OIL_GAS),
    (r"\b(?:electricity|power|energy)\b", POWER),
    (r"\b(?:airline|airlines|air|aviation|airways)\b", AVIATION),
    (r"\b(?:telecom|telecoms)\b", TELECOMS),
    (r"\b(?:technologies|technology|software|digital services|tech)\b", TECH),
    (r"\b(?:capital|investments?|invest|trustees|securities|asset management|holdings)\b", INVESTMENT),
    (r"\b(?:hospital|clinics?|pharma|pharmaceuticals?|laboratory|health)\b", HEALTH),
    (r"\b(?:cement|steel|breweries|brewery|biscuits|foods?|beverages?|manufacturing)\b", MANUFACTURING),
    (r"\b(?:construction|engineering|properties|realty)\b", CONSTRUCTION),
    (r"\b(?:transport|logistics|shipping|terminal|ports?)\b", TRANSPORT),
    (r"\b(?:hotels?|resorts?)\b", HOSPITALITY),
    (r"\b(?:consulting|consultants|advisory)\b", PROFESSIONAL),
    (r"\b(?:mining|minerals)\b", MINING),
]
_COMPILED = {
    "not": [re.compile(p) for p in _NOT_ENTITY_RULES],
    "public": [re.compile(p) for p in _PUBLIC_RULES],
    "civil": [re.compile(p) for p in _CIVIL_RULES],
    "sector": [(re.compile(p), s) for p, s in _SECTOR_RULES],
}


def _fold(name: str) -> str:
    """Lower-case, apostrophes and punctuation to spaces, company suffixes off."""
    text = _ARCHIVES.sub("", str(name or "").strip())
    text = re.sub(r"[’'`]s\b", "s", text)
    text = re.sub(r"[^\w$₦.,\s]", " ", text.lower())
    text = re.sub(r"\s+", " ", text).strip(" .,")
    while True:
        stripped = _SUFFIX.sub("", text).strip(" .,")
        if stripped == text:
            return text
        text = stripped


_POSSESSIVE = re.compile(r"[’']s?$")


def classify(name: str) -> Tuple[str, Optional[str]]:
    """(kind, sector) for a Companies row name; sector only when kind is company."""
    raw = str(name or "").strip().lstrip("\u200e\u200f\ufeff")
    kind, sector = _classify(raw)
    if kind != UNRESOLVED:
        return kind, sector
    # "Aradel’s", "Kano’s": a possessive cut out of a headline. The name
    # without it may be known; if not, the text is a fragment.
    if _POSSESSIVE.search(raw):
        kind, sector = _classify(_POSSESSIVE.sub("", raw))
        return (kind, sector) if kind != UNRESOLVED else (NOT_ENTITY, None)
    # A site's tag page ("Okoro Blessing Nkiruka Archives") whose subject is
    # not a known organisation names a person, place or topic.
    if _ARCHIVES.search(raw):
        return NOT_ENTITY, None
    # Organisation names do not carry commas once "Inc." is gone; a list of
    # names ("Irabor, Dickson, Others") or a headline does.
    if "," in raw:
        return NOT_ENTITY, None
    return UNRESOLVED, None


def _classify(raw: str) -> Tuple[str, Optional[str]]:
    if not raw:
        return NOT_ENTITY, None
    folded = _fold(raw)
    registered = bool(re.search(r"\b(?:plc|ltd|limited|inc|llc)\b", raw, re.I))
    plain = folded.replace(",", " ").replace(".", " ")
    plain = re.sub(r"\s+", " ", plain).strip()
    if not plain:
        return NOT_ENTITY, None
    for key in (plain, re.sub(r"^the ", "", plain)):
        if key in SPORTS:
            return CIVIL, None
        if key in NOT_ORGANISATIONS:
            return NOT_ENTITY, None
        if key in KNOWN:
            return COMPANY, KNOWN[key]
        if key in KNOWN_PUBLIC:
            return PUBLIC, None
        if key in KNOWN_CIVIL:
            return CIVIL, None
    if re.match(r"^(?:dr|prof|chief|alhaji|senator|hon|mr|mrs) ", plain):
        return NOT_ENTITY, None
    if _AMOUNT.match(folded) or re.match(r"^\d", plain) or len(plain) < 2:
        return NOT_ENTITY, None
    # Text cut off mid-word, a colon headline or an opening quote mark, or a
    # non-English fragment.
    if ":" in raw or "‘" in raw or raw[:1].islower() and not plain.startswith("the "):
        return NOT_ENTITY, None
    for rule in _COMPILED["not"]:
        if rule.search(plain):
            return NOT_ENTITY, None
    for rule in _COMPILED["public"]:
        if rule.search(plain):
            return PUBLIC, None
    for rule in _COMPILED["civil"]:
        if rule.search(plain):
            return CIVIL, None
    for rule, sector in _COMPILED["sector"]:
        if rule.search(plain):
            return COMPANY, sector
    # A registered company form ("... Limited") is a company even when its
    # name says nothing about what it does.
    if registered:
        return COMPANY, None
    return UNRESOLVED, None
