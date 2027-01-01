"""Owner names for anything that leaves this repository (public pages, handoff files): companies and public bodies only.

The city's tax page lists private individuals too. The models use names only to tell lots with one owner apart and to recognize
public bodies, associations and urban-renewal companies, so a private person's name is replaced with a code that is the
same on every lot they own ("OWNER 1A2B3C4D") and says nothing about who they are. A name counts as a company or public body only
when it contains a word such as LLC, Corp, Realty, City or Church; anything else is treated as a person. "c/o" and "attn"
names are cut. The key for the codes stays in core/data/owner_code_key.txt, which is never packaged.
"""
import hashlib, hmac, os, re
BIZ = re.compile(r"\b(L ?L ?C|VERIZON|TRANSMISSION|REFIN|INC|INCORPORATED|CORP|CORPORATION|L ?P|L ?L ?P|LTD|CO|COMPANY|COMPANIES|CITY|COUNTY|STATE OF|AUTHORITY|AUTH|AGENCY|DEPT|"
    r"DEPARTMENT|BOARD OF|BD OF|EDUCATION|USA|UNITED STATES|URBAN|RENEWAL|REALTY|HOLDINGS?|PROPERT\w+|CHURCH|TEMPLE OF|MOSQUE|ISLAMIC|"
    r"MINISTR\w+|PARISH|DIOCESE|ARCHDIOCESE|CONGREGATION|ASSOC\w*|ASSN|ASSO|PARTNERS\w*|TRANSIT|RAILROAD|RAILWAY|DEVELOP\w+|GROUP|"
    r"MANAGEMENT|MGMT|INVEST\w+|CONDO\w*|COOP|COOPERATIVE|CO-OP|HOUSING|SCHOOL|COLLEGE|UNIVERSITY|HOSPITAL|FOUNDATION|ENTERPRISES?|"
    r"VENTURES?|EQUITIES|APARTMENTS?|APTS|TOWERS|BUILDERS|CONSTRUCTION|UTILIT\w+|SEWERAGE|CLUB|SOCIETY|REIT|INDUSTR\w+|CEMETERY|"
    r"U ?R|CENTRE|CENTER|YMCA|SAVINGS|WAREHOUSE|LOGISTICS|PSE ?& ?G|BANK|NATIONAL|FEDERAL|\w+LLC)\b")
CARE = re.compile(r"\s*(?:C ?[/\\] ?[O0]\b|C/0(?=[A-Z])|%|#(?=[A-Z])|\bATTN\b|\bCARE OF\b|\bFBO\b).*$", re.I)
_HERE = os.path.dirname(os.path.abspath(__file__)); _KEY = os.path.join(_HERE, "data", "owner_code_key.txt")

# institutions known by weaker words: counted only for a name with no comma that isn't a family trust or estate
WEAK = re.compile(r"\b(RAIL|R ?R|DOT|D O T|NJDEP|JCMUA|JCPSHQ|JCHA|TURNPIKE|POLICE|FACILIT\w+|CHURC\w*|CHUR|CH|IGLESIAS?|INGLESIA|DIOS|BAPTIST|METHODIST|"
    r"COPTIC|CATHOLIC|CHRISTIAN|CRISTIANA|GOSPEL|TEMPLE|TABERNACLE|PRAYER|PENT\w*|ADVEN\w*|NAZARENE|WITNESSES|SISTERS|SALVATION ARMY|MUNDO|MISSION|"
    r"MOSLEM|MUSLIM|FEDERATION|ACADEMY|CHARTER|PRESCHOOL|COMMUNITY|COMM|HEALTH NETWORK|LODGE|BOYSTOWN|HOME FOR|REDEVELOPMENT|SCH|RNWL|RLTY|LIMITED|"
    r"LAND|PROP|MNGT|AMOCO|CAPITAL|OWNERS|ASS\w*OC|TITLE)\b")
_TRUST = re.compile(r"\b(TRUST|TR|LIVING|LIV|LVG|ESTATE|EST|REVOC\w*|IRREV\w*|IRR|FAMILY|ETALS?|DATED|TRUSTEES?|VIVOS)\b")
_dots = lambda t: re.sub(r"(?<=[A-Z]{2})\.", " ", t)

_ENT = re.compile(r"\b(L ?L ?C|L?LLC|L ?L ?P|L ?P|INC|CORP|LTD|CO|COMPANY|STATE OF|CHURCH OF|BOARD OF|DEPT)\b|LLC\b")
_PERSON = re.compile(r"^[A-Z' -]+?\s*,\s*[A-Z]")                                  # SURNAME, FIRST
_WITH = re.compile(r"\s*[;&]\s*[A-Z'-]+\s*,\s*[A-Z][A-Z. &]*$")                       # COMPANY & SURNAME, FIRST

def _company(o):
    """the company part of a name: no care-of, no private co-owner"""
    t = re.sub(r"[- ]+REV\b\.? ?\w+$", "", CARE.sub("", o or "").strip().rstrip(",").strip()); m = _WITH.search(t.upper())
    return t[:m.start()].strip() if m and not _ENT.search(re.sub(r"[^A-Z0-9 &]", "", m.group(0))) else t

def is_public_name(o):
    """a company or public body, judged on the name without any care-of part"""
    t = re.sub(r"\bCO[- ]?TRU\w*", "", _dots(_company(o).upper())); c = re.sub(r"[^A-Z0-9 &-]", "", t.replace(",", " ")).strip()
    if "," not in t and not _TRUST.search(c) and WEAK.search(c): return True
    return bool(BIZ.search(c)) and not (_PERSON.match(t) and not _ENT.search(c))

def _key():
    if not os.path.exists(_KEY):
        with open(_KEY, "w") as f: f.write(os.urandom(24).hex())
    return open(_KEY).read().strip().encode()

def code(text, prefix="OWNER"):
    t = re.sub(r"[^A-Z0-9]", "", (text or "").upper())
    return f"{prefix} {hmac.new(_key(), t.encode(), hashlib.sha256).hexdigest()[:8].upper()}" if t else ""

def shared(o):
    """for handoff files: company names kept, a person's name coded"""
    o = (o or "").strip()
    return "" if not o else _company(o) if is_public_name(o) else o if re.fullmatch(r"OWNER [0-9A-F]{8}", o) else code(o)

def page(o):
    """for public pages: company names kept, anyone else blank"""
    o = (o or "").strip()
    return _company(o) if is_public_name(o) else ""
