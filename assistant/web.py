"""Adaptateur HTTP de l’assistant des fiches support."""

import json
import mimetypes
from dataclasses import dataclass, field
from threading import Lock
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from assistant import client, conversation, outils
from assistant.configuration import RACINE, charger_configuration, charger_limites

INTERFACE = RACINE / "web"
MODULES_NPM = RACINE / "node_modules"
mimetypes.add_type("text/javascript", ".mjs")
ERREUR_SERVICE = "Le service d’IA n’a pas pu répondre."
QUESTION_NON_ENREGISTREE = "La question n’a pas été ajoutée à la conversation : tu peux la renvoyer."


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    fiche: str | None = Field(default=None, max_length=255)

    @field_validator("question", mode="before")
    @classmethod
    def retirer_espaces(cls, valeur):
        return valeur.strip() if isinstance(valeur, str) else valeur


@dataclass
class ConversationWeb:
    messages: list
    verrou: Lock = field(default_factory=Lock)


def refuser_ecrasement(nom):
    return False


def ignorer_signal(texte):
    pass


def format_sse(evenement):
    """Écrit un événement au format SSE : son type, ses données en JSON, puis une ligne vide."""
    return f"event: {evenement['type']}\ndata: {json.dumps(evenement, ensure_ascii=False)}\n\n"


def creer_application(*, configuration=None, limites=None):
    configuration = charger_configuration() if configuration is None else configuration
    limites = charger_limites() if limites is None else limites
    service = client.creer_client(configuration, limites)
    conversations = {}
    app = FastAPI(title="Assistant des fiches support Batifact")
    app.mount("/static", StaticFiles(directory=INTERFACE), name="static")
    # Paquets installés par npm install. La table d’import de index.html y pointe.
    app.mount("/modules", StaticFiles(directory=MODULES_NPM, check_dir=False), name="modules")

    @app.get("/", include_in_schema=False)
    def accueil():
        return FileResponse(INTERFACE / "index.html")

    @app.get("/api/fiches")
    def lister_fiches() -> list[str]:
        return outils.lister_fiches(limites)

    @app.post("/api/conversations", status_code=201)
    def ouvrir_conversation() -> dict[str, UUID]:
        identifiant = uuid4()
        conversations[identifiant] = ConversationWeb(conversation.nouvelle_conversation(limites))
        return {"id": identifiant}

    # BAT-2 : garde la proposition dans la conversation sans modifier la fiche.
    def suivre_tour(session, question):
        """Transmet chaque événement du tour dès que la boucle le produit."""
        with session.verrou:
            messages = session.messages.copy()
            try:
                for evenement in conversation.poser(
                    question, messages, service, configuration["modele"], limites,
                    refuser_ecrasement, ignorer_signal,
                ):
                    yield format_sse(evenement)
            except client.ServiceIndisponible:
                yield format_sse({"type": "erreur", "message": f"{ERREUR_SERVICE} {QUESTION_NON_ENREGISTREE}"})
                return
            except conversation.LimiteAtteinte as erreur:
                yield format_sse({"type": "erreur", "message": f"{erreur} {QUESTION_NON_ENREGISTREE}"})
                return
            session.messages = messages

    @app.post(
        "/api/conversations/{identifiant}/questions",
        response_class=StreamingResponse,
        responses={200: {"content": {"text/event-stream": {}}, "description": "Événements du tour, au format SSE."}},
    )
    def poser_question(identifiant: UUID, demande: Question):
        session = conversations.get(identifiant)
        if session is None:
            raise HTTPException(404, "Conversation introuvable. Ouvre une nouvelle conversation.")
        question = demande.question
        if demande.fiche:
            try:
                question = conversation.joindre_fiche(demande.fiche, question, limites)
            except outils.AccesRefuse as erreur:
                raise HTTPException(400, str(erreur)) from erreur
        # Les erreurs détectées avant le flux gardent leur statut HTTP. Après, elles deviennent des événements.
        return StreamingResponse(suivre_tour(session, question), media_type="text/event-stream")

    # BAT-2 : traite le choix dans une route POST distincte, sans rappeler le modèle.
    return app
