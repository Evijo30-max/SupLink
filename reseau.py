"""Découverte et surveillance du réseau : ping, test de port, table ARP, scan."""
import errno
import ipaddress
import platform
import re
import socket
import subprocess
from concurrent.futures import ThreadPoolExecutor

import oui

WINDOWS = platform.system() == "Windows"
_SANS_FENETRE = subprocess.CREATE_NO_WINDOW if WINDOWS else 0

# Ports souvent ouverts : web, partage Windows, SSH, bureau à distance, imprimante.
PORTS_TEST = (80, 443, 445, 139, 22, 3389, 9100)
# « Connexion refusée » = l'appareil a répondu (par un RST TCP), donc il est allumé.
CODES_REFUS = {errno.ECONNREFUSED, 10061}


def _commande(cmd, delai):
    return subprocess.run(cmd, capture_output=True, text=True, errors="ignore",
                          timeout=delai, creationflags=_SANS_FENETRE)


def ping(ip, delai_ms=800):
    """Envoie un ping (ICMP) avec la commande du système : pas besoin de droits admin."""
    if WINDOWS:
        cmd = ["ping", "-n", "1", "-w", str(delai_ms), ip]
    else:
        cmd = ["ping", "-c", "1", "-W", str(max(1, round(delai_ms / 1000))), ip]
    try:
        r = _commande(cmd, delai_ms / 1000 + 3)
    except (OSError, subprocess.TimeoutExpired):
        return False
    if WINDOWS:
        # Sous Windows, « Impossible de joindre l'hôte » renvoie parfois le code 0 :
        # on vérifie donc qu'une vraie réponse (avec TTL) est arrivée.
        return r.returncode == 0 and "TTL=" in r.stdout.upper()
    return r.returncode == 0


def port_repond(ip, ports=PORTS_TEST, delai=0.5):
    """Autre façon de savoir si un appareil est allumé : tenter une connexion TCP."""
    for port in ports:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(delai)
            code = s.connect_ex((ip, port))
        if code == 0 or code in CODES_REFUS:
            return True
    return False


def est_joignable(ip):
    """Le pare-feu Windows bloque souvent le ping : on essaie aussi les ports."""
    return ping(ip) or port_repond(ip)


_LIGNE_ARP = re.compile(r"(\d{1,3}(?:\.\d{1,3}){3})\D.*?((?:[0-9a-fA-F]{1,2}[:-]){5}[0-9a-fA-F]{1,2})")


def table_arp():
    """Lit la table ARP du système : {ip: mac}.

    ARP fait le lien entre IP et MAC sur le réseau local. Après un ping,
    le système connaît la MAC de l'appareil (même si le ping a été bloqué
    par un pare-feu, la requête ARP, elle, a reçu une réponse).
    """
    resultats = {}
    for cmd in (["arp", "-a"], ["ip", "neigh"]):
        try:
            sortie = _commande(cmd, 5).stdout
        except (OSError, subprocess.TimeoutExpired):
            continue
        for ligne in sortie.splitlines():
            m = _LIGNE_ARP.search(ligne)
            if not m:
                continue
            octets = re.split(r"[:-]", m.group(2))
            try:
                mac = oui.normaliser_mac(":".join(o.zfill(2) for o in octets))
            except ValueError:
                continue
            # on ignore diffusion (broadcast) et multicast
            if mac in ("FF:FF:FF:FF:FF:FF", "00:00:00:00:00:00") or mac.startswith("01:00:5E"):
                continue
            resultats[m.group(1)] = mac
        if resultats:
            break
    return resultats


def ip_locale():
    """IP de cette machine sur le réseau local.

    connect() sur un socket UDP n'envoie aucun paquet : le système choisit juste
    la carte réseau qu'il utiliserait, et getsockname() nous donne son IP.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def reseau_local():
    return str(ipaddress.ip_network(f"{ip_locale()}/24", strict=False))


def broadcast_local():
    """Adresse de diffusion du réseau local, ex. 192.168.1.255 pour 192.168.1.0/24."""
    return str(ipaddress.ip_network(reseau_local(), strict=False).broadcast_address)


def adresse_valide(ip):
    try:
        ipaddress.ip_address(ip)
        return True
    except ValueError:
        return False


def reveiller(mac):
    """Wake on LAN : envoie le « paquet magique » en UDP broadcast (port 9).

    Le paquet = 6 octets FF suivis de 16 fois l'adresse MAC de l'ordinateur.
    La carte réseau d'un PC éteint (mais branché, avec le WoL activé dans le BIOS)
    écoute le réseau et allume la machine quand elle reconnaît son adresse.
    Le broadcast est nécessaire : un PC éteint n'a plus d'adresse IP.
    """
    octets = bytes.fromhex(mac.replace(":", "").replace("-", ""))
    if len(octets) != 6:
        raise ValueError(f"Adresse MAC invalide : {mac}")
    paquet = b"\xff" * 6 + octets * 16
    reseau = ipaddress.ip_network(reseau_local(), strict=False)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)   # autorise l'envoi en broadcast
        for destination in ("255.255.255.255", str(reseau.broadcast_address)):
            for port in (9, 7):
                s.sendto(paquet, (destination, port))
    return len(paquet)


def scanner(cible=None, nb_threads=64):
    """Ping de toutes les adresses du réseau en parallèle, puis lecture de la table ARP.

    Un ping dure jusqu'à ~1 s : 254 pings l'un après l'autre prendraient
    plusieurs minutes. Avec 64 threads, le scan prend quelques secondes.
    """
    reseau = ipaddress.ip_network(cible or reseau_local(), strict=False)
    adresses = [str(ip) for ip in reseau.hosts()]
    with ThreadPoolExecutor(max_workers=nb_threads) as executeur:
        reponses = dict(zip(adresses, executeur.map(ping, adresses)))
    arp = table_arp()
    moi = ip_locale()

    trouves = []
    for ip in adresses:
        mac = arp.get(ip, "")
        if reponses[ip] or mac:
            # Notre propre adresse n'est jamais dans la table ARP : on la signale.
            nom = oui.fabricant(mac) if ip != moi else "Ce serveur (SupLink)"
            trouves.append({"ip": ip, "mac": mac, "fabricant": nom,
                            "type": oui.deviner_type(nom), "ping": reponses[ip]})
    return trouves
