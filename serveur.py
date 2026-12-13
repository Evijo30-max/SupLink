"""Serveur central de SupLink, la gestion des équipements de Sup'PTIC.

Ce que fait le serveur :
  * socket TCP (port config.PORT_TCP) : reçoit les commandes, un thread par client ;
  * socket UDP : envoie les alertes en temps réel aux clients abonnés ;
  * thread « surveillance » : ping régulier des équipements supervisés ;
  * thread « scan-auto » : scan régulier du réseau pour trouver les nouveaux appareils.

Lancement :  python serveur.py
"""
import ipaddress
import json
import logging
import os
import socket
import sqlite3
import sys
import threading
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import config
import database as bd
import identification
import oui
import protocole
import reseau

ADMIN, CHEF, MAINT = "administrateur", "chef_service", "maintenance"
TOUS = {ADMIN, CHEF, MAINT}
ETATS = ("fonctionnel", "en panne", "en maintenance", "hors ligne")
URGENCES = ("faible", "moyenne", "urgente")
STATUTS = ("signalee", "en cours", "resolue")

journal = logging.getLogger("serveur")
journal_alertes = logging.getLogger("serveur.alertes")


def configurer_journal():
    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter("%(asctime)s [%(threadName)s] %(message)s", "%H:%M:%S"))
    journal.addHandler(console)
    journal.setLevel(logging.INFO)
    # Les alertes vont aussi dans un fichier (une ligne = date;ALERTE;...)
    fichier = logging.FileHandler(config.FICHIER_JOURNAL, encoding="utf-8")
    fichier.setFormatter(logging.Formatter("%(asctime)s;%(message)s", "%Y-%m-%d %H:%M:%S"))
    journal_alertes.addHandler(fichier)


def maintenant():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# =======================================================================
#  Notifications UDP
# =======================================================================

class Abonnes:
    """Clients connectés qui veulent recevoir les notifications UDP.

    Au LOGIN, le client donne le port UDP sur lequel il écoute ; l'IP est
    celle de sa connexion TCP. Le dictionnaire est partagé entre threads,
    d'où le verrou.
    """

    def __init__(self):
        self._verrou = threading.Lock()
        self._abonnes = {}   # session -> (role, (ip, port))

    def ajouter(self, session, role, adresse):
        with self._verrou:
            self._abonnes[session] = (role, adresse)

    def retirer(self, session):
        with self._verrou:
            self._abonnes.pop(session, None)

    def adresses(self, roles):
        with self._verrou:
            return [adr for role, adr in self._abonnes.values() if role in roles]


abonnes = Abonnes()
sock_udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)


def notifier(roles, *champs):
    """Envoie un datagramme UDP à chaque client abonné ayant un des rôles donnés."""
    message = protocole.construire(*champs)
    donnees = message.encode(protocole.ENCODAGE)
    for adresse in abonnes.adresses(roles):
        try:
            sock_udp.sendto(donnees, adresse)
        except OSError as e:
            journal.warning("Alerte UDP non envoyée à %s : %s", adresse, e)
    return message


def alerter(equipement, message, urgence):
    """Alerte immédiate vers la maintenance (et l'admin) + trace dans le journal."""
    texte = notifier({MAINT, ADMIN}, "ALERTE", nom_equipement(equipement),
                     equipement["service"], message, urgence)
    journal_alertes.warning(texte)   # fichier alertes.log + console


# =======================================================================
#  Outils
# =======================================================================

class ErreurClient(Exception):
    """Erreur à renvoyer au client sous la forme ERREUR;message."""


def ok(*champs):
    return protocole.construire("OK", *champs)


def erreur(message):
    return protocole.construire("ERREUR", message)


def liste(lignes):
    lignes = [protocole.construire(*l) for l in lignes]
    return [protocole.construire("LISTE", len(lignes))] + lignes


def exiger(args, n, usage):
    if len(args) < n or any(not a.strip() for a in args[:n]):
        raise ErreurClient(f"Paramètres manquants. Usage : {usage}")


def entier(valeur, nom):
    try:
        return int(valeur)
    except ValueError:
        raise ErreurClient(f"{nom} doit être un nombre") from None


def verifier_service(service_id):
    if bd.lire_un("SELECT 1 FROM service WHERE id = ?", (service_id,)) is None:
        raise ErreurClient(f"Service {service_id} introuvable")


def verifier_ip(ip):
    if ip and not reseau.adresse_valide(ip):
        raise ErreurClient(f"Adresse IP invalide : {ip}")
    return ip or None


def verifier_mac(mac):
    if not mac:
        return None
    try:
        return oui.normaliser_mac(mac)
    except ValueError as e:
        raise ErreurClient(str(e)) from None


SQL_EQUIP = """
SELECT e.id, e.type, e.marque, e.numero_serie, e.service_id, COALESCE(s.nom, '-') AS service,
       e.date_acquisition, e.etat, e.adresse_ip, e.adresse_mac, e.fabricant, e.supervise,
       e.derniere_reponse
FROM equipement e LEFT JOIN service s ON s.id = e.service_id
"""


