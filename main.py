
import os
import shutil
import sqlite3
from datetime import datetime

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
        nome = "br.com.minhaagenda.minhaagenda.ServiceAlarmService"
        servico = autoclass(nome)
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
        cursor.execute(
            "ALTER TABLE compromissos ADD COLUMN alarme_ativo INTEGER DEFAULT 1"
        )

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

        self.solicitar_permissao_notificacao()
        Clock.schedule_interval(self.atualizar_painel_avisos, 1)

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
                        cursor.execute("UPDATE compromissos SET alarme_ativo=0, avisado=1 WHERE id=?", (identificador,))
                    elif acao in ("adiar5", "adiar10"):
                        from datetime import timedelta
                        minutos = 5 if acao == "adiar5" else 10
                        novo_aviso = datetime.now() + timedelta(minutes=minutos)
                        cursor.execute("UPDATE compromissos SET aviso=?, avisado=0, alarme_ativo=0 WHERE id=?", (novo_aviso.strftime("%Y-%m-%d %H:%M"), identificador))
                    conexao.commit()
                    conexao.close()
                    intent.removeExtra("alarme_acao")
                    intent.removeExtra("alarme_id")
        except Exception as erro:
            print("Erro ao processar ação do alarme:", erro)
        return True

    def limpar(self):
        self.tela.clear_widgets()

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
        painel = getattr(self, "painel_avisos", None)
        if painel is None or painel.parent is None:
            return
        painel.clear_widgets()
        self._fase_pisca = not getattr(self, "_fase_pisca", False)
        try:
            conexao = conectar()
            cursor = conexao.cursor()
            agora = datetime.now().strftime("%Y-%m-%d %H:%M")
            cursor.execute("""
                SELECT id, data, horario, descricao
                FROM compromissos
                WHERE (data || ' ' || horario) <= ? AND confirmado=0
                ORDER BY data, horario
                LIMIT 2
            """, (agora,))
            em_andamento = cursor.fetchall()
            if em_andamento:
                intensidade = 0.30 if self._fase_pisca else 0.16
                self._painel_cor.rgba = (0.72, 0.02, 0.04, intensidade)
            else:
                self._painel_cor.rgba = (0, 0, 0, 0)

            cursor.execute("""
                SELECT id, data, horario, descricao, aviso, alarme_ativo
                FROM compromissos
                WHERE (avisado=0 OR alarme_ativo=1)
                ORDER BY CASE WHEN alarme_ativo=1 THEN 0 ELSE 1 END, aviso
                LIMIT 4
            """)
            registros = cursor.fetchall()
            conexao.close()

            for ident, data, horario, descricao in em_andamento:
                cor = (1, 0.12, 0.12, 1) if self._fase_pisca else (0.48, 0.03, 0.05, 1)
                painel.add_widget(Label(
                    text="● COMPROMISSO EM ANDAMENTO: " + descricao,
                    color=cor, bold=True, font_size=sp(14),
                    size_hint_y=None, height=dp(30)
                ))
                painel.add_widget(self.botao(
                    "CONFIRMAR",
                    lambda btn, i=ident: self.confirmar_compromisso(i),
                    (0.12, 0.48, 0.27, 1)
                ))

            ativos = [r for r in registros if r[5] == 1]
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
        cursor.execute("UPDATE compromissos SET confirmado=1 WHERE id=?", (identificador,))
        conexao.commit()
        conexao.close()
        self.atualizar_painel_avisos()
        self.mensagem("Compromisso confirmado com sucesso.")

    def acao_alarme_tela(self, identificador, acao):
        conexao = conectar()
        cursor = conexao.cursor()
        if acao == "parar":
            cursor.execute(
                "UPDATE compromissos SET alarme_ativo=0, avisado=1 WHERE id=?",
                (identificador,)
            )
        else:
            from datetime import timedelta
            minutos = 5 if acao == "adiar5" else 10
            novo_aviso = datetime.now() + timedelta(minutes=minutos)
            cursor.execute(
                "UPDATE compromissos SET aviso=?, avisado=0, alarme_ativo=0 WHERE id=?",
                (novo_aviso.strftime("%Y-%m-%d %H:%M"), identificador)
            )
        conexao.commit()
        conexao.close()
        self.atualizar_painel_avisos()
        self.mensagem("Alarme parado." if acao == "parar" else f"Alarme adiado por {minutos} minutos.")

    def mostrar_cadastro(self, *args):
        self.limpar()
        self.tela.add_widget(self.titulo("NOVO COMPROMISSO"))

        self.descricao = self.campo("Descrição do compromisso")
        self.data = self.campo("Data: AAAA-MM-DD")
        self.horario = self.campo("Horário: HH:MM")
        self.aviso = self.campo("Aviso: AAAA-MM-DD HH:MM")

        for campo in (
            self.descricao, self.data,
            self.horario, self.aviso
        ):
            self.tela.add_widget(campo)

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
            datetime.strptime(data, "%Y-%m-%d")
            datetime.strptime(horario, "%H:%M")
            datetime.strptime(aviso, "%Y-%m-%d %H:%M")

            if not descricao:
                raise ValueError("Informe a descrição.")

            conexao = conectar()
            cursor = conexao.cursor()

            cursor.execute("""
                INSERT INTO compromissos
                (data, horario, descricao, aviso, avisado, som, alarme_ativo)
                VALUES (?, ?, ?, ?, 0, ?, 0)
            """, (data, horario, descricao, aviso, self.som_atual))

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

                texto = (
                    f"{descricao}\n"
                    f"Data: {data}  Horário: {horario}\n"
                    f"Aviso: {aviso}\n"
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
