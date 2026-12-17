from dataclasses import dataclass
import re
from typing import Any, Callable, Literal

from sqlalchemy.orm import Session

from app.models.user import User
from app.schemas.chat import LanguageCode

SupportedIntent = Literal[
    "crop_listing_guidance",
    "my_crops",
    "mandi_prices",
    "buyer_demand",
    "group_pools",
    "marketplace",
    "account_summary",
]

ToolExecutor = Callable[[Session, User, dict[str, Any]], tuple[dict[str, Any], dict[str, Any], Any]]

_OUT_OF_SCOPE_PATTERNS = re.compile(
    r"\b(weather|rain|monsoon|forecast|pest|disease|blight|fungus|insect|fertilizer|pesticide|urea|dap|soil|irrigation|sowing|seed\s+treatment|diagnos)\b"
    r"|मौसम|बारिश|कीट|रोग|बीमारी|खाद|उर्वरक|सिंचाई|हवामान|पाऊस|कीड|रोग|खत|सिंचन",
    re.IGNORECASE,
)

_CROP_LISTING_FALLBACK_PATTERN = re.compile(
    r"\b(add\s+(?:a\s+|new\s+)?crop|list\s+(?:a\s+|my\s+)?crop|create\s+(?:a\s+)?(?:crop\s+)?listing|publish\s+(?:a\s+)?crop|sell\s+(?:my\s+)?crop|want\s+to\s+sell|how\s+to\s+sell)\b"
    r"|\b(?:bechne|bechna|bechni)\s+(?:hai|hain|h|chahta|chahti)\b"
    r"|\b(?:fasal|crop|pyaz|pyaaz|onion|onions|tamatar|tomato|aloo|potato|gehu|wheat|soybean|cotton|haldi|turmeric)\b.*\b(?:bechne|bechna|bechni|sell|list)\b"
    r"|फसल\s*(?:को\s*)?(?:सूचीबद्ध|लिस्ट|जोड़|बेच)"
    r"|पीक\s*(?:नोंद|जोड|विक)"
    r"|crop\s+(?:ko\s+)?list\s+karna",
    re.IGNORECASE,
)

_INTENT_PATTERNS: list[tuple[SupportedIntent, re.Pattern[str]]] = [
    (
        "crop_listing_guidance",
        re.compile(
            r"\b(how\s+(?:do\s+i\s+|to\s+)?(?:add|list|publish|sell)\s+(?:(?:a|new|my)\s+)*crop|where\s+(?:can\s+i\s+|to\s+)(?:add|list)\s+(?:(?:a|new)\s+)*crop)\b"
            r"|फसल\s*(?:कैसे|कहाँ)\s*(?:सूचीबद्ध|लिस्ट|जोड़|बेच)"
            r"|पीक\s*(?:कसे|कुठे)\s*(?:नोंद|जोड|विक)",
            re.IGNORECASE,
        ),
    ),
    (
        "my_crops",
        re.compile(
            r"\b(my\s+crop|my\s+crops|my\s+listing|my\s+listings|my\s+stock|my\s+harvest|my\s+inventory|current\s+crop\s+listings?)\b"
            r"|मेरी\s*(?:वर्तमान\s*)?(?:फसल|फसलें|उपज|सूची|सूचियाँ)|मेरा\s*स्टॉक"
            r"|माझ्या\s*(?:सध्याच्या\s*)?(?:पीक|पिके|पिकांची\s*नोंद|शेतीमाल)"
            r"|माझी\s*(?:सध्याची\s*)?(?:पिके|शेती|पीक\s*नोंद(?:णी)?)|माझा\s*साठा",
            re.IGNORECASE,
        ),
    ),
    (
        "group_pools",
        re.compile(
            r"\b(group\s+selling|group\s+pool|group\s+pools|collective\s+pool|collective\s+selling|fpo\s+pool)\b"
            r"|सामूहिक\s*(?:बिक्री|पूल)|समूह\s*(?:पूल|बिक्री)"
            r"|गट\s*विक्री|सामूहिक\s*विक्री",
            re.IGNORECASE,
        ),
    ),
    (
        "mandi_prices",
        re.compile(
            r"\b(mandi\s+price|mandi\s+prices|mandi\s+rate|mandi\s+rates|apmc\s+price|market\s+price|market\s+prices|crop\s+price|bhav|mandi\s+bhav|kya\s+bhav|kya\s+rate)\b"
            r"|मंडी\s*(?:भाव|दर|दाम|कीमत)"
            r"|मंडी(?:चे)?\s*(?:भाव|दर)|बाजार\s*भाव|बाजारभाव",
            re.IGNORECASE,
        ),
    ),
    (
        "buyer_demand",
        re.compile(
            r"\b(buyer\s+demand|active\s+buyers|who\s+is\s+buying|open\s+bids|buyer\s+interest|demand\s+insights)\b"
            r"|खरीदार(?:ों)?\s*(?:की\s*)?(?:मांग|माँग|रुचि)|खरीदार\s*बोली"
            r"|खरेदीदार(?:ांची)?\s*मागणी|बाजारातील\s*मागणी",
            re.IGNORECASE,
        ),
    ),
    (
        "marketplace",
        re.compile(
            r"\b(marketplace|available\s+crops|public\s+listings|browse\s+crops|market\s+listings)\b"
            r"|बाज़ार\s*(?:सूची|में\s*उपलब्ध)|उपलब्ध\s*फसलें"
            r"|बाजारपेठ|उपलब्ध\s*पिके",
            re.IGNORECASE,
        ),
    ),
    (
        "account_summary",
        re.compile(
            r"\b(my\s+account|account\s+summary|account\s+status|my\s+profile|verification\s+status)\b"
            r"|मेरा\s*खाता|खाते\s*की\s*स्थिति|मेरी\s*प्रोफ़ाइल"
            r"|माझे\s*खाते|माझ्या\s*खात्या(?:चा|ची)\s*(?:तपशील|स्थिती|माहिती)|खात्याची\s*स्थिती|माझी\s*प्रोफाइल",
            re.IGNORECASE,
        ),
    ),
]