def ligne_equip(e):
    return [e["id"], e["type"], e["marque"] or "", e["numero_serie"] or "", e["service"],
            e["etat"], e["adresse_ip"] or "", e["adresse_mac"] or "", e["fabricant"] or "",
            "oui" if e["supervise"] else "non", e["derniere_reponse"] or ""]


def nom_equipement(e):
    return f"{e['type']} {e['marque'] or ''}".strip() + f" (#{e['id']})"


def lire_equipement(id_equip):
    e = bd.lire_un(SQL_EQUIP + " WHERE e.id = ?", (id_equip,))
    if e is None:
        raise ErreurClient(f"Équipement {id_equip} introuvable")
    return e


def creer_panne(equip_id, description, urgence, declarant_id, nouvel_etat):
    """Ajoute la panne ET change l'état de l'équipement dans une seule transaction."""
    with bd.transaction() as conn:
        cur = conn.execute(
            "INSERT INTO panne (equipement_id, date, description, urgence, statut, declarant_id) "
            "VALUES (?, ?, ?, ?, 'signalee', ?)",
            (equip_id, maintenant(), description, urgence, declarant_id))
        conn.execute("UPDATE equipement SET etat = ? WHERE id = ?", (nouvel_etat, equip_id))
        return cur.lastrowid


# =======================================================================
#  Commandes du protocole
#  Chaque fonction reçoit (session, arguments) et renvoie une ou plusieurs lignes.
# =======================================================================

# ---- Connexion ---------------------------------------------------------

def cmd_login(s, args):
    exiger(args, 2, "LOGIN;login;mot_de_passe[;port_udp]")
    u = bd.lire_un("SELECT * FROM utilisateur WHERE login = ?", (args[0],))
    if u is None or not bd.verifier_mdp(args[1], u["mot_de_passe"]):
        journal.warning("Échec de connexion pour '%s' depuis %s", args[0], s.adresse[0])
        raise ErreurClient("Identifiant ou mot de passe incorrect")
    s.utilisateur = u
    if len(args) >= 3 and args[2].strip():
        abonnes.ajouter(s, u["role"], (s.adresse[0], entier(args[2], "port_udp")))
    journal.info("%s connecté (%s)", u["login"], u["role"])
    return ok(f"Bienvenue {u['nom']}", u["role"], u["service_id"] or "")


def cmd_logout(s, args):
    abonnes.retirer(s)
    s.utilisateur = None
    return ok("Au revoir")


# ---- Services ----------------------------------------------------------

def cmd_add_service(s, args):
    exiger(args, 1, "ADD_SERVICE;nom;localisation")
    localisation = args[1] if len(args) > 1 else ""
    id_service, _ = bd.executer("INSERT INTO service (nom, localisation) VALUES (?, ?)",
                                (args[0].strip(), localisation))
    return ok("Service créé", id_service)


def cmd_list_services(s, args):
    lignes = bd.lire("""
        SELECT s.id, s.nom, s.localisation, COUNT(e.id) AS nb
        FROM service s LEFT JOIN equipement e ON e.service_id = s.id
        GROUP BY s.id ORDER BY s.nom""")
    return liste([r["id"], r["nom"], r["localisation"] or "", r["nb"]] for r in lignes)


def cmd_del_service(s, args):
    exiger(args, 1, "DEL_SERVICE;id")
    id_service = entier(args[0], "id")
    if bd.lire_un("SELECT 1 FROM equipement WHERE service_id = ?", (id_service,)):
        raise ErreurClient("Ce service possède encore des équipements")
    if bd.lire_un("SELECT 1 FROM utilisateur WHERE service_id = ?", (id_service,)):
        raise ErreurClient("Des utilisateurs sont encore rattachés à ce service")
    _, n = bd.executer("DELETE FROM service WHERE id = ?", (id_service,))
    if n == 0:
        raise ErreurClient("Service introuvable")
    return ok("Service supprimé")


# ---- Utilisateurs ------------------------------------------------------

def cmd_add_user(s, args):
    exiger(args, 4, "ADD_USER;nom;login;mot_de_passe;role[;service_id]")
    nom, login, mdp, role = (a.strip() for a in args[:4])
    if role not in TOUS:
        raise ErreurClient(f"Rôle inconnu. Choix : {', '.join(sorted(TOUS))}")
    probleme = protocole.probleme_mot_de_passe(mdp)   # vérifié ICI, côté serveur : impossible à contourner
    if probleme:
        raise ErreurClient(probleme)
    service_id = entier(args[4], "service_id") if len(args) > 4 and args[4].strip() else None
    if service_id is not None:
        verifier_service(service_id)
    if role == CHEF and service_id is None:
        raise ErreurClient("Un chef de service doit être rattaché à un service")
    id_user, _ = bd.executer(
        "INSERT INTO utilisateur (nom, login, mot_de_passe, role, service_id) VALUES (?, ?, ?, ?, ?)",
        (nom, login, bd.hacher_mdp(mdp), role, service_id))
    return ok("Utilisateur créé", id_user)


