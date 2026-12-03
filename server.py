import logging
import os
import typing

from flask import Flask, request


def run_server(handlers: typing.Dict):
    app = Flask("Battlesnake")

    @app.get("/")
    def on_info():
        return handlers["info"]()

    @app.post("/start")
    def on_start():
        handlers["start"](request.get_json())
        return "ok"

    @app.post("/move")
    def on_move():
        return handlers["move"](request.get_json())

    @app.post("/end")
    def on_end():
        handlers["end"](request.get_json())
        return "ok"

    @app.after_request
    def identify_server(response):
        response.headers.set("server", "battlesnake/github/starter-snake-python")
        return response

    host = "0.0.0.0"
    port = int(os.environ.get("PORT", "8000"))

    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    print(f"\nRunning Battlesnake at http://{host}:{port}")
    app.run(host=host, port=port)
