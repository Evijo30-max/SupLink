"""Client en ligne de commande (menu dans le terminal).

Lancement :  python client.py [ip_du_serveur] [port]
Exemple   :  python client.py 192.168.1.10

Le client ouvre :
  * une connexion TCP vers le serveur pour envoyer les commandes ;
  * un socket UDP (port choisi par le système) pour recevoir les alertes
    en temps réel. Il donne ce port au serveur dans le message LOGIN.
"""
import getpass
import socket
import sys
import threading
import time

import config
import protocole


# =======================================================================
#  Partie réseau
# =======================================================================

class ClientReseau:
    def __init__(self, hote, port):
        self.sock = socket.create_connection((hote, port), timeout=10)
        self.sock.settimeout(120)     # un SCAN peut prendre un peu de temps
        self.ip_serveur = self.sock.getpeername()[0]
        self.lecteur = protocole.LecteurLignes(self.sock)
        self.verrou = threading.Lock()

    def requete(self, *champs):
        """Envoie une commande et lit la réponse.

        Renvoie (statut, champs, lignes) :
          OK;a;b        -> ("OK", ["a", "b"], [])
          ERREUR;msg    -> ("ERREUR", ["msg"], [])
          LISTE;n + n lignes -> ("OK", [], [[...], [...]])
        """
        with self.verrou:
            protocole.envoyer(self.sock, *champs)
            reponse = protocole.decouper(self._lire())
            if reponse[0] == "LISTE":
                lignes = [protocole.decouper(self._lire()) for _ in range(int(reponse[1]))]
                return "OK", [], lignes
            return reponse[0], reponse[1:], []

    def _lire(self):
        ligne = self.lecteur.lire_ligne()
        if ligne is None:
            raise ConnectionError("Le serveur a fermé la connexion")
        return ligne

    def fermer(self):
        self.sock.close()


def chercher_serveurs(delai=1.5):
    """Trouve les serveurs SupLink du réseau local, sans connaître leur adresse.

    On envoie en UDP BROADCAST (à tous les appareils du réseau) la question
    « SUPLINK_RECHERCHE ». Chaque serveur répond directement à notre socket
    « SUPLINK_SERVEUR;nom_du_poste;port_tcp;ip ». Son adresse IP est celle
    d'où vient la réponse (recvfrom) ou celle qu'il annonce. Renvoie une liste de dictionnaires.
    """
    question = protocole.construire("SUPLINK_RECHERCHE").encode(protocole.ENCODAGE)
    trouves = {}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)   # autorise l'envoi en broadcast
        s.settimeout(0.3)
        destinations = ["255.255.255.255", "127.0.0.1"]           # tout le réseau + ce poste
        try:
            import reseau
            destinations.append(reseau.broadcast_local())         # ex. 192.168.1.255
        except Exception:
            pass
        for destination in destinations:
            try:
                s.sendto(question, (destination, config.PORT_DECOUVERTE))
            except OSError:
                pass
        fin = time.time() + delai
        while time.time() < fin:            # on écoute les réponses pendant « delai » secondes
            try:
                donnees, (ip, _) = s.recvfrom(1024)
            except socket.timeout:
                continue
            except OSError:
                break
            champs = protocole.decouper(donnees.decode(protocole.ENCODAGE, errors="replace"))
            if len(champs) >= 3 and champs[0] == "SUPLINK_SERVEUR" and champs[2].isdigit():
                # Un même serveur peut répondre plusieurs fois (une par carte réseau) : on regroupe.
                serveur = trouves.setdefault((champs[1], champs[2]),
                                             {"nom": champs[1], "port": int(champs[2]), "adresses": set()})
                serveur["adresses"].add(ip)
                if len(champs) > 3 and adresse_ipv4(champs[3]):       # IP annoncée par le serveur
                    serveur["adresses"].add(champs[3])
    for serveur in trouves.values():
        serveur["ip"] = meilleure_adresse(serveur.pop("adresses"))
    return sorted(trouves.values(), key=lambda t: t["ip"])


def adresse_ipv4(texte):
    try:
        socket.inet_aton(texte)
        return texte.count(".") == 3
    except OSError:
        return False


def meilleure_adresse(adresses):
    """Parmi les adresses d'un serveur, celle qui est sur NOTRE réseau local (même /24),
    sinon une adresse du réseau, sinon 127.0.0.1 (serveur sur ce poste)."""
    import ipaddress
    try:
        import reseau
        notre_reseau = ipaddress.ip_network(reseau.reseau_local(), strict=False)
    except Exception:
        notre_reseau = None

    def priorite(ip):
        if notre_reseau and ipaddress.ip_address(ip) in notre_reseau:
            return 0
        return 2 if ip.startswith("127.") else 1
    return min(adresses, key=lambda ip: (priorite(ip), ip))


