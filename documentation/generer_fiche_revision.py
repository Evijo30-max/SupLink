"""Génère la fiche de révision pour la présentation orale (Word + PDF).

    python documentation/generer_fiche_revision.py

Produit, à la racine du projet :
  * Fiche_revision_SupLink.docx
  * Fiche_revision_SupLink.pdf
"""
import os
import sys

from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generer_documentation as gd  # noqa: E402  (on réutilise la mise en page de la documentation)

SORTIE_DOCX = os.path.join(gd.RACINE, "Fiche_revision_SupLink.docx")
SORTIE_PDF = os.path.join(gd.RACINE, "Fiche_revision_SupLink.pdf")
AMBRE = RGBColor(0xB4, 0x53, 0x09)


class Fiche(gd.Doc):
    def pied_de_page(self):
        pied = self.d.sections[0].footer.paragraphs[0]
        pied.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = pied.add_run("SupLink — fiche de révision pour la présentation  ·  page ")
        r.font.size, r.font.color.rgb = Pt(8.5), gd.DOUX
        self.champ(pied, "PAGE", 8.5)

    def h1(self, texte, saut=False):
        """Les chapitres s'enchaînent (pas de page presque vide) ; saut=True pour les grandes parties."""
        return super().h1(texte, saut)

    def tableau(self, entetes, lignes, largeurs=None):
        """Comme la documentation, mais l'en-tête ne reste jamais seul en bas de page et se répète."""
        resultat = super().tableau(entetes, lignes, largeurs)
        table = self.d.tables[-1]
        entete = table.rows[0]
        entete._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
        for ligne in table.rows[:2]:
            for cellule in ligne.cells:
                for par in cellule.paragraphs:
                    par.paragraph_format.keep_with_next = True
        return resultat

    def qr(self, question, reponse, etoile=False):
        """Une question (en gras) et la réponse à dire (en retrait, sur fond clair)."""
        q = self.d.add_paragraph()
        q.paragraph_format.space_before = Pt(6)
        q.paragraph_format.space_after = Pt(2)
        q.paragraph_format.keep_with_next = True
        r = q.add_run(("★ " if etoile else "") + "Q. ")
        r.bold, r.font.color.rgb = True, AMBRE
        self.ecrire(q, "**" + question + "**")
        for morceau in reponse.split("\n"):
            par = self.d.add_paragraph()
            par.paragraph_format.left_indent = Cm(0.6)
            par.paragraph_format.space_after = Pt(1)
            gd.ombrer_paragraphe(par, "F8FAFC")
            self.ecrire(par, morceau, taille=10.5)


# =======================================================================
#  Contenu
# =======================================================================

def garde(doc):
    d = doc.d
    for _ in range(2):
        doc.espace()
    logo = os.path.join(gd.RACINE, "logo_suplink.png")
    if os.path.exists(logo):
        d.add_paragraph().add_run().add_picture(logo, width=Cm(2.4))
    p = d.add_paragraph()
    r = p.add_run("PRÉPARATION DE LA PRÉSENTATION ORALE")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(10), AMBRE
    p = d.add_paragraph()
    r = p.add_run("SupLink — fiche de révision")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(30), gd.TEXTE
    p = d.add_paragraph()
    r = p.add_run("Tout ce qu'il faut savoir sur l'application : le fonctionnement, les choix, le vocabulaire, "
                  "le code, et les questions que le jury peut poser, avec les réponses à donner.")
    r.font.size, r.font.color.rgb = Pt(13), gd.DOUX
    doc.espace()
    doc.encadre("Comment utiliser cette fiche",
                "1. Lisez d'abord **les 5 phrases à retenir** (page suivante) : elles répondent à la majorité "
                "des questions.\n"
                "2. Les questions marquées **★** sont les plus probables : apprenez leur réponse en priorité.\n"
                "3. Les réponses sur fond gris sont **à dire avec vos propres mots**, pas à réciter mot à mot.\n"
                "4. À la fin, la partie **« Testez-vous »** reprend les questions sans les réponses : "
                "entraînez-vous à voix haute.")
    doc.tableau(["", "Résumé de l'application"], [
        ["Nom", "**SupLink** — gestion des équipements de Sup'PTIC"],
        ["Cours", "Programmation d'application réseau"],
        ["Langage", "Python 3, bibliothèque standard uniquement (+ version .exe pour Windows)"],
        ["Architecture", "Client-serveur : 1 serveur central, plusieurs clients"],
        ["Réseau", "TCP port 5000 (commandes), UDP (alertes), UDP 5001 (recherche du serveur), ICMP, ARP"],
        ["Base", "SQLite, fichier `allocation.db`, 5 tables"],
        ["Rôles", "Administrateur, chef de service, maintenance"],
    ], [3.4, 13.2])


