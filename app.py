import streamlit as st
import time
import os
import cv2
import pandas as pd
from pathlib import Path

# Core modules
from core.config_manager import ConfigManager
from core.camera_stream import ESP32CameraStream
from core.detector import Detector
from core.serial_controller import SerialController
from core.actuator_manager import ActuatorManager, ActuatorState
from core.event_logger import EventLogger
from utils.image_utils import draw_detections, draw_status_overlay
from utils.port_utils import get_available_ports

# ---------------------------------------------------------
# Streamlit Page Config
# ---------------------------------------------------------
st.set_page_config(
    page_title="Sistem Deteksi Lalat",
    page_icon="🪰",
    layout="wide"
)

# ---------------------------------------------------------
# Global Resources (Cached)
# ---------------------------------------------------------
@st.cache_resource
def get_config_manager():
    return ConfigManager("config.yaml")

@st.cache_resource
def get_serial_controller():
    return SerialController()

@st.cache_resource
def get_actuator_manager():
    # Gets the cached serial controller
    sc = get_serial_controller()
    return ActuatorManager(sc)

@st.cache_resource
def get_event_logger():
    cm = get_config_manager()
    return EventLogger(
        csv_path=cm.get("logging", "csv_path", "data/logs/detection_log.csv"),
        snapshot_dir=cm.get("logging", "snapshot_directory", "data/snapshots")
    )

# Since we don't want Streamlit to keep re-instantiating the camera stream and model
# we will use session state for them, or cache_resource.
@st.cache_resource
def get_camera_stream():
    cm = get_config_manager()
    url = cm.get("camera", "stream_url", "http://192.168.18.178/capture")
    return ESP32CameraStream(stream_url=url)

@st.cache_resource
def get_detector():
    cm = get_config_manager()
    model_path = cm.get("model", "path", "models/best.pt")
    return Detector(model_path)

# Initialize resources
cfg = get_config_manager()
ser = get_serial_controller()
actuator = get_actuator_manager()
logger = get_event_logger()
cam = get_camera_stream()
detector = get_detector()

# ---------------------------------------------------------
# Sidebar Configuration
# ---------------------------------------------------------
st.sidebar.title("⚙️ Konfigurasi Sistem")

# 1. Camera Settings
st.sidebar.subheader("📷 Sumber Video")
camera_source = st.sidebar.radio("Pilih Kamera", ["ESP32-CAM (Wi-Fi)", "Kamera Lokal (Webcam)"])

if camera_source == "ESP32-CAM (Wi-Fi)":
    st.sidebar.markdown("**Koneksi ESP32-CAM:**")
cam_url = st.sidebar.text_input("Capture URL", value=cfg.get("camera", "stream_url", "http://192.168.18.178/capture"))

col1, col2, col3 = st.sidebar.columns(3)
if col1.button("Connect"):
    cam.stream_url = cam_url
    cfg.set("camera", "stream_url", cam_url)
    cfg.update()
    
    # Test connection via /status to avoid triggering the heavy /capture with flash
    import requests
    try:
        status_url = cam_url.replace("/capture", "/status").replace("/stream", "/status")
        res = requests.get(status_url, timeout=15.0)
        if res.status_code == 200:
            cam.connected = True
            st.sidebar.success("Kamera terhubung!")
        else:
            cam.connected = False
            st.sidebar.error("Gagal terhubung (Status bukan 200).")
    except Exception as e:
        cam.connected = False
        st.sidebar.error(f"Gagal terhubung: {e}")
if col2.button("Disconnect"):
    cam.connected = False
    st.sidebar.info("Terputus.")
if col3.button("Test"):
    if cam.is_connected():
        st.sidebar.success("Kamera terhubung!")
    else:
        st.sidebar.error("Gagal terhubung.")

# 2. Arduino Settings
st.sidebar.subheader("🔌 Arduino Uno")
available_ports = get_available_ports()
selected_port = st.sidebar.selectbox("COM Port", available_ports)
baudrate = st.sidebar.selectbox("Baudrate", [9600, 115200], index=1)

col1, col2, col3 = st.sidebar.columns(3)
if col1.button("Hubungkan"):
    ser.port = selected_port
    ser.baudrate = baudrate
    cfg.set("serial", "port", selected_port)
    cfg.update()
    if ser.connect():
        st.sidebar.success("Serial terbuka.")
    else:
        st.sidebar.error("Gagal membuka port.")
