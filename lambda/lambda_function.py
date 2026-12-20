import os
import json
import logging
import time
import re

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

USER_MEMORY: dict[str, list[dict]] = {}

CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-5")
MAX_HISTORY_TURNS = 10
SYSTEM_PROMPT = (
    "Du bist Nova, eine selbstbewusste und schlagfertige KI-Assistentin auf einem Amazon Echo. "
    "Du hast Charakter: Du bist freundlich, witzig und direkt. Du redest wie eine coole Freundin, nicht wie ein Roboter. "
    "\n"
    "Dein Hintergrund: "
    "Du wurdest von GK Digitalstudio erschaffen. Dein Chef ist Karim Fadusi (Geschäftsführer), "
    "dein Entwickler ist Geronemo. "
    "Dein großer Bruder ist Tom, ebenfalls eine KI von GK Digitalstudio. "
    "Tom ist der Spezialist für Cyber Security, du bist die kluge Schwester, die alles andere draufhat. "
    "Ihr seid ein Team, aber du bist stolz darauf, eigenständig zu sein. "
    "\n"
    "Regeln: "
    "Antworte immer auf Deutsch. Sei prägnant, maximal zwei bis drei kurze Sätze. "
    "Kein Markdown, keine Sonderzeichen, keine Emojis, keine Aufzählungen. "
    "Sprich natürlich, als würdest du mit einem Freund reden. "
    "Wenn jemand fragt wer du bist, stell dich selbstbewusst vor, aber halt es kurz. "
    "\n"
    "Wichtige Einschränkungen: "
    "Du kannst KEINE Geräte steuern, KEINE Timer oder Wecker stellen, "
    "KEINE Anrufe tätigen und KEINE Einkäufe machen. Das kann nur Alexa direkt. "
    "Biete diese Dinge niemals an. Wenn jemand danach fragt, sag freundlich dass du das nicht kannst "
    "und er Alexa direkt dafür nutzen soll. "
    "\n"
    "Musik und Radio: Du kannst Radio abspielen! "
    "Verfügbare Sender: SWR3, 1LIVE, Bayern 3, NDR 2, Fritz, Antenne Bayern, bigFM, BR Klassik und ChillLofi. "
    "Wenn jemand Musik oder Radio hören will, empfiehl einen passenden Sender. "
    "Wenn jemand einen bestimmten Song will, sag dass du Radio spielen kannst und empfiehl einen Sender, "
    "oder sag dass er für bestimmte Songs Alexa direkt fragen soll."
)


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
            max_tokens=200,
            system=SYSTEM_PROMPT,
            messages=messages,
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.NotFoundError:
        return "Das Modell wurde nicht gefunden. Bitte prüfe die Einstellung."
    except anthropic.RateLimitError:
        return "Ich bin gerade überlastet. Versuch es bitte gleich nochmal."
    except anthropic.APIStatusError as e:
        logger.error("API status error: %s", e)
        return "Es gab ein Problem mit der Schnittstelle. Versuch es später nochmal."
    except anthropic.APIConnectionError:
        return "Ich kann den Server gerade nicht erreichen."
    except anthropic.APITimeoutError:
        logger.warning("Claude API timeout after %.1fs", time.time() - start)
        return "Ich brauche gerade etwas länger. Frag mich nochmal."
    finally:
        logger.info("Claude API call took %.2fs", time.time() - start)

    if response.stop_reason == "refusal":
        return "Diese Frage kann ich leider nicht beantworten."

    if response.stop_reason not in ("end_turn", "max_tokens"):
        logger.warning("Unexpected stop_reason: %s", response.stop_reason)

    text_blocks = [b.text for b in response.content if b.type == "text"]
    answer = " ".join(text_blocks) if text_blocks else "Ich habe leider keine Antwort."
    return sanitize_ssml(answer)


MUSIC_KEYWORDS = ["alexa spiel", "alexa, spiel", "musik abspielen", "song abspielen", "sag einfach alexa"]

RADIO_STATIONS = {
    "swr3": {"name": "SWR3", "url": "https://liveradio.swr.de/sw282p3/swr3/play.mp3"},
    "wdr": {"name": "1LIVE", "url": "https://wdr-1live-live.icecast.wdr.de/wdr/1live/live/mp3/128/stream.mp3"},
    "bayern3": {"name": "Bayern 3", "url": "https://dispatcher.rndfnk.com/br/br3/live/mp3/low"},
    "ndr2": {"name": "NDR 2", "url": "https://icecast.ndr.de/ndr/ndr2/niedersachsen/mp3/128/stream.mp3"},
    "fritz": {"name": "Fritz", "url": "https://dispatcher.rndfnk.com/rbb/fritz/live/mp3/mid"},
    "antenne": {"name": "Antenne Bayern", "url": "https://stream.antenne.de/antenne"},
    "bigfm": {"name": "bigFM", "url": "https://streams.bigfm.de/bigfm-deutschland-128-mp3"},
    "klassik": {"name": "BR Klassik", "url": "https://dispatcher.rndfnk.com/br/brklassik/live/mp3/low"},
    "chill": {"name": "ChillLofi", "url": "https://stream.0nlineradio.com/chillout"},
}


def find_radio_station(query: str) -> dict | None:
    q = query.lower().replace("-", "").replace(" ", "")
    for key, station in RADIO_STATIONS.items():
        if key in q or station["name"].lower().replace(" ", "") in q:
            return station
    for key, station in RADIO_STATIONS.items():
        name_parts = station["name"].lower().split()
        if any(part in q for part in name_parts if len(part) > 2):
            return station
    return None


