
export function creerAppel(tour, evenement) {
  // Copier le template HTML "appel"
  const modele = document.querySelector("#appel");
  const ligne = modele.content.firstElementChild.cloneNode(true);

  // Conserver l'identifiant de l'appel
  ligne.dataset.id = evenement.id;

  // Récupérer le nom de la fiche si possible
  const argumentsOutil = evenement.arguments;

  const nomFiche =
    argumentsOutil &&
    typeof argumentsOutil === "object"
      ? argumentsOutil.nom
      : null;

  // Afficher le titre de l'appel
  ligne.querySelector(".appel-titre").textContent =
    `${evenement.outil}${nomFiche ? ` — ${nomFiche}` : ""} — En cours`;

  // Afficher les arguments
  ligne.querySelector(".appel-arguments").textContent =
    typeof argumentsOutil === "string"
      ? argumentsOutil
      : JSON.stringify(argumentsOutil, null, 2);

  // Ajouter la ligne avant la réponse de l'assistant
  tour.querySelector(".message-assistant").before(ligne);
}


export function terminerAppel(tour, evenement) {
  // Retrouver la ligne correspondant à l'identifiant
  const ligne = [...tour.querySelectorAll(".appel-outil")]
    .find(element => element.dataset.id === evenement.id);

  if (!ligne) return;

  // Déterminer le statut
  const statut = evenement.statut === "execute"
    ? "Exécuté"
    : "Refusé";

  // Mettre à jour le titre
  const titre = ligne.querySelector(".appel-titre");

  titre.textContent = titre.textContent.replace(
    / — En cours$/,
    ` — ${statut}`
  );

  // Afficher le résultat reçu du serveur
  ligne.querySelector(".appel-resultat").textContent =
    evenement.resultat;
}
