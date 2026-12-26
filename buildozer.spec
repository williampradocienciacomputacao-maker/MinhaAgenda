
[app]

title = Minha Agenda
package.name = minhaagenda
package.domain = br.com.minhaagenda

source.dir = .



source.include_exts = py,db,mp3,wav,ogg,png,jpg

version = 1.0

requirements = python3,kivy,plyer 

orientation = portrait
fullscreen = 0

android.api = 35
android.minapi = 23
android.ndk = 28b
android.archs = arm64-v8a

android.permissions = INTERNET,POST_NOTIFICATIONS,WAKE_LOCK,FOREGROUND_SERVICE,FOREGROUND_SERVICE_MEDIA_PLAYBACK

[buildozer]

log_level = 2
warn_on_root = 1
