"""Notre protocole d'application (partagé par le serveur et les clients).

Règles :
  * un message = une ligne de texte UTF-8 terminée par « \\n » ;
  * les champs sont séparés par « ; » ;
  * réponse simple  : OK;...      ou  ERREUR;message
  * réponse liste   : LISTE;n     suivie de n lignes de données.

Pourquoi un « \\n » à la fin ? TCP transporte un FLUX d'octets, pas des
messages : un recv() peut renvoyer la moitié d'un message, ou deux messages
collés. Le « \\n » nous dit où chaque message s'arrête.
"""

SEPARATEUR = ";"
FIN_MESSAGE = "\n"
ENCODAGE = "utf-8"
TAILLE_MAX_LIGNE = 64 * 1024   # protège le serveur contre une ligne sans fin


class ErreurProtocole(Exception):
    """Message mal formé ou trop long."""


def nettoyer(valeur):
    """Empêche un champ de casser le découpage (« ; » ou retour à la ligne)."""
    texte = "" if valeur is None else str(valeur)
    return texte.replace(SEPARATEUR, ",").replace("\r", " ").replace("\n", " ")


REGLE_MOT_DE_PASSE = ("au moins 8 caractères, dont une majuscule, un chiffre "
                      "et un caractère spécial (ex. @ # ! - _ .)")


def probleme_mot_de_passe(mdp):
    """Vérifie la règle de robustesse. Renvoie None si le mot de passe est correct,
    sinon une phrase qui explique ce qui manque."""
    manques = []
    if len(mdp) < 8:
        manques.append("au moins 8 caractères")
    if not any(c.isupper() for c in mdp):
        manques.append("une majuscule")
    if not any(c.isdigit() for c in mdp):
        manques.append("un chiffre")
    if not any(not c.isalnum() and not c.isspace() for c in mdp):
        manques.append("un caractère spécial (@ # ! - _ . …)")
    if SEPARATEUR in mdp or FIN_MESSAGE in mdp:
        return "Le mot de passe ne doit pas contenir « ; » (séparateur du protocole)"
    if manques:
        return "Mot de passe trop faible : il faut " + ", ".join(manques)
    return None


def construire(*champs):
    return SEPARATEUR.join(nettoyer(c) for c in champs)


def decouper(ligne):
    return ligne.split(SEPARATEUR)


def envoyer(sock, *champs):
    """Envoie un message d'une ligne sur un socket TCP."""
    sock.sendall((construire(*champs) + FIN_MESSAGE).encode(ENCODAGE))


def envoyer_lignes(sock, lignes):
    """Envoie plusieurs lignes déjà construites en un seul sendall()."""
    sock.sendall("".join(l + FIN_MESSAGE for l in lignes).encode(ENCODAGE))


class LecteurLignes:
    """Reconstitue les lignes à partir du flux TCP.

    Les octets reçus sont gardés dans un tampon ; on ne rend une ligne que
    lorsqu'on a vu son « \\n ».
    """

    def __init__(self, sock):
        self.sock = sock
        self.tampon = b""

    def lire_ligne(self):
        """Renvoie la ligne suivante (sans « \\n »), ou None si la connexion est fermée."""
        while b"\n" not in self.tampon:
            if len(self.tampon) > TAILLE_MAX_LIGNE:
                raise ErreurProtocole("Ligne trop longue")
            donnees = self.sock.recv(4096)
            if not donnees:          # b"" : l'autre côté a fermé la connexion
                return None
            self.tampon += donnees
        ligne, _, self.tampon = self.tampon.partition(b"\n")
        return ligne.decode(ENCODAGE, errors="replace").rstrip("\r")