def cmd_list_users(s, args):
    lignes = bd.lire("""
        SELECT u.id, u.nom, u.login, u.role, COALESCE(s.nom, '-') AS service
        FROM utilisateur u LEFT JOIN service s ON s.id = u.service_id ORDER BY u.id""")
    return liste([r["id"], r["nom"], r["login"], r["role"], r["service"]] for r in lignes)


# ---- Équipements -------------------------------------------------------

def cmd_add_equip(s, args):
    exiger(args, 4, "ADD_EQUIP;type;marque;numero_serie;service_id[;date_acquisition;adresse_ip;adresse_mac]")
    args = [a.strip() for a in args] + [""] * 7
    type_, marque, serie, service, date_acq, ip, mac = args[:7]
    service_id = entier(service, "service_id")
    verifier_service(service_id)
    ip, mac = verifier_ip(ip), verifier_mac(mac)
    id_equip, _ = bd.executer(
        "INSERT INTO equipement (type, marque, numero_serie, service_id, date_acquisition, "
        "adresse_ip, adresse_mac, fabricant, supervise) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (type_, marque, serie, service_id, date_acq or None, ip, mac,
         oui.fabricant(mac) or None, 1 if ip else 0))
    return ok("Équipement ajouté", id_equip)


CHAMPS_MODIFIABLES = ("type", "marque", "numero_serie", "service_id", "date_acquisition",
                      "etat", "adresse_ip", "adresse_mac", "supervise")


def cmd_mod_equip(s, args):
    exiger(args, 2, "MOD_EQUIP;id;champ;valeur")
    id_equip = entier(args[0], "id")
    lire_equipement(id_equip)
    champ = args[1].strip().lower()
    valeur = args[2].strip() if len(args) > 2 else ""
    if champ not in CHAMPS_MODIFIABLES:
        raise ErreurClient(f"Champ non modifiable. Choix : {', '.join(CHAMPS_MODIFIABLES)}")
    if champ == "service_id":
        valeur = entier(valeur, "service_id")
        verifier_service(valeur)
    elif champ == "etat" and valeur not in ETATS:
        raise ErreurClient(f"État inconnu. Choix : {', '.join(ETATS)}")
    elif champ == "adresse_ip":
        valeur = verifier_ip(valeur)
    elif champ == "adresse_mac":
        valeur = verifier_mac(valeur)
        bd.executer("UPDATE equipement SET fabricant = ? WHERE id = ?",
                    (oui.fabricant(valeur) or None, id_equip))
    elif champ == "supervise":
        valeur = 1 if valeur.lower() in ("1", "oui", "o", "yes") else 0
    # « champ » vient de la liste CHAMPS_MODIFIABLES : on peut l'insérer dans la requête.
    bd.executer(f"UPDATE equipement SET {champ} = ? WHERE id = ?", (valeur, id_equip))
    return ok("Équipement modifié")


def cmd_del_equip(s, args):
    exiger(args, 1, "DEL_EQUIP;id")
    _, n = bd.executer("DELETE FROM equipement WHERE id = ?", (entier(args[0], "id"),))
    if n == 0:
        raise ErreurClient("Équipement introuvable")
    return ok("Équipement supprimé")


def service_demande(s, args):
    """Service visé par la commande. Un chef de service ne voit que le sien."""
    if s.role == CHEF:
        return s.utilisateur["service_id"]
    if args and args[0].strip() not in ("", "*"):
        return entier(args[0], "service_id")
    return None   # tous les services


def cmd_list_equip(s, args):
    service_id = service_demande(s, args)
    if service_id is None:
        lignes = bd.lire(SQL_EQUIP + " ORDER BY service, e.id")
    else:
        lignes = bd.lire(SQL_EQUIP + " WHERE e.service_id = ? ORDER BY e.id", (service_id,))
    return liste(ligne_equip(e) for e in lignes)


def cmd_count(s, args):
    service_id = service_demande(s, args)
    lignes = bd.lire("""
        SELECT s.nom, COUNT(e.id) AS total,
               COALESCE(SUM(CASE WHEN e.etat != 'fonctionnel' THEN 1 ELSE 0 END), 0) AS hs
        FROM service s LEFT JOIN equipement e ON e.service_id = s.id
        WHERE ? IS NULL OR s.id = ?
        GROUP BY s.id ORDER BY s.nom""", (service_id, service_id))
    return liste([r["nom"], r["total"], r["hs"]] for r in lignes)


