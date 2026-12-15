[app]

title = Jarvis AI
package.name = jarvisai
package.domain = org.personalassistant

source.dir = .
source.include_exts = py,kv,png,jpg,atlas,json
version = 1.0.0

requirements = python3,kivy,requests,plyer,pyjnius

orientation = portrait
fullscreen = 0

android.permissions = INTERNET,RECORD_AUDIO
android.api = 35
android.minapi = 23
android.ndk = 27c
android.accept_sdk_license = True
android.archs = arm64-v8a
android.allow_backup = False

# Keep your API key out of source code and GitHub.
# The app asks for the key when it starts.

[buildozer]

log_level = 2
warn_on_root = 1
