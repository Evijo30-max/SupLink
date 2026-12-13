"""Dessine les schémas de la documentation (images PNG) avec Pillow."""
import os

from PIL import Image, ImageDraw, ImageFont

POLICES = "C:/Windows/Fonts/"
E = 2   # on dessine en double taille pour une image nette

COUL = {
    "texte": (15, 23, 42), "doux": (100, 116, 139), "bord": (203, 213, 225), "fond": (248, 250, 252),
    "accent": (79, 70, 229), "accent_clair": (224, 231, 255), "violet": (139, 92, 246),
    "rouge": (220, 38, 38), "rouge_clair": (254, 226, 226), "vert": (5, 150, 105), "vert_clair": (209, 250, 229),
    "orange": (217, 119, 6), "orange_clair": (254, 243, 199), "gris": (100, 116, 139), "gris_clair": (241, 245, 249),
    "bleu": (2, 132, 199), "bleu_clair": (224, 242, 254),
}


def fonte(taille, gras=False):
    nom = "segoeuib.ttf" if gras else "segoeui.ttf"
    try:
        return ImageFont.truetype(os.path.join(POLICES, nom), taille * E)
    except OSError:
        return ImageFont.load_default()


class Dessin:
    def __init__(self, largeur, hauteur):
        self.img = Image.new("RGB", (largeur * E, hauteur * E), "white")
        self.d = ImageDraw.Draw(self.img)

    def boite(self, x, y, l, h, titre, sous_titre="", fond="gris_clair", bord="bord", couleur_titre="texte",
              taille=15):
        self.d.rounded_rectangle([x * E, y * E, (x + l) * E, (y + h) * E], radius=12 * E, fill=COUL[fond],
                                 outline=COUL[bord], width=2 * E)
        lignes = [(titre, fonte(taille, True), COUL[couleur_titre])]
        for s in sous_titre.split("\n") if sous_titre else []:
            lignes.append((s, fonte(taille - 4), COUL["doux"]))
        hauteurs = [self.d.textbbox((0, 0), t, font=f)[3] for t, f, _ in lignes]
        total = sum(hauteurs) + 4 * E * (len(lignes) - 1)
        cy = (y + h / 2) * E - total / 2
        for (t, f, c), hl in zip(lignes, hauteurs):
            lt = self.d.textlength(t, font=f)
            self.d.text(((x + l / 2) * E - lt / 2, cy), t, font=f, fill=c)
            cy += hl + 4 * E

    def texte(self, x, y, t, taille=12, gras=False, couleur="texte", centre=False, fond=None):
        f = fonte(taille, gras)
        lt = self.d.textlength(t, font=f)
        px = x * E - lt / 2 if centre else x * E
        if fond:
            b = self.d.textbbox((px, y * E), t, font=f)
            self.d.rounded_rectangle([b[0] - 6 * E, b[1] - 3 * E, b[2] + 6 * E, b[3] + 3 * E], radius=5 * E,
                                     fill="white", outline=COUL[fond], width=E)
        self.d.text((px, y * E), t, font=f, fill=COUL[couleur])

    def fleche(self, x1, y1, x2, y2, couleur="accent", pointille=False, double=False, epaisseur=3):
        c = COUL[couleur]
        p1, p2 = (x1 * E, y1 * E), (x2 * E, y2 * E)
        if pointille:
            import math
            longueur = math.dist(p1, p2)
            n = max(1, int(longueur / (14 * E)))
            for i in range(n):
                if i % 2 == 0:
                    a = (p1[0] + (p2[0] - p1[0]) * i / n, p1[1] + (p2[1] - p1[1]) * i / n)
                    b = (p1[0] + (p2[0] - p1[0]) * (i + 1) / n, p1[1] + (p2[1] - p1[1]) * (i + 1) / n)
                    self.d.line([a, b], fill=c, width=epaisseur * E)
        else:
            self.d.line([p1, p2], fill=c, width=epaisseur * E)
        self._pointe(p1, p2, c)
        if double:
            self._pointe(p2, p1, c)

    def _pointe(self, depart, arrivee, c):
        import math
        angle = math.atan2(arrivee[1] - depart[1], arrivee[0] - depart[0])
        t = 13 * E
        pts = [arrivee,
               (arrivee[0] - t * math.cos(angle - 0.4), arrivee[1] - t * math.sin(angle - 0.4)),
               (arrivee[0] - t * math.cos(angle + 0.4), arrivee[1] - t * math.sin(angle + 0.4))]
        self.d.polygon(pts, fill=c)

    def cylindre(self, x, y, l, h, titre, sous_titre):
        e = 14
        self.d.rectangle([x * E, (y + e / 2) * E, (x + l) * E, (y + h - e / 2) * E], fill=COUL["orange_clair"])
        self.d.ellipse([x * E, (y + h - e) * E, (x + l) * E, (y + h) * E], fill=COUL["orange_clair"],
                       outline=COUL["orange"], width=2 * E)
        self.d.rectangle([x * E + 2 * E, (y + e / 2) * E, (x + l) * E - 2 * E, (y + h - e / 2) * E],
                         fill=COUL["orange_clair"])
        self.d.line([x * E, (y + e / 2) * E, x * E, (y + h - e / 2) * E], fill=COUL["orange"], width=2 * E)
        self.d.line([(x + l) * E, (y + e / 2) * E, (x + l) * E, (y + h - e / 2) * E], fill=COUL["orange"],
                    width=2 * E)
        self.d.ellipse([x * E, y * E, (x + l) * E, (y + e) * E], fill="white", outline=COUL["orange"], width=2 * E)
        self.texte(x + l / 2, y + h / 2 - 8, titre, 14, True, centre=True)
        self.texte(x + l / 2, y + h / 2 + 12, sous_titre, 11, couleur="doux", centre=True)

    def enregistrer(self, chemin):
        self.img.save(chemin)
        return chemin


