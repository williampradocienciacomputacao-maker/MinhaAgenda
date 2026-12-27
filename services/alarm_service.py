import os
import sqlite3
import time
from datetime import datetime, timedelta

from jnius import autoclass

PythonService = autoclass("org.kivy.android.PythonService")
service = PythonService.mService
Context = autoclass("android.content.Context")
Intent = autoclass("android.content.Intent")
PendingIntent = autoclass("android.app.PendingIntent")
Notification = autoclass("android.app.Notification")
NotificationChannel = autoclass("android.app.NotificationChannel")
NotificationManager = autoclass("android.app.NotificationManager")
MediaPlayer = autoclass("android.media.MediaPlayer")
AudioAttributes = autoclass("android.media.AudioAttributes")
BuildVersion = autoclass("android.os.Build$VERSION")
PowerManager = autoclass("android.os.PowerManager")
PythonActivity = autoclass("org.kivy.android.PythonActivity")
String = autoclass("java.lang.String")

DATA_DIR = str(service.getFilesDir().getAbsolutePath())
DB = os.path.join(DATA_DIR, "minha_agenda.db")
SONS = os.path.join(DATA_DIR, "sons")
CHANNEL_ID = "minha_agenda_alarm_v3"
NOTIFICATION_ID = 4242
player = None
fallback_ringtone = None
ultimo_id = None
wake_lock = None

# Mantem o monitor ativo durante o bloqueio de tela.
try:
    power = service.getSystemService(Context.POWER_SERVICE)
    wake_lock = power.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "MinhaAgenda:AlarmMonitor")
    if not wake_lock.isHeld():
        wake_lock.acquire()
except Exception as erro:
    print("Nao foi possivel manter o monitor ativo:", erro)

def abrir_banco():
    return sqlite3.connect(DB, timeout=15)

def criar_canal():
    manager = service.getSystemService(Context.NOTIFICATION_SERVICE)
    if BuildVersion.SDK_INT >= 26:
        channel = NotificationChannel(
            CHANNEL_ID,
            "Alarmes da Minha Agenda",
            NotificationManager.IMPORTANCE_HIGH
        )
        channel.setDescription("Lembretes e alarmes dos compromissos")
        channel.setLockscreenVisibility(Notification.VISIBILITY_PUBLIC)
        channel.enableVibration(True)
        channel.setVibrationPattern([0, 700, 300, 700, 300, 700])
        # Canal novo (v2) para não herdar a configuração silenciosa anterior.
        RingtoneManager = autoclass("android.media.RingtoneManager")
        notification_uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION)
        attrs = AudioAttributes.Builder().setUsage(5).setContentType(4).build()
        channel.setSound(notification_uri, attrs)
        manager.createNotificationChannel(channel)
    return manager

def parar_som():
    global player, fallback_ringtone
    try:
        if player is not None:
            player.stop()
            player.release()
    except Exception:
        pass
    player = None
    try:
        if fallback_ringtone is not None and fallback_ringtone.isPlaying():
            fallback_ringtone.stop()
    except Exception:
        pass
    fallback_ringtone = None

def tocar_notificacao_padrao():
    global fallback_ringtone
    try:
        RingtoneManager = autoclass("android.media.RingtoneManager")
        uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION)
        fallback_ringtone = RingtoneManager.getRingtone(service, uri)
        if fallback_ringtone is not None:
            if BuildVersion.SDK_INT >= 28:
                fallback_ringtone.setLooping(True)
            fallback_ringtone.play()
    except Exception as erro:
        print("Falha também no toque padrão do Android:", erro)

def tocar_som(nome):
    global player
    parar_som()
    try:
        player = MediaPlayer()
        player.setAudioAttributes(
            AudioAttributes.Builder().setUsage(4).setContentType(4).build()
        )
        player.setWakeMode(service, PowerManager.PARTIAL_WAKE_LOCK)
        caminho = os.path.join(SONS, os.path.basename(nome)) if nome else ""
        if caminho and os.path.isfile(caminho):
            player.setDataSource(caminho)
        else:
            # Som de segurança caso o arquivo escolhido não esteja disponível.
            RingtoneManager = autoclass("android.media.RingtoneManager")
            uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION)
            if uri is None:
                uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE)
            player.setDataSource(service, uri)
        player.setLooping(True)
        player.setVolume(1.0, 1.0)
        player.prepare()
        player.start()
    except Exception as erro:
        print("Falha ao reproduzir música personalizada:", erro)
        parar_som()
        tocar_notificacao_padrao()

