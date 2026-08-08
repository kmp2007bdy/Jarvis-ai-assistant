#!/usr/bin/env python3
# ============================================================
# FILE: jarvis_hud.py
# J.A.R.V.I.S. - CIRCULAR HUD EDITION
# Full-screen animated HUD interface + Voice (macOS say + ElevenLabs)
# ============================================================

import os
import sys
import time
import math
import json
import random
import datetime
import threading
import subprocess
import webbrowser
import platform
import tempfile
import traceback
from tkinter import *
from tkinter import ttk, messagebox, simpledialog

# ─── DEPENDENCIES ──────────────────────────────────────────

try:
    import speech_recognition as sr
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "SpeechRecognition"])
    import speech_recognition as sr

try:
    from groq import Groq
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "groq"])
    from groq import Groq

try:
    import requests
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "requests"])
    import requests

try:
    from dotenv import load_dotenv
    from pathlib import Path
    env_file = Path(__file__).parent / '.env'
    load_dotenv(dotenv_path=env_file)
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "python-dotenv"])
    from dotenv import load_dotenv
    from pathlib import Path
    env_file = Path(__file__).parent / '.env'
    load_dotenv(dotenv_path=env_file)

try:
    import psutil
except ImportError:
    psutil = None

try:
    import pyautogui
except ImportError:
    pyautogui = None


def validate_api_key(name, value):
    if not value:
        return None
    value = value.strip()
    if " " in value or len(value) < 20:
        print(f"⚠️ {name} format looks incorrect.")
        return None
    return value

# ============================================================
# MODEL / VOICE CONFIG
# ============================================================

MODEL = "llama-3.3-70b-versatile"  # Change here if your Groq account uses another model
DEFAULT_VOICE_ID = "EXAVITQu4L4JlT7jY4sK"  # Free ElevenLabs voice (Sarah)
ELEVEN_MODEL = "eleven_multilingual_v2"

# ============================================================
# HUD THEME (matches the reference circular HUD look)
# ============================================================

THEME = {
    "bg":       "#05070d",
    "bg2":      "#0a0e1a",
    "panel":    "#0d1220",
    "text":     "#e8edf5",
    "text2":    "#5f6a8a",
    "border":   "#1c2440",
    "accent":   "#7fb8ff",   # idle ring / ready
    "accent2":  "#cdeeff",   # bright tick highlight
    "listen":   "#5ddcff",
    "think":    "#ffcc66",
    "speak":    "#5ddf8e",
    "error":    "#ff6b7a",
}

PERSONALITIES = {
    "friendly": "You are a friendly, helpful AI assistant named JARVIS.",
    "professional": "You are a professional, formal AI assistant named JARVIS.",
    "casual": "You are a casual, relaxed AI assistant named JARVIS.",
    "funny": "You are a funny, witty AI assistant named JARVIS.",
    "sarcastic": "You are a sarcastic, clever AI assistant named JARVIS.",
    "technical": "You are a technical, precise AI assistant named JARVIS."
}
PERSONALITY_KEYS = list(PERSONALITIES.keys())

# ============================================================
# ELEVENLABS TTS ENGINE (Optional - Fallback)
# ============================================================