def essentiel(doc):
    doc.h1("1. L'essentiel", True)
    doc.h2("1.1 Présenter l'application en une minute")
    doc.encadre("À dire en introduction",
                "« SupLink est une application **client-serveur** qui gère le parc informatique de Sup'PTIC. "
                "Chaque service (scolarité, informatique…) a des équipements : ordinateurs, imprimantes, routeurs. "
                "L'application permet de faire l'**inventaire**, de **déclarer une panne** — la maintenance est alors "
                "prévenue **instantanément** — de **détecter automatiquement** un équipement qui ne répond plus, "
                "et de **scanner le réseau** pour découvrir les nouveaux appareils.\n"
                "Les commandes passent en **TCP**, les alertes en **UDP**. Le serveur gère plusieurs clients en même "
                "temps grâce aux **threads**, et les données sont dans une base **SQLite**. Il y a trois rôles : "
                "administrateur, chef de service et maintenance. »")
    doc.h2("1.2 Les 5 phrases à retenir")
    doc.etapes([
        "**Client-serveur** : un serveur central garde les données et les règles ; plusieurs clients se connectent "
        "à lui. Les clients ne se parlent pas entre eux.",
        "**TCP pour les commandes** (fiable : tout arrive, dans l'ordre) ; **UDP pour les alertes** (instantané, "
        "sans connexion, vers plusieurs postes).",
        "**Un thread par client** sur le serveur, et un **verrou** (`Lock`) pour protéger la base de données.",
        "Le **`\\n`** termine chaque message, car TCP est un **flux** d'octets : un message peut arriver en morceaux "
        "ou collé au suivant.",
        "Le **scan** utilise le **ping (ICMP)** pour trouver les appareils allumés et la **table ARP** pour obtenir "
        "leur adresse **MAC** (donc leur fabricant).",
    ], titre="")
    doc.h2("1.3 Ce que fait chaque utilisateur")
    doc.tableau(["Rôle", "Ce qu'il peut faire"], [
        ["**Administrateur**", "Tout : services, équipements, utilisateurs, pannes, alertes, scan du réseau, "
                               "Wake on LAN."],
        ["**Chef de service**", "Voir les équipements de **son** service, déclarer une panne, suivre les pannes "
                                "de son service."],
        ["**Maintenance**", "Recevoir les alertes, prendre en charge et résoudre les pannes, voir les équipements, "
                            "allumer un PC à distance."],
    ], [4, 12.6])
    doc.h2("1.4 Les programmes")
    doc.tableau(["Fichier", "Rôle"], [
        ["`serveur.py`", "Le serveur central : TCP, UDP, threads, surveillance, scan"],
        ["`client.py`", "Le client en mode texte (menu) + la partie réseau commune aux clients"],
        ["`client_graphique.py`", "Le client avec fenêtres (Tkinter)"],
        ["`protocole.py`", "Les règles du protocole : construire / découper / lire les messages"],
        ["`database.py`", "La base SQLite, le verrou, le hachage des mots de passe"],
        ["`reseau.py`", "Ping, table ARP, scan, Wake on LAN"],
        ["`identification.py`", "Nom (DNS, NetBIOS, mDNS), services ouverts et type d'un appareil"],
        ["`oui.py` + `manuf`", "Fabricant à partir de l'adresse MAC"],
        ["`interface.py`", "Le panneau de contrôle qui lance les autres programmes"],
        ["`config.py`", "Les réglages : port 5000, intervalles, chemins"],
        ["`test_clients.py`", "Les tests réseau automatiques"],
    ], [4.4, 12.2])


def technologies(doc):
    doc.h1("2. Les technologies et les « modèles »", True)
    doc.h2("2.1 Python")
    doc.qr("Pourquoi avoir choisi Python ?",
           "« Python est simple à lire, très utilisé pour la programmation réseau, et il contient déjà tout ce "
           "qu'il faut : sockets, threads, base de données, fenêtres. Pas besoin d'installer d'autres logiciels. »",
           True)
    doc.qr("Quelle version ?", "« Python 3 (versions 3.13 / 3.15). »")
    doc.qr("Python est-il compilé ou interprété ?",
           "« Interprété : un programme, l'interpréteur, lit le code et l'exécute. Pour Windows, nous avons aussi "
           "fabriqué des **.exe** (avec PyInstaller) qui contiennent Python : on peut lancer l'application sans "
           "installer Python. »")
    doc.qr("Qu'est-ce qu'un module ? une bibliothèque ?",
           "« Un **module** est un fichier de code réutilisable, par exemple `socket`. Une **bibliothèque** est un "
           "ensemble de modules. La *bibliothèque standard* est fournie avec Python ; on l'utilise avec "
           "`import socket`. »")
    doc.qr("Qu'est-ce qu'une fonction ? une classe ?",
           "« Une **fonction** est un bloc de code qui fait une tâche, par exemple `ping(ip)`. Une **classe** est un "
           "modèle d'objet qui regroupe des données et des fonctions, par exemple `ClientReseau`, qui garde la "
           "connexion et sait envoyer une requête. »")
    doc.qr("Qu'est-ce qu'une exception ?",
           "« Une erreur pendant l'exécution, par exemple un serveur injoignable. On l'attrape avec `try / except` "
           "pour afficher un message au lieu de faire planter le programme. »")
    doc.qr("Avez-vous utilisé un framework (Django, Flask…) ?",
           "« Non. Tout le réseau est fait directement avec les **sockets**, pour montrer qu'on maîtrise ce qui se "
           "passe. »", True)

    doc.h2("2.2 Les modules Python utilisés")
    doc.qr("Quelles bibliothèques avez-vous utilisées ?", "Voir le tableau ci-dessous.", True)
    doc.tableau(["Module", "À quoi il sert dans SupLink", "Phrase simple"], [
        ["`socket`", "Connexions TCP et UDP", "« La prise réseau : envoyer et recevoir des messages. »"],
        ["`threading`", "Plusieurs tâches en même temps", "« Un thread par client, plus la surveillance. »"],
        ["`sqlite3`", "La base de données", "« Ranger les données dans `allocation.db`. »"],
        ["`tkinter`", "Les fenêtres", "« Les boutons, tableaux, formulaires. »"],
        ["`subprocess`", "Lancer d'autres programmes", "« Le panneau lance le serveur ; on lance `ping`. »"],
        ["`hashlib`", "Hacher les mots de passe", "« Ne jamais stocker le mot de passe en clair. »"],
        ["`queue`", "File d'attente entre threads", "« Le thread réseau dépose, la fenêtre récupère. »"],
        ["`concurrent.futures`", "Groupe de threads", "« 64 pings en parallèle pendant le scan. »"],
        ["`ipaddress`", "Calculs d'adresses IP", "« Liste des adresses de 192.168.1.0/24. »"],
        ["`logging`", "Journal", "« Écrire les événements et `alertes.log`. »"],
        ["`json`, `struct`, `ssl`", "Formats de données", "« Ranger les services, construire les paquets "
                                                         "NetBIOS/mDNS, lire les sites HTTPS. »"],
    ], [3.6, 5.4, 7.6])
    doc.p("**Outils hors Python**, utilisés seulement pour *fabriquer* l'application : **PyInstaller** (les .exe), "
          "**python-docx** et **Pillow** (la documentation et le logo).")

    doc.h2("2.3 Les « modèles »")
    doc.qr("Quel modèle d'architecture ?",
           "« Le modèle **client-serveur** : un serveur central garde les données et les règles, plusieurs clients "
           "se connectent à lui. »", True)
    doc.qr("Différence avec le pair-à-pair (peer-to-peer) ?",
           "« En pair-à-pair, chaque ordinateur est à la fois client et serveur (comme le torrent). Chez nous, il y "
           "a **un seul serveur central** : c'est plus simple pour garder une base unique et contrôler les droits. »")
    doc.qr("Où se situe votre application dans le modèle OSI / TCP-IP ?",
           "« Nous avons programmé la **couche application** (notre protocole) et utilisé directement la "
           "**couche transport** (TCP et UDP). »", True)
    doc.tableau(["Couche", "Dans SupLink"], [
        ["**7 — Application**", "Notre protocole (`LOGIN;…`), DNS, HTTP, mDNS, NetBIOS"],
        ["**4 — Transport**", "**TCP** (commandes, port 5000) et **UDP** (alertes, recherche du serveur)"],
        ["**3 — Réseau**", "**IP** (adresses) et **ICMP** (ping)"],
        ["**2 — Liaison**", "**ARP**, adresses **MAC** (fabricant, Wake on LAN)"],
        ["**1 — Physique**", "Câble Ethernet, Wi-Fi"],
    ], [4.4, 12.2])
    doc.qr("Quel est le modèle de données ?",
           "« 5 tables reliées : un **service** contient des **équipements** et des **utilisateurs** ; un "
           "équipement peut avoir des **pannes** ; la table **appareil** garde ce que le scan a trouvé. »")

    doc.h2("2.4 L'aide de l'intelligence artificielle")
    doc.qr("Avez-vous utilisé l'IA ?",
           "Répondez **honnêtement**. Par exemple : « Oui, je me suis fait aider par l'assistant IA "
           "**Claude Opus 5.5** (Anthropic), via **Claude Code**, pour une partie du code et la documentation. "
           "J'ai testé l'application et je sais expliquer comment elle fonctionne. »\n"
           "Le jury pardonne l'aide, pas un mensonge découvert par une question technique : c'est pour cela qu'il "
           "faut connaître le contenu de cette fiche.", True)