class EcouteurAlertes(threading.Thread):
    """Thread qui attend les datagrammes UDP du serveur et les affiche."""

    def __init__(self, ip_serveur, callback=None):
        super().__init__(daemon=True, name="alertes-udp")
        self.ip_serveur = ip_serveur
        self.callback = callback                 # fonction(champs) ; None = affichage terminal
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("", 0))                  # 0 = le système choisit un port libre
        self.port = self.sock.getsockname()[1]

    def arreter(self):
        self.sock.close()                        # recvfrom() lève OSError : le thread se termine

    def run(self):
        while True:
            try:
                donnees, expediteur = self.sock.recvfrom(4096)
            except OSError:
                return
            # UDP n'a pas de connexion : n'importe qui peut nous écrire.
            # On ignore ce qui ne vient pas du serveur.
            if expediteur[0] != self.ip_serveur:
                continue
            champs = protocole.decouper(donnees.decode(protocole.ENCODAGE, errors="replace"))
            if self.callback:
                self.callback(champs)
            elif champs[0] == "ALERTE" and len(champs) >= 5:
                _, equip, service, message, urgence = champs[:5]
                print(f"\n\a*** ALERTE [{urgence}] {equip} - {service} : {message} ***")
            elif champs[0] == "NOUVEL_APPAREIL" and len(champs) >= 5:
                _, ip, mac, fab, type_ = champs[:5]
                nom = f" « {champs[5]} »" if len(champs) > 5 and champs[5] else ""
                print(f"\n*** Nouvel appareil trouvé : {ip}{nom} {mac} ({fab}, {type_}). "
                      f"Voulez-vous l'enregistrer ? (menu Réseau) ***")
            else:
                print(f"\n*** Notification : {';'.join(champs)} ***")


# =======================================================================
#  Affichage et saisie
# =======================================================================

def demander(question, obligatoire=True):
    while True:
        valeur = input(f"{question} : ").strip()
        if valeur or not obligatoire:
            return valeur
        print("  (valeur obligatoire)")


def choisir(question, options):
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")
    while True:
        choix = input(f"{question} : ").strip()
        if choix.isdigit() and 1 <= int(choix) <= len(options):
            return options[int(choix) - 1]


def afficher_tableau(entetes, lignes, colonnes=None):
    if colonnes is not None:
        lignes = [[l[i] if i < len(l) else "" for i in colonnes] for l in lignes]
    if not lignes:
        print("  (aucun résultat)")
        return
    largeurs = [max(len(str(x)) for x in col) for col in zip(entetes, *lignes)]
    ligne_fmt = " | ".join(f"{{:<{w}}}" for w in largeurs)
    print(ligne_fmt.format(*entetes))
    print("-+-".join("-" * w for w in largeurs))
    for l in lignes:
        print(ligne_fmt.format(*l))
    print(f"  {len(lignes)} ligne(s)")


def afficher_resultat(statut, champs):
    message = " - ".join(c for c in champs if c)
    print(("OK : " if statut == "OK" else "ERREUR : ") + message)


def envoyer(client, *champs):
    statut, reponse, _ = client.requete(*champs)
    afficher_resultat(statut, reponse)


def lister(client, entetes, *champs, colonnes=None):
    statut, reponse, lignes = client.requete(*champs)
    if statut != "OK":
        afficher_resultat(statut, reponse)
    else:
        afficher_tableau(entetes, lignes, colonnes)


# =======================================================================
#  Actions du menu
# =======================================================================

ENTETES_EQUIP = ["ID", "Type", "Marque", "Service", "État", "IP", "MAC", "Fabricant", "Supervisé"]
COLONNES_EQUIP = [0, 1, 2, 4, 5, 6, 7, 8, 9]


def voir_services(c, role):
    lister(c, ["ID", "Nom", "Localisation", "Équipements"], "LIST_SERVICES")


def ajouter_service(c, role):
    envoyer(c, "ADD_SERVICE", demander("Nom"), demander("Localisation", False))


def supprimer_service(c, role):
    envoyer(c, "DEL_SERVICE", demander("ID du service"))


def voir_equipements(c, role):
    service = "" if role == "chef_service" else demander("ID du service (vide = tous)", False)
    lister(c, ENTETES_EQUIP, "LIST_EQUIP", service or "*", colonnes=COLONNES_EQUIP)


def compter(c, role):
    service = "" if role == "chef_service" else demander("ID du service (vide = tous)", False)
    lister(c, ["Service", "Nombre", "Hors service"], "COUNT", service or "*")


def rechercher(c, role):
    lister(c, ENTETES_EQUIP, "SEARCH", demander("Texte à chercher"), colonnes=COLONNES_EQUIP)