def cmd_search(s, args):
    exiger(args, 1, "SEARCH;texte")
    motif = f"%{args[0].strip()}%"
    colonnes = ("e.type", "e.marque", "e.numero_serie", "e.adresse_ip", "e.adresse_mac",
                "e.fabricant", "s.nom")
    sql = SQL_EQUIP + " WHERE (" + " OR ".join(f"{c} LIKE ?" for c in colonnes) + ")"
    params = [motif] * len(colonnes)
    if s.role == CHEF:
        sql += " AND e.service_id = ?"
        params.append(s.utilisateur["service_id"])
    return liste(ligne_equip(e) for e in bd.lire(sql + " ORDER BY e.id", params))


# ---- Pannes ------------------------------------------------------------

def cmd_declare_panne(s, args):
    exiger(args, 3, "DECLARE_PANNE;id_equipement;description;urgence")
    equip = lire_equipement(entier(args[0], "id_equipement"))
    urgence = args[2].strip().lower()
    if urgence not in URGENCES:
        raise ErreurClient(f"Urgence inconnue. Choix : {', '.join(URGENCES)}")
    if s.role == CHEF and equip["service_id"] != s.utilisateur["service_id"]:
        raise ErreurClient("Cet équipement n'appartient pas à votre service")
    description = args[1].strip()
    id_panne = creer_panne(equip["id"], description, urgence, s.utilisateur["id"], "en panne")
    alerter(equip, description, urgence.upper())
    return ok("Panne enregistrée, la maintenance est prévenue", id_panne)


def cmd_update_panne(s, args):
    exiger(args, 2, "UPDATE_PANNE;id_panne;statut")
    id_panne = entier(args[0], "id_panne")
    statut = args[1].strip().lower().replace("_", " ").replace("é", "e")
    if statut not in STATUTS:
        raise ErreurClient(f"Statut inconnu. Choix : {', '.join(STATUTS)}")
    panne = bd.lire_un("SELECT * FROM panne WHERE id = ?", (id_panne,))
    if panne is None:
        raise ErreurClient("Panne introuvable")
    with bd.transaction() as conn:
        conn.execute("UPDATE panne SET statut = ? WHERE id = ?", (statut, id_panne))
        if statut == "en cours":
            nouvel_etat = "en maintenance"
        elif statut == "signalee":
            nouvel_etat = "en panne"
        else:
            # Résolue : l'équipement redevient fonctionnel s'il n'a plus d'autre panne ouverte.
            reste = conn.execute(
                "SELECT COUNT(*) FROM panne WHERE equipement_id = ? AND statut != 'resolue'",
                (panne["equipement_id"],)).fetchone()[0]
            nouvel_etat = "fonctionnel" if reste == 0 else None
        if nouvel_etat:
            conn.execute("UPDATE equipement SET etat = ? WHERE id = ?",
                         (nouvel_etat, panne["equipement_id"]))
    journal.info("Panne %d -> %s (par %s)", id_panne, statut, s.utilisateur["login"])
    return ok(f"Panne {id_panne} : {statut}")


def cmd_list_pannes(s, args):
    conditions, params = [], []
    if not (args and args[0].strip().lower() == "tous"):
        conditions.append("p.statut != 'resolue'")
    if s.role == CHEF:
        conditions.append("e.service_id = ?")
        params.append(s.utilisateur["service_id"])
    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
    lignes = bd.lire(f"""
        SELECT p.id, e.type || ' ' || COALESCE(e.marque, '') || ' (#' || e.id || ')' AS equipement,
               COALESCE(s.nom, '-') AS service, p.date, p.description, p.urgence, p.statut,
               COALESCE(u.nom, 'système') AS declarant
        FROM panne p JOIN equipement e ON e.id = p.equipement_id
        LEFT JOIN service s ON s.id = e.service_id
        LEFT JOIN utilisateur u ON u.id = p.declarant_id
        {where}
        ORDER BY CASE p.urgence WHEN 'urgente' THEN 0 WHEN 'moyenne' THEN 1 ELSE 2 END, p.date DESC
        """, params)
    return liste([r["id"], r["equipement"], r["service"], r["date"], r["description"] or "",
                  r["urgence"], r["statut"], r["declarant"]] for r in lignes)


def cmd_list_alertes(s, args):
    n = entier(args[0], "nombre") if args and args[0].strip() else 20
    if not os.path.exists(config.FICHIER_JOURNAL):
        return liste([])
    with open(config.FICHIER_JOURNAL, encoding="utf-8") as f:
        dernieres = deque(f, maxlen=n)
    return liste(protocole.decouper(l.rstrip("\n")) for l in dernieres if l.strip())


# ---- Réseau ------------------------------------------------------------

# Chaque appareil vu par un scan est gardé dans la table « appareil » : la liste
# survit au redémarrage du serveur, avec les dates « vu la première / dernière fois ».
# « connu » = un équipement de l'inventaire a la même IP ou la même MAC.
SQL_APPAREILS = """
SELECT a.*, (SELECT MIN(e.id) FROM equipement e
             WHERE e.adresse_ip = a.ip OR (COALESCE(a.mac, '') != '' AND e.adresse_mac = a.mac)) AS equip_id
FROM appareil a
"""
verrou_scan = threading.Lock()   # un seul scan à la fois (manuel ou automatique)


