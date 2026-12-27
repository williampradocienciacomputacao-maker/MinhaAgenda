
[app]

title = Minha Agenda
package.name = minhaagenda
package.domain = br.com.minhaagenda
version = 1.0

source.dir = .
source.include_exts = py,db,mp3,wav,ogg,png,jpg,kv

requirements = python3,kivy,pyjnius,plyer,charset_normalizer==3.4.4

orientation = portrait
fullscreen = 0

android.api = 35
android.minapi = 24
android.ndk = 28b
android.archs = arm64-v8a
android.build_tools_version = 35.0.0
android.accept_sdk_license = True

android.permissions = INTERNET,POST_NOTIFICATIONS,WAKE_LOCK,FOREGROUND_SERVICE,FOREGROUND_SERVICE_MEDIA_PLAYBACK,USE_FULL_SCREEN_INTENT

services = AlarmService:services/alarm_service.py:foreground:sticky:foregroundServiceType=mediaPlayback

[buildozer]

log_level = 2
warn_on_root = 1