class ElevenLabsTTS:
    """Wraps the ElevenLabs text-to-speech REST API and plays the result."""

    def __init__(self, api_key, voice_id):
        self.api_key = api_key
        self.voice_id = voice_id
        self.enabled = bool(api_key)
        self._playsound = None
        try:
            import playsound
            self._playsound = playsound.playsound
        except ImportError:
            try:
                subprocess.check_call([sys.executable, "-m", "pip", "install", "playsound==1.2.2"])
                import playsound
                self._playsound = playsound.playsound
            except Exception:
                self._playsound = None

    def speak(self, text, on_start=None, on_end=None):
        """Blocking call — run this in a background thread."""
        if not text:
            if on_end:
                on_end()
            return
        if not self.enabled:
            print("⚠️ ElevenLabs API key missing — skipping speech.")
            if on_end:
                on_end()
            return
        path = None
        try:
            if on_start:
                on_start()
            url = f"https://api.elevenlabs.io/v1/text-to-speech/{self.voice_id}"
            headers = {
                "xi-api-key": self.api_key,
                "Content-Type": "application/json",
                "Accept": "audio/mpeg"
            }
            payload = {
                "text": text,
                "model_id": ELEVEN_MODEL,
                "voice_settings": {
                    "stability": 0.45,
                    "similarity_boost": 0.8,
                    "style": 0.25,
                    "use_speaker_boost": True
                }
            }
            resp = requests.post(url, headers=headers, json=payload, timeout=30)
            if resp.status_code == 401:
                print("❌ ElevenLabs rejected the API key (401 invalid_api_key).")
                return
            if resp.status_code == 402:
                print("❌ ElevenLabs error 402: Free users cannot use library voices via the API.")
                print("   Falling back to macOS 'say' command...")
                self._fallback_say(text)
                return
            if resp.status_code != 200:
                print(f"❌ ElevenLabs error {resp.status_code}: {resp.text[:200]}")
                self._fallback_say(text)
                return
            fd, path = tempfile.mkstemp(suffix=".mp3")
            with os.fdopen(fd, "wb") as f:
                f.write(resp.content)
            self._play(path)
        except Exception as e:
            print(f"❌ TTS error: {e}")
            self._fallback_say(text)
        finally:
            if path and os.path.exists(path):
                try:
                    os.remove(path)
                except Exception:
                    pass
            if on_end:
                on_end()

    def _play(self, path):
        if self._playsound:
            try:
                self._playsound(path)
                return
            except Exception as e:
                print(f"playsound failed, falling back: {e}")
        system = platform.system()
        try:
            if system == "Darwin":
                subprocess.run(["afplay", path])
            elif system == "Windows":
                os.startfile(path)
                time.sleep(2)
            else:
                subprocess.run(["mpg123", "-q", path])
        except Exception as e:
            print(f"❌ Playback error: {e}")

    def _fallback_say(self, text):
        """Fallback to macOS 'say' command if ElevenLabs fails."""
        if platform.system() == "Darwin":
            print("🔊 Using macOS 'say' command as fallback...")
            try:
                subprocess.run(["say", text], check=True)
            except Exception as e:
                print(f"❌ Fallback speech failed: {e}")
        else:
            print("⚠️ No fallback TTS available for this platform.")

    def list_voices(self):
        """Optional helper: fetch available voices from the account."""
        if not self.enabled:
            return []
        try:
            resp = requests.get(
                "https://api.elevenlabs.io/v1/voices",
                headers={"xi-api-key": self.api_key},
                timeout=15
            )
            if resp.status_code == 200:
                return resp.json().get("voices", [])
        except Exception as e:
            print(f"❌ Could not list voices: {e}")
        return []


# ============================================================
# MACOS TTS ENGINE (Primary - Free)
# ============================================================

class MacOSTTS:
    """Simple wrapper for macOS 'say' command - free and works offline."""
    
    def __init__(self):
        self.enabled = (platform.system() == "Darwin")
        if self.enabled:
            print("✅ macOS TTS Ready (free, offline)")
        else:
            print("⚠️ macOS TTS only available on macOS")
    
    def speak(self, text, on_start=None, on_end=None):
        """Speak text using macOS 'say' command."""
        if not text or not self.enabled:
            if on_end:
                on_end()
            return
        
        if on_start:
            on_start()
        
        try:
            # You can change the voice by adding -v flag, e.g.:
            # subprocess.run(["say", "-v", "Samantha", text])
            subprocess.run(["say", text], check=True)
        except Exception as e:
            print(f"❌ macOS TTS error: {e}")
        finally:
            if on_end:
                on_end()


# ============================================================
# CIRCULAR HUD WIDGET
# ============================================================