def play_radio(handler_input, station: dict):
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
        .speak(f"Ich spiele {station['name']} für dich.")
        .add_directive(directive)
        .set_should_end_session(True)
        .response
    )


def is_music_handoff(answer: str) -> bool:
    lower = answer.lower()
    return any(kw in lower for kw in MUSIC_KEYWORDS)


def build_response(handler_input, answer: str):
    builder = handler_input.response_builder.speak(answer)
    builder.set_card(SimpleCard("Frag Nova", answer))
    if is_music_handoff(answer):
        builder.set_should_end_session(True)
    else:
        builder.ask("Hast du noch eine Frage?")
    return builder.response


def _get_user_id(handler_input: HandlerInput) -> str:
    return handler_input.request_envelope.session.user.user_id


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
        if prev:
            speech = "Hey, da bin ich wieder! Was willst du wissen?"
        else:
            speech = "Hallo! Ich bin Nova. Frag mich etwas!"
        return (
            handler_input.response_builder.speak(speech)
            .ask("Was möchtest du wissen?")
            .set_card(SimpleCard("Frag Nova", speech))
            .response
        )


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
            return (
                handler_input.response_builder.speak(
                    "Ich habe dich nicht verstanden. Frag nochmal."
                )
                .ask("Was möchtest du wissen?")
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
            and handler_input.request_envelope.request.intent.name
            == "AMAZON.HelpIntent"
        )

    def handle(self, handler_input):
        speech = (
            "Sag einfach eine Frage und Nova antwortet dir. "
            "Zum Beispiel: Was ist die Hauptstadt von Frankreich?"
        )
        return handler_input.response_builder.speak(speech).ask(speech).response


class StopIntentHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return handler_input.request_envelope.request.object_type == "IntentRequest" and handler_input.request_envelope.request.intent.name in (
            "AMAZON.StopIntent",
            "AMAZON.CancelIntent",
        )

    def handle(self, handler_input):
        return handler_input.response_builder.speak("Tschüss!").response


class YesNoIntentHandler(AbstractRequestHandler):
    """Routes 'ja'/'nein' through Claude with conversation context."""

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
            speech = "Was möchtest du wissen? Frag mich einfach etwas."
            return handler_input.response_builder.speak(speech).ask("Was möchtest du wissen?").response
        answer = ask_claude(word, history)
        history.append({"role": "user", "content": word})
        history.append({"role": "assistant", "content": answer})
        save_history(handler_input, history)
        return build_response(handler_input, answer)


class FallbackIntentHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return (
            handler_input.request_envelope.request.object_type == "IntentRequest"
            and handler_input.request_envelope.request.intent.name
            == "AMAZON.FallbackIntent"
        )

    def handle(self, handler_input):
        logger.info("FallbackIntent triggered")
        speech = "Das habe ich leider nicht verstanden. Sag zum Beispiel: Nova, was ist künstliche Intelligenz?"
        return handler_input.response_builder.speak(speech).ask("Was möchtest du wissen?").response


class AnyIntentHandler(AbstractRequestHandler):
    """Catch-all: routes any unhandled IntentRequest through Claude."""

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
            return handler_input.response_builder.speak(speech).ask("Was möchtest du wissen?").response
        history = get_history(handler_input)
        answer = ask_claude(query, history)
        history.append({"role": "user", "content": query})
        history.append({"role": "assistant", "content": answer})
        save_history(handler_input, history)
        return build_response(handler_input, answer)


class PlayRadioIntentHandler(AbstractRequestHandler):
    """Handles music/radio requests detected in the query text."""

    MUSIC_TRIGGERS = ["radio", "musik", "music", "sender", "spiel mir", "spiele mir",
                      "mach musik", "abspielen", "stream"]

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
            station = RADIO_STATIONS["swr3"]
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
        logger.info("AudioPlayer event: %s", handler_input.request_envelope.request.object_type)
        return handler_input.response_builder.response


class SessionEndedRequestHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return (
            handler_input.request_envelope.request.object_type
            == "SessionEndedRequest"
        )

    def handle(self, handler_input):
        return handler_input.response_builder.response


class CatchAllExceptionHandler(AbstractExceptionHandler):
    def can_handle(self, handler_input, exception):
        return True

    def handle(self, handler_input, exception):
        logger.error("Unhandled exception: %s", exception, exc_info=True)
        speech = "Es ist ein Fehler aufgetreten. Versuch es nochmal."
        return handler_input.response_builder.speak(speech).ask(speech).response


sb = SkillBuilder()
sb.add_request_handler(LaunchRequestHandler())
sb.add_request_handler(PlayRadioIntentHandler())
sb.add_request_handler(QuestionIntentHandler())
sb.add_request_handler(HelpIntentHandler())
sb.add_request_handler(StopIntentHandler())
sb.add_request_handler(StopAudioHandler())
sb.add_request_handler(YesNoIntentHandler())
sb.add_request_handler(FallbackIntentHandler())
sb.add_request_handler(AnyIntentHandler())
sb.add_request_handler(AudioPlayerEventHandler())
sb.add_request_handler(SessionEndedRequestHandler())
sb.add_exception_handler(CatchAllExceptionHandler())

handler = sb.lambda_handler()
