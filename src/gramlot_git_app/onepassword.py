"""Resolve a single token field on demand in the installed desktop app."""

from base64 import urlsafe_b64encode, urlsafe_b64decode
from pathlib import Path
import os
import subprocess

from .accounts import ConnectionProblem, desktop_credentials

SERVICE = b"it.softwell.gramlotx.gitapp.op-reference"
BINARIES = (Path("/opt/homebrew/bin/op"), Path("/usr/local/bin/op"))


def validate(reference):
    parts = reference.removeprefix("op://").split("/")
    if (
        not reference.startswith("op://")
        or len(parts) not in (3, 4)
        or len(reference) > 1024
        or not reference.isprintable()
        or any(not part.strip() or part in (".", "..") for part in parts)
        or any(c in reference for c in "?#")
    ):
        raise ConnectionProblem(
            "Usa op://cassaforte/elemento/campo, con eventuale sezione prima del campo."
        )
    return reference


def reference(base, action="read", value=""):
    if not desktop_credentials():
        raise ConnectionProblem("1Password è disponibile solo nell’app installata.")
    from providers import system_credential

    # GramlotX Keychain values must contain printable ASCII without spaces.
    encoded = urlsafe_b64encode(validate(value).encode()).decode() if action == "write" else ""
    try:
        result = system_credential(SERVICE, base, action, encoded)
        if action == "read" and result:
            return validate(urlsafe_b64decode(result).decode())
        return result
    except (ValueError, OSError):
        raise ConnectionProblem(
            "Impossibile leggere o aggiornare il riferimento 1Password."
        ) from None


def binary():
    for path in BINARIES:
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
    raise ConnectionProblem("CLI 1Password non trovata. Installa op per macOS.")


def resolve(ref):
    if not desktop_credentials():
        raise ConnectionProblem("1Password è disponibile solo nell’app installata.")
    # Use the desktop identity, never an inherited service account or Connect server.
    env = {
        k: os.environ[k]
        for k in ("HOME", "USER", "LOGNAME", "LANG", "TMPDIR", "PATH")
        if k in os.environ
    }
    try:
        result = subprocess.run(
            [binary(), "read", "--no-newline", validate(ref)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=45,
            env=env,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise ConnectionProblem("CLI 1Password non disponibile o tempo scaduto.") from None
    if result.returncode:
        raise ConnectionProblem(
            "Lettura 1Password non riuscita. Controlla il riferimento e autorizza la CLI nell’app 1Password."
        )
    if not 0 < len(result.stdout) <= 16384 or any(x < 33 or x > 126 for x in result.stdout):
        raise ConnectionProblem("Il campo 1Password non contiene un token valido.")
    return result.stdout.decode("ascii")


def configure(base, remove=False):
    if not desktop_credentials():
        raise ConnectionProblem("Usa Git App installata sul Mac.")
    if not remove:
        binary()
    script = """on run argv
    set target to item 1 of argv
    if item 2 of argv is "remove" then
        display dialog ("Scollegare 1Password per " & target & "? Il token locale, se presente, tornerà attivo.") buttons {"Annulla", "Scollega"} default button 1 cancel button 1 with title "Git App"
        return "confirmed"
    end if
    set answer to display dialog ("Riferimento 1Password per " & target & return & "Incolla solo op://cassaforte/elemento/campo. Il token sarà inviato a questo server.") default answer "" buttons {"Annulla", "Collega"} default button 2 cancel button 1 with title "Git App"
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
        raise ConnectionProblem("Finestra di configurazione non disponibile.") from None
    if result.returncode or not result.stdout.strip():
        raise ConnectionProblem("Operazione annullata.")
    if remove:
        if result.stdout.strip() != "confirmed":
            raise ConnectionProblem("Operazione annullata.")
        reference(base, "delete")
        return "1Password scollegato"
    reference(base, "write", result.stdout.strip())
    return "Riferimento 1Password salvato. Premi Collega per accedere"