def schema_architecture(chemin):
    d = Dessin(1500, 900)
    d.texte(750, 18, "Architecture de l'application", 22, True, centre=True)

    # Clients
    clients = [("Client administrateur", "client_graphique.py\n(ou client.py)", 250),
               ("Client chef de service", "client_graphique.py\n(ou client.py)", 750),
               ("Client maintenance", "client_graphique.py\n(ou client.py)", 1250)]
    for titre, st, cx in clients:
        d.boite(cx - 160, 70, 320, 110, titre, st, "accent_clair", "accent", "accent")

    # Serveur
    d.d.rounded_rectangle([300 * E, 330 * E, 1200 * E, 620 * E], radius=16 * E, fill=COUL["fond"],
                          outline=COUL["texte"], width=3 * E)
    d.texte(750, 342, "SERVEUR  —  serveur.py  (un seul programme, sur l'ordinateur central)", 15, True, centre=True)
    sous = [("Thread d'accueil", "accept() sur le port TCP 5000", 330),
            ("1 thread par client", "lit les commandes, répond", 545),
            ("Thread surveillance", "ping des équipements / 30 s", 760),
            ("Thread scan auto", "scan du réseau / 10 min", 975)]
    for titre, st, x in sous:
        d.boite(x, 390, 195, 90, titre, st, "gris_clair", "bord", taille=13)
    d.boite(330, 505, 410, 90, "Socket UDP d'alertes", "envoie ALERTE / NOUVEL_APPAREIL", "rouge_clair", "rouge",
            "rouge", 13)
    d.boite(760, 505, 410, 90, "Verrou (Lock)", "un seul thread à la fois dans la base", "gris_clair", "bord", taille=13)

    # Flèches TCP
    for _, _, cx in clients:
        d.fleche(cx, 180, cx if cx == 750 else (cx + 750) / 2 + (cx - 750) * 0.25, 330, "accent", double=True)
    d.texte(555, 230, "TCP port 5000 : commandes ↔ réponses", 13, True, "accent", fond="accent")
    # Flèches UDP vers maintenance et admin
    d.fleche(420, 330, 210, 180, "rouge", pointille=True)
    d.fleche(1080, 330, 1290, 180, "rouge", pointille=True)
    d.texte(990, 270, "UDP : alertes en temps réel", 13, True, "rouge", fond="rouge")

    # Bas
    d.cylindre(330, 700, 260, 120, "allocation.db", "base SQLite (4 tables)")
    d.fleche(460, 620, 460, 700, "orange", double=True)
    d.texte(472, 650, "sqlite3", 11, couleur="orange")
    d.boite(640, 715, 240, 90, "alertes.log", "journal des alertes", "gris_clair", "bord", taille=14)
    d.fleche(760, 620, 760, 715, "gris")
    d.boite(940, 700, 400, 120, "Appareils du réseau", "imprimantes, PC, switchs…\nrépondent au ping et à ARP",
            "vert_clair", "vert", "vert", 14)
    d.fleche(1080, 620, 1110, 700, "vert", double=True)
    d.texte(1112, 645, "ICMP (ping) + ARP", 12, True, "vert", fond="vert")

    # Panneau de contrôle
    d.boite(20, 380, 230, 150, "Panneau de contrôle", "interface.py\nlance les scripts\n(subprocess)",
            "violet_clair" if "violet_clair" in COUL else "accent_clair", "accent", "accent", 14)
    d.fleche(250, 455, 300, 455, "gris", pointille=True)
    d.fleche(135, 380, 180, 182, "gris", pointille=True)
    d.texte(30, 560, "« python serveur.py »", 11, couleur="doux")
    d.texte(30, 580, "« python client_graphique.py »", 11, couleur="doux")
    return d.enregistrer(chemin)