def vocabulaire(doc):
    doc.h1("3. Le vocabulaire à connaître")
    doc.tableau(["Mot", "Définition simple"], [
        ["**Adresse IP** ★", "Le « numéro de maison » d'un appareil sur le réseau, ex. `192.168.1.207`."],
        ["**Port** ★", "Le « numéro de porte » d'un programme sur un ordinateur. Notre serveur écoute la porte 5000."],
        ["**Socket**", "Le point de connexion d'un programme au réseau : on y écrit et on y lit des messages."],
        ["**127.0.0.1**", "« Moi-même » : l'ordinateur sur lequel on est (localhost)."],
        ["**Adresse MAC**", "L'identifiant de la carte réseau, fixé à l'usine. Le début indique le fabricant."],
        ["**IP ou MAC ?**", "L'IP peut changer selon le réseau ; la MAC est liée à la carte. **ARP** fait le lien."],
        ["**Masque /24**", "Les 3 premiers nombres désignent le réseau : 192.168.1.x = 254 adresses possibles."],
        ["**Protocole**", "Des règles communes pour se comprendre, comme une langue."],
        ["**TCP**", "Transport **fiable**, avec connexion : tout arrive, dans l'ordre. Comme un appel téléphonique."],
        ["**UDP**", "Transport **rapide**, sans connexion ni garantie. Comme crier dans la cour."],
        ["**ICMP / ping**", "Message « tu es là ? ». S'il y a une réponse, l'appareil est allumé."],
        ["**ARP**", "Protocole qui trouve la MAC correspondant à une IP sur le réseau local."],
        ["**Broadcast**", "Message envoyé à **tous** les appareils du réseau local (255.255.255.255)."],
        ["**Multicast**", "Message envoyé à un **groupe** d'appareils intéressés (ex. 224.0.0.251 pour mDNS)."],
        ["**DHCP**", "Le service de la box qui donne automatiquement une IP aux appareils."],
        ["**DNS**", "L'annuaire qui traduit un nom en adresse IP, ou l'inverse."],
        ["**Pare-feu**", "Le « gardien » qui bloque ou autorise les connexions."],
        ["**Processus / thread**", "Un processus est un programme qui tourne ; les threads sont des tâches à "
                                   "l'intérieur, qui partagent sa mémoire et travaillent en même temps."],
        ["**Hachage**", "Transformation à sens unique d'un mot de passe : on stocke le résultat, jamais le mot de passe."],
        ["**UTF-8**", "La façon de transformer le texte (avec accents) en octets."],
        ["**Wake on LAN**", "Allumer un PC éteint à distance avec un « paquet magique »."],
    ], [4.2, 12.4])