@dataclass(frozen=True)
class DeterministicFallbackOutcome:
    intent: SupportedIntent
    content: str
    tool_calls_used: list[str]
    data_sources: list[dict[str, Any]]
    contains_demo_data: bool


def classify_supported_intent(
    message: str, *, include_listing_draft_phrases: bool = False
) -> SupportedIntent | None:
    """Return a single unambiguous supported database intent, or None for multi-topic/open-ended queries."""
    cleaned = message.strip()
    if not cleaned or _OUT_OF_SCOPE_PATTERNS.search(cleaned):
        return None
    matches = [intent for intent, pattern in _INTENT_PATTERNS if pattern.search(cleaned)]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        return None
    if include_listing_draft_phrases and _CROP_LISTING_FALLBACK_PATTERN.search(cleaned):
        return "crop_listing_guidance"
    return None


def _format_my_crops(result: dict[str, Any], lang: LanguageCode) -> str:
    records = result.get("records") or []
    if not records:
        if lang == "hi":
            return "आपके खाते में अभी कोई फसल सूची दर्ज नहीं है। नई फसल जोड़ने के लिए 'फसल जोड़ें' (/farmer/crops/add) पेज का उपयोग करें।"
        if lang == "mr":
            return "तुमच्या खात्यात सध्या कोणतीही पीक नोंद नाही. नवीन पीक जोडण्यासाठी 'पीक जोडा' (/farmer/crops/add) पानाचा वापर करा."
        return "No crop listings were found in your account. Use Add Crop Listing (/farmer/crops/add) to publish a produce lot."

    lines = []
    for r in records[:5]:
        demo_tag = " [DEMO DATA]" if r.get("is_demo") else ""
        lines.append(
            f"- {r['crop_name']}: {r['quantity']} {r['unit']} @ ₹{r['min_price_per_unit']}/{r['unit']} ({r['status']}, {r['district']}){demo_tag}"
        )
    body = "\n".join(lines)
    if lang == "hi":
        return f"आपके खाते में {len(records)} फसल सूची(याँ) मिलीं (शीर्ष {len(lines)}):\n{body}"
    if lang == "mr":
        return f"तुमच्या खात्यात {len(records)} पीक नोंद(ी) आढळल्या (पहिले {len(lines)}):\n{body}"
    return f"Found {len(records)} crop listing(s) in your account (showing {len(lines)}):\n{body}"