def schema_sequence(chemin, titre, participants, messages, largeur=1500):
    """participants : [(nom, sous_titre)] ; messages : [(de, vers, texte, style)] style = tcp/udp/local/icmp."""
    pas = 56
    hauteur = 150 + len(messages) * pas + 50
    d = Dessin(largeur, hauteur)
    d.texte(largeur / 2, 14, titre, 19, True, centre=True)
    n = len(participants)
    xs = [largeur * (i + 0.5) / n for i in range(n)]
    for (nom, st), x in zip(participants, xs):
        d.boite(x - 150, 55, 300, 64, nom, st, "accent_clair", "accent", "accent", 13)
        for y in range(119, hauteur - 20, 16):
            d.d.line([x * E, y * E, x * E, (y + 8) * E], fill=COUL["bord"], width=2 * E)
    styles = {"tcp": ("accent", False), "udp": ("rouge", True), "icmp": ("vert", False), "local": ("gris", False),
              "sql": ("orange", False)}
    y = 150
    for i, (de, vers, texte, style) in enumerate(messages, 1):
        couleur, pointille = styles[style]
        x1, x2 = xs[de], xs[vers]
        if de == vers:
            d.d.rounded_rectangle([(x1 - 6) * E, (y - 10) * E, (x1 + 6) * E, (y + 26) * E], radius=3 * E,
                                  fill=COUL[couleur])
            if x1 > largeur * 0.6:   # dernière colonne : le texte part vers la gauche
                f = fonte(12)
                d.texte(x1 - 16 - d.d.textlength(f"{i}. {texte}", font=f) / E, y - 4, f"{i}. {texte}", 12,
                        couleur=couleur)
            else:
                d.texte(x1 + 16, y - 4, f"{i}. {texte}", 12, couleur=couleur)
        else:
            d.fleche(x1, y + 14, x2, y + 14, couleur, pointille)
            gauche = min(x1, x2)
            d.texte(gauche + abs(x2 - x1) / 2, y - 12, f"{i}. {texte}", 12, couleur=couleur, centre=True)
        y += pas
    legende = [("TCP", "accent"), ("UDP", "rouge"), ("ICMP / ARP", "vert"), ("base SQLite", "orange"),
               ("action interne", "gris")]
    d.d.rectangle([0, (hauteur - 40) * E, largeur * E, hauteur * E], fill="white")
    x = 30
    for nom, c in legende:
        d.d.rectangle([x * E, (hauteur - 30) * E, (x + 14) * E, (hauteur - 16) * E], fill=COUL[c])
        d.texte(x + 20, hauteur - 34, nom, 11, couleur="doux")
        x += 44 + d.d.textlength(nom, font=fonte(11)) / E
    return d.enregistrer(chemin)