class HUDCanvas(Canvas):
    """Animated circular HUD, drawn purely with tkinter Canvas primitives."""

    STATE_COLORS = {
        "ready": "accent",
        "listening": "listen",
        "thinking": "think",
        "speaking": "speak",
        "error": "error",
    }

    def __init__(self, parent, colors, size=520, **kw):
        super().__init__(parent, width=size, height=size, bg=colors["bg"],
                          highlightthickness=0, **kw)
        self.colors = colors
        self.size = size
        self.cx = size / 2
        self.cy = size / 2
        self.angle = 0.0
        self.pulse = 0.0
        self.pulse_dir = 1
        self.state = "ready"
        self.status_label = "READY"
        self._running = True
        self._animate()

    def set_state(self, state, label=None):
        self.state = state if state in self.STATE_COLORS else "ready"
        self.status_label = label if label else state.upper()

    def stop(self):
        self._running = False

    def _color(self):
        return self.colors[self.STATE_COLORS.get(self.state, "accent")]

    def _blend(self, hex1, hex2, t):
        t = max(0.0, min(1.0, t))
        h1, h2 = hex1.lstrip("#"), hex2.lstrip("#")
        r1, g1, b1 = int(h1[0:2], 16), int(h1[2:4], 16), int(h1[4:6], 16)
        r2, g2, b2 = int(h2[0:2], 16), int(h2[2:4], 16), int(h2[4:6], 16)
        r = int(r1 + (r2 - r1) * t)
        g = int(g1 + (g2 - g1) * t)
        b = int(b1 + (b2 - b1) * t)
        return f"#{r:02x}{g:02x}{b:02x}"

    def _animate(self):
        if not self._running:
            return
        self.delete("all")
        cx, cy = self.cx, self.cy
        outer_r = self.size * 0.46
        mid_r = self.size * 0.35
        core_r = self.size * 0.17
        color = self._color()
        c = self.colors

        # outer tick ring
        tick_count = 60
        for i in range(tick_count):
            a = math.radians(i * (360 / tick_count) + self.angle)
            major = (i % 5 == 0)
            inner = outer_r - (16 if major else 8)
            x1, y1 = cx + inner * math.cos(a), cy + inner * math.sin(a)
            x2, y2 = cx + outer_r * math.cos(a), cy + outer_r * math.sin(a)
            self.create_line(x1, y1, x2, y2,
                              fill=color if major else c["text2"],
                              width=2 if major else 1)

        # outer ring
        self.create_oval(cx - outer_r, cy - outer_r, cx + outer_r, cy + outer_r,
                          outline=c["border"], width=1)

        # sweeping accent arcs on outer ring
        for offset in (0, 120, 240):
            start = (self.angle * 1.3 + offset) % 360
            self.create_arc(cx - outer_r, cy - outer_r, cx + outer_r, cy + outer_r,
                             start=start, extent=16, style="arc", outline=color, width=3)

        # mid ring + counter-rotating arcs
        self.create_oval(cx - mid_r, cy - mid_r, cx + mid_r, cy + mid_r,
                          outline=color, width=1)
        for offset in (30, 150, 270):
            start = (-self.angle * 1.8 + offset) % 360
            self.create_arc(cx - mid_r, cy - mid_r, cx + mid_r, cy + mid_r,
                             start=start, extent=24, style="arc", outline=c["text2"], width=2)

        # crosshair
        self.create_line(cx - mid_r * 0.9, cy, cx + mid_r * 0.9, cy, fill=c["border"])
        self.create_line(cx, cy - mid_r * 0.9, cx, cy + mid_r * 0.9, fill=c["border"])

        # pulsing glowing core (layered ovals to fake a radial gradient)
        pulse_r = core_r + self.pulse
        layers = 6
        for i in range(layers, 0, -1):
            frac = i / layers
            r = pulse_r * frac
            fill = self._blend(color, c["bg"], 1 - frac * 0.85)
            self.create_oval(cx - r, cy - r, cx + r, cy + r, fill=fill, outline="")

        # status text
        self.create_text(cx, cy, text=self.status_label,
                          fill=c["text"], font=("Helvetica", 13, "bold"))
        self.create_text(cx, cy + core_r + 26, text=datetime.datetime.now().strftime("%H:%M:%S"),
                          fill=c["text2"], font=("Helvetica", 10))

        # advance animation state
        speed = 0.6 if self.state == "ready" else 2.4
        self.angle = (self.angle + speed) % 360
        pulse_speed = {"ready": 0.3, "listening": 1.4, "thinking": 1.0,
                        "speaking": 1.9, "error": 1.2}.get(self.state, 0.4)
        max_pulse = 10 if self.state == "ready" else 24
        self.pulse += self.pulse_dir * pulse_speed
        if self.pulse > max_pulse or self.pulse < 0:
            self.pulse_dir *= -1
            self.pulse = max(0, min(self.pulse, max_pulse))

        self.after(45, self._animate)