def tcp_udp(doc):
    doc.h1("4. TCP, UDP et le protocole")
    doc.h2("4.1 TCP et UDP — le cœur du cours")
    doc.qr("Pourquoi TCP pour les commandes et UDP pour les alertes ?",
           "« Une commande — déclarer une panne, ajouter un équipement — doit arriver **à coup sûr**, complète et "
           "dans l'ordre : c'est TCP, avec une réponse `OK`. Une alerte doit partir **tout de suite** vers "
           "plusieurs postes, sans établir de connexion : c'est UDP. »", True)
    doc.qr("Et si une alerte UDP se perd ?",
           "« Rien ne repose seulement sur elle : la panne est déjà enregistrée dans la base (par TCP), et "
           "l'alerte est écrite dans `alertes.log`, que la page Alertes relit en TCP (`LIST_ALERTES`). "
           "L'UDP sert à prévenir vite, pas à garder l'information. »", True)
    doc.qr("Comment le serveur sait-il où envoyer l'alerte ?",
           "« Le client ouvre un socket UDP sur le **port 0** (le système choisit un port libre) et annonce ce "
           "port dans `LOGIN;login;mdp;port_udp`. Le serveur prend l'IP de la connexion TCP et ce port. »")
    doc.qr("Pourquoi le port 0 ?",
           "« Pour pouvoir lancer plusieurs clients sur le même PC : avec un port fixe, le 2e client aurait "
           "l'erreur « adresse déjà utilisée ». »")
    doc.qr("Qu'est-ce que la poignée de main TCP ?",
           "« **SYN → SYN-ACK → ACK**, faite par `connect()` côté client et `accept()` côté serveur. La fermeture "
           "se fait avec **FIN / ACK**. »")
    doc.qr("Un pirate peut-il envoyer de fausses alertes UDP ?",
           "« Le client ignore tout datagramme qui ne vient pas de l'IP du serveur. Une IP peut être usurpée, "
           "mais c'est une première protection. »")
    doc.qr("Pourquoi ne pas avoir fait un site web (HTTP) ?",
           "« Le but du cours est de programmer les sockets nous-mêmes. Avec HTTP, une bibliothèque aurait tout "
           "caché. Et un serveur HTTP classique ne peut pas prévenir un client sans qu'il le demande, alors que "
           "l'UDP le fait. »")

    doc.h2("4.2 Notre protocole")
    doc.puces([
        "un message = **une ligne de texte UTF-8** terminée par `\\n` ;",
        "les informations sont séparées par **`;`** ; le premier mot est la **commande** ;",
        "le serveur répond `OK;…`, `ERREUR;message`, ou `LISTE;n` suivi de **n lignes** ;",
        "un `;` tapé par l'utilisateur est remplacé par `,` pour ne pas casser le découpage.",
    ])
    doc.code("""Client  → LOGIN;maint;Maint@2026;50983
Serveur → OK;Bienvenue Équipe Maintenance;maintenance;
Client  → LIST_PANNES
Serveur → LISTE;1
Serveur → 5;Imprimante HP (#3);Scolarité;2026-12-03 20:49;Bourrage papier;urgente;signalee;Chef Scolarité
Client  → UPDATE_PANNE;5;en cours
Serveur → OK;Panne 5 : en cours""")
    doc.qr("Pourquoi un `\\n` à la fin de chaque message ?",
           "« TCP est un **flux d'octets**, pas une suite de messages : un `recv()` peut rendre la moitié d'un "
           "message, ou deux messages collés. La classe `LecteurLignes` accumule les octets jusqu'au `\\n`. "
           "Le test n°4 le prouve. »", True)
    doc.qr("Comment le serveur envoie-t-il une liste ?",
           "« `LISTE;n` puis exactement n lignes : le client sait combien de lignes lire. »")
    doc.qr("Que fait le serveur avec une commande inconnue ?",
           "« Il répond `ERREUR;Commande inconnue` et la connexion reste ouverte. Une ligne de plus de 64 Ko "
           "ferme la connexion (protection contre un client malveillant). »")
    doc.h3("Les commandes principales")
    doc.tableau(["Commande", "Qui ?", "Rôle"], [
        ["`LOGIN` / `LOGOUT`", "tous", "Connexion / déconnexion"],
        ["`LIST_EQUIP`, `COUNT`, `SEARCH`", "tous", "Voir, compter, chercher les équipements"],
        ["`ADD_EQUIP`, `MOD_EQUIP`, `DEL_EQUIP`", "admin", "Gérer l'inventaire"],
        ["`DECLARE_PANNE`", "tous", "Déclarer une panne → alerte UDP"],
        ["`UPDATE_PANNE`, `LIST_PANNES`", "admin, maint.", "Suivre les pannes"],
        ["`LIST_ALERTES`", "admin, maint.", "Relire les alertes en TCP"],
        ["`ADD_SERVICE`, `ADD_USER`…", "admin", "Services et comptes"],
        ["`SCAN`, `LIST_APPAREILS`, `DETAIL_APPAREIL`", "admin", "Découverte du réseau"],
        ["`VALIDER_APPAREIL`", "admin", "Enregistrer un appareil trouvé"],
        ["`REVEILLER`", "admin, maint.", "Wake on LAN"],
    ], [6.6, 2.8, 7.2])
    doc.h3("Les messages UDP")
    doc.tableau(["Message", "Envoyé à"], [
        ["`ALERTE;équipement;service;message;urgence`", "maintenance + admin"],
        ["`NOUVEL_APPAREIL;ip;mac;fabricant;type;nom`", "admin"],
        ["`SUPLINK_RECHERCHE` (broadcast, port 5001)", "tous les serveurs du réseau (envoyé par le client)"],
        ["`SUPLINK_SERVEUR;nom;port;ip`", "le client qui cherche (réponse du serveur)"],
    ], [9.6, 7])


def threads(doc):
    doc.h1("5. Threads et accès concurrents")
    doc.qr("Comment le serveur gère-t-il plusieurs clients en même temps ?",
           "« **Un thread par client.** La boucle principale fait `accept()`, puis lance un thread qui ne s'occupe "
           "que de ce client. Un scan de 10 s ne bloque que celui qui l'a demandé. Le test n°1 lance 10 clients "
           "en parallèle : 200 échanges, 0 erreur. »", True)
    doc.qr("Deux clients modifient la base en même temps : que se passe-t-il ?",
           "« La base est protégée par un **verrou** (`threading.Lock`) : un seul thread à la fois. La déclaration "
           "de panne se fait en **transaction** (panne + état de l'équipement) : tout ou rien. »", True)
    doc.qr("Combien de threads dans le serveur ?",
           "« Le principal (`accept`), un par client, 3 de fond (`surveillance`, `scan-auto`, `decouverte`), et "
           "64 temporaires pendant un scan. »")
    doc.qr("Pourquoi des threads plutôt que `select` ou `asyncio` ?",
           "« C'est plus simple à lire et à expliquer, et suffisant pour une école (quelques dizaines de clients). "
           "Pour des milliers de clients, `asyncio` serait plus économe. »")
    doc.qr("Pourquoi la fenêtre du client ne se fige-t-elle pas ?",
           "« Chaque requête part dans un **thread** ; le résultat revient par une **file** (`queue`), car "
           "Tkinter ne doit être modifié que depuis son propre thread. »", True)
    doc.qr("Différence entre thread et processus ?",
           "« Un processus est un programme en cours d'exécution, avec sa mémoire. Les threads sont des tâches "
           "à l'intérieur d'un processus : ils partagent la même mémoire, d'où le besoin d'un verrou. »")


