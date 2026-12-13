"""Paramètres communs au serveur et aux clients."""
import os
import sys

# Dossier des données (base, journal, manuf). Pour un .exe (PyInstaller), c'est le
# dossier de l'exécutable, et non le dossier temporaire où il se décompresse.
EXECUTABLE = getattr(sys, "frozen", False)
DOSSIER = os.path.dirname(os.path.abspath(sys.executable if EXECUTABLE else __file__))

# --- Identité de la plateforme -------------------------------------------
NOM_APP = "SupLink"
ECOLE = "Sup'PTIC"
SLOGAN = "Le lien entre les services, la maintenance et le réseau"


def ressource(nom):
    """Fichier livré avec le programme (ex. le logo). Dans un .exe, PyInstaller le
    décompresse dans un dossier temporaire (sys._MEIPASS)."""
    return os.path.join(getattr(sys, "_MEIPASS", DOSSIER), nom)

# --- Réseau -------------------------------------------------------------
HOTE_ECOUTE = "0.0.0.0"          # le serveur écoute sur toutes ses cartes réseau
PORT_TCP = 5000                  # port des commandes (LOGIN, ADD_EQUIP, ...)
SERVEUR_PAR_DEFAUT = "127.0.0.1" # adresse utilisée par le client si on n'en donne pas
PORT_DECOUVERTE = 5001           # UDP : les clients y cherchent les serveurs (broadcast)

# Réseau à scanner, ex. "192.168.1.0/24". None = réseau /24 de la machine serveur.
RESEAU_A_SCANNER = None

# --- Surveillance -------------------------------------------------------
INTERVALLE_SURVEILLANCE = 30     # secondes entre deux tours de ping
ECHECS_AVANT_ALERTE = 3          # pings ratés de suite avant de déclarer « hors ligne »
INTERVALLE_SCAN_AUTO = 600       # secondes entre deux scans automatiques (0 = désactivé)

# --- Fichiers -----------------------------------------------------------
FICHIER_BD = os.path.join(DOSSIER, "allocation.db")
FICHIER_JOURNAL = os.path.join(DOSSIER, "alertes.log")
FICHIER_MANUF = os.path.join(DOSSIER, "manuf")   # liste des fabricants de Wireshark
FICHIER_OUI = os.path.join(DOSSIER, "oui.txt")   # ou liste officielle IEEE (facultative)

# --- Compte créé au premier démarrage -----------------------------------
# Tous les mots de passe respectent la règle : 8 caractères minimum, au moins une
# majuscule, un chiffre et un caractère spécial (voir protocole.probleme_mot_de_passe).
ADMIN_LOGIN = "admin"
ADMIN_MDP = "Admin@2026"         # à changer après la première connexion

# Comptes de démonstration (créés par donnees_demo.py, affichés sur l'écran de connexion)
COMPTES_DEMO = [
    # login, mot de passe, rôle
    (ADMIN_LOGIN, ADMIN_MDP, "administrateur"),
    ("chef_scol", "Scol@2026", "chef_service"),
    ("chef_info", "Info@2026", "chef_service"),
    ("maint", "Maint@2026", "maintenance"),
]
