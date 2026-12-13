"""Base de données SQLite : création des tables et accès partagé entre threads.

Le serveur a plusieurs threads (un par client + la surveillance) qui utilisent
la même connexion SQLite. Un verrou (Lock) garantit qu'un seul thread à la fois
touche la base.
"""
import hashlib
import os
import sqlite3
import threading
from contextlib import contextmanager

import config

_verrou = threading.Lock()
_connexion = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS service (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    nom          TEXT NOT NULL UNIQUE,
    localisation TEXT
);

CREATE TABLE IF NOT EXISTS utilisateur (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    nom          TEXT NOT NULL,
    login        TEXT NOT NULL UNIQUE,
    mot_de_passe TEXT NOT NULL,            -- haché, jamais en clair
    role         TEXT NOT NULL CHECK (role IN ('administrateur', 'chef_service', 'maintenance')),
    service_id   INTEGER REFERENCES service(id)
);

CREATE TABLE IF NOT EXISTS equipement (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    type             TEXT NOT NULL,
    marque           TEXT,
    numero_serie     TEXT,
    service_id       INTEGER REFERENCES service(id),
    date_acquisition TEXT,
    etat             TEXT NOT NULL DEFAULT 'fonctionnel'
                     CHECK (etat IN ('fonctionnel', 'en panne', 'en maintenance', 'hors ligne')),
    adresse_ip       TEXT,
    adresse_mac      TEXT,
    fabricant        TEXT,
    supervise        INTEGER NOT NULL DEFAULT 0,
    derniere_reponse TEXT
);

CREATE TABLE IF NOT EXISTS panne (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    equipement_id INTEGER NOT NULL REFERENCES equipement(id) ON DELETE CASCADE,
    date          TEXT NOT NULL,
    description   TEXT,
    urgence       TEXT NOT NULL CHECK (urgence IN ('faible', 'moyenne', 'urgente')),
    statut        TEXT NOT NULL DEFAULT 'signalee'
                  CHECK (statut IN ('signalee', 'en cours', 'resolue')),
    declarant_id  INTEGER REFERENCES utilisateur(id)   -- NULL = détecté par le système
);

-- Tous les appareils vus par les scans (enregistrés comme équipement ou pas)
CREATE TABLE IF NOT EXISTS appareil (
    ip            TEXT PRIMARY KEY,
    mac           TEXT,
    fabricant     TEXT,
    nom           TEXT,
    noms          TEXT,          -- JSON : {"DNS": ..., "NetBIOS": ..., "mDNS": ...}
    type          TEXT,
    services      TEXT,          -- JSON : [[port, service, bannière], ...]
    en_ligne      INTEGER NOT NULL DEFAULT 0,
    ping          INTEGER NOT NULL DEFAULT 0,
    premiere_vue  TEXT,
    derniere_vue  TEXT
);
"""


def _conn():
    global _connexion
    if _connexion is None:
        _connexion = sqlite3.connect(config.FICHIER_BD, check_same_thread=False)
        _connexion.row_factory = sqlite3.Row
        _connexion.execute("PRAGMA foreign_keys = ON")
    return _connexion


@contextmanager
def transaction():
    """Plusieurs requêtes d'un coup : tout est enregistré, ou rien."""
    with _verrou:
        conn = _conn()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise


def executer(sql, params=()):
    """INSERT / UPDATE / DELETE. Renvoie (id de la ligne créée, nombre de lignes touchées)."""
    with transaction() as conn:
        cur = conn.execute(sql, params)
        return cur.lastrowid, cur.rowcount


def lire(sql, params=()):
    with _verrou:
        return [dict(r) for r in _conn().execute(sql, params).fetchall()]


def lire_un(sql, params=()):
    lignes = lire(sql, params)
    return lignes[0] if lignes else None


# --- Mots de passe ------------------------------------------------------

def hacher_mdp(mdp, sel=None):
    sel = sel or os.urandom(16).hex()
    empreinte = hashlib.pbkdf2_hmac("sha256", mdp.encode(), bytes.fromhex(sel), 100_000)
    return f"{sel}${empreinte.hex()}"


def verifier_mdp(mdp, stocke):
    sel = stocke.split("$", 1)[0]
    return hacher_mdp(mdp, sel) == stocke


# --- Initialisation -----------------------------------------------------

def init_bd():
    with _verrou:
        _conn().executescript(SCHEMA)
    if lire_un("SELECT 1 FROM utilisateur WHERE role = 'administrateur'") is None:
        executer(
            "INSERT INTO utilisateur (nom, login, mot_de_passe, role) VALUES (?, ?, ?, 'administrateur')",
            ("Administrateur", config.ADMIN_LOGIN, hacher_mdp(config.ADMIN_MDP)),
        )
        return True   # compte admin créé
    return False