def decouverte(doc):
    doc.h1("6. La découverte du réseau")
    doc.qr("Comment fonctionne le scan ?",
           "« 1) **Ping** des 254 adresses du réseau en parallèle (64 threads, ICMP). 2) Lecture de la **table "
           "ARP** (`arp -a`) pour les adresses MAC. 3) Pour chaque appareil : son **nom** (DNS, NetBIOS, mDNS), "
           "ses **ports ouverts** et son **type**. Le tout prend environ 10 secondes. »", True)
    doc.qr("Comment trouvez-vous un appareil qui bloque le ping ?",
           "« Pour envoyer le ping, Windows doit d'abord connaître sa MAC : la requête **ARP** reçoit une réponse "
           "même si le pare-feu bloque le ping. L'appareil apparaît donc dans la table ARP (ex. 192.168.1.241). »",
           True)
    doc.qr("Comment trouvez-vous le fabricant ?",
           "« Les 3 premiers octets de la MAC (l'**OUI**) sont attribués par l'IEEE à un fabricant. Le serveur "
           "cherche ce préfixe dans le fichier `manuf` de Wireshark (environ 59 000 préfixes). »")
    doc.qr("Pourquoi « MAC aléatoire » pour certains appareils ?",
           "« Les téléphones récents inventent une MAC pour protéger la vie privée : le bit « administré "
           "localement » est à 1, et on ne peut pas trouver le fabricant. »")
    doc.qr("Comment obtenez-vous le nom des appareils ?",
           "« Trois méthodes en parallèle : **DNS inverse** ; **NetBIOS** (UDP 137) pour les PC Windows ; "
           "**mDNS** en **multicast** vers 224.0.0.251:5353 pour les téléphones et imprimantes, "
           "ex. `Android_74N9849C.local`. »")
    doc.qr("Comment trouvez-vous les services d'un appareil ?",
           "« Connexion TCP sur 14 ports courants (22 SSH, 80 HTTP, 443 HTTPS, 445 partage Windows, 9100 "
           "imprimante…). Si la connexion réussit, un programme écoute. Je lis son annonce : SSH envoie sa version "
           "(`SSH-2.0-OpenSSH_8.4`) ; pour un site web, j'envoie une requête `GET / HTTP/1.0` et je lis le titre. »")
    doc.qr("Comment devinez-vous le type d'appareil ?",
           "« Par les ports : 9100 → imprimante ; 135/445/3389 → PC Windows ; 53 → box ; un nom « Android… » → "
           "téléphone ; sinon d'après le fabricant. »")
    doc.qr("Comment faites-vous le ping sans droits administrateur ?",
           "« Fabriquer un paquet ICMP demande un « raw socket », donc les droits admin. J'appelle donc la "
           "commande `ping` de Windows avec `subprocess`. Si le ping échoue, je tente une connexion TCP : même "
           "une réponse « connexion refusée » prouve que l'appareil est allumé. »")
    doc.qr("Est-ce légal de scanner les ports ?",
           "« Sur **son propre réseau**, avec l'accord de l'administrateur, oui ; sur un réseau qui ne nous "
           "appartient pas, non. L'application ne scanne que le réseau local du serveur, et c'est réservé à "
           "l'administrateur. »", True)
    doc.qr("Comment fonctionne le Wake on LAN ?",
           "« Le serveur envoie un **paquet magique** : 6 octets `FF` puis 16 fois l'adresse MAC, en **UDP "
           "broadcast**. Un PC éteint n'a plus d'IP, mais sa carte réseau écoute encore et allume la machine. "
           "Il faut un PC relié par câble, avec le Wake on LAN activé dans le BIOS. »")
    doc.qr("Comment le client trouve-t-il le serveur sans connaître son IP ?",
           "« Il envoie `SUPLINK_RECHERCHE` en **broadcast UDP** sur le port 5001. Chaque serveur répond "
           "`SUPLINK_SERVEUR;nom;port;ip`. Le broadcast ne traverse pas les routeurs : cela ne marche que sur le "
           "réseau local ; sinon, on tape l'adresse à la main. »", True)
    doc.qr("Différence broadcast / multicast ?",
           "« Broadcast : à **tous** (Wake on LAN, recherche du serveur). Multicast : à un **groupe** intéressé "
           "(mDNS). »")


def surveillance(doc):
    doc.h1("7. Surveillance automatique et alertes")
    doc.qr("En combien de temps un équipement hors ligne est-il détecté ?",
           "« Entre **1 minute et 1 minute 30** : un test toutes les **30 s**, et il faut **3 échecs de suite**, "
           "pour éviter les fausses alertes (un PC qui redémarre). C'est réglable dans `config.py`. »", True)
    doc.tableau(["Cas", "Délai"], [
        ["L'appareil tombe juste **avant** un tour de vérification", "3e échec 60 s plus tard → **≈ 1 min**"],
        ["L'appareil tombe juste **après** un tour", "1er échec 30 s plus tard, 3e à 90 s → **≈ 1 min 30**"],
        ["Chaque test raté ajoute quelques secondes", "ping 0,8 s + essais TCP → **1 min à 1 min 35**"],
    ], [8.6, 8])
    doc.qr("Que se passe-t-il au 3e échec ?",
           "« L'équipement passe **hors ligne**, une panne « système » est créée, et une alerte **UDP** part "
           "instantanément vers la maintenance. »")
    doc.qr("Et quand l'appareil revient ?",
           "« Au tour suivant (30 s au plus) : il redevient fonctionnel, la panne automatique est fermée, et une "
           "alerte verte « De nouveau en ligne » est envoyée. »")
    doc.qr("Que se passe-t-il quand on déclare une panne ?",
           "« 1) Le client envoie `DECLARE_PANNE;3;Bourrage papier;urgente` en TCP. 2) Le serveur enregistre la "
           "panne et change l'état de l'équipement dans **une transaction**. 3) Il envoie `ALERTE;…` en **UDP** "
           "aux clients maintenance et admin connectés. 4) Il l'écrit dans `alertes.log`. 5) Il répond `OK` au "
           "déclarant. Chez la maintenance : bip, notification rouge, tableaux mis à jour. »", True)
    doc.qr("Les appareils seulement détectés (pas enregistrés) sont-ils surveillés ?",
           "« Seulement au scan automatique, toutes les 10 minutes. Pour une surveillance toutes les 30 s, il "
           "faut les enregistrer comme équipement. »")


