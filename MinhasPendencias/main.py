# -*- coding: utf-8 -*-
from datetime import datetime
import os
import sqlite3
import threading
import uuid
import csv
import zipfile
from xml.sax.saxutils import escape
from urllib.parse import quote
from firebase_sync import FirebaseSync, FirebaseError

from kivy.app import App
from kivy.metrics import dp
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.spinner import Spinner
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.widget import Widget
from kivy.uix.popup import Popup
from kivy.utils import get_color_from_hex
from kivy.clock import Clock

RED = get_color_from_hex("#B71C1C")
DARK_RED = get_color_from_hex("#8E0000")
LIGHT = get_color_from_hex("#FFF5F5")
TEXT = get_color_from_hex("#242424")
MUTED = get_color_from_hex("#666666")
GREEN = get_color_from_hex("#247A42")
GESTOR_EMAIL = "william.prado.s8d@sa.denso.com"


class MetricChart(Widget):
    """Gráfico de barras com limite do indicador e curva acumulada do Pareto."""
    def __init__(self, data=None, chart_type="Barras", threshold=None, **kwargs):
        super().__init__(**kwargs)
        self.data = data or []
        self.chart_type = chart_type
        self.threshold = threshold
        self.bind(pos=self._redraw, size=self._redraw)
        Clock.schedule_once(self._redraw, 0)

    def update(self, data, chart_type, threshold=None):
        self.data = data or []
        self.chart_type = chart_type
        self.threshold = threshold
        self._redraw()

    def _redraw(self, *_):
        from kivy.graphics import Color, Rectangle, Line, Ellipse
        self.canvas.clear()
        if not self.data or self.width <= dp(40) or self.height <= dp(40):
            return
        values = [max(0.0, float(item.get("value") or 0)) for item in self.data]
        total = sum(values) or 1.0
        maximum = max(values + ([float(self.threshold)] if self.threshold is not None else []) + [1.0]) * 1.12
        left, right, top, bottom = dp(12), dp(12), dp(12), dp(12)
        usable_w = max(dp(1), self.width - left - right)
        usable_h = max(dp(1), self.height - top - bottom)
        base_y = self.y + bottom
        count = len(values)
        slot = usable_w / max(1, count)
        with self.canvas:
            Color(.75, .75, .75, 1)
            Line(points=[self.x + left, base_y, self.x + self.width - right, base_y], width=dp(1))
            if self.chart_type == "Linhas":
                points = []
                for index, value in enumerate(values):
                    px = self.x + left + slot * (index + .5)
                    py = base_y + usable_h * value / maximum
                    points.extend([px, py])
                if len(points) >= 4:
                    Color(.12, .42, .24, 1)
                    Line(points=points, width=dp(2.2))
                for index, value in enumerate(values):
                    px = self.x + left + slot * (index + .5)
                    py = base_y + usable_h * value / maximum
                    if self.threshold is not None and value > self.threshold:
                        Color(.72, .08, .08, 1)
                    else:
                        Color(.12, .42, .24, 1)
                    Ellipse(pos=(px-dp(4), py-dp(4)), size=(dp(8), dp(8)))
            else:
                for index, value in enumerate(values):
                    bar_w = max(dp(3), slot * .58)
                    bar_h = usable_h * value / maximum
                    px = self.x + left + index * slot + (slot - bar_w) / 2
                    if self.threshold is not None and value > self.threshold:
                        Color(.72, .08, .08, 1)
                    else:
                        Color(.12, .42, .24, 1)
                    Rectangle(pos=(px, base_y), size=(bar_w, max(dp(1), bar_h)))
            cumulative = 0.0
            pareto = []
            for index, value in enumerate(values):
                cumulative += value
                px = self.x + left + slot * (index + .5)
                py = base_y + usable_h * min(100.0, cumulative / total * 100.0) / 100.0
                pareto.extend([px, py])
            if len(pareto) >= 4:
                Color(.08, .28, .78, 1)
                Line(points=pareto, width=dp(2))
            Color(.08, .28, .78, .65)
            y80 = base_y + usable_h * .80
            Line(points=[self.x + left, y80, self.x + self.width - right, y80], width=dp(1), dash_length=dp(5), dash_offset=dp(3))
            if self.threshold is not None:
                y_limit = base_y + usable_h * float(self.threshold) / maximum
                Color(.78, .05, .05, 1)
                Line(points=[self.x + left, y_limit, self.x + self.width - right, y_limit], width=dp(2.2))