# ============================================================
# MAIN APPLICATION
# ============================================================

class JarvisHUDApp:
    def __init__(self, root):
        self.root = root
        self.root.title("✦ J.A.R.V.I.S.")
        self.root.geometry("620x900")
        self.root.minsize(520, 780)
        self.colors = THEME
        self.root.configure(bg=self.colors["bg"])

        self.current_personality = "friendly"
        self.is_listening = False
        self.is_running = True
        self.conversation_history = []  # Will store ALL conversation history
        self.reminders = []
        self.todos = []
        self.startup_time = datetime.datetime.now()

        # ── API keys (env vars only — no startup prompts) ──
        self.groq_key = validate_api_key("GROQ_API_KEY", os.getenv("GROQ_API_KEY"))

        if self.groq_key:
            print("✅ GROQ API KEY FOUND:", self.groq_key[:8] + "...")
        else:
            print("⚠️ GROQ_API_KEY missing or invalid. AI chat will run in offline mode.")
            self.groq_key = None

        self.eleven_key = validate_api_key("ELEVENLABS_API_KEY", os.getenv("ELEVENLABS_API_KEY"))
        if not self.eleven_key:
            print("⚠️ ELEVENLABS_API_KEY not set — using macOS built-in TTS.")
        self.voice_id = os.getenv("ELEVENLABS_VOICE_ID", DEFAULT_VOICE_ID)
        
        # Choose TTS engine: macOS first, ElevenLabs as fallback
        self.use_macos_tts = (platform.system() == "Darwin")
        self.macos_tts = MacOSTTS() if self.use_macos_tts else None
        
        self._init_components()
        self._audio_selftest()
        self._build_ui()
        self._show_welcome()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ─── INIT ──────────────────────────────────────────────

    def _init_components(self):
        try:
            self.recognizer = sr.Recognizer()
            self.microphone = sr.Microphone()
            with self.microphone as source:
                self.recognizer.adjust_for_ambient_noise(source, duration=0.5)
            print("✅ STT Ready")
        except Exception:
            self.recognizer = None
            self.microphone = None

        # Initialize ElevenLabs TTS (optional)
        self.tts = ElevenLabsTTS(self.eleven_key, self.voice_id)
        if self.tts.enabled:
            print("✅ ElevenLabs TTS Ready (optional)")
        else:
            print("ℹ️ ElevenLabs TTS disabled — using macOS TTS.")

        try:
            self.client = Groq(api_key=self.groq_key.strip()) if self.groq_key else None
            self.model = MODEL
            print(f"✅ AI Brain Ready (Model: {self.model})" if self.client else "⚠️ Offline mode")
        except Exception as e:
            print(f"❌ AI Error: {e}")
            self.client = None

    def _audio_selftest(self):
        """Play a loud, unmistakable chime on launch so audio problems are obvious."""
        print("\n" + "=" * 50)
        print(" AUDIO SELF-TEST")
        print("=" * 50)
        if platform.system() == "Darwin":
            chime = "/System/Library/Sounds/Glass.aiff"
            if os.path.exists(chime):
                try:
                    result = subprocess.run(["afplay", chime], capture_output=True, text=True, timeout=5)
                    if result.returncode == 0:
                        print("🔔 Startup chime played.")
                        print("   If you did NOT hear it — check System Settings > Sound > Output")
                    else:
                        print(f"❌ Chime failed — afplay exited {result.returncode}: {result.stderr.strip()}")
                except Exception as e:
                    print(f"❌ Chime error: {e}")
            else:
                print("⚠️ Glass.aiff not found, skipping chime.")
        else:
            print("⚠️ Startup chime only implemented for macOS — skipping.")
        print("=" * 50 + "\n")

    # ─── UI ────────────────────────────────────────────────

    def _build_ui(self):
        c = self.colors

        # top bar — minimal controls
        top = Frame(self.root, bg=c["bg"], height=46)
        top.pack(fill=X, padx=18, pady=(16, 0))
        top.pack_propagate(False)

        Label(top, text="✦ J.A.R.V.I.S.", font=("Helvetica", 15, "bold"),
              fg=c["text"], bg=c["bg"]).pack(side=LEFT)

        self.personality_btn = Button(
            top, text=f"🧠 {self.current_personality.capitalize()}",
            font=("Helvetica", 9), bg=c["panel"], fg=c["text2"],
            relief=FLAT, padx=10, pady=4, cursor="hand2",
            command=self._cycle_personality
        )
        self.personality_btn.pack(side=RIGHT, padx=4)

        self.mute_btn = Button(
            top, text="🔊", font=("Helvetica", 11), bg=c["panel"], fg=c["text2"],
            relief=FLAT, padx=10, pady=4, cursor="hand2", command=self._toggle_mute
        )
        self.mute_btn.pack(side=RIGHT, padx=4)
        self.muted = False

        # HUD canvas — centerpiece
        hud_wrap = Frame(self.root, bg=c["bg"])
        hud_wrap.pack(fill=BOTH, expand=True, pady=(10, 0))
        self.hud = HUDCanvas(hud_wrap, c, size=460)
        self.hud.pack(expand=True)

        # transcript ticker — slim, unobtrusive
        transcript_frame = Frame(self.root, bg=c["panel"], height=110,
                                  highlightbackground=c["border"], highlightthickness=1)
        transcript_frame.pack(fill=X, padx=18, pady=(14, 8))
        transcript_frame.pack_propagate(False)

        self.transcript = Text(
            transcript_frame, wrap=WORD, font=("Segoe UI", 10),
            bg=c["panel"], fg=c["text2"], relief=FLAT, borderwidth=0,
            highlightthickness=0, padx=14, pady=8, height=5
        )
        self.transcript.pack(fill=BOTH, expand=True)
        self.transcript.tag_config("user", foreground=c["accent2"], font=("Segoe UI", 10, "bold"))
        self.transcript.tag_config("assistant", foreground=c["speak"])
        self.transcript.tag_config("system", foreground=c["text2"], font=("Segoe UI", 9, "italic"))
        self.transcript.tag_config("error", foreground=c["error"])
        self.transcript.config(state=DISABLED)

        # input row
        input_row = Frame(self.root, bg=c["bg"])
        input_row.pack(fill=X, padx=18, pady=(0, 18))

        input_container = Frame(input_row, bg=c["panel"],
                                 highlightthickness=1, highlightbackground=c["border"])
        input_container.pack(fill=X)

        self.input_entry = Entry(
            input_container, font=("Segoe UI", 12), bg=c["panel"], fg=c["text"],
            insertbackground=c["accent"], relief=FLAT, borderwidth=0, highlightthickness=0
        )
        self.input_entry.pack(side=LEFT, fill=X, expand=True, ipady=10, padx=(12, 4))
        self.input_entry.bind("<Return>", self._send_text)

        self.mic_btn = Button(
            input_container, text="🎤", font=("Segoe UI", 13), bg=c["panel"], fg=c["text"],
            relief=FLAT, padx=12, pady=8, cursor="hand2", command=self._toggle_mic
        )
        self.mic_btn.pack(side=RIGHT, padx=2)

        self.send_btn = Button(
            input_container, text="➤", font=("Segoe UI", 13, "bold"),
            bg=c["accent"], fg=c["bg"], relief=FLAT, padx=14, pady=8,
            cursor="hand2", command=self._send_text
        )
        self.send_btn.pack(side=RIGHT, padx=2)

    # ─── PERSONALITY / MUTE ─────────────────────────────────

    def _cycle_personality(self):
        idx = PERSONALITY_KEYS.index(self.current_personality)
        self.current_personality = PERSONALITY_KEYS[(idx + 1) % len(PERSONALITY_KEYS)]
        self.personality_btn.config(text=f"🧠 {self.current_personality.capitalize()}")
        self._log("system", f"Style set to {self.current_personality.capitalize()}")

    def _toggle_mute(self):
        self.muted = not self.muted
        self.mute_btn.config(text="🔇" if self.muted else "🔊")

    # ─── LOGGING ─────────────────────────────────────────────

    def _show_welcome(self):
        self._log("system", "J.A.R.V.I.S. HUD online.")
        voice_type = "macOS" if self.use_macos_tts else "ElevenLabs" if self.tts.enabled else "disabled"
        self._log("system", f"Model: {MODEL}  ·  Voice: {voice_type}")
        self._log("system", "Say or type 'jarvis' + your request to activate.")
        self._log("system", "🧠 All conversations are stored in memory (no auto-cleanup)")

    def _log(self, msg_type, text):
        t = datetime.datetime.now().strftime("%H:%M:%S")
        self.transcript.config(state=NORMAL)
        if msg_type == "user":
            self.transcript.insert(END, f"[{t}] You: ", "user")
            self.transcript.insert(END, f"{text}\n")
        elif msg_type == "assistant":
            self.transcript.insert(END, f"[{t}] JARVIS: ", "assistant")
            self.transcript.insert(END, f"{text}\n")
        elif msg_type == "error":
            self.transcript.insert(END, f"[{t}] {text}\n", "error")
        else:
            self.transcript.insert(END, f"[{t}] {text}\n", "system")
        self.transcript.see(END)
        self.transcript.config(state=DISABLED)

    # ─── VOICE ───────────────────────────────────────────────

    def _speak(self, text):
        """Speak text using macOS TTS or ElevenLabs fallback."""
        if self.muted or not text:
            self.hud.set_state("ready", "READY")
            return
        
        self.hud.set_state("speaking", "SPEAKING")
        
        # Try macOS TTS first (free, works offline)
        if self.use_macos_tts and self.macos_tts:
            self.macos_tts.speak(text, 
                on_start=None,
                on_end=lambda: self.hud.set_state("ready", "READY")
            )
        else:
            # Fallback to ElevenLabs
            self.tts.speak(text, 
                on_start=None,
                on_end=lambda: self.hud.set_state("ready", "READY")
            )

    def _listen(self):
        if not self.recognizer or not self.microphone:
            return None
        try:
            with self.microphone as source:
                self.hud.set_state("listening", "LISTENING")
                self.root.update()
                audio = self.recognizer.listen(source, timeout=5, phrase_time_limit=10)
                text = self.recognizer.recognize_google(audio)
                return text
        except Exception:
            return None
        finally:
            self.hud.set_state("ready", "READY")

    def _toggle_mic(self):
        self.is_listening = not self.is_listening
        c = self.colors
        if self.is_listening:
            self.mic_btn.config(bg=c["listen"], fg=c["bg"])
            self._log("system", "Microphone ON")
            threading.Thread(target=self._mic_loop, daemon=True).start()
        else:
            self.mic_btn.config(bg=c["panel"], fg=c["text"])
            self._log("system", "Microphone OFF")

    def _mic_loop(self):
        while self.is_listening and self.is_running:
            text = self._listen()
            if text:
                self.root.after(0, self._process_input, text)
            time.sleep(0.1)

    # ─── AI ──────────────────────────────────────────────────

    def _get_response(self, user_input):
        if not self.client:
            return "AI not available. Check your GROQ_API_KEY in .env"
        system_prompt = PERSONALITIES.get(self.current_personality, PERSONALITIES["friendly"])
        system_prompt += " Keep responses concise and helpful."
        messages = [{"role": "system", "content": system_prompt}]
        
        # Send ALL conversation history (no limit)
        for ex in self.conversation_history:
            messages.append({"role": "user", "content": ex.get("user", "")})
            messages.append({"role": "assistant", "content": ex.get("assistant", "")})
        messages.append({"role": "user", "content": user_input})
        
        try:
            response = self.client.chat.completions.create(
                messages=messages, model=self.model, temperature=0.7, max_tokens=1024
            )
            return response.choices[0].message.content
        except Exception as e:
            return f"AI Connection Error: {e}\nCheck your GROQ_API_KEY in .env"

    # ─── COMMANDS ────────────────────────────────────────────

    def _execute(self, cmd):
        c = cmd.lower().strip()

        # apps
        app_map = {
            "open chrome": ("Google Chrome", "Opening Chrome..."),
            "open safari": ("Safari", "Opening Safari..."),
            "open terminal": ("Terminal", "Opening Terminal..."),
            "open vscode": ("Visual Studio Code", "Opening VS Code..."),
            "open spotify": ("Spotify", "Opening Spotify..."),
            "open discord": ("Discord", "Opening Discord..."),
            "open calculator": ("Calculator", "Opening Calculator..."),
            "open notes": ("Notes", "Opening Notes..."),
        }
        for trigger, (app, msg) in app_map.items():
            if trigger in c:
                return self._open_app(app, msg)
        if "open youtube" in c:
            webbrowser.open("https://youtube.com"); return "Opening YouTube..."
        if "open gmail" in c:
            webbrowser.open("https://mail.google.com"); return "Opening Gmail..."
        if "open github" in c:
            webbrowser.open("https://github.com"); return "Opening GitHub..."

        # system (macOS-focused)
        if "volume up" in c:
            if platform.system() == "Darwin":
                os.system("osascript -e 'set volume output volume (output volume of (get volume settings) + 10)'")
            return "Volume up."
        if "volume down" in c:
            if platform.system() == "Darwin":
                os.system("osascript -e 'set volume output volume (output volume of (get volume settings) - 10)'")
            return "Volume down."
        if "mute" in c and "unmute" not in c:
            if platform.system() == "Darwin":
                os.system("osascript -e 'set volume output muted true'")
            return "Muted."
        if "unmute" in c:
            if platform.system() == "Darwin":
                os.system("osascript -e 'set volume output muted false'")
            return "Unmuted."
        if "lock screen" in c or c.strip() == "lock":
            if platform.system() == "Darwin":
                os.system("pmset displaysleepnow")
            return "Screen locked."

        # files
        if "create file" in c:
            name = c.split("create file", 1)[1].strip()
            if name:
                try:
                    with open(name, "w") as f:
                        f.write(f"Created by JARVIS on {datetime.datetime.now()}\n")
                    return f"Created: {name}"
                except Exception:
                    return "Error creating file."
            return "Specify a filename."
        if "read file" in c:
            name = c.split("read file", 1)[1].strip()
            if name and os.path.exists(name):
                try:
                    with open(name, "r") as f:
                        content = f.read()
                    if len(content) > 500:
                        content = content[:500] + "...\n(truncated)"
                    return f"{name}:\n{content}"
                except Exception:
                    return f"Could not read {name}"
            return f"File not found: {name}"
        if "list files" in c:
            path = c.replace("list files", "").strip() or "."
            try:
                files = os.listdir(path)
                if files:
                    result = f"Files in {path}:\n" + "\n".join(f"  • {f}" for f in files[:20])
                    if len(files) > 20:
                        result += f"\n  ... and {len(files) - 20} more"
                    return result
                return "No files."
            except Exception:
                return "Could not list files."

        # info
        if "system info" in c:
            return self._system_info()
        if "battery" in c:
            return self._battery_info()
        if "memory" in c or "ram" in c:
            return self._memory_info()
        if "cpu" in c:
            return self._cpu_info()

        # web
        if "search for" in c:
            q = c.split("search for")[-1].strip()
            if q:
                webbrowser.open(f"https://google.com/search?q={q.replace(' ', '+')}")
                return f"Searching: {q}"
            return "What should I search for?"
        if "calculate" in c:
            expr = c.replace("calculate", "").strip()
            if expr:
                try:
                    return f"{expr} = {eval(expr, {'__builtins__': None}, {})}"
                except Exception:
                    return "Could not calculate that."
            return "What should I calculate?"

        # productivity
        if "add todo" in c:
            task = c.replace("add todo", "").strip()
            if task:
                self.todos.append(task)
                return f"Added: {task}"
            return "What's the task?"
        if "show todos" in c:
            return ("Todos:\n" + "\n".join(f"  {i+1}. {t}" for i, t in enumerate(self.todos))) if self.todos else "No todos."
        if "complete todo" in c:
            try:
                n = int(c.replace("complete todo", "").strip()) - 1
                if 0 <= n < len(self.todos):
                    return f"Completed: {self.todos.pop(n)}"
                return "Invalid number."
            except Exception:
                return "Specify a todo number."
        if "remind me" in c:
            r = c.replace("remind me", "").strip()
            if r:
                self.reminders.append(r)
                return f"Reminder set: {r}"
            return "What should I remind you about?"
        if "show reminders" in c:
            return ("Reminders:\n" + "\n".join(f"  {i+1}. {r}" for i, r in enumerate(self.reminders))) if self.reminders else "No reminders."

        # fun
        if "joke" in c:
            jokes = [
                "Why do programmers prefer dark mode? Light attracts bugs.",
                "What do you call a fake noodle? An impasta.",
                "Why did the AI cross the road? To get to the other side of the internet."
            ]
            return random.choice(jokes)
        if "flip coin" in c:
            return random.choice(["Heads", "Tails"])
        if "roll dice" in c:
            return str(random.randint(1, 6))
        if "hello" in c or c.strip() == "hi":
            return "Hello! How can I help you today?"
        if "how are you" in c:
            return "Functioning perfectly. Ready to assist."
        if "what is your name" in c:
            return "My name is J.A.R.V.I.S. — Just A Rather Very Intelligent System."

        # basic
        if "what time" in c:
            return datetime.datetime.now().strftime("%I:%M %p")
        if "what date" in c:
            return datetime.datetime.now().strftime("%B %d, %Y")
        if "clear memory" in c:
            self.conversation_history = []
            return "🧠 Memory cleared."
        if "memory status" in c:
            return f"🧠 Memory: {len(self.conversation_history)} conversations stored (unlimited)"

        return None

    def _open_app(self, name, msg):
        try:
            if platform.system() == "Darwin":
                subprocess.Popen(["open", "-a", name])
            else:
                subprocess.Popen([name])
            return msg
        except Exception:
            return f"Could not open {name}"

    def _system_info(self):
        return (f"System: {platform.system()} {platform.release()}\n"
                f"Machine: {platform.machine()}\n"
                f"Python: {sys.version.split()[0]}\n"
                f"Model: {MODEL}\n"
                f"Style: {self.current_personality.capitalize()}\n"
                f"Uptime: {datetime.datetime.now() - self.startup_time}")

    def _battery_info(self):
        if psutil:
            try:
                b = psutil.sensors_battery()
                if b:
                    return f"Battery: {b.percent}% {'(plugged in)' if b.power_plugged else ''}"
                return "No battery detected."
            except Exception:
                pass
        return "psutil not installed."

    def _memory_info(self):
        if psutil:
            try:
                m = psutil.virtual_memory()
                return f"RAM: {m.used/(1024**3):.1f}GB / {m.total/(1024**3):.1f}GB ({m.percent}%)"
            except Exception:
                pass
        return "psutil not installed."

    def _cpu_info(self):
        if psutil:
            try:
                return f"CPU: {psutil.cpu_percent(interval=1)}%"
            except Exception:
                pass
        return "psutil not installed."

    # ─── PROCESS INPUT ───────────────────────────────────────

    def _process_input(self, user_input):
        if not user_input:
            return
        self._log("user", user_input)

        if user_input.lower().strip() in ("jarvis quit", "jarvis exit", "jarvis goodbye"):
            self._log("assistant", "Goodbye!")
            self._speak("Goodbye!")
            self.is_running = False
            self.root.after(500, self.root.quit)
            return

        threading.Thread(target=self._process_async, args=(user_input,), daemon=True).start()

    def _process_async(self, user_input):
        try:
            self.hud.set_state("thinking", "THINKING")

            result = self._execute(user_input)
            if result:
                self._log("assistant", result)
                self._speak(result)
                self.hud.set_state("ready", "READY")
                return

            response = self._get_response(user_input)
            if response:
                self._log("assistant", response)
                self._speak(response)
                
                # Store ALL conversation history (no auto-cleanup)
                self.conversation_history.append({"user": user_input, "assistant": response})

            self.hud.set_state("ready", "READY")
        except Exception as e:
            self._log("error", f"Error: {e}")
            self.hud.set_state("error", "ERROR")
            self.root.after(1500, lambda: self.hud.set_state("ready", "READY"))

    def _send_text(self, event=None):
        text = self.input_entry.get().strip()
        if text:
            self.input_entry.delete(0, END)
            self._process_input(text)

    def _on_close(self):
        if messagebox.askokcancel("Quit", "Exit J.A.R.V.I.S.?"):
            self.is_running = False
            self.hud.stop()
            self.root.quit()
            self.root.destroy()


# ============================================================
# RUN
# ============================================================

if __name__ == "__main__":
    try:
        root = Tk()
        app = JarvisHUDApp(root)
        root.mainloop()
    except Exception as e:
        print(f"❌ Error: {e}")
        traceback.print_exc()
        input("Press Enter to exit...")

# SECURITY NOTE:
# Keep API keys in .env only.
# Never paste API keys into source code or public repositories.