def _format_mandi_prices(result: dict[str, Any], lang: LanguageCode) -> str:
    records = result.get("records") or []
    if not records:
        if lang == "hi":
            return "Agrimart डेटाबेस में अभी कोई सत्यापित मंडी भाव रिकॉर्ड उपलब्ध नहीं है। हम अनुमानित या काल्पनिक भाव नहीं दिखाते।"
        if lang == "mr":
            return "Agrimart डेटाबेसमध्ये सध्या कोणतेही पडताळलेले मंडी दर उपलब्ध नाहीत. आम्ही अंदाजे किंवा काल्पनिक दर दाखवत नाही."
        return "No verified mandi price records are currently stored in Agrimart's database. No prices are fabricated."

    lines = []
    for r in records[:5]:
        demo_tag = " [DEMO DATA]" if r.get("is_demo") else ""
        lines.append(
            f"- {r['crop_name']} ({r['mandi_name']}, {r['district']}): Modal ₹{r['modal_price']}/{r['unit']} (Min ₹{r['min_price']} – Max ₹{r['max_price']}, {r['recorded_date']}){demo_tag}"
        )
    body = "\n".join(lines)
    if lang == "hi":
        return f"Agrimart डेटाबेस से {len(records)} मंडी भाव रिकॉर्ड:\n{body}"
    if lang == "mr":
        return f"Agrimart डेटाबेसमधील {len(records)} मंडी दर नोंदी:\n{body}"
    return f"Retrieved {len(records)} mandi price record(s) from Agrimart:\n{body}"


def _format_buyer_demand(result: dict[str, Any], lang: LanguageCode) -> str:
    open_demand = result.get("open_bid_demand") or []
    active_buyers = int(result.get("active_registered_buyers") or 0)
    if not result.get("available"):
        if lang == "hi":
            return "Agrimart डेटाबेस में अभी कोई सक्रिय खरीदार मांग या खुली बोली रिकॉर्ड उपलब्ध नहीं है।"
        if lang == "mr":
            return "Agrimart डेटाबेसमध्ये सध्या कोणतीही सक्रिय खरेदीदार मागणी किंवा खुली बोली नोंद नाही."
        return "No active buyer demand or open bid records were found in Agrimart's database."

    lines = [
        f"- {d['crop_name']}: {d['open_bid_count']} open bid(s), {d['total_quantity_requested']} {d['unit']} requested, {d['confirmed_order_count']} confirmed order(s)"
        for d in open_demand[:5]
    ]
    summary = "\n".join(lines)
    if lang == "hi":
        base = f"पंजीकृत सक्रिय खरीदार: {active_buyers}."
        return f"{base}\n{summary}" if summary else base
    if lang == "mr":
        base = f"नोंदणीकृत सक्रिय खरेदीदार: {active_buyers}."
        return f"{base}\n{summary}" if summary else base
    base = f"Active registered buyers: {active_buyers}."
    return f"{base}\n{summary}" if summary else base


def _format_group_pools(result: dict[str, Any], lang: LanguageCode) -> str:
    pools = result.get("pools") or []
    if not pools:
        if lang == "hi":
            return "Agrimart में अभी कोई सामूहिक बिक्री पूल उपलब्ध नहीं है।"
        if lang == "mr":
            return "Agrimart मध्ये सध्या कोणताही गट विक्री पूल उपलब्ध नाही."
        return "No group selling pools currently exist in Agrimart's database."

    lines = []
    for p in pools[:5]:
        demo_tag = " [DEMO DATA]" if p.get("is_demo") else ""
        lines.append(
            f"- {p['title']} ({p['crop_name']}): {p['current_quantity']}/{p['target_quantity']} {p['unit']} ({p['status']}, {p['district']}){demo_tag}"
        )
    body = "\n".join(lines)
    if lang == "hi":
        return f"{len(pools)} सामूहिक बिक्री पूल मिले:\n{body}"
    if lang == "mr":
        return f"{len(pools)} गट विक्री पूल आढळले:\n{body}"
    return f"Found {len(pools)} group selling pool(s):\n{body}"


