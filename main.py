
import os
import shutil
import sqlite3
import calendar
import ast
from datetime import datetime, timedelta

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.scrollview import ScrollView
from kivy.uix.popup import Popup
from kivy.graphics import Color, RoundedRectangle


# PASTAS DO APLICATIVO
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

def diretorio_dados():
    try:
        from kivy.utils import platform
        if platform == "android":
            from jnius import autoclass
            atividade = autoclass("org.kivy.android.PythonActivity").mActivity
            return str(atividade.getFilesDir().getAbsolutePath())
    except Exception:
        pass
    return BASE_DIR

DADOS_DIR = diretorio_dados()
BANCO = os.path.join(DADOS_DIR, "minha_agenda.db")
PASTA_SONS = os.path.join(DADOS_DIR, "sons")
SONS_ORIGEM = os.path.join(BASE_DIR, "sons")

def preparar_arquivos():
    os.makedirs(PASTA_SONS, exist_ok=True)
    if os.path.isdir(SONS_ORIGEM):
        for nome in os.listdir(SONS_ORIGEM):
            origem = os.path.join(SONS_ORIGEM, nome)
            destino = os.path.join(PASTA_SONS, nome)
            if os.path.isfile(origem) and not os.path.exists(destino):
                shutil.copy2(origem, destino)

def iniciar_servico_alarme():
    try:
        from kivy.utils import platform
        if platform != "android":
            return
        from jnius import autoclass
        atividade = autoclass("org.kivy.android.PythonActivity").mActivity
        # Serviço Python registrado pelo python-for-android.
        servico = autoclass("org.kivy.android.PythonService")
        servico.start(atividade, "")
    except Exception as erro:
        print("Não foi possível iniciar o serviço de alarmes:", erro)

Window.clearcolor = (0.04, 0.07, 0.12, 1)