def securite(doc):
    doc.h1("8. Sécurité, robustesse, base de données")
    doc.h2("8.1 Sécurité")
    doc.qr("Comment les mots de passe sont-ils stockés ?",
           "« **Hachés** avec PBKDF2-SHA256, 100 000 tours et un **sel** aléatoire. Même en lisant la base, on ne "
           "retrouve pas les mots de passe. »", True)
    doc.qr("Quelles sont les règles du mot de passe ?",
           "« 8 caractères minimum, une majuscule, un chiffre, un caractère spécial. Vérifiées par le client "
           "**et** par le serveur, qu'on ne peut pas contourner. »")
    doc.qr("Le mot de passe passe-t-il en clair sur le réseau ?",
           "« **Oui**, c'est la principale limite. Quelqu'un qui écoute le réseau avec Wireshark peut le lire. "
           "L'amélioration : chiffrer la connexion avec **TLS** (module `ssl`, `wrap_socket`), comme HTTPS. »\n"
           "→ Répondez franchement : reconnaître une limite et donner la solution est très bien vu.", True)
    doc.qr("Un chef de service peut-il voir les équipements des autres services ?",
           "« Non : le serveur vérifie le **rôle à chaque commande** et filtre côté serveur. Un client modifié ne "
           "peut pas contourner ce contrôle. »")
    doc.qr("Et l'injection SQL ?",
           "« Toutes les requêtes utilisent des paramètres `?` : la valeur est traitée comme une donnée, jamais "
           "comme du code SQL. »")
    doc.h2("8.2 Robustesse")
    doc.qr("Un client coupe brutalement (câble, Ctrl+C) ?",
           "« Le serveur reçoit 0 octet ou une erreur : le thread de ce client se termine proprement et son "
           "abonnement UDP est retiré. Les autres clients ne sont pas touchés (test n°3). »")
    doc.qr("Le serveur s'arrête : que voient les clients ?",
           "« À la commande suivante : « Connexion perdue », retour à l'écran de connexion. Rien n'est perdu : "
           "tout était déjà enregistré dans la base. »")
    doc.qr("On lance deux serveurs ?",
           "« Le second ne peut pas prendre le port 5000 : il affiche un message clair. Le bouton ■ Arrêter du "
           "panneau sait arrêter un serveur lancé ailleurs. »")
    doc.qr("Comment arrêter le serveur ?",
           "« Ctrl+C dans sa fenêtre, fermer la fenêtre, ou le bouton ■ Arrêter du panneau de contrôle. »")
    doc.qr("Le pare-feu Windows bloque ?",
           "« Il faut autoriser le programme sur les réseaux privés : TCP 5000 pour le serveur, UDP pour les "
           "alertes et la recherche du serveur. »")
    doc.h2("8.3 Base de données")
    doc.qr("Pourquoi SQLite et pas MySQL ?",
           "« Un simple fichier, sans serveur à installer, suffisant pour une école. Seul le serveur y accède. »",
           True)
    doc.tableau(["Table", "Contenu"], [
        ["`service`", "Les services de l'école (nom, localisation)"],
        ["`utilisateur`", "Les comptes (login, mot de passe haché, rôle, service)"],
        ["`equipement`", "Le matériel (type, marque, état, IP, MAC, fabricant, surveillé…)"],
        ["`panne`", "Les pannes (équipement, date, urgence, statut, déclarant ; vide = « système »)"],
        ["`appareil`", "Les appareils vus par les scans (nom, services, en ligne, première / dernière vue)"],
    ], [3.4, 13.2])


