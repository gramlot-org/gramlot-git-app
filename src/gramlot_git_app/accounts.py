"""Public preview or local GramlotX Keychain, scoped to a single provider endpoint."""

import os
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit

GITHUB = "https://api.github.com"
SERVICE = b"it.softwell.gramlotx.gitapp"


class ConnectionProblem(Exception):
    pass


def desktop_credentials():
    """Never expose account operations to web previews or editable projects."""
    home = Path.home() / "Library/Application Support/GramlotX"
    root = os.environ.get("GRAMLOT_APP_ROOT", "")
    return os.environ.get("GRAMLOTX_HOME") == str(home) and root in {
        str(home / folder / "gitapp") for folder in ("apps", "Gramlotx Apps")
    }


def base_url(provider, server=""):
    if provider == "github":
        return GITHUB
    if provider != "forgejo" or not isinstance(server, str) or not desktop_credentials():
        raise ConnectionProblem("Forgejo è disponibile nell’app installata sul Mac.")
    try:
        url = urlsplit(server.strip())
        port = url.port
    except ValueError:
        raise ConnectionProblem("Indirizzo Forgejo non valido.") from None
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username is not None
        or url.query
        or url.fragment
        or not re.fullmatch(r"[a-z0-9][a-z0-9.-]*", url.hostname)
        or not re.fullmatch(r"(/[A-Za-z0-9_~-]+)*/?", url.path)
        or port == 0
    ):
        raise ConnectionProblem("Inserisci l’URL HTTPS del server Forgejo, senza credenziali.")
    host = url.hostname + (f":{port}" if port and port != 443 else "")
    if host in ("api.github.com", "github.com"):
        raise ConnectionProblem("Seleziona GitHub per questo indirizzo.")
    return "https://" + host + url.path.rstrip("/").removesuffix("/api/v1") + "/api/v1"


def credential(base, action, token=""):
    if not desktop_credentials():
        if action == "read":
            return ""
        raise ConnectionProblem("Portachiavi disponibile solo nell’app installata.")
    from . import onepassword

    if action == "read":
        ref = onepassword.reference(base)
        if ref:
            return onepassword.resolve(ref)
    from providers import system_credential

    try:
        return system_credential(SERVICE, base, action, token)
    except (OSError, ValueError):
        raise ConnectionProblem("Operazione sul Portachiavi non riuscita.") from None


def prompt(base, remove):
    # The secret never passes through page Data, command arguments or a log.
    script = """on run argv
    set target to item 1 of argv
    if item 2 of argv is "remove" then
        display dialog ("Rimuovere il token per " & target & "?") buttons {"Annulla", "Rimuovi"} default button 1 cancel button 1 with title "Git App"
        return "confirmed"
    end if
    set answer to display dialog ("Token di sola lettura per " & target & return & "Sostituisce il token precedente per questo server.") default answer "" with hidden answer buttons {"Annulla", "Salva"} default button 2 cancel button 1 with title "Git App"
    return text returned of answer
end run"""
    try:
        result = subprocess.run(
            ["/usr/bin/osascript", "-", base, "remove" if remove else "save"],
            input=script,
            capture_output=True,
            text=True,
            timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise ConnectionProblem("Finestra del Portachiavi non disponibile.") from None
    if result.returncode or not result.stdout.strip():
        raise ConnectionProblem("Operazione annullata.")
    return result.stdout.strip()


def manage(provider, server, operation):
    if not desktop_credentials():
        raise ConnectionProblem("Usa Git App installata sul Mac.")
    base = base_url(provider, server)
    from . import onepassword

    if operation in ("op_save", "op_remove"):
        message = onepassword.configure(base, operation == "op_remove")
    elif onepassword.reference(base, "status"):
        if operation == "status":
            message = "1Password attivo · riferimento configurato"
        else:
            raise ConnectionProblem("Scollega 1Password prima di modificare il token locale.")
    elif operation == "status":
        message = "Token configurato" if credential(base, "status") else "Nessun token"
    elif operation == "save":
        credential(base, "write", prompt(base, False))
        message = "Token salvato nel Portachiavi"
    elif operation == "remove":
        if prompt(base, True) != "confirmed":
            raise ConnectionProblem("Operazione annullata.")
        credential(base, "delete")
        message = "Token rimosso"
    else:
        raise ConnectionProblem("Operazione non disponibile.")
    return message + " · " + base