def _format_marketplace(result: dict[str, Any], lang: LanguageCode) -> str:
    records = result.get("records") or []
    if not records:
        if lang == "hi":
            return "बाज़ार में अभी कोई सक्रिय एवं स्वीकृत फसल सूची उपलब्ध नहीं है।"
        if lang == "mr":
            return "बाजारपेठेत सध्या कोणतीही सक्रिय आणि मंजूर पीक नोंद उपलब्ध नाही."
        return "No active, moderated-clear marketplace listings are currently available."

    lines = []
    for r in records[:5]:
        demo_tag = " [DEMO DATA]" if r.get("is_demo") else ""
        lines.append(
            f"- {r['crop_name']}: {r['quantity']} {r['unit']} @ ₹{r['min_price_per_unit']}/{r['unit']} ({r['district']}, {r['state']}){demo_tag}"
        )
    body = "\n".join(lines)
    if lang == "hi":
        return f"बाज़ार में {len(records)} सक्रिय फसल सूची(याँ) उपलब्ध हैं:\n{body}"
    if lang == "mr":
        return f"बाजारपेठेत {len(records)} सक्रिय पीक नोंद(ी) उपलब्ध आहेत:\n{body}"
    return f"Found {len(records)} active marketplace listing(s):\n{body}"


def _format_account_summary(result: dict[str, Any], lang: LanguageCode) -> str:
    role = result.get("role", "user")
    ver = result.get("verification_status", "unverified")
    loc = f"{result.get('district', '')}, {result.get('state', '')}".strip(", ")
    if role == "farmer":
        total = result.get("total_crop_listings", 0)
        active = result.get("active_crop_listings", 0)
        bids = result.get("open_incoming_bids", 0)
        orders = result.get("orders_count", 0)
        if lang == "hi":
            return (
                f"खाता सारांश ({loc}): सत्यापन स्थिति: {ver} | कुल फसलें: {total} "
                f"(सक्रिय: {active}) | खुली बोलियाँ: {bids} | ऑर्डर: {orders}"
            )
        if lang == "mr":
            return (
                f"खाते सारांश ({loc}): पडताळणी स्थिती: {ver} | एकूण पिके: {total} "
                f"(सक्रिय: {active}) | खुल्या बोल्या: {bids} | ऑर्डर: {orders}"
            )
        return (
            f"Account summary ({loc}): verification {ver} | total crops: {total} "
            f"(active: {active}) | open incoming bids: {bids} | orders: {orders}"
        )

    if lang == "hi":
        return f"खाता सारांश ({loc}): भूमिका {role}, सत्यापन स्थिति: {ver}"
    if lang == "mr":
        return f"खाते सारांश ({loc}): भूमिका {role}, पडताळणी स्थिती: {ver}"
    return f"Account summary ({loc}): role {role}, verification {ver}"


def _format_crop_listing_guidance(result: dict[str, Any], lang: LanguageCode) -> str:
    loc = f"{result.get('district', '')}, {result.get('state', '')}".strip(", ")
    if lang == "hi":
        return (
            f"नई फसल जोड़ने के लिए अपने डैशबोर्ड में 'फसल जोड़ें' (/farmer/crops/add) पेज खोलें। "
            f"वहाँ फसल का नाम, श्रेणी, मात्रा, इकाई, न्यूनतम मूल्य, गुणवत्ता ग्रेड, कटाई की तारीख और स्थान ({loc}) भरकर सुरक्षित रूप से प्रकाशित करें।"
        )
    if lang == "mr":
        return (
            f"नवीन पीक नोंदवण्यासाठी तुमच्या डॅशबोर्डमधील 'पीक जोडा' (/farmer/crops/add) पान उघडा. "
            f"तिथे पिकाचे नाव, प्रकार, प्रमाण, एकक, किमान दर, गुणवत्ता श्रेणी, कापणी दिनांक आणि ठिकाण ({loc}) भरून सुरक्षितपणे प्रकाशित करा."
        )
    return (
        f"To publish a new crop safely, open Add Crop Listing (/farmer/crops/add). "
        f"Enter the crop name, category, quantity, unit, minimum price, quality grade, harvest date, and location ({loc}) — nothing is published automatically without your confirmation."
    )


