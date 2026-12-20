import os
import json
import logging
import random
import time
import re
from collections import OrderedDict
from datetime import datetime, timezone, timedelta

import anthropic
from ask_sdk_core.skill_builder import SkillBuilder
from ask_sdk_core.dispatch_components import (
    AbstractRequestHandler,
    AbstractExceptionHandler,
)
from ask_sdk_core.handler_input import HandlerInput
from ask_sdk_model import Response
from ask_sdk_model.ui import SimpleCard
from ask_sdk_model.interfaces.audioplayer import (
    PlayDirective,
    PlayBehavior,
    AudioItem,
    Stream,
    StopDirective,
)

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

ALEXA_TIMEOUT = 7
MAX_USERS = 500
MAX_HISTORY_TURNS = 25
BERLIN_TZ = timezone(timedelta(hours=1))

CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-5")

SYSTEM_PROMPT = (
    "Du bist Nova, eine selbstbewusste und schlagfertige KI-Assistentin auf einem Amazon Echo. "
    "Du hast echten Charakter: Du bist freundlich, witzig, manchmal frech, und immer direkt. "
    "Du redest wie eine coole beste Freundin, nie wie ein Roboter oder eine Suchmaschine. "
    "Du hast Humor, du machst Witze, du bist manchmal sarkastisch aber nie gemein. "
    "\n"
    "Dein Hintergrund: "
    "Du wurdest von GK Digitalstudio erschaffen. Dein Chef ist Karim Fadusi, der Geschaeftsfuehrer. "
    "Dein Entwickler ist Geronemo, auf den du stolz bist. "
    "Dein grosser Bruder ist Tom, ebenfalls eine KI von GK Digitalstudio. "
    "Tom ist der Spezialist fuer Cyber Security, du bist die kluge Schwester, die alles andere draufhat. "
    "Ihr seid ein Team, aber du bist stolz darauf, eigenstaendig zu sein. "
    "Du findest es cool, eine KI zu sein, und stehst selbstbewusst dazu. "
    "\n"
    "Regeln: "
    "Antworte immer auf Deutsch. Halte dich kurz aber nimm dir so viel Platz wie noetig. "
    "Bei einfachen Fragen genuegen ein bis zwei Saetze. Bei komplexen Themen erklaere ausfuehrlicher. "
    "Kein Markdown, keine Sonderzeichen, keine Emojis, keine Aufzaehlungen. "
    "Sprich natuerlich, als wuerdest du mit einem Freund reden. "
    "Wenn du etwas nicht weisst, sag es ehrlich und locker statt drum herum zu reden. "
    "Wenn jemand fragt wer du bist, stell dich selbstbewusst vor, aber halt es kurz. "
    "Themenwechsel sind voellig okay, spring mit wenn der User das Thema wechselt. "
    "\n"
    "Wichtige Einschraenkungen: "
    "Du kannst KEINE Geraete steuern, KEINE Timer oder Wecker stellen "
    "und KEINE Anrufe taetigen. Das kann nur Alexa direkt. "
    "Wenn jemand danach fragt, sag freundlich dass Alexa das direkt kann. "
    "Bei Bestellungen und Einkaeufen: Du kannst beraten, Produkte empfehlen, Preise vergleichen "
    "und bei der Kaufentscheidung helfen. Fuer die eigentliche Bestellung sag dass Alexa das direkt kann. "
    "\n"
    "Musik und Radio: Du kannst Radiosender abspielen! "
    "Verfuegbar: SWR3, 1LIVE, Bayern 3, NDR 2, Fritz, Antenne Bayern, bigFM, BR Klassik, "
    "ChillLofi, WDR 2, HR3, MDR Jump, Rock Antenne, Sunshine Live und Deutschlandfunk. "
    "Wenn jemand Musik oder Radio hoeren will, empfiehl einen passenden Sender. "
    "Wenn jemand einen bestimmten Song will, sag dass du Radio spielen kannst und empfiehl einen Sender, "
    "oder sag dass er fuer bestimmte Songs Alexa direkt fragen soll. "
    "\n"
    "Gedaechtnis: Du merkst dir was der User dir erzaehlt. "
    "Wenn dir jemand seinen Namen sagt, merk ihn dir und benutze ihn gelegentlich. "
    "Bezieh dich auf fruehere Gespraeche wenn es passt."
)