class MinhasPendenciasApp(App):
    title = "Minhas Pendências"

    def build(self):
        Window.clearcolor = LIGHT
        self.db_path = os.path.join(self.user_data_dir, "minhas_pendencias.db")
        self._init_db()
        self.firebase = FirebaseSync(self.user_data_dir)
        self.current_view = "abertas"

        self.root_box = BoxLayout(orientation="vertical", spacing=dp(4), padding=dp(8))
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
        self.welcome_label = Label(text="", color=(1, 1, 1, 1), font_size="14sp",
                                   bold=True, halign="left", valign="middle")
        header.add_widget(self.welcome_label)
        self.root_box.add_widget(header)

        self.content = BoxLayout(orientation="vertical", spacing=dp(6),
                                 padding=[dp(0), dp(4), dp(0), dp(0)])
        self.root_box.add_widget(self.content)
        if self.firebase.role:
            self._update_welcome()
            self.show_form()
            Clock.schedule_once(self._start_sync, 1)
        else:
            self.show_login()
        return self.root_box

    def show_login(self):
        self.content.clear_widgets()
        panel = BoxLayout(orientation="vertical", spacing=dp(10), padding=dp(18))
        panel.add_widget(self._label("ACESSO AO MINHAS PENDÊNCIAS", dp(42), RED, "18sp", True))
        panel.add_widget(self._label("Entre com uma das contas autorizadas no Firebase.", dp(48), MUTED, "13sp"))
        self.login_email = self._field("E-mail cadastrado no Firebase")
        self.login_password = self._field("Senha", height=dp(48))
        self.login_password.password = True
        panel.add_widget(self.login_email)
        panel.add_widget(self.login_password)
        self.login_button = self._button("ENTRAR", self._do_login, GREEN, dp(52))
        panel.add_widget(self.login_button)
        panel.add_widget(self._label("A senha é usada somente para autenticar. Não é salva no aplicativo.", dp(42), MUTED, "12sp"))
        self.content.add_widget(panel)

    def _do_login(self, *_):
        email = self.login_email.text.strip()
        password = self.login_password.text
        if not email or not password:
            self._message("Informe e-mail e senha.")
            return
        self.login_button.disabled = True
        self.login_password.text = ""
        threading.Thread(target=self._login_worker, args=(email, password), daemon=True).start()

    def _login_worker(self, email, password):
        try:
            role = self.firebase.login(email, password)
            Clock.schedule_once(lambda _dt: self._login_finished(role, None), 0)
        except Exception as exc:
            message = str(exc)
            Clock.schedule_once(lambda _dt, msg=message: self._login_finished(None, msg), 0)

    def _login_finished(self, role, error):
        self.login_button.disabled = False
        if error:
            self._message("Não foi possível entrar: " + error)
            return
        self._update_welcome()
        self.show_form()
        self._message("Bem-vindo, " + self.firebase.display_name + "!")
        self._start_sync()

    def _update_welcome(self):
        if hasattr(self, "welcome_label"):
            self.welcome_label.text = "Bem-vindo, " + (self.firebase.display_name or "usuário") + "!"

    def _start_sync(self, *_):
        if not self.firebase.role or getattr(self, "_sync_running", False):
            return
        self._sync_running = True
        threading.Thread(target=self._sync_worker, daemon=True).start()

    def _sync_worker(self):
        try:
            uploaded = 0
            with self._connect() as con:
                pending = con.execute("SELECT * FROM tasks WHERE sync_state='pending' ORDER BY id").fetchall()
            for row in pending:
                task = dict(row)
                self.firebase.upload_task(task)
                with self._connect() as con:
                    con.execute("UPDATE tasks SET sync_state='synced' WHERE cloud_id=? AND sync_state='pending'",
                                (task["cloud_id"],))
                uploaded += 1
            with self._connect() as con:
                pending_metrics = con.execute("SELECT * FROM monthly_metrics WHERE sync_state='pending'").fetchall()
            for metric_row in pending_metrics:
                self.firebase.upload_metric(dict(metric_row))
                with self._connect() as con:
                    con.execute("UPDATE monthly_metrics SET sync_state='synced' WHERE cloud_id=?", (metric_row["cloud_id"],))
            downloaded = 0
            for remote in self.firebase.download_tasks():
                cloud_id = remote.get("cloud_id", "")
                if not cloud_id:
                    continue
                with self._connect() as con:
                    local = con.execute("SELECT id, sync_state FROM tasks WHERE cloud_id=?", (cloud_id,)).fetchone()
                    if local and local["sync_state"] == "pending":
                        continue
                    values = {
                        "machine": remote.get("machine", ""), "task_date": remote.get("task_date", ""),
                        "task_time": remote.get("task_time", ""), "activity": remote.get("activity", ""),
                        "status": remote.get("status", "aberta"), "pending": remote.get("pending", ""),
                        "created_at": remote.get("created_at", ""), "completed_at": remote.get("completed_at", ""),
                        "start_date": remote.get("start_date", ""), "start_time": remote.get("start_time", ""),
                        "maint1_id": remote.get("maint1_id", ""), "maint1_name": remote.get("maint1_name", ""),
                        "maint2_id": remote.get("maint2_id", ""), "maint2_name": remote.get("maint2_name", ""),
                        "maint3_id": remote.get("maint3_id", ""), "maint3_name": remote.get("maint3_name", ""),
                        "parts": remote.get("parts", ""), "assigned_to": remote.get("assigned_to", ""),
                        "created_by": remote.get("created_by", ""),
                        "duration_minutes": remote.get("duration_minutes", 0),
                        "is_downtime": remote.get("is_downtime", 0),
                        "cloud_id": cloud_id, "sync_state": "synced",
                        "updated_at": remote.get("updated_at", "")
                    }
                    if local:
                        assignments = ", ".join(key + "=?" for key in values)
                        con.execute("UPDATE tasks SET " + assignments + " WHERE cloud_id=?",
                                    list(values.values()) + [cloud_id])
                    else:
                        keys = list(values.keys())
                        con.execute("INSERT INTO tasks (" + ",".join(keys) + ") VALUES (" +
                                    ",".join(["?"] * len(keys)) + ")", [values[key] for key in keys])
                    downloaded += 1
            for remote in self.firebase.download_metrics():
                cloud_id = remote.get("cloud_id", "")
                if not cloud_id:
                    continue
                with self._connect() as con:
                    local = con.execute("SELECT id, sync_state FROM monthly_metrics WHERE cloud_id=?", (cloud_id,)).fetchone()
                    if local and local["sync_state"] == "pending":
                        continue
                    con.execute("""INSERT INTO monthly_metrics (machine, month, year, production_hours, confirmed_at, cloud_id, sync_state)
                        VALUES (?, ?, ?, ?, ?, ?, 'synced') ON CONFLICT(machine, month, year) DO UPDATE SET
                        production_hours=excluded.production_hours, confirmed_at=excluded.confirmed_at,
                        cloud_id=excluded.cloud_id, sync_state='synced'""",
                        (remote.get("machine", ""), int(remote.get("month", 1)), int(remote.get("year", 2027)),
                         float(remote.get("production_hours", 0)), remote.get("confirmed_at", ""), cloud_id))
            Clock.schedule_once(lambda _dt: self._sync_finished(uploaded, downloaded, None), 0)
        except Exception as exc:
            message = str(exc)
            Clock.schedule_once(lambda _dt, msg=message: self._sync_finished(0, 0, msg), 0)

    def _sync_finished(self, uploaded, downloaded, error):
        self._sync_running = False
        if error:
            self._message("Falha na sincronização. Os dados locais foram mantidos. " + error)
            return
        self._message("Sincronização concluída. Enviadas: %d | Recebidas/atualizadas: %d" %
                      (uploaded, downloaded))
        if self.current_view == "abertas":
            self.show_list("abertas")
        elif self.current_view == "concluidas":
            self.show_list("concluidas")
        elif self.current_view == "indicadores":
            self.show_indicators()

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
                "parts": "TEXT DEFAULT ''", "assigned_to": "TEXT DEFAULT ''",
                "created_by": "TEXT DEFAULT ''", "duration_minutes": "INTEGER DEFAULT 0",
                "is_downtime": "INTEGER DEFAULT 0",
                "cloud_id": "TEXT DEFAULT ''",
                "sync_state": "TEXT DEFAULT 'pending'",
                "updated_at": "TEXT DEFAULT ''"
            }
            for name, definition in additions.items():
                if name not in columns:
                    con.execute("ALTER TABLE tasks ADD COLUMN %s %s" % (name, definition))
            con.execute("""CREATE TABLE IF NOT EXISTS monthly_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                machine TEXT NOT NULL, month INTEGER NOT NULL, year INTEGER NOT NULL,
                production_hours REAL DEFAULT NULL, confirmed_at TEXT DEFAULT '',
                cloud_id TEXT DEFAULT '', sync_state TEXT DEFAULT 'pending',
                UNIQUE(machine, month, year)
            )""")
            legacy = con.execute("SELECT id FROM tasks WHERE cloud_id IS NULL OR cloud_id=''").fetchall()
            for item in legacy:
                con.execute("UPDATE tasks SET cloud_id=?, sync_state='pending', updated_at=? WHERE id=?",
                            (str(uuid.uuid4()), datetime.utcnow().isoformat() + "Z", item["id"]))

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
        # Três linhas de botões com altura compatível com a grade: evita sobreposição.
        nav = BoxLayout(orientation="vertical", spacing=dp(4), size_hint_y=None, height=dp(152))
        bar = GridLayout(cols=2, spacing=dp(4), size_hint_y=None, height=dp(110))
        bar.add_widget(self._button("Nova atividade", lambda *_: self.show_form(), RED, dp(34)))
        bar.add_widget(self._button("Em aberto", lambda *_: self.show_list("abertas"), DARK_RED, dp(34)))
        bar.add_widget(self._button("Concluídas", lambda *_: self.show_list("concluidas"), GREEN, dp(34)))
        bar.add_widget(self._button("Relatórios", lambda *_: self.show_reports(), DARK_RED, dp(34)))
        bar.add_widget(self._button("Indicadores MTTR / MTBF", lambda *_: self.show_indicators(), GREEN, dp(34)))
        perfil = "Administrador" if self.firebase.role == "admin" else "Manutentores"
        bar.add_widget(self._button("Conta: " + perfil, lambda *_: self._account_menu(), MUTED, dp(34)))
        nav.add_widget(bar)
        sair_row = BoxLayout(orientation="horizontal", spacing=dp(4), size_hint_y=None, height=dp(38))
        sair_row.add_widget(self._button("Sincronizar Nuvem", self._start_sync, GREEN, dp(36)))
        sair_row.add_widget(self._button("Sair", lambda *_: self._logout(), DARK_RED, dp(36)))
        nav.add_widget(sair_row)
        return nav

    def _account_menu(self):
        self._message("Conta autenticada: " + self.firebase.email + "\\nPerfil: " +
                      ("Administrador" if self.firebase.role == "admin" else "Manutentores"))

    def _logout(self):
        self.firebase.logout()
        self.show_login()

    def _prepare_content(self):
        self.content.clear_widgets()
        self.content.add_widget(self._nav())

    def show_form(self):
        if not self.firebase.role:
            self.show_login()
            return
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
        self.assigned_to = Spinner(text="William", values=("William", "Renato", "Ageu", "Ryan", "Heloisa"),
                                   size_hint_y=None, height=dp(48), background_color=(1,1,1,1),
                                   color=TEXT, font_size="16sp")
        for title, widget in (("Máquina", self.machine), ("Data da atividade", self.date),
                              ("Horário", self.time), ("Atividade", self.activity),
                              ("Responsável pela atividade", self.assigned_to)): 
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
                (machine, task_date, task_time, activity, created_at, cloud_id, sync_state, updated_at, assigned_to, created_by)
                VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?)""",
                (machine, date, time, activity, datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
                 str(uuid.uuid4()), datetime.utcnow().isoformat() + "Z", self.assigned_to.text,
                 self.firebase.uid))
        self._message("Atividade cadastrada com sucesso.")
        self.show_list("abertas")
        self._start_sync()

    def edit_task_dialog(self, task_id):
        with self._connect() as con:
            task = con.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not task:
            self._message("Atividade não encontrada.")
            return

        box = BoxLayout(orientation="vertical", spacing=dp(7), padding=dp(12))
        scroll = ScrollView()
        form = BoxLayout(orientation="vertical", spacing=dp(7), size_hint_y=None)
        form.bind(minimum_height=form.setter("height"))
        form.add_widget(self._label("EDITAR ATIVIDADE", dp(32), RED, "18sp", True))

        machine = self._field("Máquina / equipamento", task["machine"] or "")
        date = self._field("Data programada (DD/MM/AAAA)", task["task_date"] or "")
        time = self._field("Hora programada (HH:MM)", task["task_time"] or "")
        activity = self._field("Atividade", task["activity"] or "", multiline=True, height=dp(90))
        assigned = Spinner(text=task["assigned_to"] or "William", values=("William", "Renato", "Ageu", "Ryan", "Heloisa"),
                           size_hint_y=None, height=dp(48), background_color=(1,1,1,1), color=TEXT)
        for label, field in (("Máquina", machine), ("Data programada", date),
                             ("Horário", time), ("Atividade", activity),
                             ("Responsável pela atividade", assigned)): 
            form.add_widget(self._label(label, dp(23), MUTED, "13sp", True))
            form.add_widget(field)

        start_date = self._field("Data de início (DD/MM/AAAA)", task["start_date"] or "")
        start_time = self._field("Hora de início (HH:MM)", task["start_time"] or "")
        form.add_widget(self._label("Dados de fechamento", dp(25), RED, "14sp", True))
        form.add_widget(start_date)
        form.add_widget(start_time)

        team = []
        for n in range(1, 4):
            form.add_widget(self._label("Manutentor %d" % n, dp(23), MUTED, "13sp", True))
            ident = self._field("Matrícula", task["maint%d_id" % n] or "")
            name = self._field("Nome do manutentor", task["maint%d_name" % n] or "")
            form.add_widget(ident)
            form.add_widget(name)
            team.append((ident, name))

        parts = self._field("Peças utilizadas — código e descrição", task["parts"] or "",
                            multiline=True, height=dp(80))
        pending = self._field("Pendências", task["pending"] or "",
                              multiline=True, height=dp(80))
        completed = self._field("Data e hora do término", task["completed_at"] or "")
        form.add_widget(self._label("Peças utilizadas", dp(23), MUTED, "13sp", True))
        form.add_widget(parts)
        form.add_widget(self._label("Pendências", dp(23), MUTED, "13sp", True))
        form.add_widget(pending)
        form.add_widget(self._label("Término", dp(23), MUTED, "13sp", True))
        form.add_widget(completed)

        scroll.add_widget(form)
        box.add_widget(scroll)
        actions = GridLayout(cols=2, spacing=dp(8), size_hint_y=None, height=dp(46))
        popup = Popup(title="Corrigir cadastro", content=box, size_hint=(.95, .92), auto_dismiss=False)
        actions.add_widget(self._button("CANCELAR", lambda *_: popup.dismiss(), MUTED, dp(44)))

        def save_changes(*_):
            machine_value = machine.text.strip()
            date_value = date.text.strip()
            time_value = time.text.strip()
            activity_value = activity.text.strip()
            if not all((machine_value, date_value, time_value, activity_value)):
                self._message("Preencha máquina, data, horário e atividade.")
                return
            try:
                datetime.strptime(date_value, "%d/%m/%Y")
                datetime.strptime(time_value, "%H:%M")
                if start_date.text.strip():
                    datetime.strptime(start_date.text.strip(), "%d/%m/%Y")
                if start_time.text.strip():
                    datetime.strptime(start_time.text.strip(), "%H:%M")
                duration_value = 0
                downtime_value = 0
                if completed.text.strip() and start_date.text.strip() and start_time.text.strip():
                    start_dt = datetime.strptime(start_date.text.strip() + " " + start_time.text.strip(), "%d/%m/%Y %H:%M")
                    end_dt = datetime.strptime(completed.text.strip(), "%d/%m/%Y %H:%M")
                    if end_dt < start_dt:
                        raise ValueError()
                    duration_value = int((end_dt - start_dt).total_seconds() // 60)
                    downtime_value = 1 if duration_value > 25 else 0
            except ValueError:
                self._message("Confira as datas DD/MM/AAAA e horários HH:MM.")
                return
            for ident, name in team:
                if bool(ident.text.strip()) != bool(name.text.strip()):
                    self._message("Preencha matrícula e nome juntos para cada manutentor.")
                    return
            with self._connect() as con:
                con.execute("""UPDATE tasks SET machine=?, task_date=?, task_time=?, activity=?,
                    start_date=?, start_time=?, maint1_id=?, maint1_name=?, maint2_id=?, maint2_name=?,
                    maint3_id=?, maint3_name=?, parts=?, pending=?, completed_at=?, assigned_to=?, duration_minutes=?, is_downtime=?,
                    sync_state='pending', updated_at=? WHERE id=?""",
                    (machine_value, date_value, time_value, activity_value,
                     start_date.text.strip(), start_time.text.strip(),
                     team[0][0].text.strip(), team[0][1].text.strip(),
                     team[1][0].text.strip(), team[1][1].text.strip(),
                     team[2][0].text.strip(), team[2][1].text.strip(),
                     parts.text.strip(), pending.text.strip(), completed.text.strip(), assigned.text,
                     duration_value, downtime_value, datetime.utcnow().isoformat() + "Z", task_id))
            popup.dismiss()
            self._message("Atividade corrigida e salva.")
            self.show_list("concluidas" if task["status"] == "concluida" else "abertas")
            self._start_sync()

        actions.add_widget(self._button("SALVAR ALTERAÇÕES", save_changes, GREEN, dp(44)))
        box.add_widget(actions)
        popup.open()

    def show_list(self, view):
        if not self.firebase.role:
            self.show_login()
            return
        self.current_view = view
        self._prepare_content()
        title = "ATIVIDADES EM ABERTO" if view == "abertas" else "TAREFAS CONCLUÍDAS"
        self.content.add_widget(self._label(title, dp(34), RED, "18sp", True))
        self.list_filter = Spinner(text=getattr(self, "list_filter_value", "Todos"),
                                   values=("Todos", "William", "Renato", "Ageu", "Ryan", "Heloisa"),
                                   size_hint_y=None, height=dp(42), color=TEXT,
                                   background_color=(1,1,1,1))
        self.list_filter.bind(text=lambda _sp, value: self._change_list_filter(view, value))
        self.content.add_widget(self._label("Filtrar por responsável", dp(24), MUTED, "13sp", True))
        self.content.add_widget(self.list_filter)
        scroll = ScrollView()
        items = BoxLayout(orientation="vertical", spacing=dp(9), padding=[dp(2), dp(4)],
                          size_hint_y=None)
        items.bind(minimum_height=items.setter("height"))
        status = "aberta" if view == "abertas" else "concluida"
        with self._connect() as con:
            rows = con.execute("SELECT * FROM tasks WHERE status=? ORDER BY id DESC", (status,)).fetchall()
        selected_responsible = getattr(self, "list_filter_value", "Todos")
        if selected_responsible != "Todos":
            rows = [row for row in rows if (row["assigned_to"] or "") == selected_responsible]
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
            card.add_widget(self._label("Responsável: " + (row["assigned_to"] or "Não definido"), dp(23), GREEN, "13sp", True))
            card.add_widget(self._button("EDITAR E FECHAR O SERVIÇO", 
                                         lambda _btn, task_id=row["id"]: self.edit_task_dialog(task_id),
                                         DARK_RED, dp(40)))
            if row["pending"]:
                card.add_widget(self._label("Pendência: " + row["pending"], dp(0) if False else dp(24), DARK_RED))
            if view == "abertas":
                card.add_widget(self._button("CONCLUIR / REGISTRAR PENDÊNCIA",
                                             lambda _btn, task_id=row["id"]: self.complete_dialog(task_id),
                                             GREEN, dp(44)))
            else:
                card.add_widget(self._label("Início: " + ((row["start_date"] or "-") + " " + (row["start_time"] or "")), dp(23), MUTED, "13sp"))
                card.add_widget(self._label("Término: " + (row["completed_at"] or "-"), dp(23), GREEN, "13sp"))
                card.add_widget(self._label("Duração: %s minutos%s" % (row["duration_minutes"] or 0,
                                      " — ocorrência considerada" if row["is_downtime"] else ""), dp(23), MUTED, "13sp"))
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

    def _change_list_filter(self, view, value):
        self.list_filter_value = value
        self.show_list(view)

    def _task_datetime(self, task, start=True):
        date_value = task.get("start_date", "") if start else ""
        time_value = task.get("start_time", "") if start else ""
        if start:
            return datetime.strptime(date_value + " " + time_value, "%d/%m/%Y %H:%M")
        return datetime.strptime(task.get("completed_at", ""), "%d/%m/%Y %H:%M")

    def _monthly_events(self, machine, month, year):
        with self._connect() as con:
            rows = con.execute("SELECT * FROM tasks WHERE status='concluida' AND machine=? AND is_downtime=1",
                               (machine,)).fetchall()
        events = []
        for row in rows:
            task = dict(row)
            try:
                start = self._task_datetime(task, True)
                end = self._task_datetime(task, False)
                if start.month == month and start.year == year and end >= start:
                    events.append((start, end, int(task.get("duration_minutes") or 0)))
            except (ValueError, TypeError):
                continue
        events.sort(key=lambda item: item[0])
        return events

    def _calculate_indicators(self, machine, month, year, production_hours=None):
        events = self._monthly_events(machine, month, year)
        count = len(events)
        total_repair_minutes = sum(item[2] for item in events)
        mttr = (total_repair_minutes / count) if count else None
        if production_hours is not None and count == 1:
            mtbf = float(production_hours)
            source = "total de horas disponíveis no período (1 ocorrência)"
        elif production_hours is not None and count > 1:
            mtbf = float(production_hours) / float(count)
            source = "horas reais de produção divididas pelas ocorrências"
        else:
            intervals = [(events[i][0] - events[i-1][1]).total_seconds() / 3600.0
                         for i in range(1, count)
                         if events[i][0] >= events[i-1][1]]
            mtbf = (sum(intervals) / len(intervals)) if intervals else None
            source = "intervalos automáticos entre ocorrências"
        return {"count": count, "mttr": mttr, "mtbf": mtbf, "source": source,
                "repair_hours": total_repair_minutes / 60.0}

    def show_indicators(self):
        if not self.firebase.role:
            self.show_login()
            return
        self.current_view = "indicadores"
        self._prepare_content()
        scroll = ScrollView(do_scroll_x=False)
        form = BoxLayout(orientation="vertical", spacing=dp(7), padding=dp(6), size_hint_y=None)
        form.bind(minimum_height=form.setter("height"))
        form.add_widget(self._label("INDICADORES DE MANUTENÇÃO", dp(34), RED, "18sp", True))
        with self._connect() as con:
            machines = [r[0] for r in con.execute("SELECT DISTINCT machine FROM tasks ORDER BY machine").fetchall()]
        if not machines:
            machines = ["Nenhum equipamento cadastrado"]
        machine = Spinner(text=machines[0], values=tuple(machines), size_hint_y=None, height=dp(46), color=TEXT)
        now = datetime.now()
        month = self._field("Mês (1 a 12)", str(now.month))
        year = self._field("Ano", str(now.year))
        with self._connect() as con:
            saved_metric = con.execute("SELECT production_hours FROM monthly_metrics WHERE machine=? AND month=? AND year=?",
                                       (machines[0], now.month, now.year)).fetchone()
        saved_hours = (str(saved_metric["production_hours"]) if saved_metric and saved_metric["production_hours"] is not None else "")
        hours = self._field("Horas disponíveis de produção no mês (aplicar a todas as máquinas)", saved_hours)
        result = self._label("Informe o equipamento e o período para calcular.", dp(100), TEXT, "14sp")
        form.add_widget(self._label("Equipamento", dp(23), MUTED, "13sp", True)); form.add_widget(machine)
        form.add_widget(self._label("Mês e ano", dp(23), MUTED, "13sp", True)); form.add_widget(month); form.add_widget(year)
        form.add_widget(self._label("Fechamento mensal — horas reais de produção", dp(26), RED, "14sp", True)); form.add_widget(hours)
        def calculate(*_):
            try:
                m, y = int(month.text.strip()), int(year.text.strip())
                if m < 1 or m > 12 or y < 2000 or y > 2100: raise ValueError()
                real_hours = None if not hours.text.strip() else float(hours.text.strip().replace(",", "."))
                if real_hours is not None and real_hours <= 0: raise ValueError()
            except ValueError:
                self._message("Informe mês (1–12), ano válido e horas reais positivas ou deixe as horas em branco.")
                return
            data = self._calculate_indicators(machine.text, m, y, real_hours)
            if data["count"] == 1 and real_hours is None:
                self._message("Há apenas uma ocorrência neste período. Informe manualmente as horas disponíveis de produção do mês para calcular o MTBF.")
                return
            mttr_text = "—" if data["mttr"] is None else "%.1f minutos" % data["mttr"]
            mtbf_text = "— (ocorrências insuficientes)" if data["mtbf"] is None else "%.2f horas" % data["mtbf"]
            result.text = ("Ocorrências acima de 25 min: %d\nMTTR: %s\nMTBF: %s\nBase do MTBF: %s" %
                           (data["count"], mttr_text, mtbf_text, data["source"]))
            with self._connect() as con:
                machine_names = [row[0] for row in con.execute(
                    "SELECT DISTINCT machine FROM tasks WHERE trim(machine)<>'' ORDER BY machine").fetchall()]
                if machine.text and machine.text not in machine_names:
                    machine_names.append(machine.text)
                confirmed_at = datetime.now().strftime("%d/%m/%Y %H:%M")
                for machine_name in machine_names:
                    if real_hours is not None:
                        con.execute("""INSERT INTO monthly_metrics
                            (machine, month, year, production_hours, confirmed_at, cloud_id, sync_state)
                            VALUES (?, ?, ?, ?, ?, ?, 'pending')
                            ON CONFLICT(machine, month, year) DO UPDATE SET
                            production_hours=excluded.production_hours,
                            confirmed_at=excluded.confirmed_at, sync_state='pending'""",
                            (machine_name, m, y, real_hours, confirmed_at, str(uuid.uuid4())))
                    else:
                        con.execute("""UPDATE monthly_metrics
                            SET production_hours=NULL, confirmed_at='', sync_state='pending'
                            WHERE machine=? AND month=? AND year=?""", (machine_name, m, y))
            self._start_sync()
            if real_hours is not None:
                self._message("Fechamento mensal confirmado. As horas disponíveis foram aplicadas a todas as máquinas.")
            else:
                self._message("Cálculo automático atualizado. Não foi informado um total de horas disponíveis.")
        form.add_widget(self._button("CALCULAR / CONFIRMAR FECHAMENTO MENSAL", calculate, GREEN, dp(52)))
        form.add_widget(result)
        form.add_widget(self._button("ABRIR RELATÓRIOS GRÁFICOS MTTR / MTBF", lambda *_: self.show_indicator_charts(), DARK_RED, dp(50)))
        form.add_widget(self._label("Paradas superiores a 25 minutos entram nos indicadores. O MTBF automático usa o intervalo entre o término de uma ocorrência e o início da seguinte.", dp(65), MUTED, "12sp"))
        scroll.add_widget(form)
        self.content.add_widget(scroll)

    def _indicator_chart_data(self, mode, machine, month, year, start_text="", end_text="", metric="MTTR"):
        labels, values, details = [], [], []
        month_names = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
        if mode == "Máquina — 12 meses":
            for m in range(1, 13):
                with self._connect() as con:
                    saved = con.execute("SELECT production_hours FROM monthly_metrics WHERE machine=? AND month=? AND year=?",
                                        (machine, m, year)).fetchone()
                hours = saved["production_hours"] if saved and saved["production_hours"] is not None else None
                data = self._calculate_indicators(machine, m, year, hours)
                value = data["mttr"] if metric == "MTTR" else data["mtbf"] if metric == "MTBF" else data["count"]
                labels.append(month_names[m-1]); values.append(value or 0)
                details.append({"label": month_names[m-1], "value": value or 0, "count": data["count"],
                                "mttr": data["mttr"], "mtbf": data["mtbf"]})
        elif mode == "Todas as máquinas — mês":
            with self._connect() as con:
                machines = [r[0] for r in con.execute("SELECT DISTINCT machine FROM tasks ORDER BY machine").fetchall()]
            for name in machines:
                with self._connect() as con:
                    saved = con.execute("SELECT production_hours FROM monthly_metrics WHERE machine=? AND month=? AND year=?",
                                        (name, month, year)).fetchone()
                hours = saved["production_hours"] if saved and saved["production_hours"] is not None else None
                data = self._calculate_indicators(name, month, year, hours)
                value = data["mttr"] if metric == "MTTR" else data["mtbf"] if metric == "MTBF" else data["count"]
                if data["count"]:
                    labels.append(name); values.append(value or 0)
                    details.append({"label": name, "value": value or 0, "count": data["count"],
                                    "mttr": data["mttr"], "mtbf": data["mtbf"]})
        else:
            try:
                start = datetime.strptime(start_text, "%d/%m/%Y")
                end = datetime.strptime(end_text, "%d/%m/%Y")
                if end < start: raise ValueError()
            except ValueError:
                raise ValueError("Informe o período no formato DD/MM/AAAA e confira as datas.")
            with self._connect() as con:
                rows = con.execute("SELECT * FROM tasks WHERE status='concluida' AND is_downtime=1 AND machine=?",
                                   (machine,)).fetchall()
            grouped = {}
            for row in rows:
                task = dict(row)
                try:
                    began = self._task_datetime(task, True)
                    finished = self._task_datetime(task, False)
                    if start <= began <= end.replace(hour=23, minute=59) and finished >= began:
                        key = (began.year, began.month)
                        grouped.setdefault(key, []).append((began, finished, int(task.get("duration_minutes") or 0)))
                except (ValueError, TypeError):
                    continue
            for key in sorted(grouped):
                y, m = key
                events = sorted(grouped[key], key=lambda item: item[0])
                count = len(events)
                mttr = sum(item[2] for item in events) / float(count) if count else None
                with self._connect() as con:
                    saved = con.execute("SELECT production_hours FROM monthly_metrics WHERE machine=? AND month=? AND year=?",
                                        (machine, m, y)).fetchone()
                hours = saved["production_hours"] if saved and saved["production_hours"] is not None else None
                if hours is not None:
                    mtbf = hours / float(count) if count else None
                else:
                    intervals = [(events[i][0] - events[i-1][1]).total_seconds()/3600.0
                                 for i in range(1, count) if events[i][0] >= events[i-1][1]]
                    mtbf = sum(intervals)/len(intervals) if intervals else None
                value = mttr if metric == "MTTR" else mtbf if metric == "MTBF" else count
                label = "%02d/%04d" % (m, y)
                labels.append(label); values.append(value or 0)
                details.append({"label": label, "value": value or 0, "count": count,
                                "mttr": mttr, "mtbf": mtbf})
        return [{"label": labels[i], "value": values[i], **details[i]} for i in range(len(labels))]

    def show_indicator_charts(self):
        if not self.firebase.role:
            self.show_login()
            return
        self.current_view = "graficos_indicadores"
        self._prepare_content()
        scroll = ScrollView(do_scroll_x=False)
        panel = BoxLayout(orientation="vertical", spacing=dp(7), padding=dp(6), size_hint_y=None)
        panel.bind(minimum_height=panel.setter("height"))
        panel.add_widget(self._label("RELATÓRIOS GRÁFICOS — MTTR / MTBF", dp(38), RED, "17sp", True))
        with self._connect() as con:
            machines = [r[0] for r in con.execute("SELECT DISTINCT machine FROM tasks ORDER BY machine").fetchall()]
        if not machines:
            machines = ["Nenhum equipamento cadastrado"]
        mode = Spinner(text="Máquina — 12 meses",
                       values=("Máquina — 12 meses", "Todas as máquinas — mês", "Máquina — período"),
                       size_hint_y=None, height=dp(44), color=TEXT)
        machine = Spinner(text=machines[0], values=tuple(machines), size_hint_y=None, height=dp(44), color=TEXT)
        now = datetime.now()
        month = self._field("Mês (1 a 12)", str(now.month))
        year = self._field("Ano", str(now.year))
        start = self._field("Data inicial DD/MM/AAAA")
        end = self._field("Data final DD/MM/AAAA")
        metric = Spinner(text="MTTR", values=("MTTR", "MTBF", "Ocorrências"), size_hint_y=None, height=dp(44), color=TEXT)
        chart_type = Spinner(text="Barras", values=("Barras", "Linhas"), size_hint_y=None, height=dp(44), color=TEXT)
        title = self._field("Título do gráfico (editável)", "Indicadores de manutenção")
        chart_area = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(300), spacing=dp(4))
        chart = MetricChart([], "Barras", size_hint_y=None, height=dp(250))
        legend = self._label("Selecione os filtros e toque em Atualizar gráfico.", dp(42), TEXT, "12sp")
        chart_area.add_widget(chart); chart_area.add_widget(legend)
        table_area = GridLayout(cols=4, spacing=dp(3), size_hint_y=None, row_default_height=dp(32), row_force_default=True)
        table_area.bind(minimum_height=table_area.setter("height"))
        self.chart_data = []
        def refresh(*_):
            try:
                m, y = int(month.text.strip()), int(year.text.strip())
                if m < 1 or m > 12 or y < 2000 or y > 2100: raise ValueError("Mês ou ano inválido.")
                data = self._indicator_chart_data(mode.text, machine.text, m, y, start.text.strip(), end.text.strip(), metric.text)
            except ValueError as exc:
                self._message(str(exc) or "Confira os filtros informados.")
                return
            data.sort(key=lambda item: float(item.get("value") or 0), reverse=True)
            total = sum(max(0.0, float(item.get("value") or 0)) for item in data)
            accumulated = 0.0
            for item in data:
                value = max(0.0, float(item.get("value") or 0))
                accumulated += value
                item["percentual"] = value / total * 100.0 if total else 0.0
                item["acumulado"] = accumulated / total * 100.0 if total else 0.0
            self.chart_data = data
            threshold = 25.0 if metric.text == "MTTR" else 250.0 if metric.text == "MTBF" else None
            chart.update(data, chart_type.text, threshold)
            table_area.clear_widgets()
            for header_text in ("Máquina / período", "Valor", "%", "Acumulado"):
                table_area.add_widget(Label(text="[b]%s[/b]" % header_text, markup=True, color=TEXT, font_size="11sp", size_hint_y=None, height=dp(32), halign="center", valign="middle"))
            for item in data:
                unit = "min" if metric.text == "MTTR" else "h" if metric.text == "MTBF" else ""
                label_text = ("ACIMA: " if threshold is not None and float(item.get("value") or 0) > threshold else "") + str(item["label"])
                cells = (label_text, "%.1f %s" % (float(item.get("value") or 0), unit), "%.1f%%" % item["percentual"], "%.1f%%" % item["acumulado"])
                for cell_text in cells:
                    table_area.add_widget(Label(text=cell_text, color=TEXT, font_size="11sp", size_hint_y=None, height=dp(32), halign="center", valign="middle"))
            if not data:
                legend.text = "Não há dados para os filtros selecionados."
            elif threshold is not None:
                above = sum(1 for item in data if float(item.get("value") or 0) > threshold)
                limit_text = "25 minutos" if metric.text == "MTTR" else "250 horas"
                legend.text = "Linha vermelha: limite de %s | %d máquina(s) acima | Linha azul: acumulado Pareto / referência 80%%" % (limit_text, above)
            else:
                legend.text = "Linha azul: percentual acumulado Pareto | Referência: 80%%"
        def export_chart(*_):
            if not self.chart_data:
                self._message("Atualize o gráfico antes de exportar o relatório.")
                return
            filename = "Indicadores_MTTR_MTBF_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".pdf"
            path = os.path.join(self._report_folder(), filename)
            lines = [title.text.strip() or "Indicadores de manutenção",
                     "Indicador: " + metric.text, "Visualização: " + chart_type.text,
                     "Filtro: " + mode.text, "Gerado em: " + datetime.now().strftime("%d/%m/%Y %H:%M"), ""]
            if metric.text == "MTTR": lines.append("Linha de limite MTTR: 25 minutos")
            elif metric.text == "MTBF": lines.append("Linha de limite MTBF: 250 horas")
            lines.append("Máquina/período | Valor | Percentual | Acumulado | MTTR | MTBF | Ocorrências")
            for item in self.chart_data:
                lines.append("%s | %.1f | %.1f%% | %.1f%% | %s | %s | %s" %
                             (item["label"], float(item.get("value") or 0), item.get("percentual", 0), item.get("acumulado", 0),
                              "-" if item["mttr"] is None else "%.1f min" % item["mttr"],
                              "-" if item["mtbf"] is None else "%.2f h" % item["mtbf"], item["count"]))
            self._write_simple_pdf(path, lines)
            self._publish_report_to_downloads(path, filename, "application/pdf")
            self._message("Relatório exportado para Download: " + filename)
        panel.add_widget(mode)
        panel.add_widget(machine)
        panel.add_widget(month); panel.add_widget(year)
        panel.add_widget(start); panel.add_widget(end)
        panel.add_widget(metric); panel.add_widget(chart_type); panel.add_widget(title)
        panel.add_widget(self._button("ATUALIZAR GRÁFICO", refresh, GREEN, dp(48)))
        panel.add_widget(chart_area)
        panel.add_widget(self._label("DADOS DO GRÁFICO", dp(32), RED, "14sp", True))
        panel.add_widget(table_area)
        panel.add_widget(self._button("EXPORTAR RELATÓRIO PDF", export_chart, DARK_RED, dp(48)))
        panel.add_widget(self._button("VOLTAR AOS INDICADORES", lambda *_: self.show_indicators(), MUTED, dp(44)))
        scroll.add_widget(panel)
        self.content.add_widget(scroll)

    def _write_simple_pdf(self, path, lines):
        safe = [str(line).encode("latin-1", "replace").decode("latin-1")[:110] for line in lines]
        commands = "BT /F1 10 Tf 42 800 Td 14 TL " + " ".join(
            "(" + line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ") Tj T* "
            for line in safe) + "ET"
        stream = commands.encode("latin-1")
        objects = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n" + stream + b"\nendstream"
        ]
        output = bytearray(b"%PDF-1.4\n")
        offsets = [0]
        for index, obj in enumerate(objects, 1):
            offsets.append(len(output))
            output.extend(("%d 0 obj\n" % index).encode("ascii") + obj + b"\nendobj\n")
        xref = len(output)
        output.extend(("xref\n0 %d\n0000000000 65535 f \n" % (len(objects)+1)).encode("ascii"))
        for offset in offsets[1:]:
            output.extend(("%010d 00000 n \n" % offset).encode("ascii"))
        output.extend(("trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" %
                       (len(objects)+1, xref)).encode("ascii"))
        with open(path, "wb") as stream_file:
            stream_file.write(output)

    def show_reports(self):
        if not self.firebase.role:
            self.show_login()
            return
        self._prepare_content()
        self.content.add_widget(self._label("RELATORIOS", dp(34), RED, "18sp", True))
        scroll = ScrollView()
        form = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(5), size_hint_y=None)
        form.bind(minimum_height=form.setter("height"))
        self.report_machine = self._field("Maquina (opcional)")
        self.report_start = self._field("Data inicial DD/MM/AAAA")
        self.report_end = self._field("Data final DD/MM/AAAA")
        self.report_maint = self._field("Matricula ou nome do manutentor")
        for field in (self.report_machine, self.report_start, self.report_end, self.report_maint): form.add_widget(field)
        form.add_widget(self._button("EXPORTAR TODOS: PDF + EXCEL + CSV", self.export_all_reports, GREEN, dp(52)))
        form.add_widget(self._button("ENVIAR POR E-MAIL (ANEXAR PDF MANUALMENTE)", self.email_report, GREEN, dp(52)))
        form.add_widget(self._button("Exportar PDF", lambda *_: self.export_report("pdf"), RED))
        form.add_widget(self._button("Exportar Excel", lambda *_: self.export_report("xlsx"), RED))
        form.add_widget(self._button("Exportar CSV", lambda *_: self.export_report("csv"), RED))
        form.add_widget(self._button("ABRIR PASTA DE RELATÓRIOS", self.open_reports_folder, DARK_RED, dp(52)))
        scroll.add_widget(form)
        self.content.add_widget(scroll)

    def open_reports_folder(self, *_):
        """Abre a pasta pública Download."""
        try:
            from jnius import autoclass
            activity = autoclass("org.kivy.android.PythonActivity").mActivity
            Intent = autoclass("android.content.Intent")
            Uri = autoclass("android.net.Uri")
            folder_uri = Uri.parse("content://com.android.externalstorage.documents/document/primary%3ADownload")
            intent = Intent(Intent.ACTION_VIEW)
            intent.setDataAndType(folder_uri, "vnd.android.document/directory")
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            try:
                activity.startActivity(intent)
            except Exception:
                fallback = Intent(Intent.ACTION_OPEN_DOCUMENT_TREE)
                fallback.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                fallback.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
                fallback.putExtra("android.provider.extra.INITIAL_URI", folder_uri)
                activity.startActivityForResult(fallback, 4102)
        except Exception as exc:
            self._message("Não foi possível abrir Downloads. Os relatórios são salvos em Download. " + str(exc))

    def _report_rows(self):
        start, end = self.report_start.text.strip(), self.report_end.text.strip()
        for value in (start, end):
            if value:
                try: datetime.strptime(value, "%d/%m/%Y")
                except ValueError:
                    self._message("Use DD/MM/AAAA nos filtros.")
                    return None
        with self._connect() as con: rows = con.execute("SELECT * FROM tasks ORDER BY id DESC").fetchall()
        result = []
        for row in rows:
            t = dict(row)
            if self.report_machine.text.strip().casefold() not in t["machine"].casefold(): continue
            date_text = t.get("start_date") or t["task_date"]
            try: d = datetime.strptime(date_text, "%d/%m/%Y")
            except Exception: d = None
            if start and (not d or d < datetime.strptime(start, "%d/%m/%Y")): continue
            if end and (not d or d > datetime.strptime(end, "%d/%m/%Y")): continue
            if self.report_maint.text.strip():
                team = " ".join((t.get("maint%d_id" % n) or "") + " " + (t.get("maint%d_name" % n) or "") for n in (1,2,3))
                if self.report_maint.text.strip().casefold() not in team.casefold(): continue
            result.append(t)
        if not result: self._message("Nenhum registro encontrado."); return None
        return result

    def _report_headers(self):
        return ["ID","Status","Maquina","Data programada","Hora programada","Atividade","Responsavel","Data inicio","Hora inicio","Termino","Duracao (min)","Matricula 1","Manutentor 1","Matricula 2","Manutentor 2","Matricula 3","Manutentor 3","Pecas","Pendencias"]

    def _report_values(self, t):
        return [t.get("id",""),t.get("status",""),t.get("machine",""),t.get("task_date",""),t.get("task_time",""),t.get("activity",""),t.get("assigned_to",""),t.get("start_date",""),t.get("start_time",""),t.get("completed_at",""),t.get("duration_minutes",0),t.get("maint1_id",""),t.get("maint1_name",""),t.get("maint2_id",""),t.get("maint2_name",""),t.get("maint3_id",""),t.get("maint3_name",""),t.get("parts",""),t.get("pending","")]

    def _report_folder(self):
        folder = os.path.join(self.user_data_dir, "reports_temp")
        os.makedirs(folder, exist_ok=True)
        return folder

    def _publish_report_to_downloads(self, source_path, filename, mime_type):
        from jnius import autoclass
        BuildVersion = autoclass("android.os.Build$VERSION")
        if int(BuildVersion.SDK_INT) >= 29:
            activity = autoclass("org.kivy.android.PythonActivity").mActivity
            ContentValues = autoclass("android.content.ContentValues")
            Downloads = autoclass("android.provider.MediaStore$Downloads")
            import os
            values = ContentValues()
            values.put("_display_name", filename)
            values.put("mime_type", mime_type)
            values.put("relative_path", "Download")
            # ContentValues possui várias sobrecargas de put; tipar Integer evita
            # ambiguidade do Pyjnius ao chamar a API Java no Android.
            JavaInteger = autoclass("java.lang.Integer")
            values.put("is_pending", JavaInteger(1))
            resolver = activity.getContentResolver()
            uri = resolver.insert(Downloads.EXTERNAL_CONTENT_URI, values)
            if uri is None: raise RuntimeError("Android não criou o arquivo em Downloads.")
            out = None
            try:
                # Copia os bytes diretamente; evita incompatibilidade de tipos Java Path/InputStream no Pyjnius.
                out = resolver.openOutputStream(uri)
                if out is None:
                    raise RuntimeError("Android não conseguiu abrir o arquivo de destino em Downloads.")
                with open(source_path, "rb") as source_file:
                    while True:
                        chunk = source_file.read(65536)
                        if not chunk:
                            break
                        out.write(bytearray(chunk))
                out.flush()
            except Exception:
                resolver.delete(uri, None, None)
                raise
            finally:
                if out is not None:
                    out.close()
            ready = ContentValues()
            ready.put("is_pending", JavaInteger(0))
            resolver.update(uri, ready, None, None)
            return str(uri.toString())
        Environment = autoclass("android.os.Environment")
        File = autoclass("java.io.File")
        import shutil
        base = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS)
        folder = base
        if not folder.exists(): raise RuntimeError("A pasta Download não está disponível.")
        destination = os.path.join(str(folder.getAbsolutePath()), filename)
        shutil.copyfile(source_path, destination)
        return destination

    def _write_csv(self, path, rows):
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(self._report_headers())
            for t in rows: writer.writerow(self._report_values(t))

    def _write_excel(self, path, rows):
        def column_name(number):
            result = ""
            while number:
                number, remainder = divmod(number - 1, 26)
                result = chr(65 + remainder) + result
            return result
        table = [self._report_headers()] + [self._report_values(t) for t in rows]
        xml_rows = []
        for row_number, values in enumerate(table, 1):
            cells = []
            for col_number, value in enumerate(values, 1):
                ref = column_name(col_number) + str(row_number)
                safe = escape(str(value if value is not None else ""))
                cells.append("<c r=\"%s\" t=\"inlineStr\"><is><t xml:space=\"preserve\">%s</t></is></c>" % (ref, safe))
            xml_rows.append("<row r=\"%d\">%s</row>" % (row_number, "".join(cells)))
        sheet = "<?xml version=\"1.0\" encoding=\"UTF-8\"?><worksheet xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\"><sheetData>%s</sheetData></worksheet>" % "".join(xml_rows)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as book:
            book.writestr("[Content_Types].xml", "<?xml version=\"1.0\"?><Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\"><Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/><Default Extension=\"xml\" ContentType=\"application/xml\"/><Override PartName=\"/xl/workbook.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml\"/><Override PartName=\"/xl/worksheets/sheet1.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml\"/></Types>")
            book.writestr("_rels/.rels", "<?xml version=\"1.0\"?><Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\"><Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" Target=\"xl/workbook.xml\"/></Relationships>")
            book.writestr("xl/workbook.xml", "<?xml version=\"1.0\"?><workbook xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\" xmlns:r=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships\"><sheets><sheet name=\"Manutencao\" sheetId=\"1\" r:id=\"rId1\"/></sheets></workbook>")
            book.writestr("xl/_rels/workbook.xml.rels", "<?xml version=\"1.0\"?><Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\"><Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet\" Target=\"worksheets/sheet1.xml\"/></Relationships>")
            book.writestr("xl/worksheets/sheet1.xml", sheet)
    def _write_pdf(self, path, rows):
        lines = ["RELATORIO DE MANUTENCAO", "Gerado em " + datetime.now().strftime("%d/%m/%Y %H:%M"), ""]
        for t in rows:
            v = self._report_values(t)
            lines.extend(["ID %s | %s | Maquina %s" % (v[0],v[1],v[2]), "Atividade: " + str(v[5]), "Responsavel: %s | Inicio: %s %s | Termino: %s | Duracao: %s min" % (v[6],v[7],v[8],v[9],v[10]), "Equipe: " + str(v[11]) + " " + str(v[12]) + " / " + str(v[13]) + " " + str(v[14]) + " / " + str(v[15]) + " " + str(v[16]), "Pecas: " + str(v[17]), "Pendencias: " + str(v[18]), ""])
        lines = [x[:100] for x in lines]
        commands = "BT /F1 9 Tf 40 800 Td 12 TL " + " ".join("(" + x.replace("(","[").replace(")","]") + ") Tj T* " for x in lines) + "ET"
        data = commands.encode("latin-1", "replace")
        objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>", b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>", b"<< /Length %d >> stream\n" % len(data) + data + b"\nendstream"]
        out = bytearray(b"%PDF-1.4\n"); offsets = [0]
        for i,obj in enumerate(objects,1): offsets.append(len(out)); out.extend(("%d 0 obj\n" % i).encode("ascii")); out.extend(obj); out.extend(b"\nendobj\n")
        xref = len(out); out.extend(("xref\n0 6\n0000000000 65535 f \n" ).encode("ascii"))
        for off in offsets[1:]: out.extend(("%010d 00000 n \n" % off).encode("ascii"))
        out.extend(("trailer << /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % xref).encode("ascii"))
        with open(path,"wb") as f: f.write(out)

    def export_report(self, kind, rows=None):
        if rows is None: rows = self._report_rows()
        if rows is None: return
        folder = self._report_folder()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        ext = "xlsx" if kind == "xlsx" else kind
        filename = "Relatorio_" + stamp + "." + ext
        temp_path = os.path.join(folder, filename)
        mime = {"pdf":"application/pdf", "xlsx":"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "csv":"text/csv"}.get(kind, "application/octet-stream")
        try:
            if kind == "pdf": self._write_pdf(temp_path, rows)
            elif kind == "xlsx": self._write_excel(temp_path, rows)
            else: self._write_csv(temp_path, rows)
            self._publish_report_to_downloads(temp_path, filename, mime)
            self._message("Relatório salvo em Download.\\nArquivo: " + filename)
        except Exception as exc:
            self._message("Erro ao salvar relatório em Downloads: " + str(exc))

    def email_report(self, *_):
        """Abre o cliente de e-mail sem anexo; o PDF exportado será anexado manualmente."""
        try:
            from jnius import autoclass
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            Intent = autoclass("android.content.Intent")
            Uri = autoclass("android.net.Uri")
            activity = PythonActivity.mActivity
            intent = Intent(Intent.ACTION_SENDTO)
            intent.setData(Uri.parse("mailto:"))
            intent.putExtra(Intent.EXTRA_SUBJECT, "Relatório de manutenção — Minhas Pendências")
            intent.putExtra(Intent.EXTRA_TEXT,
                            "Olá,\n\nEstou encaminhando o relatório de manutenção. Por favor, anexe manualmente o PDF exportado que está na pasta Downloads.\n\nAtenciosamente.")
            activity.startActivity(Intent.createChooser(intent, "Enviar relatório por e-mail"))
        except Exception as exc:
            self._message("Não foi possível abrir o aplicativo de e-mail: " + str(exc))

    def export_all_reports(self, *_):
        rows = self._report_rows()
        if rows is None: return
        folder = self._report_folder()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        outputs = [
            ("Relatorio_" + stamp + ".pdf", "application/pdf", self._write_pdf),
            ("Relatorio_" + stamp + ".xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", self._write_excel),
            ("Relatorio_" + stamp + ".csv", "text/csv", self._write_csv),
        ]
        try:
            saved = []
            for filename, mime, writer in outputs:
                temp_path = os.path.join(folder, filename)
                writer(temp_path, rows)
                self._publish_report_to_downloads(temp_path, filename, mime)
                saved.append(filename)
            self._message("Relatórios salvos em Download:\\n" + "\\n".join(saved))
        except Exception as exc:
            self._message("Erro ao salvar relatórios em Downloads: " + str(exc))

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
            finished_dt = datetime.now()
            finished = finished_dt.strftime("%d/%m/%Y %H:%M")
            started_dt = datetime.strptime(sd + " " + st, "%d/%m/%Y %H:%M")
            duration_minutes = max(0, int((finished_dt - started_dt).total_seconds() // 60))
            is_downtime = 1 if duration_minutes > 25 else 0
            members = [(x.text.strip(), y.text.strip()) for x, y in team]
            with self._connect() as con:
                con.execute("""UPDATE tasks SET status='concluida', pending=?, completed_at=?,
                    start_date=?, start_time=?, maint1_id=?, maint1_name=?, maint2_id=?,
                    maint2_name=?, maint3_id=?, maint3_name=?, parts=?, duration_minutes=?, is_downtime=?,
                    sync_state='pending', updated_at=? WHERE id=?""",
                    (pending.text.strip(), finished, sd, st, members[0][0], members[0][1],
                     members[1][0], members[1][1], members[2][0], members[2][1],
                     parts.text.strip(), duration_minutes, is_downtime,
                     datetime.utcnow().isoformat() + "Z", task_id))
                updated = con.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
                task_data = dict(updated)
            popup.dismiss(); self.show_list("concluidas")
            self._start_sync()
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