"""Identifier un appareil trouvé par le scan : son nom, ses services, son type.

Trois façons de connaître le NOM d'un appareil à partir de son IP :
  * DNS inverse  : on demande au serveur DNS « quel nom pour 192.168.1.42 ? » ;
  * NetBIOS      : requête UDP sur le port 137, les PC Windows répondent avec leur nom ;
  * mDNS         : requête UDP sur le port 5353 envoyée en MULTICAST (groupe 224.0.0.251) :
                   téléphones, imprimantes et Mac répondent (noms en « .local »).

Les SERVICES : on tente une connexion TCP sur les ports courants. Si elle
réussit, un programme écoute sur ce port. On lit ensuite ce qu'il annonce
(« bannière ») : SSH et FTP parlent les premiers ; pour un site web, on envoie
nous-mêmes une requête HTTP « GET / » et on lit le titre de la page.

Le TYPE de l'appareil est ensuite deviné à partir des ports ouverts et du nom.
"""
import random
import re
import socket
import ssl
import struct
from concurrent.futures import ThreadPoolExecutor

import oui

# port -> nom du service
PORTS_SERVICES = {
    21: "FTP (transfert de fichiers)",
    22: "SSH (connexion à distance)",
    23: "Telnet",
    53: "DNS",
    80: "HTTP (site web)",
    135: "RPC Windows",
    139: "NetBIOS (partage Windows)",
    443: "HTTPS (site web chiffré)",
    445: "SMB (partage de fichiers Windows)",
    554: "RTSP (flux vidéo, caméra)",
    631: "IPP (impression)",
    3389: "Bureau à distance Windows",
    8080: "HTTP (site web, port 8080)",
    9100: "Impression directe (RAW)",
}
PORTS_WEB = {80: False, 8080: False, 443: True}   # port -> chiffré (TLS) ?
DELAI_CONNEXION = 0.6
DELAI_LECTURE = 1.5


# =======================================================================
#  Les noms
# =======================================================================

def nom_dns(ip):
    """DNS inverse (enregistrement PTR). Sous Windows, le système essaie aussi d'autres méthodes."""
    try:
        nom = socket.gethostbyaddr(ip)[0]
    except OSError:
        return ""
    return "" if nom == ip else nom


def _requete_netbios():
    """Demande « NBSTAT » : « donne-moi la liste de tes noms NetBIOS »."""
    entete = struct.pack(">HHHHHH", random.randint(0, 0xFFFF), 0, 1, 0, 0, 0)
    # Le nom demandé est « * » complété à 16 octets ; chaque octet est codé en 2 lettres (A + 4 bits).
    nom = b"*" + b"\x00" * 15
    code = bytes(c for o in nom for c in (0x41 + (o >> 4), 0x41 + (o & 0x0F)))
    return entete + bytes([32]) + code + b"\x00" + struct.pack(">HH", 0x21, 1)


def nom_netbios(ip, delai=1.0):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(delai)
        try:
            s.sendto(_requete_netbios(), (ip, 137))
            reponse, _ = s.recvfrom(1024)
        except OSError:
            return ""
    # Réponse : en-tête (12) + nom (34) + type, classe, durée, longueur (10) = 56 octets,
    # puis le nombre de noms, puis 18 octets par nom (15 caractères, 1 suffixe, 2 drapeaux).
    if len(reponse) < 57:
        return ""
    for i in range(reponse[56]):
        debut = 57 + 18 * i
        bloc = reponse[debut:debut + 18]
        if len(bloc) < 18:
            break
        suffixe, drapeaux = bloc[15], struct.unpack(">H", bloc[16:18])[0]
        if suffixe == 0x00 and not drapeaux & 0x8000:   # 0x00 = nom de la machine, pas un groupe
            return bloc[:15].decode("ascii", "ignore").strip()
    return ""