def execute_deterministic_intent(
    db: Session,
    user: User,
    intent: SupportedIntent,
    language: LanguageCode,
    tool_registry: dict[str, ToolExecutor],
) -> DeterministicFallbackOutcome:
    """Execute one supported database intent deterministically via existing tool executors."""
    intent_to_tool: dict[SupportedIntent, tuple[str, dict[str, Any]]] = {
        "my_crops": ("query_my_crops", {"limit": 10}),
        "mandi_prices": ("query_mandi_prices", {"limit": 10}),
        "buyer_demand": ("query_buyer_demand", {"limit": 10}),
        "group_pools": ("query_group_pools", {"limit": 10}),
        "marketplace": ("query_marketplace_listings", {"limit": 10}),
        "account_summary": ("query_my_account_summary", {}),
        "crop_listing_guidance": ("query_my_account_summary", {}),
    }
    tool_name, args = intent_to_tool[intent]
    executor = tool_registry[tool_name]
    result, source_meta, _ = executor(db, user, args)

    formatters: dict[SupportedIntent, Callable[[dict[str, Any], LanguageCode], str]] = {
        "my_crops": _format_my_crops,
        "mandi_prices": _format_mandi_prices,
        "buyer_demand": _format_buyer_demand,
        "group_pools": _format_group_pools,
        "marketplace": _format_marketplace,
        "account_summary": _format_account_summary,
        "crop_listing_guidance": _format_crop_listing_guidance,
    }
    content = formatters[intent](result, language)
    return DeterministicFallbackOutcome(
        intent=intent,
        content=content,
        tool_calls_used=[tool_name],
        data_sources=[dict(source_meta)],
        contains_demo_data=bool(source_meta.get("contains_demo_data", False)),
    )


def build_general_fallback_outcome(language: LanguageCode) -> DeterministicFallbackOutcome:
    """Return an honest non-AI guidance message when Gemini is unavailable and no specific intent matched."""
    if language == "hi":
        content = (
            "लाइव Gemini AI सेवा अभी उपलब्ध नहीं है, इसलिए यह नियम-आधारित सारांश (Non-AI) दिखाया जा रहा है।\n"
            "मैं अभी आपके Agrimart डेटाबेस से इन विषयों पर सटीक जानकारी दे सकता हूँ:\n"
            "- मेरी फसलें: 'मेरी फसलें दिखाओ'\n"
            "- मंडी भाव: 'मंडी भाव दिखाओ'\n"
            "- खरीदार मांग: 'खरीदार मांग दिखाओ'\n"
            "- सामूहिक बिक्री पूल: 'समूह पूल दिखाओ'\n"
            "- नई फसल जोड़ना: 'फसल जोड़ें' (/farmer/crops/add) पेज खोलें"
        )
    elif language == "mr":
        content = (
            "थेट Gemini AI सेवा सध्या उपलब्ध नाही, त्यामुळे हा नियम-आधारित सारांश (Non-AI) दाखवला जात आहे.\n"
            "मी सध्या तुमच्या Agrimart डेटाबेसमधून या विषयांवर अचूक माहिती देऊ शकतो:\n"
            "- माझी पिके: 'माझी पिके दाखवा'\n"
            "- मंडी भाव: 'मंडीचे भाव दाखवा'\n"
            "- खरेदीदार मागणी: 'बाजारातील मागणी दाखवा'\n"
            "- गट विक्री पूल: 'गट विक्री दाखवा'\n"
            "- नवीन पीक नोंदणी: 'पीक जोडा' (/farmer/crops/add) पान उघडा"
        )
    else:
        content = (
            "Live Gemini AI is currently unavailable, so this is a rule-based summary (Non-AI) without fabricated advice or prices.\n"
            "You can ask directly about:\n"
            "- Your crops: \"Show my crops\"\n"
            "- Verified mandi prices: \"Show mandi prices\"\n"
            "- Buyer demand: \"Show buyer demand\"\n"
            "- Group selling pools: \"Show group pools\"\n"
            "- Publishing a crop: open Add Crop Listing (/farmer/crops/add)"
        )
    return DeterministicFallbackOutcome(
        intent="account_summary",
        content=content,
        tool_calls_used=[],
        data_sources=[],
        contains_demo_data=False,
    )