def code(doc):
    doc.h1("9. Le code : où est quoi ?", True)
    doc.p("Le jury demande souvent « **montrez-moi dans le code où…** ». Ouvrez ces 6 endroits à l'avance, "
          "chacun dans un onglet de l'éditeur :")
    doc.tableau(["#", "Fichier : ligne", "Ce qu'on y montre"], [
        ["1", "`serveur.py:805` — `main()`", "bind, listen, accept, un thread par client"],
        ["2", "`serveur.py:88` — `notifier()`", "l'envoi de l'alerte UDP (`sendto`)"],
        ["3", "`protocole.py:71` — `LecteurLignes`", "le découpage des messages TCP"],
        ["4", "`client.py:129` — `EcouteurAlertes`", "la réception UDP côté client"],
        ["5", "`database.py:88` et `:119`", "le verrou / la transaction, et le hachage"],
        ["6", "`reseau.py:145` — `scanner()`", "le scan (64 threads + ARP)"],
    ], [0.8, 6.4, 9.4])

    doc.h2("9.1 Le serveur attend les clients (serveur.py)")
    doc.code("""serveur = socket.socket(socket.AF_INET, socket.SOCK_STREAM)   # socket TCP, IPv4
serveur.bind((config.HOTE_ECOUTE, config.PORT_TCP))   # port 5000
serveur.listen()                                              # se met à écouter
conn, adresse = serveur.accept()                              # attend un client
threading.Thread(target=Session(conn, adresse).traiter).start()  # 1 thread""")
    doc.qr("Montrez-moi où le serveur attend les clients.",
           "« `AF_INET` = IPv4, `SOCK_STREAM` = TCP. `bind` réserve le port 5000, `listen` ouvre l'écoute, "
           "`accept` attend un client. Pour chaque client, je crée un thread, puis je retourne attendre le "
           "suivant. »", True)
    doc.qr("Où est traitée une commande ?",
           "« Dans la classe `Session` (`serveur.py:668`) : elle lit les lignes du client. `executer()` "
           "(ligne 697) découpe la ligne, cherche la commande dans le dictionnaire `COMMANDES` (ligne 636), "
           "vérifie le rôle, puis appelle la bonne fonction. »", True)
    doc.qr("Où l'alerte UDP est-elle envoyée ?",
           "« Dans `notifier()` (`serveur.py:88`) : `sock_udp.sendto(donnees, adresse)` envoie un datagramme, "
           "sans connexion, à l'IP et au port donnés par le client au LOGIN. »", True)
    doc.qr("Où est la surveillance ?",
           "« `verifier_equipements()` (`serveur.py:725`) : ping des équipements surveillés, compteur d'échecs, "
           "panne + alerte au 3e échec. »")

    doc.h2("9.2 Le découpage des messages (protocole.py)")
    doc.code("""while b"\\n" not in self.tampon:        # tant qu'on n'a pas un message complet
    donnees = self.sock.recv(4096)     # on lit jusqu'à 4096 octets
    if not donnees:                    # 0 octet = l'autre a fermé la connexion
        return None
    self.tampon += donnees             # on accumule
ligne, _, self.tampon = self.tampon.partition(b"\\n")   # coupe au \\n""")
    doc.qr("Comment découpez-vous les messages TCP ?",
           "« `recv` peut rendre un demi-message ou deux messages collés. Je garde les octets dans un tampon et je "
           "ne rends une ligne que quand j'ai vu le `\\n`. Ce qui reste est le début du message suivant. »", True)
    doc.qr("Pourquoi `sendall` et pas `send` ?",
           "« `send` peut n'envoyer qu'une partie des octets ; `sendall` recommence jusqu'à tout envoyer. »")
    doc.qr("Pourquoi `.encode()` et `.decode()` ?",
           "« Le réseau transporte des **octets**, pas du texte : `encode(\"utf-8\")` transforme le texte en "
           "octets avant l'envoi, `decode` fait l'inverse à la réception. »")

    doc.h2("9.3 Le client (client.py et client_graphique.py)")
    doc.code("""self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)   # SOCK_DGRAM = UDP
self.sock.bind(("", 0))                    # port 0 : port libre
donnees, expediteur = self.sock.recvfrom(4096)   # attend un datagramme
if expediteur[0] != self.ip_serveur:       # ignore ce qui ne vient pas du serveur
    continue""")
    doc.qr("Où le client se connecte-t-il et envoie-t-il une commande ?",
           "« `ClientReseau` : `socket.create_connection((hote, port))` fait la connexion TCP. `requete()` "
           "(`client.py:33`) envoie la commande et lit la réponse ; si c'est `LISTE;n`, il lit encore n lignes. »",
           True)
    doc.qr("Où le client reçoit-il les alertes ?",
           "« Dans le thread `EcouteurAlertes` (`client.py:129`) : socket UDP (`SOCK_DGRAM`), port 0, "
           "`recvfrom` donne le message **et** l'expéditeur, ce qui permet de rejeter les faux messages. »", True)
    doc.qr("Pourquoi la fenêtre ne se bloque-t-elle pas pendant un scan ?",
           "« `en_fond()` (`client_graphique.py:962`) fait le travail réseau dans un thread ; `traiter_file()` "
           "(ligne 971) regarde la file 10 fois par seconde et affiche les résultats. »")
    doc.qr("Où le client cherche-t-il les serveurs ?",
           "« `chercher_serveurs()` (`client.py:59`) : option `SO_BROADCAST`, envoi de `SUPLINK_RECHERCHE` à "
           "255.255.255.255:5001, écoute des réponses pendant 1,5 s. Côté serveur : `boucle_decouverte()` "
           "(`serveur.py:761`). »")

    doc.h2("9.4 La base (database.py)")
    doc.code("""sel = os.urandom(16).hex()                                   # 16 octets aléatoires
empreinte = hashlib.pbkdf2_hmac("sha256", mdp.encode(), bytes.fromhex(sel), 100_000)
return f"{sel}${empreinte.hex()}"                            # on stocke sel + empreinte""")
    doc.qr("Montrez-moi le hachage du mot de passe.",
           "« Le **sel** rend chaque empreinte unique, même pour deux mots de passe identiques. Les **100 000 "
           "tours** ralentissent un pirate qui essaierait des millions de mots de passe. Pour vérifier "
           "(`database.py:125`), je hache le mot de passe reçu avec le même sel et je compare. »", True)
    doc.qr("Comment protégez-vous la base ?",
           "« `_verrou = threading.Lock()` (`database.py:15`). `transaction()` (ligne 88) prend le verrou, puis "
           "`commit()` si tout va bien, `rollback()` en cas d'erreur : un seul thread à la fois, tout ou rien. »",
           True)

    doc.h2("9.5 Le réseau (reseau.py)")
    doc.code("""with ThreadPoolExecutor(max_workers=64) as executeur:
    reponses = dict(zip(adresses, executeur.map(ping, adresses)))
arp = table_arp()                                  # puis la table ARP

paquet = b"\\xff" * 6 + octets_mac * 16    # Wake on LAN
s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
s.sendto(paquet, ("255.255.255.255", 9))""")
    doc.qr("Montrez-moi le scan.",
           "« `scanner()` (`reseau.py:145`) : `ThreadPoolExecutor` est un groupe de 64 threads qui se partagent "
           "les 254 pings. Ensuite `table_arp()` (ligne 62) lance `arp -a` et lit les adresses MAC. »", True)
    doc.qr("Comment faites-vous le ping ?",
           "« J'appelle la commande `ping` de Windows avec `subprocess` et je vérifie qu'il y a « TTL= » dans la "
           "réponse : Windows peut répondre « succès » même quand l'hôte est injoignable. »")

    doc.h2("9.6 Questions de lecture de code")
    doc.tableau(["Question", "Réponse"], [
        ["Que fait `with ... as s:` ?", "Le socket (ou fichier) est **fermé automatiquement** à la fin du bloc, "
                                        "même en cas d'erreur."],
        ["Que fait `try / except OSError` ?", "Il attrape les erreurs réseau (serveur injoignable, connexion "
                                              "coupée) pour ne pas planter."],
        ["Pourquoi `settimeout(1.0)` sur le serveur ?", "`accept()` se réveille chaque seconde : Ctrl+C peut "
                                                        "arrêter le serveur sous Windows."],
        ["Que veut dire `*champs` ?", "La fonction accepte un nombre variable de valeurs : "
                                      "`envoyer(sock, \"LOGIN\", \"admin\", \"mdp\")`."],
        ["Pourquoi `if __name__ == \"__main__\":` ?", "Le code ne s'exécute que si on lance ce fichier "
                                                       "directement, pas quand un autre l'importe."],
        ["Que veut dire `daemon=True` ?", "Le thread s'arrête tout seul quand le programme principal s'arrête."],
        ["À quoi sert `config.py` ?", "Les réglages communs (port, intervalles, chemins) : on change à un seul "
                                      "endroit."],
    ], [6.2, 10.4])


def personnel(doc):
    doc.h1("10. Votre travail, les limites, la suite")
    doc.qr("Quelle a été la plus grande difficulté ?",
           "« Le découpage des messages TCP : un message peut arriver en morceaux ou collé à un autre. Résolu avec "
           "le `\\n` et un tampon de lecture. » (Autre exemple : envoyer les alertes UDP au bon port de chaque "
           "client.)", True)
    doc.qr("Comment avez-vous testé ?",
           "« Avec `test_clients.py` : 10 clients en parallèle (200 échanges, 0 erreur), une alerte UDP reçue, "
           "un client qui coupe brutalement, un message envoyé en 3 morceaux puis deux messages collés. Et des "
           "tests réels sur notre réseau : scan, détection hors ligne. »", True)
    doc.qr("Quelles sont les limites de votre application ?",
           "Réponses honnêtes :", True)
    doc.puces([
        "**pas de chiffrement** : les mots de passe passent en clair → ajouter TLS ;",
        "**un thread par client** : limité à quelques centaines de clients → `asyncio` irait plus loin ;",
        "**IPv4 et réseau local seulement** : pas d'IPv6, la recherche du serveur ne traverse pas les routeurs ;",
        "une **IP qui change** (DHCP) peut dédoubler un appareil dans la page Réseau ;",
        "l'historique des alertes est dans un **fichier** plutôt que dans la base ;",
        "pas de **sauvegarde automatique** de la base.",
    ])
    doc.qr("Si vous deviez continuer le projet ?",
           "« Chiffrer avec TLS, gérer IPv6, sauvegarder la base automatiquement, envoyer les alertes par e-mail "
           "ou sur téléphone, faire une version mobile. »")


