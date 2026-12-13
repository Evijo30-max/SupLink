"""Tests réseau (étape 8 du planning) : à lancer pendant que le serveur tourne.

    python test_clients.py [ip_serveur] [nb_clients] [login_admin] [mdp_admin]

Ce script vérifie :
  1. plusieurs clients en même temps (un thread par client) ;
  2. la réception de l'alerte UDP par un client maintenance ;
  3. qu'un client coupé brutalement ne bloque pas le serveur ;
  4. qu'un message envoyé en plusieurs morceaux TCP est bien reconstitué.
"""
import socket
import sys
import threading
import time

import config
import protocole
from client import ClientReseau

HOTE = sys.argv[1] if len(sys.argv) > 1 else config.SERVEUR_PAR_DEFAUT
NB_CLIENTS = int(sys.argv[2]) if len(sys.argv) > 2 else 10
LOGIN = sys.argv[3] if len(sys.argv) > 3 else config.ADMIN_LOGIN
MDP = sys.argv[4] if len(sys.argv) > 4 else config.ADMIN_MDP
PORT = config.PORT_TCP
SUFFIXE = str(int(time.time()))   # noms uniques à chaque lancement

resultats = {"ok": 0, "erreurs": 0}
verrou = threading.Lock()


def verifier(condition, message):
    print(("[OK]    " if condition else "[ECHEC] ") + message)
    return condition


def connecter(udp_port=""):
    c = ClientReseau(HOTE, PORT)
    statut, champs, _ = c.requete("LOGIN", LOGIN, MDP, udp_port)
    if statut != "OK":
        sys.exit(f"Connexion refusée : {champs}")
    return c


def preparer():
    c = connecter()
    _, champs, _ = c.requete("ADD_SERVICE", f"Test {SUFFIXE}", "Labo")
    service_id = champs[1]
    _, champs, _ = c.requete("ADD_EQUIP", "Imprimante", "Test", f"SN-{SUFFIXE}", service_id)
    c.fermer()
    return service_id, champs[1]


def travail_client(numero, service_id):
    c = connecter()
    for _ in range(20):
        statut, _, _ = c.requete("COUNT", service_id)
        statut2, _, lignes = c.requete("LIST_EQUIP", service_id)
        with verrou:
            if statut == "OK" and statut2 == "OK" and len(lignes) == 1:
                resultats["ok"] += 1
            else:
                resultats["erreurs"] += 1
    c.fermer()


def test_concurrence(service_id):
    print(f"\n1. {NB_CLIENTS} clients en parallèle, 20 requêtes doubles chacun")
    debut = time.time()
    threads = [threading.Thread(target=travail_client, args=(i, service_id)) for i in range(NB_CLIENTS)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    duree = time.time() - debut
    verifier(resultats["erreurs"] == 0,
             f"{resultats['ok']} échanges réussis, {resultats['erreurs']} erreurs en {duree:.2f} s")


def test_alerte_udp(equip_id):
    print("\n2. Alerte UDP vers un client abonné")
    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    udp.bind(("", 0))
    udp.settimeout(3)
    ecoute = connecter(udp.getsockname()[1])       # s'abonne aux alertes
    declarant = connecter()
    statut, champs, _ = declarant.requete("DECLARE_PANNE", equip_id, "Bourrage papier; test", "urgente")
    verifier(statut == "OK", f"Panne déclarée en TCP : {champs}")
    try:
        debut = time.time()
        donnees, expediteur = udp.recvfrom(4096)
        verifier(donnees.startswith(b"ALERTE;"),
                 f"Alerte reçue en {1000 * (time.time() - debut):.0f} ms depuis {expediteur} : {donnees.decode()}")
    except socket.timeout:
        verifier(False, "Aucune alerte UDP reçue en 3 s (pare-feu ?)")
    finally:
        udp.close()
    _, _, pannes = declarant.requete("LIST_PANNES")
    id_panne = next(p[0] for p in pannes if p[4].startswith("Bourrage papier"))
    statut, champs, _ = declarant.requete("UPDATE_PANNE", id_panne, "resolue")
    verifier(statut == "OK", f"Panne {id_panne} marquée résolue")
    ecoute.fermer()
    declarant.fermer()


def test_coupure_brutale():
    print("\n3. Client qui envoie la moitié d'un message puis disparaît")
    s = socket.create_connection((HOTE, PORT))
    s.sendall(b"LOGIN;adm")          # pas de « \n » : message incomplet
    s.close()
    c = connecter()
    statut, _, _ = c.requete("COUNT", "*")
    verifier(statut == "OK", "Le serveur répond toujours aux autres clients")
    c.fermer()


def test_message_en_morceaux():
    print("\n4. Un message envoyé en plusieurs morceaux, puis deux messages collés")
    s = socket.create_connection((HOTE, PORT))
    lecteur = protocole.LecteurLignes(s)
    for morceau in (b"LOG", b"IN;" + LOGIN.encode(), b";" + MDP.encode() + b"\n"):
        s.sendall(morceau)
        time.sleep(0.2)
    verifier(lecteur.lire_ligne().startswith("OK"), "Message en 3 morceaux compris")
    s.sendall(b"COUNT;*\nLOGOUT\n")   # deux commandes dans un seul envoi
    premiere = lecteur.lire_ligne()
    for _ in range(int(premiere.split(";")[1])):
        lecteur.lire_ligne()
    verifier(premiere.startswith("LISTE") and lecteur.lire_ligne().startswith("OK"),
             "Deux messages collés séparés correctement")
    s.close()


def nettoyer(service_id, equip_id):
    c = connecter()
    c.requete("DEL_EQUIP", equip_id)
    c.requete("DEL_SERVICE", service_id)
    c.fermer()


if __name__ == "__main__":
    service_id, equip_id = preparer()
    try:
        test_concurrence(service_id)
        test_alerte_udp(equip_id)
        test_coupure_brutale()
        test_message_en_morceaux()
    finally:
        nettoyer(service_id, equip_id)