def generer_tous(dossier):
    os.makedirs(dossier, exist_ok=True)
    images = {"architecture": schema_architecture(os.path.join(dossier, "architecture.png"))}
    images["connexion"] = schema_sequence(
        os.path.join(dossier, "sequence_connexion.png"), "Ce qui se passe quand on clique sur « Se connecter »",
        [("Client", "client_graphique.py"), ("Serveur", "serveur.py"), ("Base", "allocation.db")],
        [(0, 0, "crée un socket UDP : le système choisit un port libre (ex. 50983)", "local"),
         (0, 1, "connexion TCP au port 5000 (SYN → SYN-ACK → ACK)", "tcp"),
         (1, 1, "accept() → un nouveau thread s'occupe de ce client", "local"),
         (0, 1, "LOGIN;admin;admin;50983\\n", "tcp"),
         (1, 2, "SELECT * FROM utilisateur WHERE login = 'admin'", "sql"),
         (2, 1, "ligne de l'utilisateur (mot de passe haché)", "sql"),
         (1, 1, "vérifie le mot de passe, retient (IP, port UDP 50983)", "local"),
         (1, 0, "OK;Bienvenue Administrateur;administrateur;", "tcp"),
         (0, 0, "affiche le tableau de bord (COUNT, LIST_EQUIP, LIST_PANNES)", "local")])
    images["panne"] = schema_sequence(
        os.path.join(dossier, "sequence_panne.png"), "Ce qui se passe quand on clique sur « Déclarer une panne »",
        [("Client chef", "client_graphique.py"), ("Serveur", "thread du client"), ("Base", "allocation.db"),
         ("Client maintenance", "thread d'écoute UDP")],
        [(0, 1, "DECLARE_PANNE;3;Bourrage papier;urgente\\n", "tcp"),
         (1, 2, "INSERT panne + UPDATE équipement (transaction)", "sql"),
         (2, 1, "numéro de la panne (ex. 5)", "sql"),
         (1, 3, "ALERTE;Imprimante HP (#3);Scolarité;Bourrage papier;URGENTE", "udp"),
         (1, 1, "écrit l'alerte dans alertes.log", "local"),
         (1, 0, "OK;Panne enregistrée, la maintenance est prévenue;5", "tcp"),
         (3, 3, "bip + notification + tableaux actualisés", "local")])
    images["scan"] = schema_sequence(
        os.path.join(dossier, "sequence_scan.png"), "Ce qui se passe quand on clique sur « Lancer le scan »",
        [("Client admin", "page Réseau"), ("Serveur", "thread du client"), ("Appareils", "192.168.1.1 … .254"),
         ("Base", "allocation.db")],
        [(0, 1, "SCAN;192.168.1.0/24\\n   (vide = réseau du serveur)", "tcp"),
         (1, 2, "254 pings en parallèle (64 threads) : « tu es là ? »", "icmp"),
         (2, 1, "réponses des appareils allumés", "icmp"),
         (1, 1, "lit la table ARP (arp -a) : IP → adresse MAC", "local"),
         (1, 1, "début de la MAC → fabricant (fichier manuf)", "local"),
         (1, 2, "noms : DNS inverse, NetBIOS (UDP 137), mDNS (UDP 5353, multicast)", "udp"),
         (1, 2, "services : connexion TCP sur 14 ports + lecture des annonces", "tcp"),
         (1, 3, "enregistre l'appareil (vu la 1re / dernière fois), déjà dans l'inventaire ?", "sql"),
         (1, 0, "NOUVEL_APPAREIL;192.168.1.42;…   (pour chaque inconnu)", "udp"),
         (1, 0, "LISTE;5  puis 5 lignes ip;nom;mac;fabricant;type;en_ligne;statut;ports;…", "tcp")])
    images["surveillance"] = schema_sequence(
        os.path.join(dossier, "sequence_surveillance.png"), "La surveillance automatique (sans aucun clic)",
        [("Thread surveillance", "serveur.py"), ("Imprimante", "192.168.1.30"), ("Base", "allocation.db"),
         ("Client maintenance", "écoute UDP")],
        [(0, 1, "ping (toutes les 30 secondes)", "icmp"),
         (1, 0, "… pas de réponse (1er échec)", "icmp"),
         (0, 1, "ping 30 s plus tard : pas de réponse (2e échec)", "icmp"),
         (0, 1, "ping 30 s plus tard : pas de réponse (3e échec)", "icmp"),
         (0, 2, "état « hors ligne » + panne créée par « système »", "sql"),
         (0, 3, "ALERTE;Imprimante (#7);Scolarité;Ne repond plus;URGENT", "udp"),
         (1, 0, "plus tard : l'imprimante répond de nouveau", "icmp"),
         (0, 2, "état « fonctionnel », panne automatique résolue", "sql"),
         (0, 3, "ALERTE;…;De nouveau en ligne;INFO", "udp")])
    return images


if __name__ == "__main__":
    print(generer_tous(os.path.join(os.path.dirname(os.path.abspath(__file__)), "schemas")))