def ip_triable(ip):
    return tuple(int(o) for o in ip.split("."))


def ports_ouverts(app):
    return ",".join(str(s[0]) for s in json.loads(app["services"] or "[]"))


def ligne_appareil(a):
    """ip;nom;mac;fabricant;type;en_ligne;statut;ports;premiere_vue;derniere_vue"""
    return [a["ip"], a["nom"] or "", a["mac"] or "", a["fabricant"] or "", a["type"] or "",
            "oui" if a["en_ligne"] else "non", "connu" if a["equip_id"] else "NOUVEAU",
            ports_ouverts(a), a["premiere_vue"] or "", a["derniere_vue"] or ""]


def enregistrer_appareil(trouve, infos):
    """Ajoute ou met à jour l'appareil. Renvoie True s'il n'avait jamais été vu."""
    ancien = bd.lire_un("SELECT * FROM appareil WHERE ip = ?", (trouve["ip"],))
    valeurs = (trouve["mac"] or (ancien["mac"] if ancien else "") or None, trouve["fabricant"],
               infos["nom"] or (ancien["nom"] if ancien else "") or None,
               json.dumps(infos["noms"], ensure_ascii=False), infos["type"],
               json.dumps(infos["services"], ensure_ascii=False), 1 if trouve["ping"] else 0, maintenant())
    if ancien:
        bd.executer("UPDATE appareil SET mac = ?, fabricant = ?, nom = ?, noms = ?, type = ?, services = ?, "
                    "ping = ?, derniere_vue = ?, en_ligne = 1 WHERE ip = ?", valeurs + (trouve["ip"],))
        return False
    bd.executer("INSERT INTO appareil (mac, fabricant, nom, noms, type, services, ping, derniere_vue, "
                "en_ligne, premiere_vue, ip) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)",
                valeurs + (maintenant(), trouve["ip"]))
    return True


def scanner_et_identifier(cible):
    """Scan (ping + ARP), puis identification de chaque appareil trouvé (noms, services, type)."""
    with verrou_scan:
        trouves = reseau.scanner(cible)
        # Les appareils sont identifiés en parallèle : chacun prend 2 à 4 s.
        with ThreadPoolExecutor(max_workers=32) as executeur:
            infos = list(executeur.map(lambda a: identification.identifier(a["ip"], a["fabricant"]), trouves))
        reseau_scanne = ipaddress.ip_network(cible, strict=False)
        vus = {a["ip"] for a in trouves}
        for a in bd.lire("SELECT ip FROM appareil"):   # ceux qui n'ont pas répondu : hors ligne
            if a["ip"] not in vus and ipaddress.ip_address(a["ip"]) in reseau_scanne:
                bd.executer("UPDATE appareil SET en_ligne = 0 WHERE ip = ?", (a["ip"],))
        resultats = []
        for trouve, info in zip(trouves, infos):
            premiere_fois = enregistrer_appareil(trouve, info)
            app = bd.lire_un(SQL_APPAREILS + " WHERE a.ip = ?", (trouve["ip"],))
            resultats.append(app)
            if premiere_fois and not app["equip_id"]:
                journal.info("Nouvel appareil : %s %s (%s)", app["ip"], app["mac"] or "MAC inconnue",
                             app["nom"] or app["fabricant"])
                notifier({ADMIN}, "NOUVEL_APPAREIL", app["ip"], app["mac"] or "", app["fabricant"],
                         app["type"], app["nom"] or "")
        return resultats


def reseau_cible(args):
    cible = args[0].strip() if args and args[0].strip() else (config.RESEAU_A_SCANNER or reseau.reseau_local())
    try:
        taille = ipaddress.ip_network(cible, strict=False).num_addresses
    except ValueError:
        raise ErreurClient(f"Réseau invalide : {cible} (ex. 192.168.1.0/24)") from None
    if taille > 1024:
        raise ErreurClient("Réseau trop grand (1024 adresses maximum)")
    return cible


def cmd_scan(s, args):
    cible = reseau_cible(args)
    journal.info("Scan de %s demandé par %s", cible, s.utilisateur["login"])
    # Le scan prend quelques secondes : seul CE client attend, grâce au thread par client.
    return liste(ligne_appareil(a) for a in scanner_et_identifier(cible))


def cmd_list_appareils(s, args):
    apps = sorted(bd.lire(SQL_APPAREILS), key=lambda a: ip_triable(a["ip"]))
    return liste(ligne_appareil(a) for a in apps)


def cmd_list_detectes(s, args):
    apps = bd.lire("SELECT * FROM (" + SQL_APPAREILS + ") WHERE equip_id IS NULL ORDER BY derniere_vue DESC")
    return liste([a["ip"], a["mac"] or "", a["fabricant"] or "", a["type"] or "", a["nom"] or ""] for a in apps)