def demo(doc):
    doc.h1("11. La démonstration")
    doc.h2("11.1 Scénario conseillé")
    doc.etapes([
        "Lancer le **panneau de contrôle** → **▶ Démarrer** : le voyant passe au vert. Montrer le journal.",
        "Ouvrir un client **maint / Maint@2026** : il recevra les alertes.",
        "Ouvrir un client **chef_scol / Scol@2026** → Équipements → **Déclarer une panne** (urgente) : "
        "**la notification arrive aussitôt chez la maintenance** (UDP).",
        "Côté maintenance : Pannes → **Prendre en charge** puis **Marquer résolue**.",
        "Client **admin / Admin@2026** : tableau de bord (cliquer sur les chiffres), puis **Réseau → Lancer le "
        "scan** : noms, services, fiche détaillée par double-clic.",
        "Montrer la **surveillance** : débrancher un appareil surveillé → alerte « Ne répond plus » après "
        "1 min à 1 min 30.",
        "Montrer dans la fenêtre du serveur les **noms de threads** : `[client-192.168.1.20:52144]`, "
        "`[surveillance]` — la preuve du multi-thread.",
    ])
    doc.h2("11.2 Check-list avant de commencer")
    doc.puces([
        "le serveur est **lancé** et le panneau affiche « En marche » ;",
        "tous les PC sont sur le **même réseau** (même Wi-Fi) ;",
        "le **pare-feu** autorise le programme (réseaux privés) ;",
        "si un client ne trouve pas le serveur : taper l'**IP** du serveur à la main ;",
        "pour une détection hors ligne rapide pendant la démo : dans `config.py`, "
        "`INTERVALLE_SURVEILLANCE = 10` et `ECHECS_AVANT_ALERTE = 2` (≈ 20 s) ;",
        "les 6 endroits du code (chapitre 9) sont ouverts dans l'éditeur.",
    ])
    doc.h2("11.3 Les comptes")
    doc.tableau(["Identifiant", "Mot de passe", "Rôle"], [
        ["admin", "Admin@2026", "Administrateur"],
        ["chef_scol", "Scol@2026", "Chef de service (Scolarité)"],
        ["chef_info", "Info@2026", "Chef de service (Informatique)"],
        ["maint", "Maint@2026", "Maintenance"],
    ], [4, 4, 8.6])


def testez_vous(doc):
    doc.h1("12. Testez-vous (sans les réponses)", True)
    doc.p("Répondez **à voix haute**, puis vérifiez dans la fiche. Visez les ★ en premier.")
    questions = [
        "★ Présentez l'application en une minute.",
        "★ Pourquoi une architecture client-serveur ?",
        "★ Pourquoi TCP pour les commandes et UDP pour les alertes ?",
        "★ Et si une alerte UDP se perd ?",
        "Comment le serveur sait-il à quel port envoyer l'alerte ?",
        "Pourquoi le client ouvre-t-il son socket UDP sur le port 0 ?",
        "Qu'est-ce que la poignée de main TCP ?",
        "★ Pourquoi un \\n à la fin de chaque message ?",
        "Comment le serveur envoie-t-il une liste ?",
        "★ Comment le serveur gère-t-il plusieurs clients en même temps ?",
        "★ Deux clients écrivent en même temps dans la base : que se passe-t-il ?",
        "Pourquoi la fenêtre du client ne se fige-t-elle pas ?",
        "Différence entre thread et processus ?",
        "★ Comment fonctionne le scan ?",
        "★ Comment trouvez-vous un appareil qui bloque le ping ?",
        "Comment trouvez-vous le fabricant d'un appareil ?",
        "Comment obtenez-vous le nom des appareils ?",
        "Différence broadcast / multicast ?",
        "Comment fonctionne le Wake on LAN ?",
        "★ Comment le client trouve-t-il le serveur sans connaître son IP ?",
        "★ En combien de temps un équipement hors ligne est-il détecté ? Pourquoi 3 échecs ?",
        "Que se passe-t-il, étape par étape, quand on déclare une panne ?",
        "★ Comment les mots de passe sont-ils stockés ?",
        "★ Le mot de passe passe-t-il en clair sur le réseau ? Que faudrait-il faire ?",
        "Comment évitez-vous l'injection SQL ?",
        "Un client coupe brutalement : que se passe-t-il ?",
        "Pourquoi SQLite ? Quelles sont les tables ?",
        "★ Quelles bibliothèques Python avez-vous utilisées ?",
        "Où se situe votre application dans le modèle OSI ?",
        "C'est quoi une adresse IP ? un port ? un socket ? une adresse MAC ?",
        "★ Montrez-moi dans le code où le serveur accepte un client.",
        "★ Montrez-moi où l'alerte UDP est envoyée.",
        "★ Montrez-moi le découpage des messages TCP.",
        "Montrez-moi le hachage du mot de passe.",
        "Que fait « with … as s: » ? Et « try / except » ?",
        "★ Quelle a été votre plus grande difficulté ?",
        "★ Quelles sont les limites de votre application ?",
        "Avez-vous utilisé l'IA ?",
    ]
    doc.tableau(["#", "Question", "✓"], [[str(i), q, "☐"] for i, q in enumerate(questions, 1)], [1, 14.2, 1.4])


def main():
    doc = Fiche()
    garde(doc)
    essentiel(doc)
    technologies(doc)
    vocabulaire(doc)
    tcp_udp(doc)
    threads(doc)
    decouverte(doc)
    surveillance(doc)
    securite(doc)
    code(doc)
    personnel(doc)
    demo(doc)
    testez_vous(doc)
    dernier = doc.d.paragraphs[-1]          # évite une page blanche à la fin (voir generer_documentation)
    dernier.paragraph_format.space_before = dernier.paragraph_format.space_after = Pt(0)
    dernier.paragraph_format.line_spacing = Pt(1)
    rpr = OxmlElement("w:rPr")
    taille = OxmlElement("w:sz")
    taille.set(qn("w:val"), "2")
    rpr.append(taille)
    dernier._p.get_or_add_pPr().append(rpr)
    try:
        doc.d.save(SORTIE_DOCX)
    except PermissionError:
        sys.exit(f"Impossible d'écrire {SORTIE_DOCX} : fermez-le dans Word puis relancez.")
    print("Word :", SORTIE_DOCX)
    if gd.convertir_en_pdf(SORTIE_DOCX, SORTIE_PDF):
        print("PDF  :", SORTIE_PDF)


if __name__ == "__main__":
    main()
