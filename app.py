import os
import sys
import logging

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lambda"))

from flask import Flask, jsonify
from flask_ask_sdk.skill_adapter import SkillAdapter
from lambda_function import sb

logging.basicConfig(level=logging.INFO)

SKILL_ID = "amzn1.ask.skill.bfbcfcb2-8d5c-4c63-8c65-6e2dd743fab5"

app = Flask(__name__)
skill_adapter = SkillAdapter(
    skill=sb.create(), skill_id=SKILL_ID, app=app
)
skill_adapter.register(app=app, route="/alexa")


@app.route("/", methods=["GET"])
def health():
    return jsonify({"status": "ok", "skill": "Frag Nova"})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