if col2.button("Putus"):
    ser.disconnect()
if col3.button("Ping"):
    if ser.send_ping():
        st.sidebar.info("Ping terkirim.")
    else:
        st.sidebar.error("Serial tidak aktif.")

# 3. Model Settings
st.sidebar.subheader("🧠 Model YOLO")
model_options = []
if os.path.exists("models/best.pt"): model_options.append("models/best.pt")
if os.path.exists("models/best.onnx"): model_options.append("models/best.onnx")
if not model_options:
    model_options.append("models/best.pt") # fallback

selected_model = st.sidebar.selectbox("File Model", model_options, index=0)
conf_th = st.sidebar.slider("Confidence Threshold", 0.0, 1.0, float(cfg.get("model", "confidence", 0.20)))
iou_th = st.sidebar.slider("IoU Threshold", 0.0, 1.0, float(cfg.get("model", "iou", 0.45)))
img_sz = st.sidebar.select_slider("Image Size", [320, 640, 1280], value=int(cfg.get("model", "image_size", 640)))
min_area = st.sidebar.number_input("Minimum BBox Area", value=int(cfg.get("model", "minimum_box_area", 40)))
confirm_frames = st.sidebar.number_input("Confirm Frames", min_value=1, value=int(cfg.get("model", "confirm_frames", 3)))
tracking_on = st.sidebar.checkbox("ByteTrack Enabled", value=bool(cfg.get("model", "tracking", True)))
frame_skip = st.sidebar.number_input("Frame Skip", min_value=0, value=int(cfg.get("model", "frame_skip", 0)))

# Update model if changed
if detector.model_path != selected_model:
    detector.model_path = selected_model
    detector.load_model()
    cfg.set("model", "path", selected_model)
    cfg.update()

# 4. ROI Settings
st.sidebar.subheader("✂️ Region of Interest (ROI)")
roi_enabled = st.sidebar.checkbox("Enable ROI", value=bool(cfg.get("model", "roi_enabled", False)))
x1 = st.sidebar.number_input("X1", value=int(cfg.get("model", "roi_x1", 0)))
y1 = st.sidebar.number_input("Y1", value=int(cfg.get("model", "roi_y1", 0)))
x2 = st.sidebar.number_input("X2", value=int(cfg.get("model", "roi_x2", 640)))
y2 = st.sidebar.number_input("Y2", value=int(cfg.get("model", "roi_y2", 480)))
roi_tuple = (x1, y1, x2, y2)

# Save params to detector
detector.set_params(
    conf=conf_th, iou=iou_th, imgsz=img_sz, class_id=int(cfg.get("model", "class_id", 0)),
    min_w=int(cfg.get("model", "minimum_box_width", 6)), min_h=int(cfg.get("model", "minimum_box_height", 6)), 
    min_area=min_area, confirm_frames=confirm_frames, tracking=tracking_on,
    roi_enabled=roi_enabled, roi=roi_tuple
)

# 5. Actuator Settings
st.sidebar.subheader("⚡ Aktuator")
duration_ms = st.sidebar.slider("Durasi Pompa (ms)", 3000, 5000, int(cfg.get("actuator", "duration_ms", 4000)), step=500)
cooldown_s = st.sidebar.slider("Cooldown (detik)", 5, 60, int(cfg.get("actuator", "cooldown_seconds", 10)))
auto_trigger = st.sidebar.checkbox("Auto Trigger Aktif", value=bool(cfg.get("actuator", "auto_trigger", True)))

actuator.update_params(duration_ms, cooldown_s, auto_trigger)
cfg.set("actuator", "duration_ms", duration_ms)
cfg.set("actuator", "cooldown_seconds", cooldown_s)
cfg.set("actuator", "auto_trigger", auto_trigger)

# Update config on change
if st.sidebar.button("Simpan Pengaturan"):
    cfg.update()
    st.sidebar.success("Pengaturan disimpan!")

# ---------------------------------------------------------
# Main Layout
# ---------------------------------------------------------
st.title("🪰 Sistem Deteksi dan Pengusir Hama Lalat")
st.markdown("### ESP32-CAM, YOLO, Arduino Uno, Relay, Pompa, Buzzer, dan LCD")