def lire_appareil(ip):
    app = bd.lire_un(SQL_APPAREILS + " WHERE a.ip = ?", (ip.strip(),))
    if app is None:
        raise ErreurClient(f"Appareil {ip} jamais vu par un scan (lancez d'abord SCAN)")
    return app


def detail(app):
    """Fiche d'un appareil : des lignes INFO;rubrique;valeur et SERVICE;port;nom;bannière."""
    noms = json.loads(app["noms"] or "{}")
    infos = [
        ("Nom", app["nom"] or "(inconnu)"),
        ("Type", app["type"] or "Inconnu"),
        ("Fabricant", app["fabricant"] or "Inconnu"),
        ("État", "en ligne" if app["en_ligne"] else "hors ligne"),
        ("Inventaire", f"équipement #{app['equip_id']}" if app["equip_id"] else "pas encore enregistré"),
        ("Vu la première fois", app["premiere_vue"] or ""),
        ("Vu la dernière fois", app["derniere_vue"] or ""),
        ("Adresse IP", app["ip"]),
        ("Adresse MAC", app["mac"] or "inconnue"),
        ("MAC aléatoire", "oui (téléphone, VM…)" if app["mac"] and oui.est_adresse_locale(app["mac"]) else "non"),
        ("Répond au ping", "oui" if app["ping"] else "non (trouvé grâce à ARP)"),
        ("Nom DNS", noms.get("DNS") or "—"),
        ("Nom NetBIOS", noms.get("NetBIOS") or "—"),
        ("Nom mDNS", noms.get("mDNS") or "—"),
    ]
    lignes = [["INFO", cle, valeur] for cle, valeur in infos]
    lignes += [["SERVICE", p, nom, b] for p, nom, b in json.loads(app["services"] or "[]")]
    return liste(lignes)


def cmd_detail_appareil(s, args):
    exiger(args, 1, "DETAIL_APPAREIL;ip")
    return detail(lire_appareil(args[0]))


def cmd_analyser_appareil(s, args):
    """Refait l'identification d'un seul appareil (noms + services)."""
    exiger(args, 1, "ANALYSER_APPAREIL;ip")
    app = lire_appareil(args[0])
    joignable = reseau.ping(app["ip"])
    infos = identification.identifier(app["ip"], app["fabricant"])
    # Présent s'il répond au ping, s'il a un service ouvert, ou s'il est dans la table ARP.
    if joignable or infos["services"] or app["ip"] in reseau.table_arp():
        enregistrer_appareil({"ip": app["ip"], "mac": app["mac"] or "", "fabricant": app["fabricant"],
                              "ping": joignable}, infos)
    else:
        bd.executer("UPDATE appareil SET en_ligne = 0 WHERE ip = ?", (app["ip"],))
    return detail(lire_appareil(app["ip"]))


def cmd_valider_appareil(s, args):
    exiger(args, 3, "VALIDER_APPAREIL;ip;type;service_id[;marque]")
    app = lire_appareil(args[0])
    if app["equip_id"]:
        raise ErreurClient(f"Cet appareil est déjà l'équipement #{app['equip_id']}")
    service_id = entier(args[2], "service_id")
    verifier_service(service_id)
    marque = args[3].strip() if len(args) > 3 and args[3].strip() else app["fabricant"]
    id_equip, _ = bd.executer(
        "INSERT INTO equipement (type, marque, service_id, adresse_ip, adresse_mac, fabricant, "
        "supervise, derniere_reponse) VALUES (?, ?, ?, ?, ?, ?, 1, ?)",
        (args[1].strip(), marque, service_id, app["ip"], app["mac"] or None,
         app["fabricant"] or None, maintenant()))
    return ok("Appareil enregistré et supervisé", id_equip)


def cmd_reveiller(s, args):
    """Wake on LAN : allume un ordinateur éteint grâce à son adresse MAC."""
    exiger(args, 1, "REVEILLER;adresse_mac|ip")
    cle = args[0].strip()
    if reseau.adresse_valide(cle):           # une IP : on cherche la MAC correspondante
        trouve = (bd.lire_un("SELECT mac FROM appareil WHERE ip = ? AND COALESCE(mac, '') != ''", (cle,))
                  or bd.lire_un("SELECT adresse_mac AS mac FROM equipement WHERE adresse_ip = ? "
                                "AND COALESCE(adresse_mac, '') != ''", (cle,)))
        if trouve is None:
            raise ErreurClient(f"Adresse MAC de {cle} inconnue : impossible de le réveiller")
        cle = trouve["mac"]
    mac = verifier_mac(cle)
    reseau.reveiller(mac)
    journal.info("Wake on LAN vers %s (demandé par %s)", mac, s.utilisateur["login"])
    return ok(f"Paquet magique envoyé à {mac}")