def conectar():
    conexao = sqlite3.connect(BANCO)
    cursor = conexao.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS compromissos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data TEXT,
            horario TEXT,
            descricao TEXT,
            aviso TEXT,
            avisado INTEGER DEFAULT 0,
            som TEXT,
            alarme_ativo INTEGER DEFAULT 1
        )
    """)

    cursor.execute("PRAGMA table_info(compromissos)")
    colunas = [coluna[1] for coluna in cursor.fetchall()]

    if "confirmado" not in colunas:
        cursor.execute(
            "ALTER TABLE compromissos ADD COLUMN confirmado INTEGER DEFAULT 0"
        )

    if "som" not in colunas:
        cursor.execute("ALTER TABLE compromissos ADD COLUMN som TEXT")

    if "alarme_ativo" not in colunas:
        cursor.execute("ALTER TABLE compromissos ADD COLUMN alarme_ativo INTEGER DEFAULT 1")
    if "repeticao" not in colunas:
        cursor.execute("ALTER TABLE compromissos ADD COLUMN repeticao TEXT DEFAULT 'nenhuma'")
    if "intervalo_dias" not in colunas:
        cursor.execute("ALTER TABLE compromissos ADD COLUMN intervalo_dias INTEGER DEFAULT 0")

    # Registros antigos futuros nao podem disparar imediatamente.
    agora = datetime.now().strftime("%Y-%m-%d %H:%M")
    cursor.execute(
        "UPDATE compromissos SET alarme_ativo=0 WHERE avisado=0 AND aviso > ?",
        (agora,)
    )
    conexao.commit()
    return conexao


def listar_sons():
    if not os.path.isdir(PASTA_SONS):
        return []

    return [
        arquivo for arquivo in os.listdir(PASTA_SONS)
        if arquivo.lower().endswith((".mp3", ".wav", ".ogg"))
    ]



def avancar_recorrencia(cursor, identificador):
    cursor.execute("SELECT data, horario, aviso, repeticao, intervalo_dias FROM compromissos WHERE id=?", (identificador,))
    registro = cursor.fetchone()
    if not registro:
        return False
    data, horario, aviso, repeticao, intervalo_dias = registro
    if repeticao in (None, "", "nenhuma"):
        cursor.execute("UPDATE compromissos SET alarme_ativo=0, avisado=1 WHERE id=?", (identificador,))
        return False
    atual = datetime.strptime(data, "%Y-%m-%d").date()
    if repeticao == "diaria":
        proxima = atual + timedelta(days=1)
    elif repeticao == "semanal":
        proxima = atual + timedelta(days=7)
    elif repeticao == "mensal":
        ano, mes = atual.year, atual.month + 1
        if mes > 12: ano, mes = ano + 1, 1
        proxima = atual.replace(year=ano, month=mes, day=min(atual.day, calendar.monthrange(ano, mes)[1]))
    elif repeticao == "anual":
        ano = atual.year + 1
        proxima = atual.replace(year=ano, day=min(atual.day, calendar.monthrange(ano, atual.month)[1]))
    elif repeticao == "personalizada" and int(intervalo_dias or 0) > 0:
        proxima = atual + timedelta(days=int(intervalo_dias))
    else:
        cursor.execute("UPDATE compromissos SET alarme_ativo=0, avisado=1 WHERE id=?", (identificador,))
        return False
    momento = datetime.strptime(data + " " + horario, "%Y-%m-%d %H:%M")
    momento_aviso = datetime.strptime(aviso, "%Y-%m-%d %H:%M")
    antecedencia = max(timedelta(0), momento - momento_aviso)
    novo_momento = datetime.combine(proxima, datetime.strptime(horario, "%H:%M").time())
    novo_aviso = novo_momento - antecedencia
    cursor.execute("""UPDATE compromissos
        SET data=?, aviso=?, avisado=0, alarme_ativo=0, confirmado=0 WHERE id=?""",
        (proxima.strftime("%Y-%m-%d"), novo_aviso.strftime("%Y-%m-%d %H:%M"), identificador))
    return True


def adiar_compromisso(cursor, identificador, minutos):
    """Adia o aviso e desloca a atividade pelo mesmo intervalo."""
    cursor.execute(
        "SELECT data, horario, aviso FROM compromissos WHERE id=?",
        (identificador,)
    )
    registro = cursor.fetchone()
    if not registro:
        return False

    data, horario, aviso = registro
    momento_atividade = datetime.strptime(
        data + " " + horario, "%Y-%m-%d %H:%M"
    )
    momento_aviso = datetime.strptime(aviso, "%Y-%m-%d %H:%M")

    novo_aviso = datetime.now() + timedelta(minutes=int(minutos))
    deslocamento = novo_aviso - momento_aviso
    nova_atividade = momento_atividade + deslocamento

    # Atualiza os dois horários juntos, preservando a antecedência do aviso.
    cursor.execute(
        """UPDATE compromissos
           SET data=?, horario=?, aviso=?, avisado=0, alarme_ativo=0
           WHERE id=?""",
        (
            nova_atividade.strftime("%Y-%m-%d"),
            nova_atividade.strftime("%H:%M"),
            novo_aviso.strftime("%Y-%m-%d %H:%M"),
            identificador
        )
    )
    return True


class MinhaAgenda(App):

    def build(self):
        preparar_arquivos()
        self.title = "Minha Agenda"
        self.tela = BoxLayout(
            orientation="vertical",
            padding=dp(16),
            spacing=dp(12)
        )

        self.mostrar_inicio()
        return self.tela

    def on_start(self):
        # Garante que o banco e as tabelas existam antes de iniciar o serviço.
        try:
            conexao = conectar()
            conexao.close()
        except Exception as erro:
            print("Não foi possível preparar o banco de dados:", erro)

        # Aplica as flags da tela bloqueada já na inicialização da Activity.
        # O alarme pode ter aberto o app por Full Screen Intent com o aparelho bloqueado.
        self.ajustar_tela_bloqueada()
        self.solicitar_permissao_notificacao()
        self.verificar_permissao_tela_cheia()
        self._agendar_atualizacao_painel()

    def _agendar_atualizacao_painel(self):
        # Mantém somente um evento ativo; evita duplicação ao voltar do segundo plano.
        evento = getattr(self, "_evento_painel", None)
        if evento is not None:
            evento.cancel()
        self._evento_painel = Clock.schedule_interval(
            self.atualizar_painel_avisos, 1
        )

    def on_pause(self):
        # O Android pode suspender e recriar a superfície gráfica do Kivy.
        # Pausa o redesenho periódico enquanto o app estiver em segundo plano.
        evento = getattr(self, "_evento_painel", None)
        if evento is not None:
            evento.cancel()
            self._evento_painel = None
        return True

    def _restaurar_interface(self, *args):
        try:
            Window.clearcolor = (0.04, 0.07, 0.12, 1)
            if getattr(self, "tela", None) is None:
                return
            # Garante que a raiz continue ligada à janela após o retorno.
            if self.root is not self.tela:
                self.root = self.tela
            if not self.tela.children:
                self.mostrar_inicio()
            self.tela.do_layout()
            self.tela.canvas.ask_update()
            Window.canvas.ask_update()
            Clock.schedule_once(
                lambda dt: self.atualizar_painel_avisos(), 0
            )
            Clock.schedule_once(
                lambda dt: self.tela.do_layout(), 0.15
            )
        except Exception as erro:
            print("Erro ao restaurar a interface:", erro)

    def solicitar_permissao_notificacao(self):
        try:
            from kivy.utils import platform
            if platform != "android":
                return
            from jnius import autoclass
            versao = autoclass("android.os.Build$VERSION").SDK_INT
            if versao >= 33:
                from android.permissions import request_permissions, Permission
                def resultado_permissao(permissoes, resultados):
                    # O serviço de áudio também pode funcionar sem a permissão
                    # de exibição; nesse caso o Android pode ocultar a notificação.
                    iniciar_servico_alarme()
                request_permissions([Permission.POST_NOTIFICATIONS], resultado_permissao)
            else:
                iniciar_servico_alarme()
        except Exception as erro:
            print("Permissão de notificação:", erro)
            iniciar_servico_alarme()

    def verificar_permissao_tela_cheia(self):
        """Solicita ao usuário a permissão especial de tela cheia no Android 14+."""
        try:
            from kivy.utils import platform
            if platform != "android":
                return
            from jnius import autoclass
            versao = autoclass("android.os.Build$VERSION").SDK_INT
            if versao < 34:
                return
            atividade = autoclass("org.kivy.android.PythonActivity").mActivity
            contexto = atividade.getApplicationContext()
            gerenciador = contexto.getSystemService(
                autoclass("android.content.Context").NOTIFICATION_SERVICE
            )
            if not gerenciador.canUseFullScreenIntent():
                Intent = autoclass("android.content.Intent")
                Uri = autoclass("android.net.Uri")
                Settings = autoclass("android.provider.Settings")
                intent = Intent(Settings.ACTION_MANAGE_APP_USE_FULL_SCREEN_INTENT)
                intent.setData(Uri.parse("package:" + contexto.getPackageName()))
                atividade.startActivity(intent)
        except Exception as erro:
            print("Permissão de alarme em tela cheia:", erro)

    def ajustar_tela_bloqueada(self):
        """Permite que a tela do alarme apareça sobre a tela de bloqueio."""
        try:
            from kivy.utils import platform
            if platform != "android":
                return
            conexao = conectar()
            cursor = conexao.cursor()
            cursor.execute("SELECT 1 FROM compromissos WHERE alarme_ativo=1 LIMIT 1")
            alarme_ativo = cursor.fetchone() is not None
            conexao.close()

            from jnius import autoclass
            atividade = autoclass("org.kivy.android.PythonActivity").mActivity
            janela = atividade.getWindow()
            FLAG_SHOW_WHEN_LOCKED = 0x00080000
            FLAG_TURN_SCREEN_ON = 0x00200000
            FLAG_KEEP_SCREEN_ON = 0x00000080
            flags = FLAG_SHOW_WHEN_LOCKED | FLAG_TURN_SCREEN_ON | FLAG_KEEP_SCREEN_ON
            if alarme_ativo:
                if autoclass("android.os.Build$VERSION").SDK_INT >= 27:
                    atividade.setShowWhenLocked(True)
                    atividade.setTurnScreenOn(True)
                janela.addFlags(flags)
            else:
                if autoclass("android.os.Build$VERSION").SDK_INT >= 27:
                    atividade.setShowWhenLocked(False)
                    atividade.setTurnScreenOn(False)
                janela.clearFlags(flags)
        except Exception as erro:
            print("Não foi possível configurar a tela do alarme:", erro)

    def on_resume(self):
        # Os botões da notificação reabrem o app com a ação solicitada.
        try:
            from kivy.utils import platform
            if platform == "android":
                from jnius import autoclass
                atividade = autoclass("org.kivy.android.PythonActivity").mActivity
                intent = atividade.getIntent()
                acao = intent.getStringExtra("alarme_acao")
                identificador = intent.getIntExtra("alarme_id", -1)
                if acao and identificador > 0:
                    conexao = conectar()
                    cursor = conexao.cursor()
                    if acao == "parar":
                        avancar_recorrencia(cursor, identificador)
                    elif acao in ("adiar5", "adiar10"):
                        minutos = 5 if acao == "adiar5" else 10
                        adiar_compromisso(cursor, identificador, minutos)
                    conexao.commit()
                    conexao.close()
                    intent.removeExtra("alarme_acao")
                    intent.removeExtra("alarme_id")
        except Exception as erro:
            print("Erro ao processar ação do alarme:", erro)

        self.ajustar_tela_bloqueada()
        # Aguarda o Android disponibilizar novamente a superfície gráfica.
        Clock.schedule_once(self._restaurar_interface, 0.25)
        self._agendar_atualizacao_painel()
        return True

    def minimizar_aplicativo(self, *args):
        """Restaura a janela ao tamanho reduzido."""
        try:
            Window.restore()
            Window.size = (dp(420), dp(760))
        except Exception as erro:
            print("Não foi possível restaurar o tamanho da janela:", erro)

    def limpar(self):
        self.tela.clear_widgets()
        # Barra superior fixa com reduzir tela e relógio no canto direito.
        barra_superior = BoxLayout(
            orientation="horizontal", spacing=dp(8),
            size_hint_y=None, height=dp(44)
        )
        reduzir = self.botao(
            "↙  REDUZIR TELA",
            self.minimizar_aplicativo,
            (0.22, 0.28, 0.38, 1)
        )
        reduzir.size_hint_x = None
        reduzir.width = dp(150)
        reduzir.height = dp(44)
        barra_superior.add_widget(reduzir)

        self.relogio_label = Label(
            text="",
            color=(0.78, 0.86, 0.98, 1),
            font_size=sp(12),
            halign="right",
            valign="middle",
            size_hint_x=1
        )
        self.relogio_label.bind(
            size=lambda widget, valor: setattr(widget, "text_size", valor)
        )
        barra_superior.add_widget(self.relogio_label)
        self.tela.add_widget(barra_superior)
        self.atualizar_relogio()

    def atualizar_relogio(self, *args):
        relogio = getattr(self, "relogio_label", None)
        if relogio is not None:
            agora = datetime.now()
            relogio.text = agora.strftime("%d/%m/%Y\n%H:%M:%S")

    def titulo(self, texto, tamanho=24):
        return Label(
            text=texto,
            font_size=sp(tamanho),
            bold=True,
            color=(0.95, 0.97, 1, 1),
            size_hint_y=None,
            height=dp(55)
        )

    def botao(self, texto, funcao, cor=(0.10, 0.35, 0.85, 1)):
        btn = Button(
            text=texto,
            font_size=sp(16),
            bold=True,
            color=(1, 1, 1, 1),
            background_normal="",
            background_color=cor,
            size_hint_y=None,
            height=dp(55)
        )
        btn.bind(on_release=funcao)
        return btn

    def campo(self, dica):
        return TextInput(
            hint_text=dica,
            multiline=False,
            font_size=sp(16),
            foreground_color=(1, 1, 1, 1),
            hint_text_color=(0.60, 0.65, 0.72, 1),
            background_normal="",
            background_active="",
            background_color=(0.12, 0.17, 0.24, 1),
            padding=[dp(12), dp(15)],
            size_hint_y=None,
            height=dp(52)
        )

    def mostrar_inicio(self, *args):
        self.limpar()

        # Espaço superior para posicionar o título um pouco mais abaixo.
        self.tela.add_widget(Label(text="", size_hint_y=None, height=dp(24)))

        subtitulo = Label(
            text="Organize seus compromissos",
            color=(0.65, 0.72, 0.82, 1),
            font_size=sp(14),
            size_hint_y=None,
            height=dp(30)
        )
        self.tela.add_widget(subtitulo)

        self.tela.add_widget(self.titulo("Minha Agenda", 25))

        self._fase_pisca = False
        self.painel_avisos = BoxLayout(
            orientation="vertical", spacing=dp(5), padding=dp(8),
            size_hint_y=None, height=dp(235)
        )
        with self.painel_avisos.canvas.before:
            self._painel_cor = Color(0, 0, 0, 0)
            self._painel_fundo = RoundedRectangle(
                pos=self.painel_avisos.pos,
                size=self.painel_avisos.size,
                radius=[dp(12)]
            )
        self.painel_avisos.bind(
            pos=lambda widget, valor: setattr(self._painel_fundo, "pos", valor),
            size=lambda widget, valor: setattr(self._painel_fundo, "size", valor)
        )
        self.tela.add_widget(self.painel_avisos)
        self.atualizar_painel_avisos()

        self.tela.add_widget(
            self.botao("+  NOVO COMPROMISSO", self.mostrar_cadastro)
        )

        self.tela.add_widget(
            self.botao("CONSULTAR COMPROMISSOS",
                       self.mostrar_consulta,
                       (0.16, 0.22, 0.32, 1))
        )

        self.tela.add_widget(
            self.botao("MÚSICAS DO ALARME",
                       self.mostrar_musicas,
                       (0.16, 0.22, 0.32, 1))
        )
        self.tela.add_widget(
            self.botao("CALCULADORA", self.mostrar_calculadora,
                       (0.12, 0.38, 0.48, 1))
        )

        self.tela.add_widget(Label())

        self.tela.add_widget(
            Label(
                text="MINHA AGENDA  •  ANDROID",
                color=(0.40, 0.48, 0.60, 1),
                font_size=sp(11),
                size_hint_y=None,
                height=dp(30)
            )
        )

    def atualizar_painel_avisos(self, *args):
        # O relógio continua atualizando em qualquer tela do aplicativo.
        self.atualizar_relogio()
        painel = getattr(self, "painel_avisos", None)
        painel_visivel = painel is not None and painel.parent is not None
        if painel_visivel:
            painel.clear_widgets()
        self._fase_pisca = not getattr(self, "_fase_pisca", False)
        try:
            conexao = conectar()
            cursor = conexao.cursor()
            agora = datetime.now().strftime("%Y-%m-%d %H:%M")

            # A própria interface ativa o aviso quando chega sua data/hora.
            # Assim o pisca-pisca não depende do serviço Android em segundo plano.
            cursor.execute("""
                UPDATE compromissos
                SET avisado=1, alarme_ativo=1
                WHERE aviso <= ? AND avisado=0
            """, (agora,))
            conexao.commit()
            cursor.execute("""
                SELECT id, data, horario, descricao
                FROM compromissos
                WHERE (data || ' ' || horario) <= ? AND confirmado=0
                ORDER BY data, horario
                LIMIT 2
            """, (agora,))
            em_andamento = cursor.fetchall()
            cursor.execute("""
                SELECT id, data, horario, descricao, aviso, alarme_ativo
                FROM compromissos
                WHERE (avisado=0 OR alarme_ativo=1)
                ORDER BY CASE WHEN alarme_ativo=1 THEN 0 ELSE 1 END, aviso
                LIMIT 4
            """)
            registros = cursor.fetchall()
            conexao.close()

            # O destaque vermelho depende exclusivamente do aviso disparado,
            # nunca do horário de início do compromisso.
            ativos = [r for r in registros if r[5] == 1]

            # Pisca o fundo de toda a janela somente enquanto um aviso estiver ativo.
            if ativos:
                Window.clearcolor = (
                    (0.62, 0.015, 0.025, 1) if self._fase_pisca
                    else (0.04, 0.07, 0.12, 1)
                )
                if hasattr(self, "_painel_cor"):
                    intensidade = 0.58 if self._fase_pisca else 0.18
                    self._painel_cor.rgba = (0.95, 0.01, 0.02, intensidade)
            else:
                Window.clearcolor = (0.04, 0.07, 0.12, 1)
                if hasattr(self, "_painel_cor"):
                    self._painel_cor.rgba = (0, 0, 0, 0)

            # Em telas secundárias, mantém o alerta visual global sem redesenhar painel inexistente.
            if not painel_visivel:
                return

            for ident, data, horario, descricao in em_andamento:
                painel.add_widget(Label(
                    text="● COMPROMISSO EM ANDAMENTO: " + descricao,
                    color=(0.75, 0.84, 1, 1), bold=True, font_size=sp(14),
                    size_hint_y=None, height=dp(30)
                ))
                painel.add_widget(self.botao(
                    "CONFIRMAR",
                    lambda btn, i=ident: self.confirmar_compromisso(i),
                    (0.12, 0.48, 0.27, 1)
                ))

            if ativos:
                for ident, data, horario, descricao, aviso, ativo in ativos:
                    painel.add_widget(Label(
                        text=f"🔔 ALARME ATIVO: {descricao}",
                        color=(1, 0.75, 0.35, 1), font_size=sp(14),
                        size_hint_y=None, height=dp(28)
                    ))
                    botoes = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(5))
                    botoes.add_widget(self.botao("PARAR", lambda btn, i=ident: self.acao_alarme_tela(i, "parar"), (0.65, 0.16, 0.20, 1)))
                    botoes.add_widget(self.botao("ADIAR 5 MIN", lambda btn, i=ident: self.acao_alarme_tela(i, "adiar5"), (0.16, 0.35, 0.60, 1)))
                    botoes.add_widget(self.botao("ADIAR 10 MIN", lambda btn, i=ident: self.acao_alarme_tela(i, "adiar10"), (0.16, 0.35, 0.60, 1)))
                    painel.add_widget(botoes)
            else:
                painel.add_widget(Label(
                    text="PRÓXIMOS AVISOS",
                    color=(0.65, 0.82, 1, 1), bold=True,
                    font_size=sp(14), size_hint_y=None, height=dp(26)
                ))
                pendentes = [r for r in registros if r[5] == 0]
                if not pendentes:
                    painel.add_widget(Label(
                        text="Nenhum aviso pendente.",
                        color=(0.75, 0.80, 0.88, 1), font_size=sp(13)
                    ))
                for ident, data, horario, descricao, aviso, ativo in pendentes[:3]:
                    painel.add_widget(Label(
                        text=f"{aviso}  •  {descricao}",
                        color=(0.90, 0.94, 1, 1), font_size=sp(12),
                        size_hint_y=None, height=dp(25)
                    ))
        except Exception as erro:
            painel.add_widget(Label(
                text="Não foi possível carregar os avisos.",
                color=(1, 0.5, 0.5, 1), font_size=sp(12)
            ))
            print("Erro no painel de avisos:", erro)

    def confirmar_compromisso(self, identificador):
        conexao = conectar()
        cursor = conexao.cursor()
        if not avancar_recorrencia(cursor, identificador):
            cursor.execute("UPDATE compromissos SET confirmado=1 WHERE id=?", (identificador,))
        conexao.commit()
        conexao.close()
        self.atualizar_painel_avisos()
        self.mensagem("Compromisso confirmado com sucesso.")

    def acao_alarme_tela(self, identificador, acao):
        conexao = conectar()
        cursor = conexao.cursor()
        if acao == "parar":
            avancar_recorrencia(cursor, identificador)
        else:
            minutos = 5 if acao == "adiar5" else 10
            adiar_compromisso(cursor, identificador, minutos)
        conexao.commit()
        conexao.close()
        self.atualizar_painel_avisos()
        self.mensagem("Alarme parado." if acao == "parar" else f"Alarme adiado por {minutos} minutos.")

    def mostrar_cadastro(self, *args):
        self.limpar()
        self.tela.add_widget(self.titulo("NOVO COMPROMISSO"))

        self.descricao = self.campo("Descrição do compromisso")
        self.data = self.campo("Data da atividade: DD/MM/AAAA")
        self.horario = self.campo("Horário da atividade: HH:MM")
        self.aviso = self.campo("Aviso: DD/MM/AAAA HH:MM")
        for campo in (self.descricao, self.data, self.horario, self.aviso):
            self.tela.add_widget(campo)
        agora = datetime.now()
        self.data.text = agora.strftime("%d/%m/%Y")
        self.horario.text = agora.strftime("%H:%M")
        self.aviso.text = agora.strftime("%d/%m/%Y %H:%M")
        self.tela.add_widget(self.botao(
            "CALENDÁRIO: DATA E HORA DA ATIVIDADE",
            lambda btn: self.abrir_calendario("atividade"),
            (0.16, 0.32, 0.52, 1)))
        self.tela.add_widget(self.botao(
            "CALENDÁRIO: DATA E HORA DO AVISO",
            lambda btn: self.abrir_calendario("aviso"),
            (0.16, 0.32, 0.52, 1)))
        self.repeticao_atual = "nenhuma"
        self.intervalo_repeticao = self.campo("Intervalo em dias (somente personalizado)")
        self.tela.add_widget(self.botao("REPETIÇÃO: NÃO REPETIR", self.escolher_repeticao, (0.16, 0.22, 0.32, 1)))
        self.tela.add_widget(self.intervalo_repeticao)
        self.som_atual = ""
        sons = listar_sons()

        if sons:
            self.som_atual = sons[0]
            self.tela.add_widget(
                self.botao(
                    "SOM: " + self.som_atual,
                    self.escolher_som,
                    (0.16, 0.22, 0.32, 1)
                )
            )
        else:
            self.tela.add_widget(
                Label(
                    text="Nenhuma música encontrada na pasta sons",
                    color=(1, 0.7, 0.4, 1),
                    size_hint_y=None,
                    height=dp(40)
                )
            )

        self.tela.add_widget(
            self.botao("SALVAR COMPROMISSO", self.salvar)
        )
        self.tela.add_widget(
            self.botao("VOLTAR", self.mostrar_inicio,
                       (0.30, 0.34, 0.42, 1))
        )


    def abrir_calendario(self, tipo):
        agora = datetime.now()
        try:
            if tipo == "atividade":
                inicial = datetime.strptime(self.data.text.strip() + " " + self.horario.text.strip(), "%d/%m/%Y %H:%M")
            else:
                inicial = datetime.strptime(self.aviso.text.strip(), "%d/%m/%Y %H:%M")
        except ValueError:
            inicial = agora
        estado = {"ano": inicial.year, "mes": inicial.month, "dia": inicial.day}
        conteudo = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(8))
        topo = BoxLayout(size_hint_y=None, height=dp(45), spacing=dp(5))
        titulo_mes = Label(color=(1, 1, 1, 1), bold=True)
        grade = GridLayout(cols=7, spacing=dp(3))
        horario = self.campo("Hora (HH:MM)")
        horario.text = inicial.strftime("%H:%M")

        def selecionar_dia(dia):
            estado["dia"] = dia
            desenhar()

        def desenhar(*args):
            grade.clear_widgets()
            titulo_mes.text = "{} {}".format(calendar.month_name[estado["mes"]], estado["ano"])
            for nome in ("D", "S", "T", "Q", "Q", "S", "S"):
                grade.add_widget(Label(text=nome, color=(0.65, 0.78, 1, 1)))
            for semana in calendar.Calendar(firstweekday=6).monthdayscalendar(estado["ano"], estado["mes"]):
                for dia in semana:
                    if dia == 0:
                        grade.add_widget(Label(text=""))
                    else:
                        cor = (0.12, 0.42, 0.78, 1) if dia == estado["dia"] else (0.16, 0.22, 0.32, 1)
                        b = Button(text=str(dia), background_normal="", background_color=cor)
                        b.bind(on_release=lambda inst, d=dia: selecionar_dia(d))
                        grade.add_widget(b)

        def mudar_mes(delta):
            mes = estado["mes"] + delta
            ano = estado["ano"]
            if mes < 1:
                mes, ano = 12, ano - 1
            elif mes > 12:
                mes, ano = 1, ano + 1
            estado["mes"], estado["ano"] = mes, ano
            estado["dia"] = min(estado["dia"], calendar.monthrange(ano, mes)[1])
            desenhar()

        anterior = Button(text="‹", size_hint_x=None, width=dp(48))
        proximo = Button(text="›", size_hint_x=None, width=dp(48))
        anterior.bind(on_release=lambda *a: mudar_mes(-1))
        proximo.bind(on_release=lambda *a: mudar_mes(1))
        topo.add_widget(anterior)
        topo.add_widget(titulo_mes)
        topo.add_widget(proximo)
        conteudo.add_widget(topo)
        conteudo.add_widget(grade)
        conteudo.add_widget(horario)
        popup = Popup(title="Data e hora da atividade" if tipo == "atividade" else "Data e hora do aviso", content=conteudo, size_hint=(0.94, 0.82))
        botoes = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))

        def confirmar(*args):
            try:
                hora = datetime.strptime(horario.text.strip(), "%H:%M").strftime("%H:%M")
                data = datetime(estado["ano"], estado["mes"], estado["dia"]).strftime("%d/%m/%Y")
                if tipo == "atividade":
                    self.data.text = data
                    self.horario.text = hora
                else:
                    self.aviso.text = data + " " + hora
                popup.dismiss()
            except ValueError:
                self.mensagem("Informe um horário válido no formato HH:MM.")

        cancelar = Button(text="CANCELAR")
        ok = Button(text="CONFIRMAR", background_normal="", background_color=(0.10, 0.45, 0.28, 1))
        cancelar.bind(on_release=popup.dismiss)
        ok.bind(on_release=confirmar)
        botoes.add_widget(cancelar)
        botoes.add_widget(ok)
        conteudo.add_widget(botoes)
        desenhar()
        popup.open()

    def mostrar_calculadora(self, *args):
        conteudo = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(10))
        expressao = self.campo("Ex.: (125 + 35) / 4")
        resultado = Label(text="Resultado: ", color=(1, 1, 1, 1), size_hint_y=None, height=dp(45))
        conteudo.add_widget(expressao)
        conteudo.add_widget(resultado)
        grade = GridLayout(cols=4, spacing=dp(5))
        teclas = ["7", "8", "9", "/", "4", "5", "6", "*", "1", "2", "3", "-", "0", ".", "(", ")", "C", "⌫", "+", "="]
        popup = Popup(title="Calculadora", content=conteudo, size_hint=(0.92, 0.72))

        def calcular(*args):
            try:
                arvore = ast.parse(expressao.text, mode="eval")
                permitidos = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow, ast.UAdd, ast.USub)
                if any(not isinstance(no, permitidos) for no in ast.walk(arvore)):
                    raise ValueError()
                valor = eval(compile(arvore, "<calculadora>", "eval"), {"__builtins__": {}}, {})
                if not isinstance(valor, (int, float)) or abs(valor) > 1e100:
                    raise ValueError()
                resultado.text = "Resultado: " + str(valor)
                expressao.text = str(valor)
            except Exception:
                resultado.text = "Confira a expressão."

        def tecla(valor):
            if valor == "=":
                calcular()
            elif valor == "C":
                expressao.text = ""
                resultado.text = "Resultado: "
            elif valor == "⌫":
                expressao.text = expressao.text[:-1]
            else:
                expressao.text += valor

        for valor in teclas:
            b = Button(text=valor, size_hint_y=None, height=dp(48))
            b.bind(on_release=lambda inst, v=valor: tecla(v))
            grade.add_widget(b)
        conteudo.add_widget(grade)
        fechar = Button(text="FECHAR", size_hint_y=None, height=dp(46))
        fechar.bind(on_release=popup.dismiss)
        conteudo.add_widget(fechar)
        popup.open()

    def escolher_repeticao(self, *args):
        opcoes = [("Não repetir", "nenhuma"), ("Diariamente", "diaria"),
                  ("Semanalmente", "semanal"), ("Mensalmente", "mensal"),
                  ("Anualmente", "anual"), ("A cada quantidade de dias", "personalizada")]
        conteudo = BoxLayout(orientation="vertical", spacing=dp(5), padding=dp(8))
        popup = Popup(title="Repetição do compromisso", content=conteudo, size_hint=(0.9, 0.75))
        for rotulo, valor in opcoes:
            btn = Button(text=rotulo, size_hint_y=None, height=dp(48))
            def selecionar(instancia, v=valor, nome=rotulo):
                self.repeticao_atual = v
                popup.dismiss()
                for widget in self.tela.children:
                    if isinstance(widget, Button) and widget.text.startswith("REPETIÇÃO:"):
                        widget.text = "REPETIÇÃO: " + nome.upper()
                        break
            btn.bind(on_release=selecionar)
            conteudo.add_widget(btn)
        popup.open()

    def escolher_som(self, *args):
        sons = listar_sons()

        if not sons:
            self.mensagem("Não há músicas na pasta sons.")
            return

        conteudo = BoxLayout(
            orientation="vertical",
            spacing=dp(8),
            padding=dp(10)
        )

        popup = Popup(
            title="Escolher música",
            content=conteudo,
            size_hint=(0.9, 0.7)
        )

        for som in sons:
            btn = Button(
                text=som,
                size_hint_y=None,
                height=dp(48)
            )

            def selecionar(instancia, nome=som):
                self.som_atual = nome
                popup.dismiss()
                self.mostrar_cadastro()

            btn.bind(on_release=selecionar)
            conteudo.add_widget(btn)

        popup.open()

    def salvar(self, *args):
        descricao = self.descricao.text.strip()
        data = self.data.text.strip()
        horario = self.horario.text.strip()
        aviso = self.aviso.text.strip()

        try:
            data_iso = datetime.strptime(data, "%d/%m/%Y").strftime("%Y-%m-%d")
            datetime.strptime(horario, "%H:%M")
            aviso_dt = datetime.strptime(aviso, "%d/%m/%Y %H:%M")
            compromisso_dt = datetime.strptime(data_iso + " " + horario, "%Y-%m-%d %H:%M")
            if aviso_dt > compromisso_dt:
                raise ValueError("O aviso não pode ser posterior ao compromisso.")
            if not descricao:
                raise ValueError("Informe a descrição.")
            intervalo = 0
            if self.repeticao_atual == "personalizada":
                intervalo = int(self.intervalo_repeticao.text.strip())
                if intervalo < 1:
                    raise ValueError("Informe um intervalo de dias maior que zero.")
            aviso_iso = aviso_dt.strftime("%Y-%m-%d %H:%M")
            conexao = conectar()
            cursor = conexao.cursor()
            cursor.execute("""INSERT INTO compromissos
                (data, horario, descricao, aviso, avisado, som, alarme_ativo, repeticao, intervalo_dias)
                VALUES (?, ?, ?, ?, 0, ?, 0, ?, ?)""",
                (data_iso, horario, descricao, aviso_iso, self.som_atual, self.repeticao_atual, intervalo))

            conexao.commit()
            conexao.close()

            self.mensagem("Compromisso salvo com sucesso!")
            self.mostrar_inicio()

        except ValueError as erro:
            self.mensagem("Confira os dados.\n" + str(erro))
        except Exception as erro:
            self.mensagem("Erro ao salvar:\n" + str(erro))

    def mostrar_consulta(self, *args):
        self.limpar()
        self.tela.add_widget(self.titulo("COMPROMISSOS"))

        rolagem = ScrollView()
        lista = GridLayout(
            cols=1,
            spacing=dp(10),
            size_hint_y=None
        )
        lista.bind(minimum_height=lista.setter("height"))

        try:
            conexao = conectar()
            cursor = conexao.cursor()
            cursor.execute("""
                SELECT id, data, horario, descricao, aviso
                FROM compromissos
                ORDER BY data, horario
            """)
            registros = cursor.fetchall()
            conexao.close()

            if not registros:
                lista.add_widget(Label(
                    text="Nenhum compromisso cadastrado.",
                    size_hint_y=None,
                    height=dp(60),
                    color=(1, 1, 1, 1)
                ))

            for registro in registros:
                identificador, data, horario, descricao, aviso = registro

                data_br = datetime.strptime(data, "%Y-%m-%d").strftime("%d/%m/%Y")
                aviso_br = datetime.strptime(aviso, "%Y-%m-%d %H:%M").strftime("%d/%m/%Y %H:%M")
                texto = (
                    f"{descricao}\n"
                    f"Data: {data_br}  Horário: {horario}\n"
                    f"Aviso: {aviso_br}\n"
                    f"ID: {identificador}"
                )

                lista.add_widget(Label(
                    text=texto,
                    size_hint_y=None,
                    height=dp(105),
                    color=(0.90, 0.94, 1, 1),
                    font_size=sp(14),
                    halign="left",
                    valign="middle"
                ))

                lista.add_widget(
                    self.botao(
                        f"EXCLUIR ID {identificador}",
                        lambda btn, i=identificador: self.excluir(i),
                        (0.60, 0.16, 0.20, 1)
                    )
                )

        except Exception as erro:
            lista.add_widget(Label(
                text="Erro: " + str(erro),
                color=(1, 0.5, 0.5, 1)
            ))

        rolagem.add_widget(lista)
        self.tela.add_widget(rolagem)

        self.tela.add_widget(
            self.botao("VOLTAR", self.mostrar_inicio,
                       (0.30, 0.34, 0.42, 1))
        )

    def excluir(self, identificador):
        conexao = conectar()
        cursor = conexao.cursor()
        cursor.execute(
            "DELETE FROM compromissos WHERE id = ?",
            (identificador,)
        )
        conexao.commit()
        conexao.close()

        self.mostrar_consulta()

    def mostrar_musicas(self, *args):
        self.limpar()
        self.tela.add_widget(self.titulo("MÚSICAS"))

        sons = listar_sons()

        if sons:
            for som in sons:
                self.tela.add_widget(
                    Label(
                        text="♫  " + som,
                        color=(0.9, 0.94, 1, 1),
                        size_hint_y=None,
                        height=dp(45)
                    )
                )
        else:
            self.tela.add_widget(
                Label(
                    text="Nenhuma música encontrada.",
                    color=(1, 1, 1, 1)
                )
            )

        self.tela.add_widget(
            self.botao("VOLTAR", self.mostrar_inicio,
                       (0.30, 0.34, 0.42, 1))
        )

    def mensagem(self, texto):
        Popup(
            title="Minha Agenda",
            content=Label(text=texto),
            size_hint=(0.85, 0.35)
        ).open()


if __name__ == "__main__":
    MinhaAgenda().run()