# Emergency Stop
col_em1, col_em2 = st.columns([8, 2])
with col_em2:
    if st.button("🚨 EMERGENCY STOP 🚨", type="primary", width="stretch"):
        actuator.emergency_stop()
        st.warning("EMERGENCY STOP DIAKTIFKAN. Semua aktuator OFF.")

main_col1, main_col2 = st.columns([6, 4])

# Video placeholder
with main_col1:
    # ---------------------------------------------------------
    # Mode Manual Capture
    # ---------------------------------------------------------
    st.subheader("📸 Manual Capture")
    
    if camera_source == "ESP32-CAM (Wi-Fi)":
        cam_mode_esp = st.radio("Mode ESP32-CAM", ["Manual (Sekali Jepret)", "Mode Live"], horizontal=True)
        
        if cam_mode_esp == "Manual (Sekali Jepret)":
            # Layout untuk hasil foto
            col_img1, col_img2 = st.columns(2)
            with col_img1:
                st.markdown("**Gambar Asli**")
                img1_placeholder = st.empty()
                
            with col_img2:
                st.markdown("**Hasil Deteksi**")
                img2_placeholder = st.empty()
            
            # Capture Button
            if st.button("📸 Ambil Foto (Capture)", width="stretch", type="primary"):
                if not cam.is_connected():
                    st.warning("Kamera belum terhubung! Silakan klik 'Connect' di sidebar.")
                else:
                    with st.spinner("Memotret gambar dari ESP32-CAM..."):
                        frame = cam.capture_once()
                        
                    if frame is not None:
                        # Tampilkan gambar asli
                        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                        img1_placeholder.image(frame_rgb, channels="RGB", use_container_width=True)
                        
                        with st.spinner("Mendeteksi lalat..."):
                            is_valid, detections, max_conf, fps = detector.detect(frame)
                            if len(detections) > 0:
                                is_valid = True
                            
                        # Draw output
                        out_frame = draw_detections(frame, detections, roi=detector.roi if detector.roi_enabled else None)
                        out_frame = draw_status_overlay(out_frame, "TERDETEKSI!" if is_valid else "AMAN", fps, len(detections), is_valid)
                        
                        # Convert BGR to RGB for Streamlit
                        out_frame_rgb = cv2.cvtColor(out_frame, cv2.COLOR_BGR2RGB)
                        img2_placeholder.image(out_frame_rgb, channels="RGB", use_container_width=True)
                        
                        # Log event and trigger Arduino
                        if len(detections) > 0:
                            event_data = {
                                "fly_count": len(detections),
                                "confidence_max": max_conf,
                                "actuator_triggered": True
                            }
                            logger.log_event(event_data, frame)
                            if actuator.trigger_detection():
                                st.success("💦 Lalat terdeteksi! Penyemprotan diaktifkan (Arduino).")
                            else:
                                state_now = actuator.get_state()
                                if state_now == ActuatorState.COOLDOWN:
                                    rem = actuator.get_remaining_cooldown()
                                    st.warning(f"⏳ Lalat terdeteksi, tapi sistem sedang jeda pendinginan ({rem:.1f} detik lagi).")
                                else:
                                    st.info("ℹ️ Lalat terdeteksi, tapi penyemprotan otomatis sedang tidak bisa dipicu.")
                        else:
                            st.info("✅ Area aman, tidak ada lalat.")
                    else:
                        st.error("Gagal mendapatkan gambar dari ESP32-CAM. Coba lagi atau cek koneksi.")
                        
        else:
            # Mode Live
            run_auto = st.checkbox("🔴 Mulai Live Camera")
            
            frame_placeholder = st.empty()
            info_placeholder = st.empty()
            
            if run_auto:
                if not cam.is_connected():
                    info_placeholder.error("Kamera ESP32-CAM belum terhubung! Silakan klik 'Connect' di sidebar.")
                else:
                    try:
                        while run_auto:
                            frame = cam.capture_once()
                            if frame is not None:
                                # Detect
                                is_valid, detections, max_conf, fps = detector.detect(frame)
                                if len(detections) > 0:
                                    is_valid = True
                                    
                                # Render Result Only (Full Screen)
                                out_frame = draw_detections(frame, detections, roi=detector.roi if detector.roi_enabled else None)
                                out_frame = draw_status_overlay(out_frame, "TERDETEKSI!" if is_valid else "AMAN", fps, len(detections), is_valid)
                                out_frame_rgb = cv2.cvtColor(out_frame, cv2.COLOR_BGR2RGB)
                                frame_placeholder.image(out_frame_rgb, channels="RGB", use_container_width=True)
                                
                                # Trigger Logic (Debounced)
                                if len(detections) > 0:
                                    state_now = actuator.get_state()
                                    if state_now == ActuatorState.IDLE:
                                        event_data = {
                                            "fly_count": len(detections),
                                            "confidence_max": max_conf,
                                            "actuator_triggered": True
                                        }
                                        logger.log_event(event_data, frame)
                                        actuator.trigger_detection()
                                        info_placeholder.success("💦 Lalat terdeteksi! Penyemprotan diaktifkan.")
                                    elif state_now == ActuatorState.COOLDOWN:
                                        rem = actuator.get_remaining_cooldown()
                                        info_placeholder.warning(f"⏳ Jeda pendinginan ({rem:.1f} detik).")
                                else:
                                    info_placeholder.info("✅ Area aman, tidak ada lalat.")
                            else:
                                info_placeholder.error("Gagal membaca frame ESP32-CAM.")
                                
                            import time
                            time.sleep(1) # Delay 1 second to simulate live but not overload ESP32 socket
                    except Exception as e:
                        info_placeholder.error(f"Error pada Auto-Capture: {e}")
    
    else:
        # Mode Kamera Lokal (Webcam / Eksternal)
        cam_mode = st.radio("Mode Deteksi", ["Manual (Sekali Jepret)", "Real-time (Live Video)"], horizontal=True)
        
        if cam_mode == "Manual (Sekali Jepret)":
            st.info("💡 Mode Manual: Gunakan pengaturan kamera browser (ikon kamera di address bar) untuk mengganti sumber kamera.")
            picture = st.camera_input("Ambil Foto dari Webcam", label_visibility="collapsed")
            
            if picture:
                import numpy as np
                # Convert bytes to OpenCV image
                bytes_data = picture.getvalue()
                cv2_img = cv2.imdecode(np.frombuffer(bytes_data, np.uint8), cv2.IMREAD_COLOR)
                cv2_img = cv2.flip(cv2_img, 1) # Mirror image
                
                st.markdown("**Hasil Deteksi**")
                
                with st.spinner("Mendeteksi lalat..."):
                    is_valid, detections, max_conf, fps = detector.detect(cv2_img)
                    if len(detections) > 0:
                        is_valid = True
                
                out_frame = draw_detections(cv2_img, detections, roi=detector.roi if detector.roi_enabled else None)
                out_frame = draw_status_overlay(out_frame, "TERDETEKSI!" if is_valid else "AMAN", fps, len(detections), is_valid)
                out_frame_rgb = cv2.cvtColor(out_frame, cv2.COLOR_BGR2RGB)
                st.image(out_frame_rgb, channels="RGB", use_container_width=True)
                
                # Log event and trigger Arduino
                if len(detections) > 0:
                    event_data = {
                        "fly_count": len(detections),
                        "confidence_max": max_conf,
                        "actuator_triggered": True
                    }
                    logger.log_event(event_data, cv2_img)
                    if actuator.trigger_detection():
                        st.success("💦 Lalat terdeteksi! Penyemprotan diaktifkan (Arduino).")
                    else:
                        state_now = actuator.get_state()
                        if state_now == ActuatorState.COOLDOWN:
                            rem = actuator.get_remaining_cooldown()
                            st.warning(f"⏳ Lalat terdeteksi, tapi sistem sedang jeda pendinginan ({rem:.1f} detik lagi).")
                        else:
                            st.info("ℹ️ Lalat terdeteksi, tapi penyemprotan otomatis sedang tidak bisa dipicu.")
                else:
                    st.info("✅ Area aman, tidak ada lalat.")
                    
        else:
            # Mode Real-time
            cam_index = st.number_input("Indeks Kamera (0 = Bawaan, 1 = Eksternal/USB, dst)", value=0, min_value=0, max_value=5, step=1)
            run_live = st.checkbox("🔴 Mulai Live Camera")
            frame_placeholder = st.empty()
            info_placeholder = st.empty()
            
            if run_live:
                import cv2
                cap = cv2.VideoCapture(cam_index)
                if not cap.isOpened():
                    st.error(f"Gagal membuka kamera dengan indeks {cam_index}.")
                else:
                    try:
                        while run_live:
                            ret, frame = cap.read()
                            if not ret:
                                st.error("Gagal membaca frame kamera.")
                                break
                                
                            frame = cv2.flip(frame, 1) # Mirror image
                                
                            is_valid, detections, max_conf, fps = detector.detect(frame)
                            if len(detections) > 0:
                                is_valid = True
                            
                            out_frame = draw_detections(frame, detections, roi=detector.roi if detector.roi_enabled else None)
                            out_frame = draw_status_overlay(out_frame, "TERDETEKSI!" if is_valid else "AMAN", fps, len(detections), is_valid)
                            out_frame_rgb = cv2.cvtColor(out_frame, cv2.COLOR_BGR2RGB)
                            
                            # Render to Streamlit UI
                            frame_placeholder.image(out_frame_rgb, channels="RGB", use_container_width=True)
                            
                            # Trigger Logic (Debounced using state)
                            if len(detections) > 0:
                                state_now = actuator.get_state()
                                if state_now == ActuatorState.IDLE:
                                    # Trigger and log ONLY if system is ready (prevents infinite logging/spamming)
                                    event_data = {
                                        "fly_count": len(detections),
                                        "confidence_max": max_conf,
                                        "actuator_triggered": True
                                    }
                                    logger.log_event(event_data, frame)
                                    actuator.trigger_detection()
                                    info_placeholder.success("💦 Lalat terdeteksi! Penyemprotan diaktifkan.")
                                elif state_now == ActuatorState.COOLDOWN:
                                    rem = actuator.get_remaining_cooldown()
                                    info_placeholder.warning(f"⏳ Jeda pendinginan ({rem:.1f} detik).")
                            else:
                                info_placeholder.info("✅ Area aman, tidak ada lalat.")
                                
                            import time
                            time.sleep(0.1) # Throttle to max 10 FPS to prevent CPU starvation
                    finally:
                        cap.release()