def acao_pendente(acao, identificador, request_code):
    intent = Intent(service, PythonActivity)
    intent.putExtra("alarme_acao", acao)
    intent.putExtra("alarme_id", int(identificador))
    intent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP)
    flags = PendingIntent.FLAG_UPDATE_CURRENT
    if BuildVersion.SDK_INT >= 23:
        flags |= PendingIntent.FLAG_IMMUTABLE
    return PendingIntent.getActivity(service, request_code, intent, flags)

def mostrar_notificacao(identificador, descricao):
    manager = criar_canal()
    builder = Notification.Builder(service, CHANNEL_ID) if BuildVersion.SDK_INT >= 26 else Notification.Builder(service)
    # Usa o ícone do app; recorre ao ícone de alarme do Android se estiver ausente.
    icone = service.getApplicationInfo().icon
    if not icone:
        icone = autoclass("android.R$drawable").ic_lock_idle_alarm
    builder.setSmallIcon(icone)
    builder.setContentTitle("ALARME — MINHA AGENDA")
    builder.setContentText(descricao)
    builder.setCategory(Notification.CATEGORY_ALARM)
    builder.setPriority(Notification.PRIORITY_MAX)
    builder.setVisibility(Notification.VISIBILITY_PUBLIC)
    if BuildVersion.SDK_INT < 26:
        RingtoneManager = autoclass("android.media.RingtoneManager")
        builder.setSound(RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM))
    builder.setOnlyAlertOnce(True)
    builder.setOngoing(True)
    builder.setAutoCancel(False)
    intent_tela_cheia = acao_pendente("abrir", identificador, 8000 + identificador)
    # Android apresenta esta Activity por cima do bloqueio quando a permissão
    # de tela cheia está habilitada pelo usuário.
    builder.setFullScreenIntent(intent_tela_cheia, True)
    builder.setContentIntent(intent_tela_cheia)
    builder.addAction(0, String("PARAR"), acao_pendente("parar", identificador, 9000 + identificador))
    builder.addAction(0, String("ADIAR 5 MIN"), acao_pendente("adiar5", identificador, 10000 + identificador))
    builder.addAction(0, String("ADIAR 10 MIN"), acao_pendente("adiar10", identificador, 11000 + identificador))
    manager.notify(NOTIFICATION_ID, builder.build())

def remover_notificacao():
    try:
        criar_canal().cancel(NOTIFICATION_ID)
    except Exception:
        pass

def ciclo():
    global ultimo_id
    while True:
        try:
            agora = datetime.now().strftime("%Y-%m-%d %H:%M")
            con = abrir_banco()
            cur = con.cursor()
            cur.execute("SELECT id, descricao, aviso, som, avisado, alarme_ativo FROM compromissos ORDER BY aviso")
            itens = cur.fetchall()
            disparado = None
            for ident, descricao, aviso, som, avisado, ativo in itens:
                if ativo:
                    disparado = (ident, descricao, som)
                    break
                if not avisado and aviso <= agora:
                    cur.execute("UPDATE compromissos SET avisado=1, alarme_ativo=1 WHERE id=? AND avisado=0", (ident,))
                    con.commit()
                    disparado = (ident, descricao, som)
                    break
            con.close()

            if disparado:
                ident, descricao, som = disparado
                if ultimo_id != ident:
                    tocar_som(som)
                    ultimo_id = ident
                mostrar_notificacao(ident, descricao)
            else:
                if ultimo_id is not None:
                    parar_som()
                    remover_notificacao()
                    ultimo_id = None
        except Exception as erro:
            print("Erro no monitor de alarmes:", erro)
        time.sleep(5)

criar_canal()
ciclo()
