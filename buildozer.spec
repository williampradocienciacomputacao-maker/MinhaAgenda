
[app]

# Identificacao do aplicativo
title = Minha Agenda
package.name = minhaagenda
package.domain = br.com.minhaagenda
version = 1.0

# Diretorio e arquivos do projeto
source.dir = .
source.include_exts = py,db,mp3,wav,ogg,png,jpg,kv

# Dependencias Python
requirements = python3,kivy,plyer

# Configuracoes de tela
orientation = portrait
fullscreen = 0

# Configuracoes Android
android.api = 35
android.minapi = 24
android.ndk = 28b
android.archs = arm64-v8a
android.build_tools_version = 35.0.0
android.accept_sdk_license = True

# Permissoes
android.permissions = INTERNET,POST_NOTIFICATIONS,WAKE_LOCK,FOREGROUND_SERVICE,FOREGROUND_SERVICE_MEDIA_PLAYBACK

# Configuracoes de compilacao
[buildozer]

log_level = 2
warn_on_root = 1
