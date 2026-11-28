# ruff: noqa: E501, RUF001  (user-facing sentences: long lines and en dashes are intended)
"""Build app/orchestrator/text.json from the frontend's en/hi translations + chat sentences.

Run after changing shared wording in frontend/src/i18n/*.json:
    python scripts/sync_chat_text.py
A test fails if the copied sections drift from the frontend files.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
I18N = ROOT / "frontend" / "src" / "i18n"
OUT = ROOT / "backend" / "app" / "orchestrator" / "text.json"

# Sections copied as-is from the frontend (same words on screen and in chat).
SHARED = (
    "ageBand",
    "commute",
    "mask",
    "risk",
    "outdoor",
    "outdoorWindow",
    "maskAdvice",
    "note",
    "indoor",
    "option",
    "disclaimer",
)

CHAT = {
    "en": {
        "now": "Air now: {category}, AQI {aqi}. Main pollutant: {pollutant}.",
        "stale": "This reading is more than 2 hours old.",
        "dayWithWindow": "{day}: worst around AQI {max} ({category}). Cleanest time {start}–{end} (AQI about {best}).",
        "dayNoWindow": "{day}: worst around AQI {max} ({category}). No clean daytime window left.",
        "dayNoData": "There's no forecast for {day} yet.",
        "today": "Today",
        "tomorrow": "Tomorrow",
        "todayMid": "today",
        "tomorrowMid": "tomorrow",
        "bestTime": "Best time out: {start}–{end}.",
        "noWindow": "No clean daytime window is left.",
        "forMember": "For {name}:",
        "typicalAdult": "For a healthy adult:",
        "signInForFamily": "Sign in to get a plan made for your family.",
        "whyNone": "The forecast doesn't show weather trapping pollution right now. Sources such as traffic, dust and burning still add to it.",
        "impactTop": "Biggest saving for {name}: {option}, about {kg} kg CO₂ a day.",
        "impactNone": "There's no travel to change for {name}.",
        "impactNoFamily": "Add family members with their daily travel to see greener options.",
        "purifier": "Use the purifier calculator on the Impact page: pick your room and purifier to see about how long it takes to clean the air.",
        "greeting": "Hi! Ask me about the air today, the best time to go out, masks, or what to do at home.",
        "outOfScope": "I can help with air quality and your family's daily plan. Try: “Is it safe to walk this evening?”",
        "signIn": "Sign in to get advice made for your family. I can still tell you about the air in your area.",
        "noData": "Air data isn't available right now. Please try again in a few minutes.",
        "homeRequired": "Set your home area in Settings so I can plan for your family.",
        "whoDoYouMean": "Who do you mean? Your family: {names}.",
        "healthSeeDoctor": "If breathing gets hard, there is chest pain or symptoms get worse, see a doctor. In an emergency, call 112.",
        "chartRisk": "{name}'s risk, hour by hour",
        "profile": "{name}: {age}. Travel: {travel}. About {outside} minutes outside on a normal day. Usual mask: {mask}.",
        "profileTravel": "{mode}, about {minutes} minutes a day",
        "todayFor": "Today for {name}:",
        "sensitiveAdult": "someone with asthma or a heart or lung condition",
        "sensitiveAdultHeader": "For someone with asthma or a heart or lung condition:",
        "scope": "This is general advice. Children, older adults, pregnant women and people with asthma, heart or lung conditions should take more care. Sign in for a plan made for your family.",
        "forecastMissing": "The forecast isn't available right now, so there's no plan for later.",
        "forecastStale": "The forecast is more than 2 hours old.",
        "askedTime": "{part} ({start}–{end}): up to AQI {max} ({category}).",
        "part": {
            "morning": "This morning",
            "afternoon": "This afternoon",
            "evening": "This evening",
            "night": "Tonight",
        },
        "partTomorrow": {
            "morning": "Tomorrow morning",
            "afternoon": "Tomorrow afternoon",
            "evening": "Tomorrow evening",
            "night": "Tomorrow night",
        },
        "outdoorAt": {
            "ok": "Fine to go out {start}–{end}.",
            "take_it_easy": "Go out {start}–{end}, but take it easy.",
            "shorten": "Even at {start}–{end}, keep it short and light.",
            "avoid": "Even at {start}–{end}, avoid going out if you can.",
        },
        "canonical": {
            "aqi_now": "How is the air right now?",
            "forecast": "How will the air be later?",
            "explain_why": "Why is the air like this today?",
            "activity_timing": "When is it OK to go out today?",
            "mask_advice": "Is a mask needed outdoors?",
            "school_office": "What should I keep in mind for school or the commute?",
            "indoor_tips": "How do I keep the air at home cleaner?",
            "impact_choice": "How can we cut travel emissions?",
            "general": "Tell me about the air today.",
        },
        "chartAqi": "Hourly AQI (estimate), {day}",
        "healthyAdult": "a healthy adult",
        "travelLine": "{name}: {option}, about {kg} kg CO₂ a day.",
        "airNowShort": "Right now: {category}, AQI {aqi}.",
    },
    "hi": {
        "now": "अभी हवा: {category}, AQI {aqi}। मुख्य प्रदूषक: {pollutant}।",
        "stale": "यह जानकारी 2 घंटे से ज़्यादा पुरानी है।",
        "dayWithWindow": "{day}: सबसे ख़राब लगभग AQI {max} ({category})। सबसे साफ़ समय {start}–{end} (AQI लगभग {best})।",
        "dayNoWindow": "{day}: सबसे ख़राब लगभग AQI {max} ({category})। दिन में अब कोई साफ़ समय नहीं बचा।",
        "dayNoData": "{day} का पूर्वानुमान अभी नहीं है।",
        "today": "आज",
        "tomorrow": "कल",
        "todayMid": "आज",
        "tomorrowMid": "कल",
        "bestTime": "बाहर जाने का सबसे अच्छा समय: {start}–{end}।",
        "noWindow": "दिन में अब कोई साफ़ समय नहीं बचा।",
        "forMember": "{name} के लिए:",
        "typicalAdult": "एक स्वस्थ वयस्क के लिए:",
        "signInForFamily": "अपने परिवार के लिए बनी योजना पाने के लिए साइन इन करें।",
        "whyNone": "पूर्वानुमान में अभी मौसम प्रदूषण को रोकता नहीं दिख रहा। ट्रैफ़िक, धूल और जलाने जैसे स्रोत फिर भी इसे बढ़ाते हैं।",
        "impactTop": "{name} के लिए सबसे बड़ी बचत: {option}, रोज़ लगभग {kg} किग्रा CO₂।",
        "impactNone": "{name} के आने-जाने में बदलने को कुछ नहीं है।",
        "impactNoFamily": "कम प्रदूषण वाले विकल्प देखने के लिए परिवार के सदस्य और उनका रोज़ का आना-जाना जोड़ें।",
        "purifier": "प्रभाव पेज पर प्यूरीफ़ायर कैलकुलेटर इस्तेमाल करें: अपना कमरा और प्यूरीफ़ायर चुनें और देखें कि हवा साफ़ होने में लगभग कितना समय लगता है।",
        "greeting": "नमस्ते! आज की हवा, बाहर जाने का सबसे अच्छा समय, मास्क या घर पर क्या करें, इसके बारे में पूछें।",
        "outOfScope": "मैं हवा की गुणवत्ता और आपके परिवार की रोज़ की योजना में मदद कर सकता हूँ। पूछकर देखें: “क्या आज शाम टहलना ठीक है?”",
        "signIn": "अपने परिवार के लिए बनी सलाह पाने के लिए साइन इन करें। आपके इलाके की हवा के बारे में मैं फिर भी बता सकता हूँ।",
        "noData": "हवा की जानकारी अभी उपलब्ध नहीं है। कुछ मिनट बाद फिर कोशिश करें।",
        "homeRequired": "परिवार की योजना के लिए सेटिंग्स में अपना घर का इलाका चुनें।",
        "whoDoYouMean": "आप किसकी बात कर रहे हैं? आपका परिवार: {names}।",
        "healthSeeDoctor": "साँस लेने में तकलीफ़, सीने में दर्द या लक्षण बढ़ें तो डॉक्टर को दिखाएँ। आपात स्थिति में 112 पर कॉल करें।",
        "chartRisk": "{name} का हर घंटे का जोखिम",
        "profile": "{name}: {age}। आना-जाना: {travel}। सामान्य दिन में लगभग {outside} मिनट बाहर। आम तौर पर मास्क: {mask}।",
        "profileTravel": "{mode}, रोज़ लगभग {minutes} मिनट",
        "todayFor": "आज {name} के लिए:",
        "sensitiveAdult": "अस्थमा या दिल या फेफड़ों की बीमारी वाला व्यक्ति",
        "sensitiveAdultHeader": "अस्थमा या दिल या फेफड़ों की बीमारी वाले व्यक्ति के लिए:",
        "scope": "यह सामान्य सलाह है। बच्चे, बुज़ुर्ग, गर्भवती महिलाएँ और अस्थमा, दिल या फेफड़ों की बीमारी वाले लोग ज़्यादा ध्यान रखें। अपने परिवार के लिए बनी योजना के लिए साइन इन करें।",
        "forecastMissing": "पूर्वानुमान अभी उपलब्ध नहीं है, इसलिए आगे की योजना नहीं बन पाई।",
        "forecastStale": "पूर्वानुमान 2 घंटे से ज़्यादा पुराना है।",
        "askedTime": "{part} ({start}–{end}): AQI {max} तक ({category})।",
        "part": {
            "morning": "आज सुबह",
            "afternoon": "आज दोपहर",
            "evening": "आज शाम",
            "night": "आज रात",
        },
        "partTomorrow": {
            "morning": "कल सुबह",
            "afternoon": "कल दोपहर",
            "evening": "कल शाम",
            "night": "कल रात",
        },
        "outdoorAt": {
            "ok": "{start}–{end} के बीच बाहर जाना ठीक है।",
            "take_it_easy": "{start}–{end} के बीच बाहर जाएँ, पर ज़्यादा मेहनत न करें।",
            "shorten": "{start}–{end} के बीच भी बाहर कम समय और हल्की गतिविधि रखें।",
            "avoid": "{start}–{end} के बीच भी हो सके तो बाहर न जाएँ।",
        },
        "canonical": {
            "aqi_now": "How is the air right now?",
            "forecast": "How will the air be later?",
            "explain_why": "Why is the air like this today?",
            "activity_timing": "When is it OK to go out today?",
            "mask_advice": "Is a mask needed outdoors?",
            "school_office": "What should I keep in mind for school or the commute?",
            "indoor_tips": "How do I keep the air at home cleaner?",
            "impact_choice": "How can we cut travel emissions?",
            "general": "Tell me about the air today.",
        },
        "chartAqi": "घंटे का AQI (अनुमान), {day}",
        "healthyAdult": "एक स्वस्थ वयस्क",
        "travelLine": "{name}: {option}, रोज़ लगभग {kg} किग्रा CO₂।",
        "airNowShort": "अभी: {category}, AQI {aqi}।",
    },
}


def build() -> dict[str, dict[str, object]]:
    result: dict[str, dict[str, object]] = {}
    for lang in ("en", "hi"):
        source = json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        text: dict[str, object] = {section: source[section] for section in SHARED}
        text["why"] = source["aqi"]["why"]
        text["category"] = source["aqi"]["category"]
        text["pollutant"] = {
            k: source["pollutants"][k] for k in ("pm2_5", "pm10", "no2", "so2", "co", "o3")
        }
        text["chat"] = CHAT[lang]
        result[lang] = text
    return result


if __name__ == "__main__":
    OUT.write_text(json.dumps(build(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
