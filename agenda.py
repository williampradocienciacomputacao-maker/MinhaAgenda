
import sqlite3
import subprocess
import threading
import time
import os
import sys
import shlex
import shutil
from datetime import datetime, timedelta

BANCO = "minha_agenda.db"
PASTA_SONS = os.path.expanduser("~/sons")
INTERVALO_ALARME = 30

# Evita iniciar duas reproduções simultâneas
trava_som = threading.Lock()


def conectar():
    return sqlite3.connect(BANCO, timeout=10)


# Criar ou atualizar banco
con = conectar()
cur = con.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS compromissos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    data TEXT NOT NULL,
    horario TEXT NOT NULL,
    descricao TEXT NOT NULL,
    aviso TEXT NOT NULL,
    avisado INTEGER DEFAULT 0
)
""")

cur.execute("PRAGMA table_info(compromissos)")
colunas = [c[1] for c in cur.fetchall()]

if "som" not in colunas:
    cur.execute("ALTER TABLE compromissos ADD COLUMN som TEXT DEFAULT ''")

if "alarme_ativo" not in colunas:
    cur.execute(
        "ALTER TABLE compromissos ADD COLUMN alarme_ativo INTEGER DEFAULT 0"
    )

con.commit()
con.close()


def converter_data(data):
    """Aceita DD/MM/AAAA e mantém padrão interno ISO."""

    return datetime.strptime(
        data.strip(), "%d/%m/%Y"
    ).strftime("%Y-%m-%d")

def formatar_data(data):
    """Aceita datas brasileiras e datas ISO."""

    for formato in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(
                data, formato
            ).strftime("%d/%m/%Y")

        except ValueError:
            continue

    return data



def formatar_data_hora(data):
    """Aceita os dois formatos de data e hora."""

    formatos = [
        "%Y-%m-%d %H:%M",
        "%d/%m/%Y %H:%M"
    ]

    for formato in formatos:
        try:
            return datetime.strptime(
                data, formato
            ).strftime("%d/%m/%Y %H:%M")

        except ValueError:
            continue

    return data



def listar_sons():
    os.makedirs(PASTA_SONS, exist_ok=True)

    return sorted([
        f for f in os.listdir(PASTA_SONS)
        if f.lower().endswith((".mp3", ".wav", ".ogg", ".m4a"))
        and os.path.isfile(os.path.join(PASTA_SONS, f))
    ])


def escolher_som():
    sons = listar_sons()

    if not sons:
        print("Nenhum som encontrado em ~/sons")
        return ""

    print("\n--- ESCOLHA O TOQUE ---")

    for i, som in enumerate(sons, 1):
        print(f"{i} - {som}")

    try:
        escolha = int(input("Número do toque: "))

        if escolha < 1 or escolha > len(sons):
            raise ValueError

        return os.path.abspath(
            os.path.join(PASTA_SONS, sons[escolha - 1])
        )

    except ValueError:
        print("Opção inválida.")
        return ""


def tocar_musica(som):
    """Reproduz o arquivo usando mpv, em modo repetição."""

    if not som or not os.path.isfile(som):
        print("Arquivo de música não encontrado:", som)
        return

    if not shutil.which("mpv"):
        print("MPV não encontrado. Instale com: pkg install mpv")
        return

    with trava_som:
        subprocess.run(
            ["mpv", "--no-video", "--loop-file=inf", som],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )


def parar_musica():
    """Encerra a reprodução do MPV."""
    subprocess.run(
        ["pkill", "-x", "mpv"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )


def executar_comando(comando):
    try:
        subprocess.run(
            comando,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10
        )
    except Exception as erro:
        print("Erro:", erro)


def cadastrar():
    print("\n--- NOVO COMPROMISSO ---")

    descricao = input("Descrição: ")

    try:
        data = converter_data(
            input("Data do compromisso (DD/MM/AAAA): ")
        )

        horario = input("Horário (HH:MM): ")

        momento = datetime.strptime(
            data + " " + horario,
            "%Y-%m-%d %H:%M"
        )

        data_aviso = converter_data(
            input("Data do aviso (DD/MM/AAAA): ")
        )

        hora_aviso = input("Horário do aviso (HH:MM): ")

        momento_aviso = datetime.strptime(
            data_aviso + " " + hora_aviso,
            "%Y-%m-%d %H:%M"
        )

        if momento_aviso > momento:
            print("O aviso não pode ser posterior ao compromisso.")
            return

    except ValueError:
        print("Data ou horário inválido.")
        print("Use DD/MM/AAAA e HH:MM.")
        return

    if not descricao.strip():
        print("A descrição não pode ficar vazia.")
        return

    aviso = momento_aviso.strftime("%Y-%m-%d %H:%M")

    som = escolher_som()

    con = conectar()
    cur = con.cursor()

    cur.execute("""
        INSERT INTO compromissos
        (data, horario, descricao, aviso, avisado, som, alarme_ativo)
        VALUES (?, ?, ?, ?, 0, ?, 0)
    """, (data, horario, descricao, aviso, som))

    con.commit()
    con.close()

    print("\nCompromisso cadastrado com sucesso!")



def consultar():
    con = conectar()
    cur = con.cursor()

    cur.execute("""
        SELECT id, data, horario, descricao, aviso, som
        FROM compromissos
        ORDER BY data, horario
    """)

    registros = cur.fetchall()
    con.close()

    print("\n--- COMPROMISSOS ---")

    for r in registros:
        print(f"\nID: {r[0]}")
        print(f"Data: {formatar_data(r[1])}")
        print(f"Horário: {r[2]}")
        print(f"Descrição: {r[3]}")
        print(f"Aviso: {formatar_data_hora(r[4])}")
        print(f"Toque: {os.path.basename(r[5] or 'Padrão')}")


def parar_alarme(id_compromisso):
    con = conectar()
    cur = con.cursor()

    cur.execute("""
        UPDATE compromissos
        SET alarme_ativo = 0, avisado = 1
        WHERE id = ?
    """, (id_compromisso,))

    con.commit()
    con.close()

    parar_musica()

    executar_comando([
        "termux-notification-remove",
        str(1000 + id_compromisso)
    ])

    print("Alarme desligado.")


def adiar_alarme(id_compromisso, minutos):
    con = conectar()
    cur = con.cursor()

    cur.execute(
        "SELECT data, horario, aviso FROM compromissos WHERE id = ?",
        (id_compromisso,)
    )
    registro = cur.fetchone()

    if not registro:
        con.close()
        print("Compromisso não encontrado.")
        return

    data, horario, aviso = registro
    momento_atividade = datetime.strptime(
        data + " " + horario, "%Y-%m-%d %H:%M"
    )
    momento_aviso = datetime.strptime(aviso, "%Y-%m-%d %H:%M")

    novo_aviso = datetime.now() + timedelta(minutes=int(minutos))
    deslocamento = novo_aviso - momento_aviso
    nova_atividade = momento_atividade + deslocamento

    cur.execute("""
        UPDATE compromissos
        SET data = ?, horario = ?, aviso = ?, avisado = 0, alarme_ativo = 0
        WHERE id = ?
    """, (
        nova_atividade.strftime("%Y-%m-%d"),
        nova_atividade.strftime("%H:%M"),
        novo_aviso.strftime("%Y-%m-%d %H:%M"),
        id_compromisso
    ))

    con.commit()
    con.close()

    parar_musica()

    executar_comando([
        "termux-notification-remove",
        str(1000 + id_compromisso)
    ])

    print(f"Alarme e compromisso adiados por {minutos} minutos.")


def acionar_notificacao(id_compromisso, descricao):
    script = os.path.abspath(__file__)
    python = sys.executable

    acao_parar = (
        f"{shlex.quote(python)} {shlex.quote(script)} "
        f"parar {id_compromisso}"
    )

    acao_5 = (
        f"{shlex.quote(python)} {shlex.quote(script)} "
        f"adiar {id_compromisso} 5"
    )

    acao_10 = (
        f"{shlex.quote(python)} {shlex.quote(script)} "
        f"adiar {id_compromisso} 10"
    )

    executar_comando([
        "termux-notification",
        "--id", str(1000 + id_compromisso),
        "--title", "DESPERTADOR DA AGENDA",
        "--content", descricao,
        "--priority", "high",
        "--button1", "PARAR",
        "--button1-action", acao_parar,
        "--button2", "ADIAR 5 MIN",
        "--button2-action", acao_5,
        "--button3", "ADIAR 10 MIN",
        "--button3-action", acao_10
    ])


def tocar_alarme(id_compromisso, descricao, som):
    print("\n!!! ALARME ATIVO !!!")
    print(descricao)

    acionar_notificacao(id_compromisso, descricao)

    # Inicia o MPV em outro processo
    processo = None

    if som and os.path.isfile(som) and shutil.which("mpv"):
        processo = subprocess.Popen(
            ["mpv", "--no-video", "--loop-file=inf", som],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
    else:
        print("Não foi possível localizar o MP3 ou o MPV.")

    try:
        while True:
            con = conectar()
            cur = con.cursor()

            cur.execute("""
                SELECT alarme_ativo
                FROM compromissos
                WHERE id = ?
            """, (id_compromisso,))

            resultado = cur.fetchone()
            con.close()

            if not resultado or resultado[0] == 0:
                break

            # Se o MPV encerrar inesperadamente, tenta novamente
            if processo and processo.poll() is not None:
                processo = subprocess.Popen(
                    ["mpv", "--no-video", "--loop-file=inf", som],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL
                )

            time.sleep(2)

    finally:
        if processo and processo.poll() is None:
            processo.terminate()
            try:
                processo.wait(timeout=3)
            except subprocess.TimeoutExpired:
                processo.kill()


def monitorar():
    print("Monitor de lembretes iniciado.")
    print("Mantenha o Termux em execução.")

    while True:
        agora = datetime.now().strftime("%Y-%m-%d %H:%M")

        con = conectar()
        cur = con.cursor()

        cur.execute("""
            SELECT id, descricao, som
            FROM compromissos
            WHERE aviso <= ?
            AND avisado = 0
            AND alarme_ativo = 0
        """, (agora,))

        registros = cur.fetchall()

        for id_compromisso, descricao, som in registros:

            cur.execute("""
                UPDATE compromissos
                SET avisado = 1, alarme_ativo = 1
                WHERE id = ?
            """, (id_compromisso,))

            con.commit()

            threading.Thread(
                target=tocar_alarme,
                args=(id_compromisso, descricao, som),
                daemon=True
            ).start()

        con.close()
        time.sleep(5)


def excluir():
    consultar()

    try:
        identificador = int(input("\nID para excluir: "))
    except ValueError:
        print("ID inválido.")
        return

    con = conectar()
    cur = con.cursor()

    cur.execute(
        "DELETE FROM compromissos WHERE id = ?",
        (identificador,)
    )

    con.commit()
    con.close()

    print("Compromisso excluído.")


def menu():
    while True:
        print("""
========= MINHA AGENDA =========

1 - Cadastrar compromisso
2 - Consultar compromissos
3 - Excluir compromisso
4 - Iniciar monitor de alarmes
5 - Sair
""")

        opcao = input("Escolha: ")

        if opcao == "1":
            cadastrar()

        elif opcao == "2":
            consultar()

        elif opcao == "3":
            excluir()

        elif opcao == "4":
            monitorar()

        elif opcao == "5":
            break

        else:
            print("Opção inválida.")


if __name__ == "__main__":

    if len(sys.argv) >= 3:
        acao = sys.argv[1]
        identificador = int(sys.argv[2])

        if acao == "parar":
            parar_alarme(identificador)

        elif acao == "adiar":
            minutos = int(sys.argv[3])
            if minutos in (5, 10):
                adiar_alarme(identificador, minutos)

    else:
        menu()
