# -*- coding: utf-8 -*-
"""Cliente REST do Firebase Authentication e Cloud Firestore para Minhas Pendências.

Não contém credenciais de serviço. A API key é a chave pública do aplicativo web.
Tokens são mantidos apenas no diretório privado do aplicativo Android.
"""
import json
import os
import ssl
import certifi
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

FIREBASE_API_KEY = "AIzaSyDZVD3mvzCnUL8bw4TtVGHHHjwvDKQRwhg"
PROJECT_ID = "minhas-pendencias-88862"
AUTH_BASE = "https://identitytoolkit.googleapis.com/v1"
TOKEN_URL = "https://securetoken.googleapis.com/v1/token"
FIRESTORE_BASE = (
    "https://firestore.googleapis.com/v1/projects/"
    + PROJECT_ID + "/databases/(default)/documents"
)
ALLOWED_UIDS = {
    "hBj2IYkaS8d39L4wpweTmDeyXj33": "admin",
    "BwsuojRVOQR9wueSG1e5bExShtC3": "manutentores",
}


class FirebaseError(Exception):
    pass


def _http_json(url, method="GET", payload=None, headers=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("Content-Type", "application/json")
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    try:
        ssl_context = ssl.create_default_context(cafile=certifi.where())
        with urllib.request.urlopen(request, timeout=20, context=ssl_context) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode("utf-8"))
            message = detail.get("error", {}).get("message", str(exc))
        except Exception:
            message = str(exc)
        raise FirebaseError(message)
    except Exception as exc:
        raise FirebaseError("Falha de conexão com Firebase: " + str(exc))


def _to_firestore(value):
    if value is None:
        return {"nullValue": None}
    if isinstance(value, bool):
        return {"booleanValue": value}
    if isinstance(value, int):
        return {"integerValue": str(value)}
    if isinstance(value, float):
        return {"doubleValue": value}
    return {"stringValue": str(value)}


def _from_firestore(value):
    if "stringValue" in value:
        return value["stringValue"]
    if "integerValue" in value:
        return int(value["integerValue"])
    if "doubleValue" in value:
        return float(value["doubleValue"])
    if "booleanValue" in value:
        return bool(value["booleanValue"])
    if "timestampValue" in value:
        return value["timestampValue"]
    if "nullValue" in value:
        return None
    return ""


