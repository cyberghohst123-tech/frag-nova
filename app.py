import os
import sys
import json
import logging
import threading
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lambda"))

from flask import Flask, request, jsonify
from ask_sdk_core.serialize import DefaultSerializer
from ask_sdk_model import RequestEnvelope
from lambda_function import sb

logging.basicConfig(level=logging.INFO)

app = Flask(__name__)
skill = sb.create()
serializer = DefaultSerializer()

SELF_URL = os.environ.get("RENDER_EXTERNAL_URL", "https://frag-nova.onrender.com")
PING_INTERVAL = 840  # 14 minutes


def keep_alive():
    while True:
        threading.Event().wait(PING_INTERVAL)
        try:
            urllib.request.urlopen(SELF_URL, timeout=10)
        except Exception:
            pass


@app.route("/", methods=["GET"])
def health():
    return jsonify({"status": "ok", "skill": "Frag Nova"})


@app.route("/alexa", methods=["POST"])
def alexa():
    body = request.get_json(force=True)
    envelope = serializer.deserialize(json.dumps(body), RequestEnvelope)
    response = skill.invoke(envelope, None)
    return jsonify(serializer.serialize(response))


threading.Thread(target=keep_alive, daemon=True).start()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