def _nom_dns_encode(nom):
    """'42.1.168.192.in-addr.arpa' -> format DNS : longueur + texte pour chaque morceau."""
    return b"".join(bytes([len(m)]) + m.encode() for m in nom.split(".")) + b"\x00"


def _lire_nom(paquet, pos):
    """Lit un nom DNS à la position pos. Les noms peuvent être « compressés » :
    deux octets 11xxxxxx xxxxxxxx renvoient à un nom déjà écrit plus haut dans le paquet."""
    morceaux, sauts = [], 0
    fin = None
    while pos < len(paquet) and sauts < 20:
        longueur = paquet[pos]
        if longueur == 0:
            pos += 1
            break
        if longueur & 0xC0 == 0xC0:          # pointeur de compression
            if fin is None:
                fin = pos + 2
            pos = ((longueur & 0x3F) << 8) | paquet[pos + 1]
            sauts += 1
            continue
        morceaux.append(paquet[pos + 1:pos + 1 + longueur].decode("utf-8", "ignore"))
        pos += 1 + longueur
    return ".".join(morceaux), (fin if fin is not None else pos)


def nom_mdns(ip, delai=1.2):
    """Question mDNS « quel nom pour cette IP ? » (type PTR), envoyée en multicast.

    Le bit 0x8000 de la classe (« QU ») demande une réponse directe (unicast)
    vers notre socket. On envoie aussi la même question directement à l'appareil,
    sur son port 5353, au cas où le multicast serait filtré.
    """
    inverse = ".".join(reversed(ip.split("."))) + ".in-addr.arpa"
    question = (struct.pack(">HHHHHH", 0, 0, 1, 0, 0, 0) + _nom_dns_encode(inverse)
                + struct.pack(">HH", 12, 0x8001))   # type 12 = PTR, classe 1 + bit QU
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(delai)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)   # reste sur le réseau local
        try:
            s.sendto(question, ("224.0.0.251", 5353))
        except OSError:
            pass
        try:
            s.sendto(question, (ip, 5353))
            while True:
                paquet, _ = s.recvfrom(4096)
                nom = _lire_reponse_ptr(paquet, inverse)
                if nom:
                    return nom
        except OSError:          # délai dépassé : pas de réponse
            return ""


def _lire_reponse_ptr(paquet, inverse):
    if len(paquet) < 12:
        return ""
    nb_questions, nb_reponses = struct.unpack(">HH", paquet[4:8])
    pos = 12
    for _ in range(nb_questions):
        _, pos = _lire_nom(paquet, pos)
        pos += 4
    for _ in range(nb_reponses):
        nom, pos = _lire_nom(paquet, pos)
        if pos + 10 > len(paquet):
            return ""
        type_, _, _, longueur = struct.unpack(">HHIH", paquet[pos:pos + 10])
        pos += 10
        if type_ == 12 and nom.lower() == inverse:
            return _lire_nom(paquet, pos)[0]
        pos += longueur
    return ""


# =======================================================================
#  Les services
# =======================================================================