def ajouter_equipement(c, role):
    envoyer(c, "ADD_EQUIP", demander("Type (Ordinateur, Imprimante...)"), demander("Marque/modèle"),
            demander("Numéro de série", False), demander("ID du service"),
            demander("Date d'acquisition (AAAA-MM-JJ)", False),
            demander("Adresse IP (vide si aucune)", False), demander("Adresse MAC (vide si inconnue)", False))


def modifier_equipement(c, role):
    id_equip = demander("ID de l'équipement")
    champ = choisir("Champ à modifier", ["type", "marque", "numero_serie", "service_id",
                                         "date_acquisition", "etat", "adresse_ip", "adresse_mac", "supervise"])
    if champ == "etat":
        valeur = choisir("Nouvel état", ["fonctionnel", "en panne", "en maintenance", "hors ligne"])
    elif champ == "supervise":
        valeur = choisir("Surveiller cet équipement ?", ["oui", "non"])
    else:
        valeur = demander("Nouvelle valeur", False)
    envoyer(c, "MOD_EQUIP", id_equip, champ, valeur)


def supprimer_equipement(c, role):
    envoyer(c, "DEL_EQUIP", demander("ID de l'équipement"))


def voir_utilisateurs(c, role):
    lister(c, ["ID", "Nom", "Login", "Rôle", "Service"], "LIST_USERS")


def ajouter_utilisateur(c, role):
    nom, login = demander("Nom complet"), demander("Login")
    print("  Règle : " + protocole.REGLE_MOT_DE_PASSE)
    while True:
        mdp = getpass.getpass("Mot de passe : ")
        probleme = protocole.probleme_mot_de_passe(mdp)
        if probleme is None:
            break
        print("  " + probleme)
    nouveau_role = choisir("Rôle", ["administrateur", "chef_service", "maintenance"])
    service = demander("ID du service" + ("" if nouveau_role == "chef_service" else " (facultatif)"),
                       nouveau_role == "chef_service")
    envoyer(c, "ADD_USER", nom, login, mdp, nouveau_role, service)


def declarer_panne(c, role):
    envoyer(c, "DECLARE_PANNE", demander("ID de l'équipement"), demander("Description"),
            choisir("Urgence", ["faible", "moyenne", "urgente"]))


def voir_pannes(c, role):
    tous = choisir("Afficher", ["pannes en cours", "toutes les pannes"]) == "toutes les pannes"
    lister(c, ["ID", "Équipement", "Service", "Date", "Description", "Urgence", "Statut", "Déclarant"],
           "LIST_PANNES", "tous" if tous else "")


def changer_etat_panne(c, role):
    envoyer(c, "UPDATE_PANNE", demander("ID de la panne"),
            choisir("Nouveau statut", ["signalee", "en cours", "resolue"]))


def voir_alertes(c, role):
    lister(c, ["Date", "Type", "Équipement", "Service", "Message", "Urgence"],
           "LIST_ALERTES", demander("Nombre d'alertes (vide = 20)", False))


ENTETES_APPAREILS = ["IP", "Nom", "MAC", "Fabricant", "Type probable", "En ligne", "Statut", "Ports ouverts"]


def scanner_reseau(c, role):
    cible = demander("Réseau à scanner, ex. 192.168.1.0/24 (vide = réseau du serveur)", False)
    print("Scan en cours (ping, ARP, puis noms et services de chaque appareil), patientez...")
    lister(c, ENTETES_APPAREILS, "SCAN", cible, colonnes=range(8))


def voir_appareils(c, role):
    statut, reponse, lignes = c.requete("LIST_APPAREILS")
    if statut != "OK":
        afficher_resultat(statut, reponse)
        return
    afficher_tableau(ENTETES_APPAREILS, lignes, range(8))
    print(f"  {sum(1 for l in lignes if l[5] == 'oui')}/{len(lignes)} en ligne")


def voir_detectes(c, role):
    lister(c, ["IP", "MAC", "Fabricant", "Type probable", "Nom"], "LIST_DETECTES")


def fiche_appareil(c, role, commande="DETAIL_APPAREIL"):
    statut, reponse, lignes = c.requete(commande, demander("IP de l'appareil"))
    if statut != "OK":
        afficher_resultat(statut, reponse)
        return
    for l in lignes:
        if l[0] == "INFO":
            print(f"  {l[1]:<22} {l[2]}")
    services = [l[1:] for l in lignes if l[0] == "SERVICE"]
    print("\n  Services :")
    afficher_tableau(["Port", "Service", "Annonce"], services)


def analyser_appareil(c, role):
    print("Analyse en cours (noms DNS/NetBIOS/mDNS + ports)...")
    fiche_appareil(c, role, "ANALYSER_APPAREIL")


def reveiller(c, role):
    envoyer(c, "REVEILLER", demander("Adresse MAC ou IP de l'ordinateur à allumer"))


