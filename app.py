import atexit
import threading
import webbrowser
from flask import Flask, Response, jsonify, render_template, request

from core.engine import PestDetectionEngine
from utils.port_utils import list_serial_ports_detailed

app = Flask(__name__)
engine = PestDetectionEngine("config.yaml")


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/video_feed")
def video_feed():
    return Response(
        engine.generate_mjpeg_frames(),
        mimetype="multipart/x-mixed-replace; boundary=frame",
    )


@app.route("/api/state", methods=["GET"])
def api_state():
    return jsonify(engine.get_state_snapshot())


@app.route("/api/camera/devices", methods=["GET"])
def api_camera_devices():
    return jsonify({"devices": engine.get_camera_devices()})


@app.route("/api/camera/start", methods=["POST"])
def api_camera_start():
    data = request.get_json(silent=True) or {}
    res = engine.start_stream(
        source_type=data.get("source_type"),
        webcam_index=data.get("webcam_index"),
        stream_url=data.get("stream_url"),
    )
    return jsonify(res)


@app.route("/api/camera/stop", methods=["POST"])
def api_camera_stop():
    engine.stop_stream()
    return jsonify({"ok": True})


@app.route("/api/camera/capture", methods=["POST"])
def api_camera_capture():
    return jsonify(engine.capture_snapshot())


@app.route("/api/infer/image", methods=["POST"])
def api_infer_image():
    if "file" not in request.files:
        return jsonify({"ok": False, "error": "File gambar tidak ditemukan."}), 400
    image_bytes = request.files["file"].read()
    return jsonify(engine.infer_image_bytes(image_bytes))


@app.route("/api/settings", methods=["POST"])
def api_settings():
    data = request.get_json(silent=True) or {}
    return jsonify(engine.update_settings(data))


@app.route("/api/serial/ports", methods=["GET"])
def api_serial_ports():
    return jsonify({"ports": list_serial_ports_detailed()})


@app.route("/api/serial/connect", methods=["POST"])
def api_serial_connect():
    data = request.get_json(silent=True) or {}
    port = str(data.get("port", "")).strip()
    baudrate = int(data.get("baudrate", 115200))
    if port == "AUTO" or not port:
        ok = engine.serial.auto_connect(preferred_port=str(engine.cfg.get("serial", "port", "")), baudrate=baudrate)
    else:
        ok = engine.serial.connect(port=port, baudrate=baudrate)

    if ok:
        engine.cfg.set("serial", "port", engine.serial.port)
        engine.cfg.set("serial", "baudrate", baudrate)
        engine.cfg.update()
        engine._sync_arduino_camera_mode()
    return jsonify({"ok": ok, "serial": engine.serial.get_status_dict()})


@app.route("/api/serial/disconnect", methods=["POST"])
def api_serial_disconnect():
    engine.serial.disconnect()
    return jsonify({"ok": True, "serial": engine.serial.get_status_dict()})


@app.route("/api/serial/command", methods=["POST"])
def api_serial_command():
    data = request.get_json(silent=True) or {}
    cmd = str(data.get("command", "")).strip()
    if not cmd:
        return jsonify({"ok": False, "error": "Perintah kosong."}), 400

    if cmd == "FULL_CYCLE":
        ok = engine.actuator.manual_full_cycle(pest_label="Test Manual")
    elif cmd == "PING":
        ok = engine.serial.send_ping()
    else:
        ok = engine.serial.send_command(cmd)
    return jsonify({"ok": ok, "serial": engine.serial.get_status_dict(), "actuator": engine.actuator.get_status_dict()})


@app.route("/api/actuator/emergency_stop", methods=["POST"])
def api_emergency_stop():
    engine.actuator.emergency_stop()
    return jsonify({"ok": True, "actuator": engine.actuator.get_status_dict()})


@app.route("/api/logs", methods=["GET"])
def api_logs():
    return jsonify({
        "stats": engine.logger.get_stats_today(),
        "logs": engine.logger.get_recent_logs(20),
    })


@app.route("/api/logs/clear", methods=["POST"])
def api_logs_clear():
    engine.logger.clear_logs()
    return jsonify({"ok": True})


if __name__ == "__main__":
    host = str(engine.cfg.get("server", "host", "127.0.0.1"))
    port = int(engine.cfg.get("server", "port", 5000))
    open_browser = bool(engine.cfg.get("server", "open_browser", True))

    engine.start()
    atexit.register(engine.shutdown)

    if open_browser:
        threading.Timer(1.2, lambda: webbrowser.open(f"http://{host}:{port}")).start()

    print(f"Server berjalan di http://{host}:{port}")
    app.run(host=host, port=port, debug=False, threaded=True, use_reloader=False)