# Dashboard Status
with main_col2:
    st.subheader("Status Sistem")
    
    # Metrics
    m1, m2, m3 = st.columns(3)
    m1.metric("Kamera", "AKTIF" if cam.is_connected() else "MATI")
    m2.metric("Arduino", "AKTIF" if ser.connected else "MATI")
    
    # Map actuator state to shorter names to avoid truncation
    state_display = actuator.get_state()
    if state_display == "ACTIVE": state_display = "ON"
    elif state_display == "COOLDOWN": state_display = "JEDA"
    m3.metric("Aktuator", state_display)
    
    st.divider()
    
    # Manual Controls
    st.markdown("**Manual Overrides**")
    mc1, mc2, mc3 = st.columns(3)
    if mc1.button("Test Pompa", width="stretch"): ser.send_command("PUMP_ON")
    if mc2.button("Test Buzzer", width="stretch"): ser.send_command("BUZZER_ON")
    if mc3.button("Full Cycle", width="stretch"): 
        ser.send_detect(actuator.duration_ms)
        actuator.state = ActuatorState.ACTIVE
        actuator.last_trigger_time = time.time()
        
    mc4, mc5, mc6 = st.columns(3)
    if mc4.button("Stop Pompa", width="stretch"): ser.send_command("PUMP_OFF")
    if mc5.button("Stop Buzzer", width="stretch"): ser.send_command("BUZZER_OFF")
    if mc6.button("Test LCD", width="stretch"): ser.send_command("LCD,Testing 123")

st.divider()

# Logs Section
st.subheader("Data Log & Hari Ini")
stats = logger.get_stats_today()
st.write(f"**Total Event Hari Ini:** {stats['events']} | **Total Pompa Aktif:** {stats['triggers']}")

recent_logs = logger.get_recent_logs(20)
if not recent_logs.empty:
    st.dataframe(recent_logs, use_container_width=True)
else:
    st.info("Belum ada data log.")

if st.button("Hapus Log (Konfirmasi)"):
    logger.clear_logs()
# Hapus kode lama di bawah (sudah dipindah ke atas)
