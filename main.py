# Jarvis AI - Python/Kivy Android app
# Gemini REST API + Android speech recognition + Android text-to-speech.
# Get an API key from https://aistudio.google.com/apikey

import json
import threading
import requests

from kivy.app import App
from kivy.clock import Clock
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import StringProperty, BooleanProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.utils import get_color_from_hex

from plyer import tts

try:
    from android.permissions import request_permissions, Permission
    from jnius import autoclass, cast
    ANDROID = True
except Exception:
    ANDROID = False


GEMINI_MODEL = "gemini-3.8-flash"
GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    + GEMINI_MODEL
    + ":generateContent"
)

KV = r"""
<ChatBubble>:
    size_hint_y: None
    height: self.texture_size[1] + dp(22)
    text_size: self.width - dp(22), None
    halign: "left"
    valign: "middle"
    padding: dp(11), dp(10)
    color: (0.92, 0.96, 1, 1)
    canvas.before:
        Color:
            rgba: (0.04, 0.20, 0.31, 1) if self.role == "Jarvis" else (0.10, 0.12, 0.18, 1)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(13)]

<JarvisRoot>:
    orientation: "vertical"
    padding: dp(12)
    spacing: dp(9)
    canvas.before:
        Color:
            rgba: (0.025, 0.035, 0.065, 1)
        Rectangle:
            pos: self.pos
            size: self.size

    BoxLayout:
        size_hint_y: None
        height: dp(56)
        Label:
            text: "[b]J.A.R.V.I.S[/b]"
            markup: True
            font_size: "25sp"
            color: (0.20, 0.82, 1, 1)
            halign: "left"
        Label:
            text: "GEMINI AI"
            font_size: "11sp"
            color: (0.45, 0.75, 0.9, 1)
            size_hint_x: None
            width: dp(80)

    Label:
        text: "YOUR PERSONAL AI ASSISTANT"
        size_hint_y: None
        height: dp(20)
        font_size: "10sp"
        color: (0.55, 0.68, 0.8, 1)

    TextInput:
        id: api_key
        hint_text: "Paste your Gemini API key here"
        password: True
        multiline: False
        size_hint_y: None
        height: dp(46)
        background_color: (0.08, 0.11, 0.17, 1)
        foreground_color: (1, 1, 1, 1)
        hint_text_color: (0.55, 0.62, 0.72, 1)
        cursor_color: (0.2, 0.8, 1, 1)
        padding: dp(12), dp(12)

    BoxLayout:
        size_hint_y: None
        height: dp(36)
        Label:
            text: root.status
            color: (0.35, 0.85, 0.95, 1)
            font_size: "12sp"
            halign: "left"
            text_size: self.size

    ScrollView:
        id: scroll
        do_scroll_x: False
        bar_width: dp(3)
        GridLayout:
            id: messages
            cols: 1
            spacing: dp(9)
            size_hint_y: None
            height: self.minimum_height
            padding: dp(2), dp(4)

    TextInput:
        id: prompt
        hint_text: "Message Jarvis..."
        multiline: True
        size_hint_y: None
        height: dp(82)
        background_color: (0.08, 0.11, 0.17, 1)
        foreground_color: (1, 1, 1, 1)
        hint_text_color: (0.55, 0.62, 0.72, 1)
        cursor_color: (0.2, 0.8, 1, 1)
        padding: dp(12), dp(12)

    BoxLayout:
        size_hint_y: None
        height: dp(50)
        spacing: dp(8)
        Button:
            text: "SEND"
            background_normal: ""
            background_color: (0.02, 0.48, 0.72, 1)
            on_release: root.send_message()
        Button:
            text: "🎙 VOICE"
            background_normal: ""
            background_color: (0.08, 0.30, 0.40, 1)
            on_release: root.start_voice_input()
        Button:
            text: "CLEAR"
            size_hint_x: 0.7
            background_normal: ""
            background_color: (0.22, 0.23, 0.29, 1)
            on_release: root.clear_chat()
"""


class ChatBubble(Label):
    role = StringProperty("Jarvis")


