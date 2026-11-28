import subprocess
import os
import glob

from flask import Flask, render_template, send_from_directory, jsonify

app = Flask(__name__)

OUTPUT_DIR = "output"
LOG_PATH = os.path.join(OUTPUT_DIR, "render_log.txt")

render_process = None  # holds the currently running subprocess, or None


def find_latest_video():
    videos = glob.glob(os.path.join(OUTPUT_DIR, "*.mp4"))
    if not videos:
        return None
    latest = max(videos, key=os.path.getmtime)
    return os.path.basename(latest)


@app.route("/")
def index():
    video_filename = find_latest_video()
    return render_template("index.html", video_filename=video_filename)


@app.route("/render", methods=["POST"])
def render():
    global render_process
    if render_process is None or render_process.poll() is not None:
        log_file = open(LOG_PATH, "w")
        render_process = subprocess.Popen(
            ["python3", "-u", "main.py"],
            stdout=log_file,
            stderr=subprocess.STDOUT
        )
    return ("", 204)


@app.route("/status")
def status():
    global render_process
    running = render_process is not None and render_process.poll() is None

    progress_line = ""
    if os.path.exists(LOG_PATH):
        with open(LOG_PATH, "r", errors="ignore") as f:
            content = f.read()
        # engine.py's progress print uses \r to overwrite the same
        # terminal line, so split on both \r and \n and take the
        # last non-empty piece to get the most recent update.
        chunks = content.replace("\r", "\n").split("\n")
        chunks = [c for c in chunks if c.strip()]
        if chunks:
            progress_line = chunks[-1]

    return jsonify(running=running, progress=progress_line)


@app.route("/output/<path:filename>")
def output_file(filename):
    return send_from_directory(OUTPUT_DIR, filename)


if __name__ == "__main__":
    app.run(debug=True)