def valider_appareil(c, role):
    envoyer(c, "VALIDER_APPAREIL", demander("IP de l'appareil"), demander("Type"),
            demander("ID du service"), demander("Marque (vide = fabricant détecté)", False))


MENUS = {
    "administrateur": [
        ("Services : lister", voir_services),
        ("Services : ajouter", ajouter_service),
        ("Services : supprimer", supprimer_service),
        ("Équipements : lister", voir_equipements),
        ("Équipements : compter par service", compter),
        ("Équipements : rechercher", rechercher),
        ("Équipements : ajouter", ajouter_equipement),
        ("Équipements : modifier", modifier_equipement),
        ("Équipements : supprimer", supprimer_equipement),
        ("Utilisateurs : lister", voir_utilisateurs),
        ("Utilisateurs : ajouter", ajouter_utilisateur),
        ("Pannes : déclarer", declarer_panne),
        ("Pannes : lister", voir_pannes),
        ("Pannes : changer le statut", changer_etat_panne),
        ("Réseau : scanner", scanner_reseau),
        ("Réseau : tous les appareils vus", voir_appareils),
        ("Réseau : appareils détectés non enregistrés", voir_detectes),
        ("Réseau : fiche d'un appareil", fiche_appareil),
        ("Réseau : analyser à nouveau un appareil", analyser_appareil),
        ("Réseau : enregistrer un appareil détecté", valider_appareil),
        ("Réseau : réveiller un PC (Wake on LAN)", reveiller),
        ("Journal des alertes", voir_alertes),
    ],
    "chef_service": [
        ("Équipements de mon service", voir_equipements),
        ("Compter les équipements de mon service", compter),
        ("Rechercher un équipement", rechercher),
        ("Déclarer une panne", declarer_panne),
        ("Pannes de mon service", voir_pannes),
    ],
    "maintenance": [
        ("Pannes", voir_pannes),
        ("Changer le statut d'une panne", changer_etat_panne),
        ("Journal des alertes", voir_alertes),
        ("Équipements", voir_equipements),
        ("Rechercher un équipement", rechercher),
        ("Déclarer une panne", declarer_panne),
        ("Réveiller un PC (Wake on LAN)", reveiller),
    ],
}


def boucle_menu(client, role):
    actions = MENUS[role]
    while True:
        print(f"\n===== Menu {role} =====")
        for i, (libelle, _) in enumerate(actions, 1):
            print(f"  {i:2}. {libelle}")
        print("   0. Quitter")
        choix = input("Votre choix : ").strip()
        if choix == "0":
            return
        if choix.isdigit() and 1 <= int(choix) <= len(actions):
            print()
            actions[int(choix) - 1][1](client, role)


# =======================================================================
#  Programme principal
# =======================================================================

def choisir_serveur():
    """Sans adresse en argument : on cherche les serveurs du réseau (UDP broadcast)."""
    print("Recherche des serveurs SupLink sur le réseau (UDP broadcast, port "
          f"{config.PORT_DECOUVERTE})...")
    serveurs = chercher_serveurs()
    if not serveurs:
        print(f"  Aucun serveur trouvé : essai avec {config.SERVEUR_PAR_DEFAUT}.")
        return config.SERVEUR_PAR_DEFAUT, config.PORT_TCP
    if len(serveurs) == 1:
        s = serveurs[0]
        print(f"  Serveur trouvé : {s['nom']} ({s['ip']}:{s['port']})")
        return s["ip"], s["port"]
    s = serveurs[[f"{s['nom']} ({s['ip']}:{s['port']})" for s in serveurs].index(
        choisir("Serveur", [f"{s['nom']} ({s['ip']}:{s['port']})" for s in serveurs]))]
    return s["ip"], s["port"]


def main():
    if len(sys.argv) > 1:
        hote = sys.argv[1]
        port = int(sys.argv[2]) if len(sys.argv) > 2 else config.PORT_TCP
    else:
        hote, port = choisir_serveur()
    try:
        client = ClientReseau(hote, port)
    except OSError as e:
        print(f"Impossible de joindre le serveur {hote}:{port} ({e})")
        return
    print(f"Connecté au serveur {hote}:{port}")

    ecouteur = EcouteurAlertes(client.ip_serveur)
    ecouteur.start()

    try:
        while True:
            login = demander("Identifiant")
            mdp = getpass.getpass("Mot de passe : ")
            statut, champs, _ = client.requete("LOGIN", login, mdp, ecouteur.port)
            afficher_resultat(statut, champs[:1])
            if statut == "OK":
                break
        boucle_menu(client, champs[1])
        client.requete("LOGOUT")
    except (ConnectionError, OSError) as e:
        print(f"\nConnexion au serveur perdue : {e}")
    except (KeyboardInterrupt, EOFError):
        print()
    finally:
        client.fermer()
        print("Au revoir.")


if __name__ == "__main__":
    main()