# Commande -> (fonction, rôles autorisés ; None = pas besoin d'être connecté)
COMMANDES = {
    "LOGIN":            (cmd_login, None),
    "LOGOUT":           (cmd_logout, TOUS),
    "ADD_SERVICE":      (cmd_add_service, {ADMIN}),
    "LIST_SERVICES":    (cmd_list_services, TOUS),
    "DEL_SERVICE":      (cmd_del_service, {ADMIN}),
    "ADD_USER":         (cmd_add_user, {ADMIN}),
    "LIST_USERS":       (cmd_list_users, {ADMIN}),
    "ADD_EQUIP":        (cmd_add_equip, {ADMIN}),
    "MOD_EQUIP":        (cmd_mod_equip, {ADMIN}),
    "DEL_EQUIP":        (cmd_del_equip, {ADMIN}),
    "LIST_EQUIP":       (cmd_list_equip, TOUS),
    "COUNT":            (cmd_count, TOUS),
    "SEARCH":           (cmd_search, TOUS),
    "DECLARE_PANNE":    (cmd_declare_panne, TOUS),
    "UPDATE_PANNE":     (cmd_update_panne, {ADMIN, MAINT}),
    "LIST_PANNES":      (cmd_list_pannes, TOUS),
    "LIST_ALERTES":     (cmd_list_alertes, {ADMIN, MAINT}),
    "SCAN":              (cmd_scan, {ADMIN}),
    "LIST_APPAREILS":    (cmd_list_appareils, {ADMIN}),
    "LIST_DETECTES":     (cmd_list_detectes, {ADMIN}),
    "DETAIL_APPAREIL":   (cmd_detail_appareil, {ADMIN}),
    "ANALYSER_APPAREIL": (cmd_analyser_appareil, {ADMIN}),
    "VALIDER_APPAREIL":  (cmd_valider_appareil, {ADMIN}),
    "REVEILLER":         (cmd_reveiller, {ADMIN, MAINT}),
}


# =======================================================================
#  Un client connecté (exécuté dans son propre thread)
# =======================================================================

class Session:
    def __init__(self, conn, adresse):
        self.conn = conn
        self.adresse = adresse
        self.utilisateur = None

    @property
    def role(self):
        return self.utilisateur["role"] if self.utilisateur else None

    def traiter(self):
        journal.info("Connexion TCP de %s:%d", *self.adresse)
        lecteur = protocole.LecteurLignes(self.conn)
        try:
            while True:
                ligne = lecteur.lire_ligne()
                if ligne is None:
                    break
                if ligne.strip():
                    protocole.envoyer_lignes(self.conn, self.executer(ligne))
        except protocole.ErreurProtocole as e:
            journal.warning("%s : %s, connexion fermée", self.adresse[0], e)
        except OSError as e:   # client coupé brutalement (câble, Ctrl+C, ...)
            journal.info("Connexion perdue avec %s : %s", self.adresse[0], e)
        finally:
            abonnes.retirer(self)
            self.conn.close()
            journal.info("Déconnexion de %s:%d", *self.adresse)

    def executer(self, ligne):
        champs = protocole.decouper(ligne)
        commande, args = champs[0].strip().upper(), champs[1:]
        entree = COMMANDES.get(commande)
        if entree is None:
            return [erreur(f"Commande inconnue : {commande}")]
        fonction, roles = entree
        if roles is not None:
            if self.utilisateur is None:
                return [erreur("Connectez-vous d'abord (LOGIN)")]
            if self.role not in roles:
                return [erreur(f"Action non autorisée pour le rôle {self.role}")]
        try:
            resultat = fonction(self, args)
        except ErreurClient as e:
            return [erreur(str(e))]
        except sqlite3.IntegrityError as e:
            return [erreur(f"Donnée refusée par la base : {e}")]
        except Exception:
            journal.exception("Erreur sur la commande %s", commande)
            return [erreur("Erreur interne du serveur")]
        return resultat if isinstance(resultat, list) else [resultat]


# =======================================================================
#  Threads de fond
# =======================================================================

def verifier_equipements(echecs):
    """Un tour de surveillance : ping de tous les équipements supervisés."""
    equipements = bd.lire(SQL_EQUIP + " WHERE e.supervise = 1 AND COALESCE(e.adresse_ip, '') != ''")
    if not equipements:
        return
    with ThreadPoolExecutor(max_workers=32) as executeur:
        reponses = list(executeur.map(lambda e: reseau.est_joignable(e["adresse_ip"]), equipements))

    for e, repond in zip(equipements, reponses):
        if repond:
            echecs[e["id"]] = 0
            bd.executer("UPDATE equipement SET derniere_reponse = ? WHERE id = ?", (maintenant(), e["id"]))
            if e["etat"] == "hors ligne":
                with bd.transaction() as conn:
                    conn.execute("UPDATE equipement SET etat = 'fonctionnel' WHERE id = ?", (e["id"],))
                    conn.execute("UPDATE panne SET statut = 'resolue' WHERE equipement_id = ? "
                                 "AND declarant_id IS NULL AND statut != 'resolue'", (e["id"],))
                alerter(e, "De nouveau en ligne", "INFO")
        else:
            echecs[e["id"]] = echecs.get(e["id"], 0) + 1
            # On attend plusieurs échecs de suite pour éviter les fausses alertes.
            if echecs[e["id"]] >= config.ECHECS_AVANT_ALERTE and e["etat"] == "fonctionnel":
                creer_panne(e["id"], "Ne répond plus (détection automatique)", "urgente", None, "hors ligne")
                alerter(e, "Ne repond plus", "URGENT")