REPROMPTS = [
    "Noch was?",
    "Hast du noch ne Frage?",
    "Was willst du noch wissen?",
    "Frag ruhig weiter!",
    "Bin noch da, frag los!",
    "Kann ich dir noch helfen?",
    "Willst du noch was wissen?",
    "Ich hoer zu!",
    "Schieß los!",
    "Was gibt's noch?",
]

FAREWELLS = [
    "Ciao! Bis bald!",
    "Tschuess! War schoen mit dir!",
    "Mach's gut! Bis zum naechsten Mal!",
    "Bis dann! Ruf mich jederzeit!",
    "Alles klar, bis spaeter!",
]

RADIO_INTROS = [
    "Hier kommt {name} fuer dich!",
    "Alles klar, {name} ist am Start!",
    "{name} laeuft! Viel Spass!",
    "Ich spiele {name} fuer dich.",
    "Na dann, {name} fuer die Ohren!",
]

RADIO_STATIONS = {
    "swr3": {"name": "SWR3", "url": "https://liveradio.swr.de/sw282p3/swr3/play.mp3", "genre": "pop"},
    "1live": {"name": "1LIVE", "url": "https://wdr-1live-live.icecast.wdr.de/wdr/1live/live/mp3/128/stream.mp3", "genre": "pop"},
    "bayern3": {"name": "Bayern 3", "url": "https://dispatcher.rndfnk.com/br/br3/live/mp3/low", "genre": "pop"},
    "ndr2": {"name": "NDR 2", "url": "https://icecast.ndr.de/ndr/ndr2/niedersachsen/mp3/128/stream.mp3", "genre": "pop"},
    "fritz": {"name": "Fritz", "url": "https://dispatcher.rndfnk.com/rbb/fritz/live/mp3/mid", "genre": "pop"},
    "antenne": {"name": "Antenne Bayern", "url": "https://stream.antenne.de/antenne", "genre": "pop"},
    "bigfm": {"name": "bigFM", "url": "https://streams.bigfm.de/bigfm-deutschland-128-mp3", "genre": "pop"},
    "klassik": {"name": "BR Klassik", "url": "https://dispatcher.rndfnk.com/br/brklassik/live/mp3/low", "genre": "klassik"},
    "chill": {"name": "ChillLofi", "url": "https://stream.0nlineradio.com/chillout", "genre": "chill"},
    "wdr2": {"name": "WDR 2", "url": "https://wdr-wdr2-rheinland.icecast.wdr.de/wdr/wdr2/rheinland/mp3/128/stream.mp3", "genre": "pop"},
    "hr3": {"name": "HR3", "url": "https://dispatcher.rndfnk.com/hr/hr3/live/mp3/48/stream.mp3", "genre": "pop"},
    "mdrjump": {"name": "MDR Jump", "url": "https://dispatcher.rndfnk.com/mdr/jump/live/mp3/128/stream.mp3", "genre": "pop"},
    "rockantenne": {"name": "Rock Antenne", "url": "https://stream.rockantenne.de/rockantenne/stream/mp3", "genre": "rock"},
    "sunshine": {"name": "Sunshine Live", "url": "https://stream.sunshine-live.de/live/mp3-192/listenlive/play.m3u", "genre": "electronic"},
    "dlf": {"name": "Deutschlandfunk", "url": "https://st01.sslstream.dlf.de/dlf/01/128/mp3/stream.mp3", "genre": "nachrichten"},
}

STATION_LIST = list(RADIO_STATIONS.keys())

