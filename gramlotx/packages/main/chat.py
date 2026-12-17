"""Session-only Git App conversation. Only typed chat turns enter the prompt."""

import asyncio
import json
import os
from pathlib import Path

from gramlot import ChatPageStore

from .accounts import desktop_credentials

HELP = "Per esplorare i repository espandi un’organizzazione a sinistra. Per leggere da GitHub o Forgejo premi l’icona del collegamento in alto. Per i dati locali scegli Tutte le tabelle."


def models():
    if not desktop_credentials():
        return {}
    import llm

    return llm.configured(Path(os.environ["GRAMLOTX_HOME"]))


def answer(model, history, text):
    if model not in models():
        raise ValueError("Unavailable model")
    from studio_assistant import request_model

    prompt = (
        "Sei l’assistente di Git App. Rispondi nella lingua dell’utente. "
        "Puoi spiegare Git e aiutare a interpretare il testo fornito. "
        "Non hai accesso ai dati dell’app. Non usare strumenti, non leggere file, "
        "non eseguire comandi. Restituisci solo una risposta testuale in answer e files vuoto. "
        "Conversazione in formato JSON: "
        + json.dumps({"history": history, "question": text}, ensure_ascii=False)
    )
    result = request_model(Path(os.environ["GRAMLOTX_HOME"]) / "projects" / "gitapp", model, prompt)
    if not isinstance(result.get("answer"), str) or not result["answer"].strip():
        raise ValueError("Missing answer")
    return result["answer"]


class GitChatStore(ChatPageStore):
    def main(self, root):
        super().main(root)
        self.turns = []

    def reset_conversation(self, chat_id):
        self.turns.clear()
        super().reset_conversation(chat_id)

    def conversation_authors(self):
        return "Tu", "Git App"

    async def process_message(self, text):
        if text.strip() == "/aiuto":
            return HELP
        model = self.request_model
        if not model or model == "offline":
            return "Per usare un modello apri Git App sul Mac e configura LLM in GramlotX. Digita /aiuto per la guida locale."
        if len(text) > 8000:
            return "Riduci il messaggio a 8.000 caratteri."
        history = [(q, a) for m, q, a in self.turns if m == model]
        try:
            response = await asyncio.to_thread(answer, model, history, text)
        except Exception:
            return "Risposta non disponibile. Controlla il modello e l’accesso in GramlotX → LLM, poi riprova."
        self.turns = (self.turns + [(model, text[:2000], response[:4000])])[-5:]
        return response