class JarvisRoot(BoxLayout):
    status = StringProperty("Ready • Enter your Gemini API key")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.history = []
        self.busy = False
        self.activity = None
        self.request_code = 7812
        Clock.schedule_once(self._welcome, 0.4)
        if ANDROID:
            try:
                request_permissions([Permission.INTERNET, Permission.RECORD_AUDIO])
                PythonActivity = autoclass("org.kivy.android.PythonActivity")
                self.activity = PythonActivity.mActivity
                self.activity.bind(on_activity_result=self._on_activity_result)
            except Exception as exc:
                self.status = "Android setup: " + str(exc)

    def _welcome(self, *_):
        self.add_message(
            "Jarvis",
            "Hello! I am Jarvis, powered by Gemini. Paste your Gemini API key above, "
            "then type a message or tap VOICE. I can chat in Nepali, Hindi, or English."
        )

    def add_message(self, role, message):
        bubble = ChatBubble(text=role + "  •  " + message, role=role)
        self.ids.messages.add_widget(bubble)
        Clock.schedule_once(lambda dt: setattr(self.ids.scroll, "scroll_y", 0), 0.1)

    def send_message(self):
        if self.busy:
            return
        prompt = self.ids.prompt.text.strip()
        key = self.ids.api_key.text.strip()
        if not key:
            self.status = "Please enter your Gemini API key."
            return
        if not prompt:
            self.status = "Type a message first."
            return

        self.ids.prompt.text = ""
        self.add_message("You", prompt)
        self.history.append({"role": "user", "parts": [{"text": prompt}]})
        self.busy = True
        self.status = "Jarvis is thinking..."
        threading.Thread(target=self._ask_gemini, args=(key,), daemon=True).start()

    def _ask_gemini(self, key):
        try:
            system_text = (
                "You are Jarvis, a helpful, polite personal AI assistant. "
                "Your voice persona is warm and friendly. Reply in the same language "
                "the user uses. You understand Nepali, Hindi, and English. "
                "Be clear and concise unless asked for detail."
            )
            payload = {
                "systemInstruction": {"parts": [{"text": system_text}]},
                "contents": self.history[-20:],
                "generationConfig": {"temperature": 0.7, "maxOutputTokens": 2048}
            }
            response = requests.post(
                GEMINI_URL,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": key
                },
                json=payload,
                timeout=60
            )
            if response.status_code != 200:
                try:
                    detail = response.json().get("error", {}).get("message", response.text)
                except Exception:
                    detail = response.text
                raise RuntimeError("Gemini API error " + str(response.status_code) + ": " + detail)

            data = response.json()
            parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
            answer = "\n".join(p.get("text", "") for p in parts if p.get("text"))
            if not answer:
                answer = "I couldn't generate a text response. Please try again."
            self.history.append({"role": "model", "parts": [{"text": answer}]})
            Clock.schedule_once(lambda dt: self._show_answer(answer), 0)
        except Exception as exc:
            message = str(exc)
            Clock.schedule_once(lambda dt: self._show_error(message), 0)

    def _show_answer(self, answer):
        self.add_message("Jarvis", answer)
        self.status = "Ready"
        self.busy = False
        try:
            tts.speak(answer)
        except Exception:
            pass

    def _show_error(self, message):
        self.add_message("Jarvis", "Error: " + message)
        self.status = "Check internet, API key, or model availability."
        self.busy = False

    def clear_chat(self):
        self.ids.messages.clear_widgets()
        self.history = []
        self.status = "Chat cleared."

    def start_voice_input(self):
        if not ANDROID or self.activity is None:
            self.status = "Voice input is available in the installed Android APK."
            return
        try:
            Intent = autoclass("android.content.Intent")
            RecognizerIntent = autoclass("android.speech.RecognizerIntent")
            intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            intent.putExtra(
                RecognizerIntent.EXTRA_LANGUAGE_MODEL,
                RecognizerIntent.LANGUAGE_MODEL_FREE_FORM
            )
            intent.putExtra(RecognizerIntent.EXTRA_PROMPT, "Speak to Jarvis")
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "ne-NP")
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, "ne-NP")
            intent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
            self.activity.startActivityForResult(intent, self.request_code)
            self.status = "Listening..."
        except Exception as exc:
            self.status = "Could not start microphone: " + str(exc)

    def _on_activity_result(self, request_code, result_code, intent):
        if request_code != self.request_code or intent is None:
            return
        try:
            Activity = autoclass("android.app.Activity")
            if result_code != Activity.RESULT_OK:
                self.status = "Voice input cancelled."
                return
            Results = intent.getStringArrayListExtra(
                autoclass("android.speech.RecognizerIntent").EXTRA_RESULTS
            )
            if Results and Results.size() > 0:
                self.ids.prompt.text = str(Results.get(0))
                self.send_message()
        except Exception as exc:
            self.status = "Voice result error: " + str(exc)


class JarvisApp(App):
    title = "Jarvis AI"

    def build(self):
        self.icon = ""
        Builder.load_string(KV)
        return JarvisRoot()


if __name__ == "__main__":
    JarvisApp().run()