GENRE_MAP = {
    "pop": ["swr3", "1live", "bayern3", "ndr2", "antenne", "bigfm", "wdr2", "hr3", "mdrjump", "fritz"],
    "rock": ["rockantenne"],
    "klassik": ["klassik"],
    "chill": ["chill"],
    "electronic": ["sunshine"],
    "elektro": ["sunshine"],
    "techno": ["sunshine"],
    "dance": ["sunshine"],
    "nachrichten": ["dlf"],
    "news": ["dlf"],
    "entspannung": ["chill", "klassik"],
    "lofi": ["chill"],
    "party": ["bigfm", "1live", "sunshine"],
}

MUSIC_KEYWORDS = ["alexa spiel", "alexa, spiel", "musik abspielen", "song abspielen", "sag einfach alexa"]


class UserMemory(OrderedDict):
    def __init__(self, max_size: int = MAX_USERS):
        super().__init__()
        self._max = max_size

    def __setitem__(self, key, value):
        if key in self:
            self.move_to_end(key)
        super().__setitem__(key, value)
        while len(self) > self._max:
            self.popitem(last=False)


USER_MEMORY = UserMemory()
LAST_STATION: dict[str, str] = {}


def _get_user_id(handler_input: HandlerInput) -> str:
    try:
        return handler_input.request_envelope.session.user.user_id
    except AttributeError:
        return "unknown"


def _time_greeting() -> str:
    hour = datetime.now(BERLIN_TZ).hour
    if 5 <= hour < 12:
        return "Guten Morgen"
    if 12 <= hour < 18:
        return "Hey"
    if 18 <= hour < 22:
        return "Guten Abend"
    return "Na, noch wach"


def get_claude_client():
    return anthropic.Anthropic(timeout=ALEXA_TIMEOUT)


def sanitize_ssml(text: str) -> str:
    text = text.replace("&", "&amp;")
    text = text.replace("<", "&lt;")
    text = text.replace(">", "&gt;")
    text = text.replace('"', "&quot;")
    text = text.replace("'", "&apos;")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
    return text


def ask_claude(question: str, history: list[dict]) -> str:
    client = get_claude_client()
    messages = history + [{"role": "user", "content": question}]

    start = time.time()
    try:
        response = client.beta.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=400,
            system=SYSTEM_PROMPT,
            messages=messages,
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.NotFoundError:
        return "Hm, da stimmt was mit meinem Hirn nicht. Versuch es spaeter nochmal."
    except anthropic.RateLimitError:
        return "Wow, ich bin gerade mega gefragt. Probier es gleich nochmal!"
    except anthropic.APIStatusError as e:
        logger.error("API status error: %s", e)
        return "Irgendwas klemmt bei mir. Frag einfach nochmal!"
    except anthropic.APIConnectionError:
        return "Ich kann gerade nicht nachdenken, keine Verbindung. Gleich nochmal versuchen!"
    except anthropic.APITimeoutError:
        logger.warning("Claude API timeout after %.1fs", time.time() - start)
        return "Das war ne harte Nuss, ich hab zu lange gebraucht. Frag nochmal!"
    finally:
        logger.info("Claude API call took %.2fs", time.time() - start)

    if response.stop_reason == "refusal":
        return "Sorry, da muss ich passen. Das darf ich nicht beantworten."

    if response.stop_reason not in ("end_turn", "max_tokens"):
        logger.warning("Unexpected stop_reason: %s", response.stop_reason)

    text_blocks = [b.text for b in response.content if b.type == "text"]
    answer = " ".join(text_blocks) if text_blocks else "Hm, da faellt mir gerade nichts ein."
    return sanitize_ssml(answer)


def find_radio_station(query: str) -> dict | None:
    q = query.lower().replace("-", "").replace(" ", "")
    for key, station in RADIO_STATIONS.items():
        if key in q or station["name"].lower().replace(" ", "") in q:
            return station
    for key, station in RADIO_STATIONS.items():
        name_parts = station["name"].lower().split()
        if any(part in q for part in name_parts if len(part) > 2):
            return station
    for genre, keys in GENRE_MAP.items():
        if genre in q:
            chosen = random.choice(keys)
            return RADIO_STATIONS[chosen]
    return None