def port_ouvert(ip, port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(DELAI_CONNEXION)
        return s.connect_ex((ip, port)) == 0


def _lire_page(ip, port, chiffre):
    """Requête HTTP écrite à la main : « GET / HTTP/1.0 », puis lecture de la réponse."""
    sock = socket.create_connection((ip, port), timeout=DELAI_LECTURE)
    try:
        if chiffre:
            contexte = ssl.create_default_context()
            contexte.check_hostname = False
            contexte.verify_mode = ssl.CERT_NONE    # certificats « maison » des box et imprimantes
            sock = contexte.wrap_socket(sock, server_hostname=ip)
        sock.sendall(f"GET / HTTP/1.0\r\nHost: {ip}\r\nUser-Agent: SupLink\r\n\r\n".encode())
        donnees = b""
        while len(donnees) < 16384:
            morceau = sock.recv(4096)
            if not morceau:
                break
            donnees += morceau
    finally:
        sock.close()
    return donnees.decode("utf-8", "ignore")


def banniere(ip, port):
    """Ce que le service annonce : première ligne (SSH, FTP…) ou titre de la page web."""
    try:
        if port in PORTS_WEB:
            page = _lire_page(ip, port, PORTS_WEB[port])
            titre = re.search(r"<title[^>]*>(.*?)</title>", page, re.I | re.S)
            serveur = re.search(r"^Server:\s*(.+)$", page, re.I | re.M)
            code = re.match(r"HTTP/\S+\s+(\d+)", page)
            morceaux = []
            if titre and titre.group(1).strip():
                morceaux.append("« " + " ".join(titre.group(1).split())[:60] + " »")
            if serveur:
                morceaux.append("serveur " + serveur.group(1).strip()[:40])
            if not morceaux and code:
                morceaux.append(f"réponse HTTP {code.group(1)}")
            return " · ".join(morceaux)
        if port in (21, 22, 23):
            with socket.create_connection((ip, port), timeout=DELAI_LECTURE) as s:
                return s.recv(256).decode("utf-8", "ignore").strip().splitlines()[0][:80]
    except (OSError, IndexError, ssl.SSLError):
        pass
    return ""


def analyser_services(ip):
    """Liste de [port, nom du service, bannière] pour chaque port ouvert."""
    ports = list(PORTS_SERVICES)
    with ThreadPoolExecutor(max_workers=len(ports)) as executeur:
        ouverts = [p for p, ok in zip(ports, executeur.map(lambda p: port_ouvert(ip, p), ports)) if ok]
        bannieres = list(executeur.map(lambda p: banniere(ip, p), ouverts))
    return [[p, PORTS_SERVICES[p], b] for p, b in zip(ouverts, bannieres)]


# =======================================================================
#  Le type
# =======================================================================

MOTS_TELEPHONE = ("android", "iphone", "ipad", "galaxy", "phone", "redmi", "pixel", "huawei")


def deviner_type(fabricant, ports, nom, ip=""):
    """Les ports ouverts trahissent souvent le rôle de l'appareil."""
    nom = (nom or "").lower()
    ports = set(ports)
    if ports & {9100, 631, 515}:
        return "Imprimante"
    if any(m in nom for m in MOTS_TELEPHONE):
        return "Téléphone / tablette"
    if 554 in ports:
        return "Caméra IP"
    if ports & {135, 445, 3389}:
        return "Ordinateur Windows"
    if 53 in ports or (ip.endswith(".1") and ports & {80, 443}):
        return "Routeur / box"
    type_fabricant = oui.deviner_type(fabricant)
    if type_fabricant != "Inconnu":
        return type_fabricant
    if 22 in ports:
        return "Serveur / Linux"
    if "aléatoire" in (fabricant or ""):
        return "Téléphone / tablette"
    return "Inconnu"


# =======================================================================
#  Tout ensemble
# =======================================================================

def identifier(ip, fabricant=""):
    """Noms + services + type d'un appareil. Les recherches se font en parallèle (~2 s)."""
    executeur = ThreadPoolExecutor(max_workers=4)
    f_dns = executeur.submit(nom_dns, ip)
    f_netbios = executeur.submit(nom_netbios, ip)
    f_mdns = executeur.submit(nom_mdns, ip)
    f_services = executeur.submit(analyser_services, ip)
    noms = {"NetBIOS": f_netbios.result(), "mDNS": f_mdns.result()}
    services = f_services.result()
    try:
        noms["DNS"] = f_dns.result(timeout=3)   # le DNS inverse peut être lent : on n'attend pas plus
    except Exception:
        noms["DNS"] = ""
    executeur.shutdown(wait=False)
    # Le nom affiché : NetBIOS (nom Windows) puis mDNS puis DNS.
    nom = noms["NetBIOS"] or noms["mDNS"] or noms["DNS"]
    return {"nom": nom, "noms": noms, "services": services,
            "type": deviner_type(fabricant, [s[0] for s in services], nom, ip)}
