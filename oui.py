"""Trouver le fabricant d'un appareil grâce au début de son adresse MAC (OUI).

Les 3 premiers octets d'une adresse MAC (ex. 00:50:56) sont attribués par
l'IEEE à un fabricant. Ci-dessous un petit échantillon ; la liste complète
est chargée au démarrage du serveur depuis l'un de ces fichiers, s'il est
présent à côté du programme :
  * manuf   : liste de Wireshark, construite à partir du registre IEEE
              (https://www.wireshark.org/download/automated/data/manuf) ;
  * oui.txt : fichier officiel de l'IEEE (https://standards-oui.ieee.org/oui/oui.txt).

Certains fabricants n'ont qu'un petit bloc d'adresses : le préfixe fait alors
28 ou 36 bits au lieu de 24 (ex. « 00:1B:C5:00:00/36 » dans le fichier manuf).
"""
import os
import re

import config

FABRICANTS = {
    "00:00:0C": "Cisco",
    "00:00:AA": "Xerox",
    "00:00:85": "Canon",
    "00:00:48": "Seiko Epson",
    "00:80:77": "Brother",
    "00:04:00": "Lexmark",
    "08:00:09": "Hewlett-Packard",
    "00:14:22": "Dell",
    "00:03:93": "Apple",
    "00:50:56": "VMware",
    "00:0C:29": "VMware",
    "08:00:27": "VirtualBox",
    "52:54:00": "QEMU/KVM",
    "B8:27:EB": "Raspberry Pi",
    "DC:A6:32": "Raspberry Pi",
}

# Petits blocs : nombre de bits -> {début de l'adresse en hexadécimal: fabricant}
BLOCS = {28: {}, 36: {}}

# mot-clé dans le nom du fabricant -> type probable de l'appareil
TYPES_PROBABLES = [
    (("cisco", "tp-link", "ubiquiti", "netgear", "juniper", "mikrotik", "d-link", "aruba", "huawei"), "Matériel réseau"),
    (("canon", "epson", "brother", "xerox", "lexmark", "kyocera", "ricoh"), "Imprimante"),
    (("hewlett", "hp"), "Ordinateur ou imprimante"),
    (("dell", "lenovo", "asus", "acer", "intel", "apple", "msi"), "Ordinateur"),
    (("vmware", "virtualbox", "qemu", "pcs systemtechnik"), "Machine virtuelle"),
    (("raspberry",), "Mini-ordinateur"),
]

_FORMAT_MAC = re.compile(r"[0-9A-Fa-f]{2}([:-]?[0-9A-Fa-f]{2}){5}")


def normaliser_mac(mac):
    """'a4-5e-60-12-34-56' -> 'A4:5E:60:12:34:56'. Lève ValueError si invalide."""
    mac = mac.strip()
    if not _FORMAT_MAC.fullmatch(mac):
        raise ValueError(f"Adresse MAC invalide : {mac}")
    chiffres = re.sub(r"[:-]", "", mac).upper()
    return ":".join(chiffres[i:i + 2] for i in range(0, 12, 2))


def est_adresse_locale(mac):
    """Bit « administré localement » : MAC inventée par le système (téléphone, VM…)."""
    return bool(int(mac[:2], 16) & 0x02)


def fabricant(mac):
    if not mac:
        return ""
    chiffres = mac.replace(":", "").upper()
    for bits in (36, 28):                      # le bloc le plus précis d'abord
        nom = BLOCS[bits].get(chiffres[:bits // 4])
        if nom:
            return nom
    nom = FABRICANTS.get(mac[:8].upper())
    if nom:
        return nom
    if est_adresse_locale(mac):
        return "Adresse aléatoire (téléphone, VM...)"
    return "Inconnu"


def deviner_type(nom_fabricant):
    nom = (nom_fabricant or "").lower()
    for mots, type_appareil in TYPES_PROBABLES:
        if any(mot in nom for mot in mots):
            return type_appareil
    return "Inconnu"


_LIGNE_IEEE = re.compile(r"^([0-9A-F]{2})-([0-9A-F]{2})-([0-9A-F]{2})\s+\(hex\)\s+(.+)$")


def _ajouter_ligne_manuf(ligne):
    """Ligne Wireshark : « préfixe<TAB>nom court<TAB>nom complet »."""
    if not ligne.strip() or ligne.startswith("#"):
        return False
    champs = [c.strip() for c in ligne.rstrip("\n").split("\t")]
    if len(champs) < 2:
        return False
    nom = champs[2] if len(champs) > 2 and champs[2] else champs[1]
    prefixe, _, bits = champs[0].partition("/")
    chiffres = prefixe.replace(":", "").upper()
    if bits:
        bits = int(bits)
        if bits not in BLOCS:
            return False
        BLOCS[bits][chiffres[:bits // 4]] = nom
    elif len(chiffres) == 6:
        FABRICANTS[":".join(chiffres[i:i + 2] for i in (0, 2, 4))] = nom
    else:
        return False
    return True


def _ajouter_ligne_ieee(ligne):
    m = _LIGNE_IEEE.match(ligne.strip())
    if m:
        FABRICANTS[f"{m[1]}:{m[2]}:{m[3]}"] = m[4].strip()
    return bool(m)


def charger_fichier(chemins=(config.FICHIER_MANUF, config.FICHIER_OUI)):
    """Charge la première liste trouvée (Wireshark ou IEEE). Renvoie le nombre d'entrées lues."""
    for chemin in chemins:
        if not os.path.exists(chemin):
            continue
        lire_ligne = _ajouter_ligne_ieee if chemin.endswith(".txt") else _ajouter_ligne_manuf
        with open(chemin, encoding="utf-8", errors="ignore") as f:
            nombre = sum(lire_ligne(ligne) for ligne in f)
        if nombre:
            return nombre
    return 0


def nombre_fabricants():
    return len(FABRICANTS) + sum(len(b) for b in BLOCS.values())