def boucle_surveillance(arret):
    echecs = {}   # id équipement -> nombre de pings ratés de suite
    while not arret.is_set():
        try:
            verifier_equipements(echecs)
        except Exception:
            journal.exception("Erreur pendant la surveillance")
        arret.wait(config.INTERVALLE_SURVEILLANCE)


def boucle_decouverte(arret):
    """Répond aux clients qui cherchent un serveur (bouton « Rechercher les serveurs »).

    Le client envoie « SUPLINK_RECHERCHE » en UDP broadcast sur le port 5001 :
    tous les postes du réseau le reçoivent. Le serveur répond directement à
    l'adresse du client avec son nom et son port TCP.
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.bind(("", config.PORT_DECOUVERTE))
    except OSError:
        journal.warning("Port UDP %d déjà pris : les clients ne pourront pas trouver ce serveur "
                        "automatiquement (il reste joignable avec son adresse IP).", config.PORT_DECOUVERTE)
        return
    sock.settimeout(1.0)
    # Réponse : nom du poste, port TCP, et IP du serveur sur le réseau principal.
    reponse = protocole.construire("SUPLINK_SERVEUR", socket.gethostname(), config.PORT_TCP, reseau.ip_locale())
    while not arret.is_set():
        try:
            donnees, adresse = sock.recvfrom(1024)
        except socket.timeout:
            continue
        except OSError:
            continue   # sous Windows, un datagramme refusé peut lever une erreur : on continue
        if donnees.decode(protocole.ENCODAGE, errors="replace").strip() == "SUPLINK_RECHERCHE":
            journal.info("Recherche de serveur reçue de %s : réponse envoyée", adresse[0])
            sock.sendto(reponse.encode(protocole.ENCODAGE), adresse)
    sock.close()


def boucle_scan_auto(arret):
    if config.INTERVALLE_SCAN_AUTO <= 0:
        return
    while not arret.wait(config.INTERVALLE_SCAN_AUTO):
        try:
            scanner_et_identifier(config.RESEAU_A_SCANNER or reseau.reseau_local())
        except Exception:
            journal.exception("Erreur pendant le scan automatique")


# =======================================================================
#  Programme principal
# =======================================================================

def main():
    configurer_journal()
    if bd.init_bd():
        journal.warning("Compte administrateur créé : %s / %s (changez le mot de passe)",
                        config.ADMIN_LOGIN, config.ADMIN_MDP)
    oui.charger_fichier()
    journal.info("Base OUI : %d préfixes de fabricants connus", oui.nombre_fabricants())

    arret = threading.Event()
    for cible, nom in ((boucle_surveillance, "surveillance"), (boucle_scan_auto, "scan-auto"),
                       (boucle_decouverte, "decouverte")):
        threading.Thread(target=cible, args=(arret,), name=nom, daemon=True).start()

    serveur = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if os.name != "nt":
        # Permet de relancer le serveur tout de suite après un arrêt (port en TIME_WAIT).
        # Sous Windows, SO_REUSEADDR permettrait à un autre programme de voler le port.
        serveur.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        serveur.bind((config.HOTE_ECOUTE, config.PORT_TCP))
    except OSError:
        journal.error("Le port TCP %d est déjà utilisé : un serveur SupLink tourne sans doute déjà "
                      "(autre fenêtre, ou lancé par le panneau). Un seul serveur à la fois : utilisez "
                      "celui-ci, ou arrêtez-le (bouton « Arrêter » du panneau de contrôle) puis relancez.",
                      config.PORT_TCP)
        arret.set()
        sys.exit(1)
    serveur.listen()
    # Un délai sur accept() permet à Ctrl+C de fonctionner (surtout sous Windows).
    serveur.settimeout(1.0)
    journal.info("Serveur en écoute sur le port TCP %d (IP de la machine : %s)",
                 config.PORT_TCP, reseau.ip_locale())

    try:
        while True:
            try:
                conn, adresse = serveur.accept()
            except socket.timeout:
                continue
            conn.settimeout(None)   # les sockets clients restent bloquants
            threading.Thread(target=Session(conn, adresse).traiter, daemon=True,
                             name=f"client-{adresse[0]}:{adresse[1]}").start()
    except KeyboardInterrupt:
        journal.info("Arrêt du serveur")
    finally:
        arret.set()
        serveur.close()
        sock_udp.close()


if __name__ == "__main__":
    main()
