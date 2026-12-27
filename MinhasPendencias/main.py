# -*- coding: utf-8 -*-
from datetime import datetime
import os
import sqlite3
from urllib.parse import quote

from kivy.app import App
from kivy.metrics import dp
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.utils import get_color_from_hex

RED = get_color_from_hex("#B71C1C")
DARK_RED = get_color_from_hex("#8E0000")
LIGHT = get_color_from_hex("#FFF5F5")
TEXT = get_color_from_hex("#242424")
MUTED = get_color_from_hex("#666666")
GREEN = get_color_from_hex("#247A42")
GESTOR_EMAIL = "william.prado.s8d@sa.denso.com"


class MinhasPendenciasApp(App):
    title = "Minhas Pendências"

    def build(self):
        Window.clearcolor = LIGHT
        self.db_path = os.path.join(self.user_data_dir, "minhas_pendencias.db")
        self._init_db()
        self.current_view = "abertas"

        self.root_box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(10))
        header = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(82),
                           padding=[dp(12), dp(8)], spacing=dp(3))
        header.canvas.before.clear()
        from kivy.graphics import Color, Rectangle
        with header.canvas.before:
            Color(*RED)
            self.header_rect = Rectangle(pos=header.pos, size=header.size)
        header.bind(pos=lambda w, p: setattr(self.header_rect, "pos", p),
                    size=lambda w, s: setattr(self.header_rect, "size", s))
        header.add_widget(Label(text="[b]MINHAS PENDÊNCIAS[/b]", markup=True,
                                color=(1, 1, 1, 1), font_size="22sp",
                                halign="left", valign="middle"))
        header.add_widget(Label(text="Manutenção UOM Denso | Segurança em Primeiro lugar",
                                color=(1, 1, 1, .95), font_size="13sp",
                                halign="left", valign="middle"))
        self.root_box.add_widget(header)

        self.content = BoxLayout(orientation="vertical", spacing=dp(8))
        self.root_box.add_widget(self.content)
        self.show_form()
        return self.root_box

    def _connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._connect() as con:
            con.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    machine TEXT NOT NULL,
                    task_date TEXT NOT NULL,
                    task_time TEXT NOT NULL,
                    activity TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'aberta',
                    pending TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    completed_at TEXT DEFAULT ''
                )
            """)
            columns = {r[1] for r in con.execute("PRAGMA table_info(tasks)").fetchall()}
            additions = {
                "start_date": "TEXT DEFAULT ''", "start_time": "TEXT DEFAULT ''",
                "maint1_id": "TEXT DEFAULT ''", "maint1_name": "TEXT DEFAULT ''",
                "maint2_id": "TEXT DEFAULT ''", "maint2_name": "TEXT DEFAULT ''",
                "maint3_id": "TEXT DEFAULT ''", "maint3_name": "TEXT DEFAULT ''",
                "parts": "TEXT DEFAULT ''"
            }
            for name, definition in additions.items():
                if name not in columns:
                    con.execute("ALTER TABLE tasks ADD COLUMN %s %s" % (name, definition))

    def _label(self, value, size=dp(24), color=TEXT, font="15sp", bold=False):
        return Label(text=value, size_hint_y=None, height=size, color=color,
                     font_size=font, bold=bold, halign="left", valign="middle")

    def _button(self, text, callback, color=RED, height=dp(46)):
        btn = Button(text=text, size_hint_y=None, height=height,
                     background_normal="", background_down="",
                     background_color=color, color=(1, 1, 1, 1),
                     font_size="15sp", bold=True)
        btn.bind(on_release=callback)
        return btn

    def _field(self, hint, value="", multiline=False, height=dp(48)):
        field = TextInput(hint_text=hint, text=value, multiline=multiline,
                          size_hint_y=None, height=height, padding=[dp(10), dp(10)],
                          background_normal="", background_active="",
                          background_color=(1, 1, 1, 1), foreground_color=TEXT,
                          hint_text_color=(.45, .45, .45, 1), cursor_color=RED,
                          font_size="16sp")
        return field

    def _nav(self):
        bar = GridLayout(cols=2, spacing=dp(6), size_hint_y=None, height=dp(96))
        bar.add_widget(self._button("Nova atividade", lambda *_: self.show_form(), RED))
        bar.add_widget(self._button("Em aberto", lambda *_: self.show_list("abertas"), DARK_RED))
        bar.add_widget(self._button("Concluídas", lambda *_: self.show_list("concluidas"), GREEN))
        return bar

    def _prepare_content(self):
        self.content.clear_widgets()
        self.content.add_widget(self._nav())

    def show_form(self):
        self.current_view = "form"
        self._prepare_content()
        scroll = ScrollView()
        form = BoxLayout(orientation="vertical", spacing=dp(8), padding=[dp(2), dp(6)],
                         size_hint_y=None)
        form.bind(minimum_height=form.setter("height"))
        form.add_widget(self._label("CADASTRAR ATIVIDADE", dp(34), RED, "18sp", True))
        now = datetime.now()
        self.machine = self._field("Máquina / equipamento")
        self.date = self._field("Data (DD/MM/AAAA)", now.strftime("%d/%m/%Y"))
        self.time = self._field("Hora (HH:MM)", now.strftime("%H:%M"))
        self.activity = self._field("Descreva a atividade a realizar", multiline=True, height=dp(110))
        for title, widget in (("Máquina", self.machine), ("Data da atividade", self.date),
                              ("Horário", self.time), ("Atividade", self.activity)):
            form.add_widget(self._label(title, dp(24), MUTED, "13sp", True))
            form.add_widget(widget)
        form.add_widget(self._button("SALVAR ATIVIDADE", self.save_task, RED, dp(52)))
        form.add_widget(self._label("Os registros ficam salvos neste dispositivo.", dp(28), MUTED, "12sp"))
        scroll.add_widget(form)
        self.content.add_widget(scroll)

    def save_task(self, *_):
        machine = self.machine.text.strip()
        date = self.date.text.strip()
        time = self.time.text.strip()
        activity = self.activity.text.strip()
        if not all((machine, date, time, activity)):
            self._message("Preencha máquina, data, horário e atividade.")
            return
        try:
            datetime.strptime(date, "%d/%m/%Y")
            datetime.strptime(time, "%H:%M")
        except ValueError:
            self._message("Confira a data (DD/MM/AAAA) e o horário (HH:MM).")
            return
        with self._connect() as con:
            con.execute("""INSERT INTO tasks
                (machine, task_date, task_time, activity, created_at)
                VALUES (?, ?, ?, ?, ?)""",
                (machine, date, time, activity, datetime.now().strftime("%d/%m/%Y %H:%M:%S")))
        self._message("Atividade cadastrada com sucesso.")
        self.show_list("abertas")

    def show_list(self, view):
        self.current_view = view
        self._prepare_content()
        title = "ATIVIDADES EM ABERTO" if view == "abertas" else "TAREFAS CONCLUÍDAS"
        self.content.add_widget(self._label(title, dp(34), RED, "18sp", True))
        scroll = ScrollView()
        items = BoxLayout(orientation="vertical", spacing=dp(9), padding=[dp(2), dp(4)],
                          size_hint_y=None)
        items.bind(minimum_height=items.setter("height"))
        status = "aberta" if view == "abertas" else "concluida"
        with self._connect() as con:
            rows = con.execute("SELECT * FROM tasks WHERE status=? ORDER BY id DESC", (status,)).fetchall()
        if not rows:
            items.add_widget(self._label("Nenhuma atividade encontrada.", dp(50), MUTED))
        for row in rows:
            card = BoxLayout(orientation="vertical", spacing=dp(5), padding=dp(10),
                             size_hint_y=None)
            card.bind(minimum_height=card.setter("height"))
            from kivy.graphics import Color, RoundedRectangle
            with card.canvas.before:
                Color(1, 1, 1, 1)
                bg = RoundedRectangle(pos=card.pos, size=card.size, radius=[dp(8)])
            card.bind(pos=lambda w, p, bg=bg: setattr(bg, "pos", p),
                      size=lambda w, s, bg=bg: setattr(bg, "size", s))
            card.add_widget(self._label("Máquina: " + row["machine"], dp(27), RED, "16sp", True))
            card.add_widget(self._label("Data: " + row["task_date"] + "   Hora: " + row["task_time"], dp(24)))
            card.add_widget(self._label("Atividade: " + row["activity"], dp(0) if False else dp(24)))
            if row["pending"]:
                card.add_widget(self._label("Pendência: " + row["pending"], dp(0) if False else dp(24), DARK_RED))
            if view == "abertas":
                card.add_widget(self._button("CONCLUIR / REGISTRAR PENDÊNCIA",
                                             lambda _btn, task_id=row["id"]: self.complete_dialog(task_id),
                                             GREEN, dp(44)))
            else:
                card.add_widget(self._label("Início: " + ((row["start_date"] or "-") + " " + (row["start_time"] or "")), dp(23), MUTED, "13sp"))
                card.add_widget(self._label("Término: " + (row["completed_at"] or "-"), dp(23), GREEN, "13sp"))
                team = []
                for n in (1, 2, 3):
                    ident, name = row["maint%d_id" % n], row["maint%d_name" % n]
                    if ident or name: team.append((ident or "-") + " - " + (name or "-"))
                if team: card.add_widget(self._label("Manutentores: " + " | ".join(team), dp(42), TEXT, "12sp"))
                if row["parts"]: card.add_widget(self._label("Peças: " + row["parts"], dp(48), TEXT, "12sp"))
                if row["pending"]:
                    card.add_widget(self._button("ENVIAR PENDÊNCIA AO GESTOR",
                                                 lambda _btn, task=dict(row): self.send_email(task),
                                                 RED, dp(42)))
            items.add_widget(card)
        scroll.add_widget(items)
        self.content.add_widget(scroll)

    def complete_dialog(self, task_id):
        with self._connect() as con:
            task = con.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not task: return
        box = BoxLayout(orientation="vertical", spacing=dp(7), padding=dp(12))
        scroll = ScrollView()
        form = BoxLayout(orientation="vertical", spacing=dp(7), size_hint_y=None)
        form.bind(minimum_height=form.setter("height"))
        form.add_widget(self._label("FECHAMENTO DA ATIVIDADE", dp(32), RED, "18sp", True))
        form.add_widget(self._label("Máquina: " + task["machine"], dp(25)))
        form.add_widget(self._label("Atividade: " + task["activity"], dp(42)))
        now = datetime.now()
        start_date = self._field("Data de início (DD/MM/AAAA)", task["task_date"] or now.strftime("%d/%m/%Y"))
        start_time = self._field("Hora de início (HH:MM)", task["task_time"] or now.strftime("%H:%M"))
        form.add_widget(self._label("Data e hora de início", dp(24), MUTED, "13sp", True))
        form.add_widget(start_date); form.add_widget(start_time)
        team = []
        for n in range(1, 4):
            form.add_widget(self._label("Manutentor %d (opcional)" % n, dp(24), RED, "14sp", True))
            ident = self._field("Matrícula", task["maint%d_id" % n] or "")
            name = self._field("Nome do manutentor", task["maint%d_name" % n] or "")
            form.add_widget(ident); form.add_widget(name); team.append((ident, name))
        form.add_widget(self._label("Peças utilizadas — código e descrição (uma por linha)", dp(40), RED, "14sp", True))
        parts = self._field("Código | Descrição da peça", task["parts"] or "", multiline=True, height=dp(90))
        form.add_widget(parts)
        form.add_widget(self._label("Pendências (deixe em branco se tudo foi concluído)", dp(40), MUTED, "13sp"))
        pending = self._field("Descreva as pendências (opcional)", task["pending"] or "", multiline=True, height=dp(85))
        form.add_widget(pending)
        send_now = {"value": False}
        toggle = self._button("☐ Enviar e-mail ao gestor agora", lambda *_: self._toggle_email(toggle, send_now), DARK_RED, dp(42))
        form.add_widget(toggle)
        scroll.add_widget(form); box.add_widget(scroll)
        actions = GridLayout(cols=2, spacing=dp(8), size_hint_y=None, height=dp(46))
        popup = Popup(title="Finalizar atividade", content=box, size_hint=(.95, .92), auto_dismiss=False)
        actions.add_widget(self._button("CANCELAR", lambda *_: popup.dismiss(), MUTED, dp(44)))
        def confirm(*_):
            sd, st = start_date.text.strip(), start_time.text.strip()
            try:
                datetime.strptime(sd, "%d/%m/%Y"); datetime.strptime(st, "%H:%M")
            except ValueError:
                self._message("Use data DD/MM/AAAA e hora HH:MM para o início.")
                return
            for ident, name in team:
                if bool(ident.text.strip()) != bool(name.text.strip()):
                    self._message("Preencha matrícula e nome juntos para cada manutentor.")
                    return
            finished = datetime.now().strftime("%d/%m/%Y %H:%M")
            members = [(x.text.strip(), y.text.strip()) for x, y in team]
            with self._connect() as con:
                con.execute("""UPDATE tasks SET status='concluida', pending=?, completed_at=?,
                    start_date=?, start_time=?, maint1_id=?, maint1_name=?, maint2_id=?,
                    maint2_name=?, maint3_id=?, maint3_name=?, parts=? WHERE id=?""",
                    (pending.text.strip(), finished, sd, st, members[0][0], members[0][1],
                     members[1][0], members[1][1], members[2][0], members[2][1],
                     parts.text.strip(), task_id))
                updated = con.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
                task_data = dict(updated)
            popup.dismiss(); self.show_list("concluidas")
            if pending.text.strip() and send_now["value"]: self.send_email(task_data)
        actions.add_widget(self._button("CONFIRMAR FECHAMENTO", confirm, GREEN, dp(44)))
        box.add_widget(actions); popup.open()

    def _toggle_email(self, button, state):
        state["value"] = not state["value"]
        button.text = ("☑ Enviar e-mail ao gestor agora" if state["value"]
                       else "☐ Enviar e-mail ao gestor agora")

    def send_email(self, task):
        pending = task.get("pending", "")
        if not pending:
            self._message("Esta tarefa não possui pendências registradas.")
            return
        subject = "Pendência de manutenção - " + task["machine"]
        body = (
            "Manutenção UOM Denso\n\n"
            "Máquina: " + task["machine"] + "\n"
            "Data programada: " + task["task_date"] + "\n"
            "Horário: " + task["task_time"] + "\n"
            "Atividade: " + task["activity"] + "\n"
            "Conclusão registrada em: " + (task.get("completed_at") or "-") + "\n\n"
            "PENDÊNCIA(S):\n" + pending
        )
        try:
            from jnius import autoclass
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            Intent = autoclass("android.content.Intent")
            Uri = autoclass("android.net.Uri")
            activity = PythonActivity.mActivity
            intent = Intent(Intent.ACTION_SENDTO)
            intent.setData(Uri.parse("mailto:" + GESTOR_EMAIL))
            intent.putExtra(Intent.EXTRA_SUBJECT, subject)
            intent.putExtra(Intent.EXTRA_TEXT, body)
            activity.startActivity(intent)
        except Exception:
            import webbrowser
            url = "mailto:" + GESTOR_EMAIL + "?subject=" + quote(subject) + "&body=" + quote(body)
            try:
                webbrowser.open(url)
            except Exception:
                self._message("Não foi possível abrir o aplicativo de e-mail neste dispositivo.")

    def _message(self, text):
        Popup(title="Minhas Pendências",
              content=Label(text=text, halign="center", valign="middle"),
              size_hint=(.86, .30)).open()


if __name__ == "__main__":
    MinhasPendenciasApp().run()