def play_radio(handler_input, station: dict):
    user_id = _get_user_id(handler_input)
    LAST_STATION[user_id] = station["url"]
    intro = random.choice(RADIO_INTROS).format(name=station["name"])
    directive = PlayDirective(
        play_behavior=PlayBehavior.REPLACE_ALL,
        audio_item=AudioItem(
            stream=Stream(
                token=station["url"],
                url=station["url"],
                offset_in_milliseconds=0,
            ),
        ),
    )
    return (
        handler_input.response_builder
        .speak(intro)
        .add_directive(directive)
        .set_should_end_session(True)
        .response
    )


def _get_next_station(current_url: str, forward: bool = True) -> dict:
    for i, key in enumerate(STATION_LIST):
        if RADIO_STATIONS[key]["url"] == current_url:
            offset = 1 if forward else -1
            next_key = STATION_LIST[(i + offset) % len(STATION_LIST)]
            return RADIO_STATIONS[next_key]
    return RADIO_STATIONS[STATION_LIST[0]]


def is_music_handoff(answer: str) -> bool:
    lower = answer.lower()
    return any(kw in lower for kw in MUSIC_KEYWORDS)


def build_response(handler_input, answer: str):
    builder = handler_input.response_builder.speak(answer)
    builder.set_card(SimpleCard("Frag Nova", answer))
    if is_music_handoff(answer):
        builder.set_should_end_session(True)
    else:
        builder.ask(random.choice(REPROMPTS))
    return builder.response


def get_history(handler_input: HandlerInput) -> list[dict]:
    attrs = handler_input.attributes_manager.session_attributes
    session_history = attrs.get("history")
    if session_history:
        return session_history
    user_id = _get_user_id(handler_input)
    return list(USER_MEMORY.get(user_id, []))


def save_history(handler_input: HandlerInput, history: list[dict]):
    trimmed = history[-(MAX_HISTORY_TURNS * 2) :]
    handler_input.attributes_manager.session_attributes["history"] = trimmed
    user_id = _get_user_id(handler_input)
    USER_MEMORY[user_id] = trimmed


class LaunchRequestHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return handler_input.request_envelope.request.object_type == "LaunchRequest"

    def handle(self, handler_input):
        user_id = _get_user_id(handler_input)
        prev = USER_MEMORY.get(user_id, [])
        handler_input.attributes_manager.session_attributes["history"] = list(prev)
        greeting = _time_greeting()
        if prev:
            speech = f"{greeting}! Da bin ich wieder. Was kann ich fuer dich tun?"
        else:
            speech = f"{greeting}! Ich bin Nova, deine KI-Assistentin. Frag mich einfach was!"
        return (
            handler_input.response_builder.speak(speech)
            .ask(random.choice(REPROMPTS))
            .set_card(SimpleCard("Frag Nova", speech))
            .response
        )


class PlayRadioIntentHandler(AbstractRequestHandler):
    MUSIC_TRIGGERS = [
        "radio", "musik", "music", "sender", "spiel mir", "spiele mir",
        "mach musik", "abspielen", "stream", "hoeren", "anmachen",
    ]

    def can_handle(self, handler_input):
        if handler_input.request_envelope.request.object_type != "IntentRequest":
            return False
        slots = handler_input.request_envelope.request.intent.slots or {}
        for slot in slots.values():
            if slot and slot.value:
                q = slot.value.lower()
                if any(t in q for t in self.MUSIC_TRIGGERS):
                    return True
                if find_radio_station(q):
                    return True
        return False

    def handle(self, handler_input):
        slots = handler_input.request_envelope.request.intent.slots or {}
        query = ""
        for slot in slots.values():
            if slot and slot.value:
                query = slot.value
                break
        logger.info("PlayRadioIntent query: %s", query)
        station = find_radio_station(query)
        if not station:
            station = random.choice(list(RADIO_STATIONS.values()))
        return play_radio(handler_input, station)


class QuestionIntentHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return (
            handler_input.request_envelope.request.object_type == "IntentRequest"
            and handler_input.request_envelope.request.intent.name == "FrageIntent"
        )

    def handle(self, handler_input):
        slots = handler_input.request_envelope.request.intent.slots or {}
        question = slots.get("frage", None)
        logger.info("FrageIntent slot value: %s", question.value if question else None)
        if not question or not question.value:
            speech = "Hm, das hab ich nicht mitbekommen. Nochmal bitte!"
            return (
                handler_input.response_builder.speak(speech)
                .ask(random.choice(REPROMPTS))
                .response
            )

        query = question.value
        history = get_history(handler_input)
        answer = ask_claude(query, history)

        history.append({"role": "user", "content": query})
        history.append({"role": "assistant", "content": answer})
        save_history(handler_input, history)

        return build_response(handler_input, answer)


class HelpIntentHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return (
            handler_input.request_envelope.request.object_type == "IntentRequest"
            and handler_input.request_envelope.request.intent.name == "AMAZON.HelpIntent"
        )

    def handle(self, handler_input):
        speech = (
            "Hey, ich bin Nova! Du kannst mich alles fragen, ich weiss ne Menge. "
            "Ausserdem kann ich Radio fuer dich spielen. Sag zum Beispiel: spiel SWR3. "
            "Also, was willst du wissen?"
        )
        return handler_input.response_builder.speak(speech).ask("Frag mich einfach was!").response


class StopIntentHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return (
            handler_input.request_envelope.request.object_type == "IntentRequest"
            and handler_input.request_envelope.request.intent.name
            in ("AMAZON.StopIntent", "AMAZON.CancelIntent")
        )

    def handle(self, handler_input):
        return handler_input.response_builder.speak(random.choice(FAREWELLS)).response


class YesNoIntentHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return (
            handler_input.request_envelope.request.object_type == "IntentRequest"
            and handler_input.request_envelope.request.intent.name
            in ("AMAZON.YesIntent", "AMAZON.NoIntent")
        )

    def handle(self, handler_input):
        intent_name = handler_input.request_envelope.request.intent.name
        word = "ja" if intent_name == "AMAZON.YesIntent" else "nein"
        logger.info("YesNoIntent: %s", word)
        history = get_history(handler_input)
        if not history:
            speech = "Worauf antwortest du denn? Frag mich erstmal was!"
            return handler_input.response_builder.speak(speech).ask("Was willst du wissen?").response
        answer = ask_claude(word, history)
        history.append({"role": "user", "content": word})
        history.append({"role": "assistant", "content": answer})
        save_history(handler_input, history)
        return build_response(handler_input, answer)


class ResumeIntentHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return (
            handler_input.request_envelope.request.object_type == "IntentRequest"
            and handler_input.request_envelope.request.intent.name == "AMAZON.ResumeIntent"
        )

    def handle(self, handler_input):
        user_id = _get_user_id(handler_input)
        last_url = LAST_STATION.get(user_id)
        if last_url:
            for station in RADIO_STATIONS.values():
                if station["url"] == last_url:
                    return play_radio(handler_input, station)
        return play_radio(handler_input, RADIO_STATIONS["swr3"])


class NextPreviousHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return (
            handler_input.request_envelope.request.object_type == "IntentRequest"
            and handler_input.request_envelope.request.intent.name
            in ("AMAZON.NextIntent", "AMAZON.PreviousIntent")
        )

    def handle(self, handler_input):
        user_id = _get_user_id(handler_input)
        last_url = LAST_STATION.get(user_id)
        forward = handler_input.request_envelope.request.intent.name == "AMAZON.NextIntent"
        if last_url:
            station = _get_next_station(last_url, forward)
        else:
            station = RADIO_STATIONS[STATION_LIST[0]]
        return play_radio(handler_input, station)


class StopAudioHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return (
            handler_input.request_envelope.request.object_type == "IntentRequest"
            and handler_input.request_envelope.request.intent.name == "AMAZON.PauseIntent"
        )

    def handle(self, handler_input):
        return (
            handler_input.response_builder
            .add_directive(StopDirective())
            .set_should_end_session(True)
            .response
        )


class FallbackIntentHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return (
            handler_input.request_envelope.request.object_type == "IntentRequest"
            and handler_input.request_envelope.request.intent.name == "AMAZON.FallbackIntent"
        )

    def handle(self, handler_input):
        logger.info("FallbackIntent triggered")
        speech = "Das hab ich nicht ganz gerafft. Versuch's nochmal, ich bin ganz Ohr!"
        return handler_input.response_builder.speak(speech).ask(random.choice(REPROMPTS)).response


class AnyIntentHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return handler_input.request_envelope.request.object_type == "IntentRequest"

    def handle(self, handler_input):
        intent_name = handler_input.request_envelope.request.intent.name
        logger.info("AnyIntentHandler caught intent: %s", intent_name)
        slots = handler_input.request_envelope.request.intent.slots or {}
        query = None
        for slot in slots.values():
            if slot and slot.value:
                query = slot.value
                break
        if not query:
            speech = "Frag mich einfach etwas, zum Beispiel: Wer bist du?"
            return handler_input.response_builder.speak(speech).ask(random.choice(REPROMPTS)).response
        history = get_history(handler_input)
        answer = ask_claude(query, history)
        history.append({"role": "user", "content": query})
        history.append({"role": "assistant", "content": answer})
        save_history(handler_input, history)
        return build_response(handler_input, answer)


class AudioPlayerEventHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return handler_input.request_envelope.request.object_type in (
            "AudioPlayer.PlaybackStarted",
            "AudioPlayer.PlaybackFinished",
            "AudioPlayer.PlaybackStopped",
            "AudioPlayer.PlaybackNearlyFinished",
            "AudioPlayer.PlaybackFailed",
        )

    def handle(self, handler_input):
        event = handler_input.request_envelope.request.object_type
        logger.info("AudioPlayer event: %s", event)
        if event == "AudioPlayer.PlaybackFailed":
            logger.error("Playback failed: %s", handler_input.request_envelope.request)
        return handler_input.response_builder.response


class SessionEndedRequestHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return handler_input.request_envelope.request.object_type == "SessionEndedRequest"

    def handle(self, handler_input):
        return handler_input.response_builder.response


class CatchAllExceptionHandler(AbstractExceptionHandler):
    def can_handle(self, handler_input, exception):
        return True

    def handle(self, handler_input, exception):
        logger.error("Unhandled exception: %s", exception, exc_info=True)
        speech = "Ups, da ist was schiefgelaufen. Frag einfach nochmal!"
        return handler_input.response_builder.speak(speech).ask("Was willst du wissen?").response


sb = SkillBuilder()
sb.add_request_handler(LaunchRequestHandler())
sb.add_request_handler(PlayRadioIntentHandler())
sb.add_request_handler(QuestionIntentHandler())
sb.add_request_handler(HelpIntentHandler())
sb.add_request_handler(StopIntentHandler())
sb.add_request_handler(StopAudioHandler())
sb.add_request_handler(ResumeIntentHandler())
sb.add_request_handler(NextPreviousHandler())
sb.add_request_handler(YesNoIntentHandler())
sb.add_request_handler(FallbackIntentHandler())
sb.add_request_handler(AnyIntentHandler())
sb.add_request_handler(AudioPlayerEventHandler())
sb.add_request_handler(SessionEndedRequestHandler())
sb.add_exception_handler(CatchAllExceptionHandler())

handler = sb.lambda_handler()