class FirebaseSync:
    def __init__(self, private_dir):
        self.private_dir = private_dir
        self.session_path = os.path.join(private_dir, "firebase_session.json")
        self.id_token = ""
        self.refresh_token = ""
        self.uid = ""
        self.email = ""
        self.role = ""
        self.expires_at = 0
        self._load_session()

    @property
    def display_name(self):
        if self.role == "admin":
            return "Administrador"
        local = (self.email.split("@", 1)[0] if self.email else "").replace(".", " ").replace("_", " ")
        first = local.split()[0] if local.split() else "Manutentor"
        aliases = {"william": "William", "wjphome829": "William", "renato": "Renato", "ageu": "Ageu",
                   "ryan": "Ryan", "heloisa": "Heloisa", "fabiana": "Fabiana"}
        return aliases.get(first.casefold(), first[:1].upper() + first[1:])

    def _load_session(self):
        try:
            with open(self.session_path, "r", encoding="utf-8") as stream:
                data = json.load(stream)
            self.id_token = data.get("idToken", "")
            self.refresh_token = data.get("refreshToken", "")
            self.uid = data.get("localId", "")
            self.email = data.get("email", "")
            self.expires_at = int(data.get("expiresAt", 0))
            self.role = ALLOWED_UIDS.get(self.uid, "")
            if not self.role:
                self.logout()
        except Exception:
            pass

    def _save_session(self):
        os.makedirs(self.private_dir, exist_ok=True)
        temp_path = self.session_path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as stream:
            json.dump({
                "idToken": self.id_token,
                "refreshToken": self.refresh_token,
                "localId": self.uid,
                "email": self.email,
                "expiresAt": self.expires_at,
            }, stream)
        os.replace(temp_path, self.session_path)

    def login(self, email, password):
        result = _http_json(
            AUTH_BASE + "/accounts:signInWithPassword?key=" + FIREBASE_API_KEY,
            "POST",
            {"email": email.strip(), "password": password,
             "returnSecureToken": True},
        )
        uid = result.get("localId", "")
        if uid not in ALLOWED_UIDS:
            raise FirebaseError("Esta conta não está autorizada no Minhas Pendências.")
        self.id_token = result["idToken"]
        self.refresh_token = result["refreshToken"]
        self.uid = uid
        self.email = result.get("email", email.strip())
        self.role = ALLOWED_UIDS[uid]
        self.expires_at = int(datetime.now(timezone.utc).timestamp()) + int(result.get("expiresIn", 3600))
        self._save_session()
        return self.role

    def logout(self):
        self.id_token = ""
        self.refresh_token = ""
        self.uid = ""
        self.email = ""
        self.role = ""
        self.expires_at = 0
        try:
            os.remove(self.session_path)
        except OSError:
            pass

    def _token(self):
        if not self.refresh_token:
            raise FirebaseError("Faça login para sincronizar.")
        now = int(datetime.now(timezone.utc).timestamp())
        if self.id_token and now < self.expires_at - 60:
            return self.id_token
        result = _http_json(
            TOKEN_URL + "?key=" + FIREBASE_API_KEY,
            "POST",
            {"grant_type": "refresh_token",
             "refresh_token": self.refresh_token},
        )
        self.id_token = result["id_token"]
        self.refresh_token = result["refresh_token"]
        self.uid = result.get("user_id", self.uid)
        self.role = ALLOWED_UIDS.get(self.uid, "")
        if not self.role:
            self.logout()
            raise FirebaseError("Conta sem autorização.")
        self.expires_at = now + int(result.get("expires_in", 3600))
        self._save_session()
        return self.id_token

    def _request(self, url, method="GET", payload=None):
        token = self._token()
        return _http_json(url, method, payload,
                          {"Authorization": "Bearer " + token})

    def upload_task(self, task):
        if not task.get("cloud_id"):
            raise FirebaseError("A tarefa ainda não possui identificador de sincronização.")
        data = dict(task)
        data["updated_by"] = self.uid
        data["updated_at"] = datetime.now(timezone.utc).isoformat()
        fields = {key: _to_firestore(value) for key, value in data.items()
                  if key not in ("id", "sync_state")}
        url = FIRESTORE_BASE + "/tarefas/" + urllib.parse.quote(str(task["cloud_id"]), safe="")
        return self._request(url, "PATCH", {"fields": fields})

    def upload_metric(self, metric):
        if not metric.get("cloud_id"):
            raise FirebaseError("Fechamento mensal sem identificador de sincronização.")
        data = dict(metric)
        data["updated_by"] = self.uid
        data["updated_at"] = datetime.now(timezone.utc).isoformat()
        fields = {key: _to_firestore(value) for key, value in data.items() if key not in ("id", "sync_state")}
        url = FIRESTORE_BASE + "/indicadores_mensais/" + urllib.parse.quote(str(metric["cloud_id"]), safe="")
        return self._request(url, "PATCH", {"fields": fields})

    def download_metrics(self):
        metrics = []
        page_token = ""
        while True:
            url = FIRESTORE_BASE + "/indicadores_mensais?pageSize=500"
            if page_token:
                url += "&pageToken=" + urllib.parse.quote(page_token, safe="")
            result = self._request(url)
            for document in result.get("documents", []):
                item = {key: _from_firestore(value) for key, value in document.get("fields", {}).items()}
                item["cloud_id"] = document["name"].rsplit("/", 1)[-1]
                metrics.append(item)
            page_token = result.get("nextPageToken", "")
            if not page_token:
                break
        return metrics

    def download_tasks(self):
        tasks = []
        page_token = ""
        while True:
            url = FIRESTORE_BASE + "/tarefas?pageSize=500"
            if page_token:
                url += "&pageToken=" + urllib.parse.quote(page_token, safe="")
            result = self._request(url)
            for document in result.get("documents", []):
                fields = document.get("fields", {})
                item = {key: _from_firestore(value) for key, value in fields.items()}
                item["cloud_id"] = document["name"].rsplit("/", 1)[-1]
                tasks.append(item)
            page_token = result.get("nextPageToken", "")
            if not page_token:
                break
        return tasks
