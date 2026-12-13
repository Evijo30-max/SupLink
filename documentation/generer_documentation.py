"""Génère la documentation pas à pas (Word + PDF) de l'application.

    python documentation/generer_documentation.py

À relancer après CHAQUE modification de l'application, en ajoutant une ligne
dans HISTORIQUE ci-dessous. Produit, à la racine du projet :
  * Documentation_application.docx
  * Documentation_application.pdf   (conversion faite par Microsoft Word)
"""
import os
import re
import subprocess
import sys
from datetime import date

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
sys.path.insert(0, ICI)
import schemas  # noqa: E402

CAPTURES = os.path.join(ICI, "captures")
SORTIE_DOCX = os.path.join(RACINE, "Documentation_application.docx")
SORTIE_PDF = os.path.join(RACINE, "Documentation_application.pdf")

# Une ligne par modification de l'application (version, date, ce qui a changé).
HISTORIQUE = [
    ("1.0", "03/12/2026", "Première version : serveur TCP/UDP multi-thread, client en terminal, base SQLite, "
                          "scan du réseau, surveillance automatique, tests réseau."),
    ("1.1", "03/12/2026", "Liste des fabricants de Wireshark (fichier manuf), scripts de lancement .bat, "
                          "données de démonstration, guide d'exécution."),
    ("1.2", "03/12/2026", "Nouvelle interface graphique moderne (client_graphique.py), panneau de contrôle "
                          "qui lance les scripts (interface.py), cette documentation Word/PDF."),
    ("1.3", "03/12/2026", "Version exécutable (.exe) sans Python : SupLink_Client.exe, SupLink_Serveur.exe, "
                          "SupLink_Panneau.exe (construire_executables.py, lanceur_serveur.py). Message clair "
                          "si le port 5000 est déjà pris."),
    ("1.4", "03/12/2026", "Mots de passe robustes obligatoires (8 caractères, majuscule, chiffre, caractère "
                          "spécial), vérifiés par le client et par le serveur ; nouveaux mots de passe des "
                          "comptes de démonstration."),
    ("1.5", "03/12/2026", "Identité visuelle SupLink : nom, logo (deux maillons sous une onde), couleurs ambre, "
                          "icône des fenêtres et des .exe (renommés SupLink_Client / _Serveur / _Panneau.exe)."),
    ("1.6", "03/12/2026", "Page Réseau enrichie : nom des appareils (DNS inverse, NetBIOS, mDNS multicast), "
                          "services ouverts et leurs annonces (SSH, titre des pages web), type deviné par les "
                          "ports, fiche détaillée à onglets, compteur « x/y en ligne », appareils gardés dans la "
                          "base (table appareil), réveil à distance Wake on LAN (nouveau fichier identification.py)."),
    ("1.7", "03/12/2026", "Tableau de bord cliquable (chaque chiffre, barre ou panne ouvre la vue correspondante, "
                          "filtre par état dans Équipements). Recherche automatique des serveurs sur l'écran de "
                          "connexion (UDP broadcast, port 5001). Bouton « Arrêter » du panneau qui arrête aussi un "
                          "serveur lancé ailleurs, sans laisser de processus caché ; la fenêtre du serveur .exe reste "
                          "ouverte en cas d'erreur."),
]
VERSION = HISTORIQUE[-1][0]

INDIGO = RGBColor(0xB4, 0x53, 0x09)   # couleur de la marque SupLink
TEXTE = RGBColor(0x0F, 0x17, 0x2A)
DOUX = RGBColor(0x64, 0x74, 0x8B)
ROUGE = RGBColor(0xDC, 0x26, 0x26)


# =======================================================================
#  Outils de mise en page
# =======================================================================

def ombrer(cellule, couleur):
    tcPr = cellule._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), couleur)
    tcPr.append(shd)


def bordures_cellule(cellule, couleur="E2E8F0", gauche=None):
    tcPr = cellule._tc.get_or_add_tcPr()
    bords = OxmlElement("w:tcBorders")
    for cote in ("top", "left", "bottom", "right"):
        b = OxmlElement(f"w:{cote}")
        if cote == "left" and gauche:
            b.set(qn("w:val"), "single")
            b.set(qn("w:sz"), "36")
            b.set(qn("w:color"), gauche)
        else:
            b.set(qn("w:val"), "single")
            b.set(qn("w:sz"), "4")
            b.set(qn("w:color"), couleur)
        bords.append(b)
    tcPr.append(bords)


def fixer_largeurs(table, largeurs):
    """Largeurs de colonnes imposées (sinon Word les recalcule à sa façon)."""
    table.autofit = False
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    table._tbl.tblPr.append(layout)
    for col, l in zip(table._tbl.tblGrid.findall(qn("w:gridCol")), largeurs):
        col.set(qn("w:w"), str(int(l * 567)))
    for ligne in table.rows:
        for c, l in zip(ligne.cells, largeurs):
            c.width = Cm(l)


def ombrer_paragraphe(paragraphe, couleur):
    pPr = paragraphe._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), couleur)
    pPr.append(shd)


def police_run(run, nom):
    run.font.name = nom
    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), nom)


class Doc:
    def __init__(self):
        self.d = Document()
        section = self.d.sections[0]
        section.page_width, section.page_height = Cm(21), Cm(29.7)
        for cote in ("left_margin", "right_margin"):
            setattr(section, cote, Cm(2.2))
        section.top_margin, section.bottom_margin = Cm(2), Cm(2)
        styles = self.d.styles
        normal = styles["Normal"]
        normal.font.name = "Calibri"
        normal.font.size = Pt(11)
        normal.font.color.rgb = TEXTE
        normal.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "Calibri")
        normal.paragraph_format.space_after = Pt(6)
        normal.paragraph_format.line_spacing = 1.15
        for nom, taille, couleur, avant, apres in (("Heading 1", 20, INDIGO, 18, 8), ("Heading 2", 15, TEXTE, 14, 6),
                                                   ("Heading 3", 12.5, INDIGO, 10, 4)):
            st = styles[nom]
            st.font.name = "Calibri"
            st.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "Calibri")
            st.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:ascii"), "Calibri")
            st.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:hAnsi"), "Calibri")
            st.font.size = Pt(taille)
            st.font.bold = True
            st.font.color.rgb = couleur
            st.paragraph_format.space_before = Pt(avant)
            st.paragraph_format.space_after = Pt(apres)
            st.paragraph_format.keep_with_next = True
        self.pied_de_page()

    def pied_de_page(self):
        pied = self.d.sections[0].footer.paragraphs[0]
        pied.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = pied.add_run(f"SupLink · gestion des équipements de Sup'PTIC — documentation v{VERSION}  ·  page ")
        r.font.size, r.font.color.rgb = Pt(8.5), DOUX
        self.champ(pied, "PAGE", 8.5)

    def champ(self, paragraphe, instruction, taille=None):
        run = paragraphe.add_run()
        if taille:
            run.font.size, run.font.color.rgb = Pt(taille), DOUX
        debut = OxmlElement("w:fldChar")
        debut.set(qn("w:fldCharType"), "begin")
        instr = OxmlElement("w:instrText")
        instr.set(qn("xml:space"), "preserve")
        instr.text = instruction
        sep = OxmlElement("w:fldChar")
        sep.set(qn("w:fldCharType"), "separate")
        texte = OxmlElement("w:t")
        texte.text = "…"
        fin = OxmlElement("w:fldChar")
        fin.set(qn("w:fldCharType"), "end")
        for el in (debut, instr, sep, texte, fin):
            run._r.append(el)

    # ---- Texte -----------------------------------------------------------

    def ecrire(self, paragraphe, texte, taille=None, couleur=None):
        """**gras**, `code` et *italique* dans le texte."""
        for morceau in re.split(r"(\*\*.+?\*\*|`.+?`|\*[^*]+?\*)", texte):
            if not morceau:
                continue
            if morceau.startswith("**") and "`" in morceau:
                for k, sous in enumerate(morceau[2:-2].split("`")):
                    if sous:
                        r = paragraphe.add_run(sous)
                        r.bold = True
                        if k % 2:
                            police_run(r, "Consolas")
                            r.font.color.rgb = RGBColor(0xBE, 0x18, 0x5D)
                        if taille:
                            r.font.size = Pt(taille)
                continue
            if morceau.startswith("**"):
                run = paragraphe.add_run(morceau[2:-2])
                run.bold = True
            elif morceau.startswith("`"):
                run = paragraphe.add_run(morceau[1:-1])
                police_run(run, "Consolas")
                run.font.size = Pt((taille or 11) - 1)
                run.font.color.rgb = RGBColor(0xBE, 0x18, 0x5D)
            elif morceau.startswith("*"):
                run = paragraphe.add_run(morceau[1:-1])
                run.italic = True
            else:
                run = paragraphe.add_run(morceau)
            if taille and not morceau.startswith("`"):
                run.font.size = Pt(taille)
            if couleur:
                run.font.color.rgb = couleur
        return paragraphe

    def h1(self, texte, saut=True):
        titre = self.d.add_heading(texte, 1)
        titre.paragraph_format.page_break_before = saut
        return titre

    def h2(self, texte):
        return self.d.add_heading(texte, 2)

    def h3(self, texte):
        return self.d.add_heading(texte, 3)

    def p(self, texte, **options):
        return self.ecrire(self.d.add_paragraph(), texte, **options)

    def puces(self, elements):
        for e in elements:
            par = self.d.add_paragraph(style="List Bullet")
            par.paragraph_format.space_after = Pt(3)
            self.ecrire(par, e)

    def etapes(self, elements, titre="Étape"):
        """Étapes numérotées à la main (« Étape 1 », « Étape 2 »…)."""
        table = self.d.add_table(rows=0, cols=2)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, e in enumerate(elements, 1):
            ligne = table.add_row().cells
            ligne[0].width, ligne[1].width = Cm(2.2), Cm(14.4)
            ombrer(ligne[0], "B45309")
            par = ligne[0].paragraphs[0]
            par.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = par.add_run(f"{titre}\n{i}" if titre else str(i))
            r.bold, r.font.size, r.font.color.rgb = True, Pt(9), RGBColor(255, 255, 255)
            ombrer(ligne[1], "F8FAFC" if i % 2 else "FFFFFF")
            for j, morceau in enumerate(e.split("\n")):
                par = ligne[1].paragraphs[0] if j == 0 else ligne[1].add_paragraph()
                par.paragraph_format.space_after = Pt(2)
                self.ecrire(par, morceau, taille=10.5)
            for c in ligne:
                bordures_cellule(c)
        fixer_largeurs(table, [2.2, 14.4])
        self.espace()

    def code(self, texte):
        for ligne in texte.strip("\n").split("\n"):
            par = self.d.add_paragraph()
            par.paragraph_format.space_after = Pt(0)
            par.paragraph_format.left_indent = Cm(0.3)
            ombrer_paragraphe(par, "0F172A")
            run = par.add_run(ligne if ligne else " ")
            police_run(run, "Consolas")
            run.font.size = Pt(9.5)
            run.font.color.rgb = RGBColor(0xE2, 0xE8, 0xF0)
        self.espace()

    def encadre(self, titre, texte, couleur="B45309", fond="FEF3C7"):
        table = self.d.add_table(rows=1, cols=1)
        cellule = table.rows[0].cells[0]
        ombrer(cellule, fond)
        bordures_cellule(cellule, fond, gauche=couleur)
        par = cellule.paragraphs[0]
        r = par.add_run(titre)
        r.bold, r.font.color.rgb = True, RGBColor.from_string(couleur)
        for morceau in texte.split("\n"):
            self.ecrire(cellule.add_paragraph(), morceau, taille=10.5)
        self.espace()

    def fiche(self, lignes):
        """Tableau 2 colonnes « question / réponse » pour décrire un bouton."""
        table = self.d.add_table(rows=0, cols=2)
        for cle, valeur in lignes:
            cellules = table.add_row().cells
            cellules[0].width, cellules[1].width = Cm(4.2), Cm(12.4)
            ombrer(cellules[0], "FEF3C7")
            r = cellules[0].paragraphs[0].add_run(cle)
            r.bold, r.font.size, r.font.color.rgb = True, Pt(10), INDIGO
            for j, morceau in enumerate(valeur.split("\n")):
                par = cellules[1].paragraphs[0] if j == 0 else cellules[1].add_paragraph()
                par.paragraph_format.space_after = Pt(2)
                self.ecrire(par, morceau, taille=10.5)
            for c in cellules:
                bordures_cellule(c)
        fixer_largeurs(table, [4.2, 12.4])
        self.espace()

    def tableau(self, entetes, lignes, largeurs=None):
        table = self.d.add_table(rows=1, cols=len(entetes))
        for i, e in enumerate(entetes):
            c = table.rows[0].cells[i]
            ombrer(c, "B45309")
            r = c.paragraphs[0].add_run(e)
            r.bold, r.font.size, r.font.color.rgb = True, Pt(10), RGBColor(255, 255, 255)
        for n, ligne in enumerate(lignes):
            cellules = table.add_row().cells
            for i, valeur in enumerate(ligne):
                if n % 2:
                    ombrer(cellules[i], "F8FAFC")
                self.ecrire(cellules[i].paragraphs[0], str(valeur), taille=10)
        for ligne in table.rows:
            for c in ligne.cells:
                bordures_cellule(c)
        if largeurs:
            fixer_largeurs(table, largeurs)
        self.espace()

    def image(self, chemin, largeur_cm=16.5, legende=""):
        if not os.path.exists(chemin):
            self.p(f"*(image manquante : {os.path.basename(chemin)})*")
            return
        par = self.d.add_paragraph()
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        par.paragraph_format.keep_with_next = bool(legende)
        par.add_run().add_picture(chemin, width=Cm(largeur_cm))
        if legende:
            l = self.d.add_paragraph()
            l.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = l.add_run(legende)
            r.italic, r.font.size, r.font.color.rgb = True, Pt(9), DOUX

    def espace(self):
        par = self.d.add_paragraph()
        par.paragraph_format.space_after = Pt(2)

    def saut_page(self):
        self.d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def capture(self, nom, legende, largeur=16.5):
        self.image(os.path.join(CAPTURES, nom + ".png"), largeur, legende)


# =======================================================================
#  Contenu
# =======================================================================

def page_de_garde(doc, images):
    d = doc.d
    for _ in range(3):
        doc.espace()
    logo = os.path.join(RACINE, "logo_suplink.png")
    if os.path.exists(logo):
        d.add_paragraph().add_run().add_picture(logo, width=Cm(2.6))
    p = d.add_paragraph()
    r = p.add_run("PROGRAMMATION D'APPLICATION RÉSEAU  ·  PYTHON")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(10), INDIGO
    p = d.add_paragraph()
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run("SupLink")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(34), TEXTE
    p = d.add_paragraph()
    r = p.add_run("La gestion des équipements de Sup'PTIC — le lien entre les services, la maintenance et le réseau")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(13), INDIGO
    p = d.add_paragraph()
    r = p.add_run("Comment fonctionne l'application, pas à pas : chaque bouton, chaque script, "
                  "chaque message réseau.")
    r.font.size, r.font.color.rgb = Pt(14), DOUX
    doc.espace()
    doc.capture("tableau_de_bord", "", 16.5)
    doc.espace()
    doc.tableau(["Version", "Mise à jour", "Contenu de cette version"],
                [[VERSION, date.today().strftime("%d/%m/%Y"), HISTORIQUE[-1][2]]], [2.2, 2.8, 11.6])
    doc.p("Ce document est **mis à jour à chaque modification de l'application**. L'historique complet "
          "se trouve à la fin (annexe B).", taille=10, couleur=DOUX)


def sommaire(doc):
    doc.h1("Sommaire")
    p = doc.d.add_paragraph()
    doc.champ(p, 'TOC \\o "1-2" \\h \\z \\u')
    doc.p("*(Si le sommaire est vide dans Word : clic droit dessus → « Mettre à jour les champs ».)*",
          taille=9, couleur=DOUX)


def chapitre_intro(doc, images):
    doc.h1("1. À quoi sert cette application ?")
    doc.p("Dans une école comme Sup'PTIC, chaque service (scolarité, informatique, comptabilité, "
          "bibliothèque…) possède du matériel : ordinateurs, imprimantes, serveurs, switchs. "
          "L'application permet de :")
    doc.puces([
        "**recenser** le matériel de chaque service et savoir combien il y en a ;",
        "**signaler une panne** en un clic : la maintenance est prévenue **immédiatement** ;",
        "**scanner le réseau** pour trouver tout seul les appareils branchés ;",
        "**surveiller** les appareils : si l'un d'eux ne répond plus, une alerte part automatiquement, "
        "même si personne n'a rien remarqué ;",
        "travailler **à plusieurs en même temps**, depuis plusieurs ordinateurs.",
    ])
    doc.h2("1.1 L'idée en une phrase")
    doc.encadre("Le principe client-serveur",
                "Un seul programme, le **serveur**, garde toutes les informations. Chaque utilisateur lance "
                "un **client** qui envoie des demandes au serveur par le réseau, et le serveur répond. "
                "C'est comme un guichet : les clients posent des questions, le guichetier (le serveur) "
                "consulte ses archives (la base de données) et répond.")
    doc.h2("1.2 Le schéma général")
    doc.image(images["architecture"], 16.8, "Figure 1 — Les programmes et la façon dont ils communiquent")
    doc.p("À retenir sur ce schéma :")
    doc.puces([
        "les flèches **bleues** sont des échanges **TCP** : fiables, pour les commandes et leurs réponses ;",
        "les flèches **rouges en pointillés** sont des messages **UDP** : très rapides, pour les alertes ;",
        "la flèche **verte** : le serveur « interroge » les appareils du réseau avec **ICMP** (le ping) "
        "et **ARP** (pour connaître leur adresse MAC) ;",
        "la flèche **orange** : le serveur lit et écrit dans la base de données **SQLite** ;",
        "le **panneau de contrôle** ne fait que **lancer** les autres programmes.",
    ])
    doc.h2("1.3 L'identité de la plateforme : SupLink")
    logo = os.path.join(RACINE, "logo_suplink.png")
    if os.path.exists(logo):
        doc.image(logo, 2.4)
    doc.p("La plateforme s'appelle **SupLink** : *Sup* pour Sup'PTIC, *Link* (« lien » en anglais) parce "
          "qu'elle relie les services, l'équipe de maintenance et le réseau. Le logo montre **deux maillons "
          "accrochés** (le lien entre les postes) sous une **onde** (les télécoms), avec « SUP » pour l'école. "
          "La couleur ambre du logo est la couleur principale de toutes les fenêtres.")
    doc.puces([
        "Le nom et le slogan sont définis une seule fois, dans `config.py` (`NOM_APP`, `ECOLE`, `SLOGAN`).",
        "Le logo est **dessiné par le programme** (fonction `dessiner_logo` de `theme.py`) : il reste net "
        "quelle que soit la taille de l'écran.",
        "Le fichier `logo_suplink.png` sert d'icône aux fenêtres ; `logo_suplink.ico` sert d'icône aux .exe. "
        "Les deux sont produits par `creer_logo.py`.",
    ])

    doc.h1("2. Les mots à connaître")
    doc.p("Voici, avec des mots simples, tous les termes techniques utilisés dans ce document.")
    doc.tableau(["Mot", "Explication simple"], [
        ["Programme / script", "Un fichier `.py` qui contient des instructions Python. Exemple : `serveur.py`."],
        ["Processus", "Un programme **en train de tourner**. Lancer `serveur.py` crée un processus."],
        ["Thread (fil d'exécution)", "Une « mini-tâche » à l'intérieur d'un processus. Plusieurs threads "
                                     "travaillent **en même temps** : c'est ce qui permet au serveur de "
                                     "servir plusieurs clients à la fois."],
        ["Adresse IP", "Le « numéro de maison » d'un ordinateur sur le réseau. Ex. `192.168.1.207`. "
                       "`127.0.0.1` veut dire « cet ordinateur-ci »."],
        ["Port", "Le « numéro de porte » d'un programme sur un ordinateur. Notre serveur écoute à la "
                 "porte **5000**."],
        ["Socket", "La « prise » par laquelle un programme envoie et reçoit des messages réseau "
                   "(module Python `socket`)."],
        ["TCP", "Protocole **fiable** : on établit une connexion, les messages arrivent complets et dans "
                "l'ordre. Comme un appel téléphonique."],
        ["UDP", "Protocole **rapide** sans connexion : on envoie un message (un « datagramme ») sans "
                "garantie d'arrivée. Comme crier dans la cour."],
        ["ICMP / ping", "Petit message « Tu es là ? » envoyé à un appareil. S'il répond, il est allumé."],
        ["Adresse MAC", "La « carte d'identité » d'une carte réseau, fixée à l'usine. Ex. `74:24:9F:D7:0C:BA`. "
                        "Le début indique le **fabricant**."],
        ["ARP", "Protocole qui fait le lien entre une adresse IP et une adresse MAC sur le réseau local. "
                "La commande `arp -a` affiche ce que l'ordinateur a appris."],
        ["Broadcast / multicast", "**Broadcast** : un message envoyé à **tous** les appareils du réseau local "
                                  "(adresse 255.255.255.255). **Multicast** : un message envoyé à un **groupe** "
                                  "d'appareils intéressés (ex. 224.0.0.251 pour mDNS)."],
        ["DNS, NetBIOS, mDNS", "Trois façons de demander le **nom** d'un appareil à partir de son adresse IP."],
        ["Service / bannière", "Un programme qui écoute sur un port (site web, SSH…). Sa **bannière** est le "
                               "texte qu'il annonce quand on se connecte."],
        ["Wake on LAN", "Allumer un ordinateur éteint à distance, en envoyant un « paquet magique » à sa carte réseau."],
        ["Protocole (d'application)", "Les règles que client et serveur suivent pour se comprendre. "
                                      "Nous avons inventé le nôtre (chapitre 8)."],
        ["Base de données SQLite", "Un fichier (`allocation.db`) qui range les informations dans des "
                                   "tableaux appelés **tables**."],
        ["Requête / commande", "Un message envoyé par le client au serveur, ex. `LIST_EQUIP;2`."],
        ["Hachage", "Transformation à sens unique d'un mot de passe. On stocke le résultat, jamais le mot "
                    "de passe lui-même."],
        ["subprocess", "Module Python qui permet à un programme d'en **lancer un autre**."],
    ], [4.2, 12.4])


def chapitre_fichiers(doc):
    doc.h1("3. Les fichiers du projet")
    doc.p("Le dossier `allocation` contient les fichiers suivants. Ceux en **gras** sont ceux qu'on lance.")
    doc.tableau(["Fichier", "Rôle", "Qui le lance ?"], [
        ["**lancer_interface.bat**", "Ouvre le panneau de contrôle (double-clic).", "Vous"],
        ["**interface.py**", "Panneau de contrôle : boutons pour lancer tous les autres scripts.",
         "lancer_interface.bat"],
        ["**serveur.py**", "Le serveur central : TCP, UDP, threads, surveillance, scan.",
         "Bouton « Démarrer » ou lancer_serveur.bat"],
        ["**client_graphique.py**", "Le client avec fenêtres (connexion, tableau de bord, pages…).",
         "Bouton « Ouvrir un client graphique »"],
        ["**client.py**", "Le client en mode texte (menu dans le terminal). Contient aussi la partie réseau "
                          "utilisée par le client graphique.", "Bouton « Ouvrir un client terminal »"],
        ["**test_clients.py**", "Tests réseau automatiques.", "Bouton « Lancer les tests réseau »"],
        ["**donnees_demo.py**", "Remplit la base avec des exemples.", "Bouton « Charger les données de démo »"],
        ["protocole.py", "Les règles de notre protocole (découpage des messages).", "serveur, clients"],
        ["database.py", "Création et accès à la base SQLite, hachage des mots de passe.", "serveur"],
        ["reseau.py", "Ping, test de port, table ARP, scan du réseau, réveil Wake on LAN.", "serveur"],
        ["identification.py", "Nom (DNS, NetBIOS, mDNS), services ouverts et type d'un appareil trouvé.",
         "serveur"],
        ["oui.py + manuf", "Trouver le fabricant à partir de l'adresse MAC.", "serveur"],
        ["theme.py", "Couleurs, polices et composants de l'interface graphique.", "interfaces"],
        ["config.py", "Réglages : port 5000, intervalles, noms des fichiers.", "tous"],
        ["**construire_executables.py**", "Fabrique les 3 fichiers .exe (avec PyInstaller) dans le dossier "
                                          "`executables`.", "Vous, après une modification"],
        ["lanceur_serveur.py", "Point de départ de SupLink_Serveur.exe (serveur, client terminal, tests, démo).",
         "SupLink_Serveur.exe"],
        ["executables/", "Les versions .exe, utilisables sans Python (chapitre 4.3).", "Vous"],
        ["creer_logo.py, logo_suplink.png / .ico", "Le logo SupLink en image (icônes des fenêtres et des .exe).",
         "construire_executables.py"],
        ["allocation.db", "La base de données (créée automatiquement).", "serveur"],
        ["alertes.log", "Le journal des alertes (créé à la première alerte).", "serveur"],
    ], [4.2, 8.6, 3.8])


def chapitre_demarrage(doc):
    doc.h1("4. Démarrer l'application, étape par étape")
    doc.p("Il n'y a **rien à installer** à part Python 3 : le projet n'utilise que des modules fournis "
          "avec Python (`socket`, `threading`, `sqlite3`, `subprocess`, `tkinter`).")
    doc.etapes([
        "Ouvrez le dossier `allocation` et **double-cliquez sur `lancer_interface.bat`**.\n"
        "→ Windows lance `pythonw interface.py` : le panneau de contrôle s'ouvre (sans fenêtre noire).",
        "Dans la carte **Serveur**, cliquez sur **▶ Démarrer**.\n"
        "→ Le voyant passe au vert « En marche » et le journal affiche « Serveur en écoute sur le port TCP 5000 ».",
        "Dans la carte **Clients**, laissez `127.0.0.1` (si le serveur est sur ce PC) et cliquez sur "
        "**Ouvrir un client graphique**. Recommencez pour ouvrir plusieurs clients.",
        "Dans la fenêtre du client, cliquez sur un **compte de démonstration** (ex. admin / Admin@2026) puis "
        "sur **Se connecter**.",
        "Pour tout arrêter : fermez les clients, puis **■ Arrêter** dans le panneau (ou fermez le panneau).",
    ])
    doc.capture("panneau", "Figure 2 — Le panneau de contrôle (interface.py)")
    doc.h2("4.1 Les comptes de démonstration")
    doc.tableau(["Identifiant", "Mot de passe", "Rôle", "Ce qu'il peut faire"], [
        ["admin", "Admin@2026", "administrateur", "Tout : services, équipements, utilisateurs, scan du réseau."],
        ["chef_scol", "Scol@2026", "chef de service (Scolarité)", "Voir le matériel de son service, déclarer une panne."],
        ["chef_info", "Info@2026", "chef de service (Informatique)", "Idem, pour le service informatique."],
        ["maint", "Maint@2026", "maintenance", "Recevoir les alertes, faire avancer les pannes."],
    ], [2.6, 2.6, 4.2, 7.2])
    doc.encadre("La règle des mots de passe (même pour les comptes de démonstration)",
                "Tout mot de passe doit avoir **au moins 8 caractères**, dont **une majuscule**, **un chiffre** "
                "et **un caractère spécial** (`@ # ! - _ .`…). Exemple valide : `Kamga@2026`. "
                "Exemples refusés : `chef123` (trop court, ni majuscule ni caractère spécial), `Motdepasse1` "
                "(pas de caractère spécial).\n"
                "La règle est écrite **une seule fois**, dans `protocole.py` (fonction `probleme_mot_de_passe`), "
                "et vérifiée à deux endroits : dans le **client**, pour prévenir tout de suite l'utilisateur, et "
                "surtout dans le **serveur** (commande `ADD_USER`), qu'aucun client ne peut contourner. "
                "Le « ; » est interdit car c'est le séparateur de notre protocole.")
    doc.h2("4.2 Utiliser plusieurs ordinateurs")
    doc.etapes([
        "Sur l'ordinateur **serveur**, lisez l'adresse IP affichée en haut du panneau (ex. `192.168.1.207`).",
        "Copiez le dossier `allocation` sur les autres ordinateurs (même Wi-Fi ou même switch).",
        "Sur chaque autre ordinateur, ouvrez le panneau, tapez **l'IP du serveur** dans « Adresse du serveur "
        "à joindre », puis **Ouvrir un client graphique**. (Ne démarrez PAS un deuxième serveur.)",
        "Si la connexion échoue : autorisez Python dans le **pare-feu Windows** (voir GUIDE_EXECUTION.md, 6.d).",
    ], titre="")
    doc.h2("4.3 La version exécutable (.exe), sans Python")
    doc.p("Le dossier `executables` contient les mêmes programmes transformés en fichiers `.exe` par l'outil "
          "**PyInstaller**. Un `.exe` contient Python, nos scripts et les modules nécessaires : on double-clique "
          "et ça marche, **même sur un PC où Python n'est pas installé**.")
    doc.tableau(["Fichier", "Ce qu'il contient", "Équivaut à"], [
        ["**SupLink_Panneau.exe**", "Le panneau de contrôle. Ses boutons lancent les deux autres .exe.",
         "`python interface.py`"],
        ["**SupLink_Serveur.exe**", "Le serveur. Avec une option, il joue aussi le rôle du client terminal "
                                    "(`--client`), des tests (`--tests`) et de la démo (`--demo`).",
         "`python serveur.py`"],
        ["**SupLink_Client.exe**", "Le client graphique. **Ce seul fichier suffit** sur un poste client : "
                                   "il demande l'adresse du serveur, le port, l'identifiant et le mot de passe.",
         "`python client_graphique.py`"],
        ["manuf, allocation.db, alertes.log", "Les données du serveur, à côté de SupLink_Serveur.exe.", "—"],
    ], [4.2, 7.6, 4.8])
    doc.p("**Ce qui se passe quand on double-clique sur un .exe :**")
    doc.etapes([
        "Windows lance le fichier. Le petit programme de départ de PyInstaller **décompresse** Python et nos "
        "scripts dans un dossier temporaire (c'est pourquoi l'ouverture prend 1 à 3 secondes).",
        "Il démarre le Python embarqué, qui exécute le script de départ (ex. `client_graphique.py`).",
        "Les fichiers de données (`allocation.db`, `manuf`, `alertes.log`) sont cherchés **dans le dossier de "
        "l'exécutable** (`config.py` le détecte grâce à `sys.frozen`), et non dans le dossier temporaire.",
        "Ensuite, tout est identique à la version Python : mêmes sockets TCP/UDP, même protocole, mêmes threads.",
    ])
    doc.encadre("Installer sur plusieurs PC",
                "**Poste serveur** : copiez tout le dossier `executables` et lancez `SupLink_Panneau.exe` "
                "(ou directement `SupLink_Serveur.exe`).\n"
                "**Postes clients** : copiez seulement `SupLink_Client.exe`, double-cliquez, tapez l'IP du serveur.\n"
                "Au premier lancement, Windows SmartScreen peut afficher « Windows a protégé votre ordinateur » "
                "(le fichier n'est pas signé) : « Informations complémentaires » → « Exécuter quand même ». "
                "Le pare-feu peut demander d'autoriser le programme : acceptez pour les réseaux privés.")
    doc.encadre("Démarrer et arrêter SupLink_Serveur.exe",
                "**Double-clic** : une fenêtre noire s'ouvre et affiche le journal du serveur. Elle doit **rester "
                "ouverte** tant que le serveur doit tourner.\n"
                "**Pour l'arrêter** : **Ctrl+C** dans cette fenêtre, ou fermez-la (croix), ou bouton **■ Arrêter** du "
                "panneau de contrôle (même pour un serveur lancé par double-clic).\n"
                "**La fenêtre s'ouvre puis se ferme aussitôt ?** Un serveur tourne déjà et occupe le port 5000 "
                "(un seul serveur à la fois). Depuis la version 1.7, la fenêtre reste ouverte et affiche le "
                "message « Le port TCP 5000 est déjà utilisé… » : utilisez le serveur déjà lancé, ou arrêtez-le "
                "avec le bouton ■ Arrêter du panneau.",
                "B45309", "FEF3C7")
    doc.p("**Après une modification du code**, il faut reconstruire les .exe : `python construire_executables.py` "
          "(environ 2 minutes). La base `allocation.db` du dossier `executables` n'est pas écrasée. "
          "Attention : la version Python et la version .exe ont **chacune leur propre base**.")


def chapitre_panneau(doc):
    doc.h1("5. Le panneau de contrôle, bouton par bouton")
    doc.p("Le panneau (`interface.py`) est une **télécommande** : il ne parle pas lui-même au serveur, "
          "il **lance des programmes** avec le module `subprocess`. Chaque programme lancé devient un "
          "**processus séparé**, exactement comme si vous l'aviez lancé à la main dans un terminal.")

    doc.h2("5.1 Bouton « ▶ Démarrer » (le serveur)")
    doc.fiche([
        ("Ce que vous voyez", "Le voyant devient vert (« En marche ») et le journal noir affiche les messages "
                              "du serveur en direct."),
        ("Script exécuté", "`python serveur.py`"),
        ("Comment il est lancé", "`subprocess.Popen([...python.exe, \"serveur.py\"], stdout=PIPE)` : le serveur "
                                 "tourne en arrière-plan, sans fenêtre. Sa sortie (ses `print`/journal) est "
                                 "redirigée vers un **tuyau** (pipe) qu'un thread du panneau lit ligne par ligne "
                                 "pour l'afficher dans le journal."),
        ("Protocoles", "Aucun échange réseau à ce moment : le serveur **ouvre** simplement ses portes "
                       "(TCP 5000) et se met à attendre."),
    ])
    doc.p("**Ce que fait `serveur.py` au démarrage, dans l'ordre :**")
    doc.etapes([
        "Il prépare le **journal** : messages à l'écran + fichier `alertes.log` pour les alertes.",
        "`database.init_bd()` : il ouvre `allocation.db` et crée les **5 tables** si elles n'existent pas "
        "(`service`, `utilisateur`, `equipement`, `panne`, `appareil`). Si aucun administrateur n'existe, il crée "
        "le compte `admin` / `Admin@2026`.",
        "`oui.charger_fichier()` : il charge la liste des fabricants (fichier `manuf`, ~59 000 lignes).",
        "Il démarre **3 threads de fond** : `surveillance` (ping des équipements toutes les 30 s), "
        "`scan-auto` (scan du réseau toutes les 10 min) et `decouverte` (répond aux clients qui cherchent "
        "un serveur, en UDP sur le port 5001 — voir 6.1).",
        "Il crée un **socket TCP** : `socket(AF_INET, SOCK_STREAM)`, puis `bind((\"0.0.0.0\", 5000))` "
        "(« j'écoute sur toutes mes cartes réseau, porte 5000 ») et `listen()`.",
        "Il entre dans une **boucle infinie** : `accept()` attend un client. À chaque nouveau client, il crée "
        "un **nouveau thread** (`Session.traiter`) qui ne s'occupera que de lui, puis retourne attendre le "
        "suivant. *(accept() se réveille chaque seconde pour que Ctrl+C fonctionne sous Windows.)*",
    ])
    doc.h2("5.2 Bouton « ■ Arrêter »")
    doc.fiche([
        ("Ce que vous voyez", "Le voyant redevient rouge (« Arrêté »)."),
        ("Ce qui se passe", "Le panneau lance la commande Windows `taskkill /PID <n°> /T /F` : elle arrête le "
                            "processus du serveur **et ceux qu'il a lancés** (/T). C'est indispensable pour le .exe, "
                            "qui tourne en réalité dans **deux** processus (un qui décompresse, un qui exécute) : "
                            "n'arrêter que le premier laisserait le second tourner, caché, en occupant le port 5000. "
                            "Les sockets sont fermés par le système ; les clients connectés reçoivent une fin "
                            "de connexion et affichent « Connexion perdue »."),
        ("Serveur « lancé ailleurs »", "Si le serveur a été lancé hors du panneau (double-clic sur le .exe, autre "
                                       "fenêtre), le voyant est orange et **Arrêter reste utilisable** : le panneau "
                                       "cherche quel processus écoute sur le port 5000 (commande `netstat -ano`), "
                                       "demande confirmation, puis l'arrête de la même façon."),
        ("Données", "Rien n'est perdu : chaque modification a déjà été enregistrée (commit) dans `allocation.db`."),
    ])
    doc.h2("5.3 Bouton « Ouvrir un client graphique »")
    doc.fiche([
        ("Script exécuté", "`pythonw client_graphique.py <adresse du serveur>`"),
        ("Comment il est lancé", "`subprocess.Popen(...)` avec `pythonw.exe` : une nouvelle fenêtre s'ouvre, "
                                 "sans terminal noir. Chaque clic ouvre **un client de plus** (un processus de plus)."),
        ("Protocoles", "Aucun tant qu'on n'a pas cliqué sur « Se connecter » (voir chapitre 6.1)."),
    ])
    doc.h2("5.4 Bouton « Ouvrir un client terminal »")
    doc.fiche([
        ("Script exécuté", "`python client.py <adresse du serveur>` dans une **nouvelle console** "
                           "(`CREATE_NEW_CONSOLE`)."),
        ("Utilisation", "Menu texte : on tape le numéro de l'action. Il utilise **exactement le même protocole** "
                        "que le client graphique : le serveur ne voit aucune différence."),
    ])
    doc.h2("5.5 Bouton « Lancer les tests réseau »")
    doc.fiche([
        ("Script exécuté", "`python test_clients.py <adresse> 10` (sortie affichée dans le journal, préfixe `[tests]`)."),
        ("Ce qu'il vérifie", "1) **10 clients en même temps** (10 threads), 20 allers-retours chacun, 0 erreur attendue.\n"
                             "2) Une panne déclarée en TCP fait **arriver une alerte UDP** chez un client abonné.\n"
                             "3) Un client qui **coupe brutalement** au milieu d'un message ne bloque pas le serveur.\n"
                             "4) Un message envoyé **en 3 morceaux**, puis **deux messages collés**, sont bien "
                             "reconstitués grâce au `\\n`."),
        ("Nettoyage", "Le test crée un service et un équipement « Test », puis les supprime."),
    ])
    doc.h2("5.6 Bouton « Charger les données de démo »")
    doc.fiche([
        ("Script exécuté", "`python donnees_demo.py`"),
        ("Ce qu'il fait", "Écrit **directement** dans `allocation.db` (sans passer par le réseau) : 4 services, "
                          "3 comptes, 8 équipements. Ce qui existe déjà n'est pas recréé."),
    ])
    doc.h2("5.7 Boutons « Documentation » et « Ouvrir le dossier »")
    doc.p("Ils ouvrent ce PDF ou le dossier du projet avec le programme par défaut de Windows "
          "(`os.startfile`). Aucun échange réseau.")


def chapitre_client(doc, images):
    doc.h1("6. Le client graphique, écran par écran")
    doc.encadre("Une règle importante dans tout le client",
                "Chaque fois qu'un bouton parle au serveur, le travail réseau se fait dans un **thread séparé**. "
                "Sinon, la fenêtre serait « gelée » pendant l'attente (un scan dure plusieurs secondes). "
                "Quand la réponse arrive, le thread la dépose dans une **file d'attente** (`queue`) ; la fenêtre "
                "vérifie cette file 10 fois par seconde et affiche le résultat.")
    doc.p("Chaque commande suit toujours le même trajet :")
    doc.etapes([
        "Le client écrit une ligne de texte, ex. `LIST_EQUIP;2`, la termine par `\\n`, l'encode en UTF-8 et "
        "l'envoie sur sa connexion **TCP** (`sendall`).",
        "Sur le serveur, le **thread de ce client** lit les octets reçus jusqu'au `\\n` (classe `LecteurLignes`), "
        "découpe la ligne sur les `;` et regarde le premier mot : la commande.",
        "Il vérifie que l'utilisateur est connecté et que **son rôle a le droit** d'utiliser cette commande.",
        "Il exécute la commande (souvent une requête dans la base SQLite).",
        "Il renvoie la réponse en TCP : `OK;…`, `ERREUR;message`, ou `LISTE;n` suivi de `n` lignes.",
        "Le client affiche le résultat (tableau, notification verte, ou message d'erreur).",
    ])

    doc.h2("6.1 Écran de connexion — bouton « Se connecter »")
    doc.capture("connexion", "Figure 3 — L'écran de connexion")
    doc.fiche([
        ("Champs", "Adresse du serveur (ex. `192.168.1.207`), port (`5000`), identifiant, mot de passe. "
                   "Cliquer sur un compte de démonstration remplit les deux derniers champs."),
        ("« 🔍 Rechercher les serveurs du réseau »", "Lancé automatiquement à l'ouverture de la fenêtre, et à chaque "
                                                   "clic. Les serveurs trouvés s'affichent sous l'adresse ; un clic "
                                                   "sur l'un d'eux remplit l'adresse et le port. S'il n'y en a qu'un, "
                                                   "il est choisi tout seul."),
        ("Commande envoyée", "`LOGIN;identifiant;mot_de_passe;port_udp`"),
        ("Protocoles", "**TCP** (connexion + commande). Un **socket UDP** est aussi ouvert pour recevoir les alertes."),
        ("Réponse", "`OK;Bienvenue Administrateur;administrateur;` (nom, rôle, numéro du service)\n"
                    "ou `ERREUR;Identifiant ou mot de passe incorrect`."),
    ])
    doc.h3("Comment le client trouve les serveurs sans connaître leur adresse ?")
    doc.etapes([
        "Le client crée un socket **UDP** et active l'option `SO_BROADCAST` (autorisation d'envoyer à tout le monde).",
        "Il envoie le datagramme `SUPLINK_RECHERCHE` en **broadcast** à l'adresse `255.255.255.255` (et à "
        "l'adresse de diffusion de son réseau, ex. `192.168.1.255`), sur le port UDP **5001**. Tous les "
        "ordinateurs du réseau local le reçoivent.",
        "Sur chaque serveur SupLink, le thread `decouverte` écoute ce port. Il répond **directement** au client "
        "(à l'adresse d'où vient la question) : `SUPLINK_SERVEUR;DESKTOP-9HGO62B;5000;192.168.1.207` "
        "(nom du poste, port TCP, adresse IP).",
        "Le client écoute les réponses pendant 1,5 seconde (`recvfrom`). Un serveur qui a plusieurs cartes réseau "
        "peut répondre plusieurs fois : le client garde l'adresse qui est **sur son propre réseau**.",
        "La liste s'affiche ; il ne reste qu'à choisir et à se connecter normalement en **TCP**.",
    ])
    doc.encadre("Pourquoi le broadcast UDP ?",
                "Pour envoyer une question à **tout le monde à la fois** sans connaître les adresses, il faut le "
                "broadcast, et il n'existe qu'en UDP (TCP a besoin d'une adresse précise pour se connecter). "
                "Le broadcast ne traverse pas les routeurs : seuls les serveurs du **même réseau local** sont "
                "trouvés. Pour un serveur ailleurs, on tape son adresse à la main.")
    doc.image(images["connexion"], 16.8, "Figure 4 — Déroulement de la connexion")
    doc.etapes([
        "Le client crée un **socket UDP** et le « branche » sur le port **0** : cela veut dire « système, "
        "choisis-moi un port libre » (ex. 50983). C'est sur ce port qu'il recevra les alertes. "
        "Un **thread d'écoute** démarre et attend les datagrammes (`recvfrom`).",
        "Il crée un **socket TCP** et appelle `connect((adresse, 5000))`. TCP fait sa « poignée de main » en "
        "3 temps : le client envoie **SYN**, le serveur répond **SYN-ACK**, le client confirme **ACK**. "
        "La connexion est ouverte et **restera ouverte** jusqu'à la déconnexion.",
        "Côté serveur, `accept()` se réveille et lance un **thread dédié** à ce client.",
        "Le client envoie `LOGIN;admin;admin;50983\\n`.",
        "Le serveur cherche l'utilisateur dans la table `utilisateur`, puis **hache** le mot de passe reçu "
        "avec le même « sel » (PBKDF2-SHA256, 100 000 tours) et compare avec ce qui est stocké.",
        "Si c'est bon, il retient que ce client écoute les alertes sur **(son adresse IP, port 50983)** "
        "et répond `OK;Bienvenue …;rôle;service`.",
        "Le client affiche l'écran principal, avec un menu qui dépend du **rôle**, puis charge les données.",
    ])

    doc.h2("6.2 Le menu de gauche")
    doc.p("Cliquer sur une entrée du menu affiche la page correspondante **et la recharge** depuis le serveur. "
          "Le menu dépend du rôle :")
    doc.tableau(["Page", "Administrateur", "Chef de service", "Maintenance"], [
        ["Tableau de bord", "✔", "✔ (son service)", "✔"],
        ["Équipements", "✔ (+ ajouter, modifier, supprimer)", "✔ (son service)", "✔"],
        ["Pannes", "✔ (+ changer le statut)", "✔ (son service)", "✔ (+ changer le statut)"],
        ["Alertes", "✔", "—", "✔"],
        ["Services, Réseau, Utilisateurs", "✔", "—", "—"],
    ], [4.6, 4.4, 3.8, 3.8])
    doc.p("Les petits nombres colorés à droite du menu (**badges**) indiquent le nombre de pannes ouvertes "
          "et d'alertes non lues. En bas : le nom de l'utilisateur et le bouton **Déconnexion**. Tout en bas "
          "de la fenêtre, une barre rappelle l'adresse du serveur (TCP) et le port d'écoute des alertes (UDP).")

    doc.h2("6.3 Page « Tableau de bord »")
    doc.capture("tableau_de_bord", "Figure 5 — Le tableau de bord")
    doc.fiche([
        ("Commandes envoyées", "Trois commandes TCP, l'une après l'autre :\n"
                               "`COUNT;*` → nombre d'équipements et d'équipements hors service par service ;\n"
                               "`LIST_EQUIP;*` → tous les équipements (pour compter fonctionnels / en panne / hors ligne) ;\n"
                               "`LIST_PANNES` → les pannes non résolues."),
        ("Affichage", "5 cartes de chiffres, un graphique en barres (orange = en service, rouge = hors service) "
                      "et la liste des pannes à traiter, les plus urgentes d'abord."),
        ("Tout est cliquable", "**Équipements** → la page Équipements (tous) ; **Fonctionnels**, **En panne**, "
                               "**Hors ligne** → la page Équipements filtrée sur cet état ; **Pannes ouvertes** → "
                               "la page Pannes ; une **barre** du graphique → les équipements de ce service ; une "
                               "**panne** de la liste → la page Pannes, avec cette panne déjà sélectionnée."),
        ("Comment ?", "Le tableau de bord ne télécharge rien de plus : il ouvre la page voulue en lui donnant ses "
                      "filtres, et cette page envoie ses propres commandes (`LIST_EQUIP`, `LIST_PANNES`). Le filtre "
                      "par état est appliqué dans le client, sur la liste reçue."),
        ("Bouton « Actualiser »", "Renvoie les trois commandes."),
        ("Chef de service", "Le serveur ignore « tous les services » et ne renvoie que **son** service : la restriction est "
                            "faite côté serveur, donc impossible à contourner depuis un client."),
    ])

    doc.h2("6.4 Page « Équipements »")
    doc.capture("equipements", "Figure 6 — La liste des équipements")
    doc.h3("Liste « Service » et bouton « Rechercher »")
    doc.fiche([
        ("Commande", "Choisir un service envoie `LIST_EQUIP;2` (2 = numéro du service, `*` = tous).\n"
                     "Taper un texte puis « Rechercher » (ou Entrée) envoie `SEARCH;texte`."),
        ("Liste « État »", "Tous les états, Fonctionnels, En panne ou en maintenance, Hors ligne : le tri est fait "
                           "par le client sur la liste reçue (aucune commande de plus)."),
        ("Côté serveur", "`SELECT … FROM equipement LEFT JOIN service …` filtré par service, ou avec "
                         "`LIKE '%texte%'` sur le type, la marque, le numéro de série, l'IP, la MAC, le fabricant."),
        ("Réponse", "`LISTE;8` puis 8 lignes `id;type;marque;série;service;état;ip;mac;fabricant;surveillé;dernière_réponse`. "
                    "Le client colore les lignes selon l'état (rouge = en panne, orange = hors ligne, bleu = en maintenance)."),
    ])
    doc.h3("Bouton « + Ajouter » (administrateur)")
    doc.fiche([
        ("Fenêtre", "Type, marque, n° de série, service, date d'achat, adresse IP et MAC (facultatives)."),
        ("Commande", "`ADD_EQUIP;Imprimante;HP LaserJet;SN1;1;2024-01-01;192.168.1.30;A4:5E:60:12:34:56`"),
        ("Côté serveur", "Vérifie le service, l'IP et la MAC ; trouve le **fabricant** grâce aux 3 premiers octets de la "
                         "MAC ; si une IP est donnée, l'équipement est marqué **surveillé** (il sera pingé). "
                         "`INSERT INTO equipement …`"),
        ("Réponse", "`OK;Équipement ajouté;9` → notification verte « Numéro attribué : 9 »."),
    ])
    doc.h3("Bouton « Modifier » (ou double-clic sur une ligne)")
    doc.fiche([
        ("Fenêtre", "Les valeurs actuelles sont pré-remplies. Seuls les champs **changés** sont envoyés."),
        ("Commande", "Une commande par champ modifié : `MOD_EQUIP;9;etat;en maintenance`, `MOD_EQUIP;9;adresse_ip;192.168.1.31`…"),
        ("Sécurité", "Le serveur n'accepte que des noms de champs d'une **liste autorisée** "
                     "(on ne peut pas glisser du SQL dans le nom du champ)."),
    ])
    doc.h3("Bouton « Supprimer »")
    doc.fiche([
        ("Ce qui se passe", "Une confirmation est demandée, puis `DEL_EQUIP;9`. Les pannes de cet équipement "
                            "sont supprimées avec lui (`ON DELETE CASCADE`)."),
    ])
    doc.h3("Bouton « ⏻ Allumer » (administrateur, maintenance)")
    doc.fiche([
        ("Ce qui se passe", "Après confirmation, `REVEILLER;<adresse MAC>` (ou l'IP si la MAC manque). Le "
                            "serveur envoie le « paquet magique » **Wake on LAN** qui allume l'ordinateur éteint "
                            "(détails au chapitre 6.8)."),
    ])
    doc.h3("Bouton « ⚠ Déclarer une panne » — le cœur du projet")
    doc.capture("formulaire_panne", "Figure 7 — La fenêtre de déclaration de panne", 11)
    doc.fiche([
        ("Fenêtre", "Description du problème + urgence (faible, moyenne, urgente)."),
        ("Commande (TCP)", "`DECLARE_PANNE;3;Bourrage papier;urgente`"),
        ("Alerte (UDP)", "`ALERTE;Imprimante HP LaserJet Pro M404 (#3);Scolarité;Bourrage papier;URGENTE`"),
        ("Qui reçoit l'alerte ?", "Tous les clients connectés avec le rôle **maintenance** ou **administrateur**."),
    ])
    doc.image(images["panne"], 16.8, "Figure 8 — Déroulement d'une déclaration de panne")
    doc.etapes([
        "Le client envoie `DECLARE_PANNE;3;Bourrage papier;urgente\\n` sur sa connexion TCP.",
        "Le serveur vérifie l'équipement et l'urgence. Un chef de service ne peut déclarer une panne que "
        "sur un équipement de **son** service.",
        "Dans **une seule transaction** SQLite : il ajoute la panne (statut « signalée ») **et** passe "
        "l'équipement à l'état « en panne ». Soit les deux réussissent, soit aucun.",
        "Il construit le message `ALERTE;…` et l'envoie en **UDP** (`sendto`) à l'adresse IP + port UDP de "
        "chaque client maintenance / admin connecté. Pas de connexion, pas d'attente : c'est instantané.",
        "Il écrit l'alerte dans `alertes.log` (une trace, au cas où un datagramme UDP se perdrait).",
        "Il répond au déclarant en TCP : `OK;Panne enregistrée, la maintenance est prévenue;5`.",
        "Chez la maintenance, le **thread d'écoute UDP** reçoit le datagramme, vérifie qu'il vient bien de "
        "l'adresse du serveur, puis la fenêtre émet un **bip**, affiche une **notification rouge** et "
        "recharge ses tableaux.",
    ])
    doc.capture("notification", "Figure 9 — La notification reçue par la maintenance", 11)
    doc.encadre("Pourquoi UDP pour l'alerte et TCP pour le reste ?",
                "La déclaration de panne doit être **enregistrée à coup sûr** : on utilise TCP, qui garantit "
                "l'arrivée et répond OK. L'alerte, elle, doit partir **le plus vite possible** vers plusieurs "
                "postes : UDP est parfait (aucune connexion à établir). Comme UDP ne garantit pas l'arrivée, "
                "l'alerte est aussi gardée dans le journal et la panne est dans la base : rien n'est perdu.",
                "DC2626", "FEF2F2")

    doc.h2("6.5 Page « Pannes »")
    doc.capture("pannes", "Figure 10 — Le suivi des pannes")
    doc.fiche([
        ("Affichage", "`LIST_PANNES` (pannes non résolues) ; cocher « Afficher aussi les pannes résolues » "
                      "envoie `LIST_PANNES;tous`. Les plus urgentes sont en haut (rouge = urgente, jaune = moyenne)."),
        ("« Prendre en charge »", "`UPDATE_PANNE;5;en cours` → la panne passe « en cours » et l'équipement "
                                  "« en maintenance »."),
        ("« Marquer résolue »", "`UPDATE_PANNE;5;resolue` → la panne est résolue ; si l'équipement n'a plus "
                                "aucune autre panne ouverte, il redevient « fonctionnel »."),
        ("Qui peut ?", "Maintenance et administrateur (le serveur refuse les autres rôles)."),
        ("Déclarant « système »", "Panne créée automatiquement par la surveillance (chapitre 7)."),
    ])

    doc.h2("6.6 Page « Alertes »")
    doc.capture("alertes", "Figure 11 — L'historique des alertes")
    doc.fiche([
        ("Historique", "`LIST_ALERTES;100` : le serveur relit les 100 dernières lignes de `alertes.log` et les "
                       "renvoie en TCP."),
        ("En direct", "Les alertes reçues en **UDP** s'ajoutent en haut, marquées « ⚡ à l'instant ». "
                      "Le badge rouge du menu compte celles qui n'ont pas encore été vues."),
    ])

    doc.h2("6.7 Page « Services » (administrateur)")
    doc.capture("services", "Figure 12 — Les services")
    doc.fiche([
        ("Affichage", "`LIST_SERVICES` → numéro, nom, localisation, nombre d'équipements."),
        ("« + Ajouter »", "`ADD_SERVICE;Bibliothèque;Bâtiment C`"),
        ("« Supprimer »", "`DEL_SERVICE;4` — refusé s'il reste des équipements ou des utilisateurs dans ce service."),
    ])

    doc.h2("6.8 Page « Réseau » (administrateur)")
    doc.p("Cette page répond à la question « **qui est sur le réseau ?** ». Chaque appareil trouvé est "
          "affiché avec son **nom**, son **fabricant**, son **type probable**, ses **services** ouverts et son "
          "état (● en ligne / ○ hors ligne). Les appareils sont gardés dans la base (table `appareil`) : la "
          "liste est toujours là après un redémarrage du serveur. En haut à droite, le compteur "
          "**« 5/5 appareils en ligne »** et le nombre d'appareils pas encore enregistrés.")
    doc.capture("reseau", "Figure 13 — La page Réseau après un scan")
    doc.h3("Bouton « 📡 Lancer le scan »")
    doc.fiche([
        ("Champ « Réseau à scanner »", "Vide = le réseau du serveur (ex. `192.168.1.0/24` = les adresses "
                                       "192.168.1.1 à 192.168.1.254). Maximum 1 024 adresses."),
        ("Commande", "`SCAN;192.168.1.0/24`"),
        ("Protocoles", "TCP (commande et réponse), **ICMP** (ping), **ARP** (adresses MAC), **DNS**, **NetBIOS** "
                       "et **mDNS** (noms, en UDP), connexions **TCP** et **HTTP** (services), puis UDP "
                       "(`NOUVEL_APPAREIL`) pour prévenir les administrateurs."),
        ("Durée", "10 à 15 secondes. Une barre de progression tourne ; la fenêtre reste utilisable."),
    ])
    doc.image(images["scan"], 16.8, "Figure 14 — Déroulement d'un scan")
    doc.etapes([
        "Le serveur calcule la liste des adresses du réseau (module `ipaddress`).",
        "Il lance **64 threads** (`ThreadPoolExecutor`) qui exécutent chacun la commande Windows "
        "`ping -n 1 -w 800 <ip>` (un seul ping, 0,8 s d'attente maximum). Un ping = un message **ICMP "
        "Echo Request** ; un appareil allumé répond **Echo Reply**. Avec 64 threads, 254 pings prennent "
        "quelques secondes au lieu de plusieurs minutes.",
        "Il lit la **table ARP** du système (`arp -a`). Pour envoyer un ping sur le réseau local, Windows a "
        "dû demander « qui a l'adresse 192.168.1.30 ? » (requête **ARP**) : la réponse contient l'**adresse MAC**. "
        "Même un appareil dont le pare-feu bloque le ping apparaît donc s'il a répondu à ARP.",
        "Les 3 premiers octets de la MAC donnent le **fabricant** (fichier `manuf`). Une MAC « aléatoire » "
        "(téléphone, machine virtuelle) est signalée comme telle.",
        "**Le nom** de chaque appareil est demandé de trois façons, en parallèle (fichier `identification.py`) : "
        "**DNS inverse** (« quel nom pour 192.168.1.207 ? » → `DESKTOP-9HGO62B.lan`) ; **NetBIOS** (un "
        "datagramme UDP vers le port **137** : les PC Windows répondent avec leur nom) ; **mDNS** (une question "
        "UDP envoyée en **multicast** au groupe **224.0.0.251**, port **5353** : téléphones, imprimantes et Mac "
        "répondent, ex. `Android_74N9849C.local`).",
        "**Les services** : le serveur essaie d'ouvrir une connexion TCP sur 14 ports courants (22 SSH, "
        "80 HTTP, 443 HTTPS, 445 partage Windows, 9100 imprimante…). Si `connect()` réussit, un programme écoute "
        "sur ce port. Il lit alors l'**annonce** du service : SSH envoie sa version tout seul "
        "(`SSH-2.0-OpenSSH_8.4`) ; pour un site web, le serveur écrit lui-même une requête **HTTP** "
        "`GET / HTTP/1.0` et lit le **titre** de la page (« Starlink »).",
        "**Le type** est deviné : port 9100 → imprimante ; 135/445/3389 → ordinateur Windows ; DNS (53) ou "
        "adresse en .1 avec un site web → routeur / box ; nom « Android… » → téléphone ; sinon le fabricant.",
        "Il enregistre chaque appareil dans la table `appareil` (« vu la première fois », « vu la dernière "
        "fois ») ; ceux qui n'ont pas répondu passent **hors ligne**. Un appareil est **connu** si un équipement "
        "de l'inventaire a la même IP ou la même MAC, sinon il est **NOUVEAU** : un datagramme UDP "
        "`NOUVEL_APPAREIL;ip;mac;fabricant;type;nom` part vers les administrateurs (la première fois seulement).",
        "Il répond `LISTE;n` + une ligne par appareil. Le client recharge ensuite la liste complète "
        "(`LIST_APPAREILS`) : les nouveaux sont **en vert**, ceux hors ligne **en gris**.",
    ])
    doc.h3("Bouton « ⓘ Fiche détaillée » (ou double-clic sur une ligne)")
    doc.p("Ouvre la fiche de l'appareil, en trois onglets. La commande `DETAIL_APPAREIL;192.168.1.1` "
          "renvoie des lignes `INFO;rubrique;valeur` et `SERVICE;port;service;annonce`.")
    doc.capture("fiche_general", "Figure 14 bis — Onglet « Général » : type, fabricant, état, première et "
                                 "dernière apparition", 8.6)
    doc.capture("fiche_reseau", "Figure 14 ter — Onglet « Réseau » : adresses et noms trouvés par DNS, "
                                "NetBIOS et mDNS", 8.6)
    doc.capture("fiche_services", "Figure 14 quater — Onglet « Services » : ports ouverts et annonces", 8.6)
    doc.fiche([
        ("« Analyser à nouveau »", "`ANALYSER_APPAREIL;192.168.1.1` : le serveur refait le ping, la recherche des "
                                   "noms et des services de **cet** appareil seulement (3 à 4 s), puis renvoie la "
                                   "fiche à jour."),
        ("« Allumer (Wake on LAN) »", "Même chose que le bouton « ⏻ Allumer » ci-dessous."),
    ])
    doc.h3("Bouton « ⏻ Allumer » — le réveil à distance (Wake on LAN)")
    doc.fiche([
        ("Commande", "`REVEILLER;A4:5E:60:12:34:56` (ou l'IP : le serveur retrouve la MAC dans la base). "
                     "Autorisé pour l'administrateur et la maintenance."),
        ("Le paquet magique", "6 octets `FF` suivis de **16 fois l'adresse MAC** de l'ordinateur (102 octets), "
                              "envoyé en **UDP broadcast** (adresse `255.255.255.255` et adresse de diffusion du "
                              "réseau, ports 9 et 7)."),
        ("Pourquoi le broadcast ?", "Un PC éteint n'a plus d'adresse IP. Mais sa carte réseau, restée sous "
                                    "tension, écoute tout ce qui passe : quand elle reconnaît son adresse MAC "
                                    "répétée 16 fois, elle allume l'ordinateur."),
        ("Conditions", "PC branché sur secteur, relié **par câble** au même réseau que le serveur, Wake on LAN "
                       "activé dans le BIOS et dans les réglages de la carte réseau."),
        ("Réponse", "`OK;Paquet magique envoyé à A4:5E:60:12:34:56`"),
    ])
    doc.h3("Bouton « ⟳ Actualiser »")
    doc.p("`LIST_APPAREILS` : réaffiche tous les appareils déjà vus (scans manuels ou automatiques), sans "
          "refaire de scan. La commande `LIST_DETECTES` (client terminal) ne donne que ceux qui ne sont pas encore "
          "dans l'inventaire.")
    doc.h3("Bouton « + Enregistrer »")
    doc.fiche([
        ("Fenêtre", "Type (pré-rempli avec le type probable), service, marque (pré-remplie avec le fabricant)."),
        ("Commande", "`VALIDER_APPAREIL;192.168.1.42;Imprimante;1;Canon`"),
        ("Résultat", "L'appareil devient un équipement **surveillé** (avec son IP et sa MAC) : le thread de "
                     "surveillance le pingera désormais toutes les 30 secondes. Dans la page Réseau, il passe "
                     "« ✓ connu »."),
    ])

    doc.h2("6.9 Page « Utilisateurs » (administrateur)")
    doc.capture("utilisateurs", "Figure 15 — Les comptes")
    doc.fiche([
        ("Affichage", "`LIST_USERS` → numéro, nom, identifiant, rôle, service. (Les mots de passe ne sont jamais envoyés.)"),
        ("Règle du mot de passe", "8 caractères minimum, une majuscule, un chiffre, un caractère spécial. "
                                  "La fenêtre vérifie avant l'envoi et affiche en rouge ce qui manque ; le "
                                  "serveur vérifie de nouveau et répond sinon "
                                  "`ERREUR;Mot de passe trop faible : il faut …`."),
        ("« + Ajouter »", "`ADD_USER;Jean Kamga;jean;Kamga@2026;chef_service;1`. Le serveur **hache** le mot de "
                          "passe avant de l'enregistrer. Un chef de service doit obligatoirement avoir un service."),
    ])
    doc.capture("formulaire_utilisateur", "Figure 15 bis — Mot de passe « chef123 » refusé : la fenêtre "
                                          "indique ce qui manque", 10)

    doc.h2("6.10 Bouton « Déconnexion » (et fermeture de la fenêtre)")
    doc.etapes([
        "Le client envoie `LOGOUT` : le serveur oublie l'abonnement UDP de ce client et répond `OK;Au revoir`.",
        "Le client ferme son socket TCP : TCP termine proprement la connexion (messages **FIN** / **ACK**). "
        "Côté serveur, `recv()` renvoie 0 octet → le thread de ce client s'arrête.",
        "Le client ferme son socket UDP : son thread d'écoute s'arrête. L'écran de connexion réapparaît.",
    ])
    doc.p("Si le serveur s'arrête pendant qu'un client est connecté, le client le détecte à sa prochaine "
          "commande et affiche « Connexion perdue », puis revient à l'écran de connexion.")


def chapitre_automatique(doc, images):
    doc.h1("7. Ce que le serveur fait tout seul (sans aucun clic)")
    doc.h2("7.1 La surveillance des équipements")
    doc.p("Le thread `surveillance` tourne en permanence dans le serveur. Toutes les **30 secondes** :")
    doc.image(images["surveillance"], 16.8, "Figure 16 — Détection automatique d'une panne")
    doc.etapes([
        "Il prend tous les équipements **surveillés** qui ont une adresse IP.",
        "Il teste chacun (32 threads en parallèle) : d'abord un **ping** (ICMP). Si le ping ne répond pas, "
        "il essaie d'ouvrir une **connexion TCP** sur des ports courants (80, 443, 445, 139, 22, 3389, 9100). "
        "Même une réponse « connexion refusée » prouve que l'appareil est allumé.",
        "S'il répond : la date de « dernière réponse » est mise à jour et le compteur d'échecs revient à 0.",
        "S'il ne répond pas : le compteur d'échecs augmente. On attend **3 échecs de suite** (environ "
        "1 min 30) pour éviter les fausses alertes (un appareil qui redémarre, par exemple).",
        "Au 3e échec, si l'équipement était « fonctionnel » : il passe **hors ligne**, une panne est créée "
        "avec comme déclarant **« système »**, et une alerte **UDP** `Ne repond plus` / `URGENT` part vers la "
        "maintenance.",
        "Quand l'appareil répond de nouveau : il redevient « fonctionnel », la panne automatique est marquée "
        "résolue et une alerte `De nouveau en ligne` / `INFO` (verte) est envoyée.",
    ])
    doc.h2("7.2 Le scan automatique")
    doc.p("Le thread `scan-auto` lance toutes les **10 minutes** le même scan que le bouton « Lancer le scan » "
          "(ping, ARP, noms, services). La table `appareil` est mise à jour : l'état en ligne / hors ligne et "
          "la date « vu la dernière fois » restent donc à jour même sans clic. Chaque nouvel appareil déclenche "
          "une notification `NOUVEL_APPAREIL` chez les administrateurs connectés. Les intervalles se règlent "
          "dans `config.py`.")


def chapitre_protocole(doc):
    doc.h1("8. Notre protocole en détail")
    doc.p("Un **protocole d'application**, c'est la « langue commune » du client et du serveur. Voici ses règles :")
    doc.puces([
        "un message = **une ligne de texte** en UTF-8, terminée par `\\n` (retour à la ligne) ;",
        "les informations sont séparées par un **point-virgule** `;` ;",
        "le premier mot est la **commande** (`LOGIN`, `LIST_EQUIP`…) ;",
        "le serveur répond `OK;…`, `ERREUR;message`, ou `LISTE;n` suivi de **n lignes** de données ;",
        "si un texte saisi contient un `;` ou un retour à la ligne, il est remplacé (par `,` ou un espace) "
        "pour ne pas casser le découpage.",
    ])
    doc.encadre("Pourquoi le « \\n » à la fin de chaque message ?",
                "TCP transporte un **flux d'octets** continu, pas des messages séparés. Un `recv()` peut donc "
                "recevoir **la moitié** d'un message, ou **deux messages collés**. Le `\\n` indique où chaque "
                "message se termine : la classe `LecteurLignes` (protocole.py) garde les octets dans un "
                "tampon et ne rend une ligne que lorsqu'elle a vu son `\\n`. Le test n°4 le prouve.")
    doc.h2("8.1 Exemple de conversation complète")
    doc.code("""Client  → LOGIN;maint;Maint@2026;50983
Serveur → OK;Bienvenue Équipe Maintenance;maintenance;
Client  → LIST_PANNES
Serveur → LISTE;1
Serveur → 5;Imprimante HP LaserJet Pro M404 (#3);Scolarité;2026-12-03 20:49;Bourrage papier;urgente;signalee;Chef Scolarité
Client  → UPDATE_PANNE;5;en cours
Serveur → OK;Panne 5 : en cours
Client  → LOGOUT
Serveur → OK;Au revoir""")
    doc.h2("8.2 Toutes les commandes (TCP, port 5000)")
    doc.tableau(["Commande", "Qui ?", "Bouton qui l'envoie", "Réponse"], [
        ["`LOGIN;login;mdp;port_udp`", "tous", "Se connecter", "`OK;Bienvenue X;rôle;service`"],
        ["`LOGOUT`", "tous", "Déconnexion", "`OK;Au revoir`"],
        ["`LIST_SERVICES`", "tous", "Page Services, chargement", "LISTE : id;nom;localisation;nb"],
        ["`ADD_SERVICE;nom;localisation`", "admin", "Services → Ajouter", "`OK;Service créé;id`"],
        ["`DEL_SERVICE;id`", "admin", "Services → Supprimer", "`OK`"],
        ["`LIST_USERS`", "admin", "Page Utilisateurs", "LISTE : id;nom;login;rôle;service"],
        ["`ADD_USER;nom;login;mdp;rôle;service`", "admin", "Utilisateurs → Ajouter", "`OK;…;id`"],
        ["`LIST_EQUIP;service|*`", "tous", "Équipements, tableau de bord", "LISTE de 11 champs"],
        ["`COUNT;service|*`", "tous", "Tableau de bord, Équipements", "LISTE : service;total;hors_service"],
        ["`SEARCH;texte`", "tous", "Équipements → Rechercher", "LISTE (comme LIST_EQUIP)"],
        ["`ADD_EQUIP;type;marque;série;service;date;ip;mac`", "admin", "Équipements → Ajouter", "`OK;…;id`"],
        ["`MOD_EQUIP;id;champ;valeur`", "admin", "Équipements → Modifier", "`OK`"],
        ["`DEL_EQUIP;id`", "admin", "Équipements → Supprimer", "`OK`"],
        ["`DECLARE_PANNE;id;description;urgence`", "tous", "Déclarer une panne", "`OK;…;id` + alerte UDP"],
        ["`UPDATE_PANNE;id;statut`", "admin, maint.", "Prendre en charge / Marquer résolue", "`OK`"],
        ["`LIST_PANNES[;tous]`", "tous", "Page Pannes, tableau de bord", "LISTE de 8 champs"],
        ["`LIST_ALERTES[;n]`", "admin, maint.", "Page Alertes", "LISTE : date;ALERTE;équip.;service;msg;urgence"],
        ["`SCAN[;réseau]`", "admin", "Réseau → Lancer le scan",
         "LISTE : ip;nom;mac;fabricant;type;en_ligne;statut;ports;1re_vue;dernière_vue"],
        ["`LIST_APPAREILS`", "admin", "Réseau → Actualiser", "LISTE (comme SCAN), tous les appareils vus"],
        ["`LIST_DETECTES`", "admin", "Client terminal", "LISTE : ip;mac;fabricant;type;nom"],
        ["`DETAIL_APPAREIL;ip`", "admin", "Réseau → Fiche détaillée", "LISTE : INFO;… et SERVICE;port;…"],
        ["`ANALYSER_APPAREIL;ip`", "admin", "Fiche → Analyser à nouveau", "comme DETAIL_APPAREIL"],
        ["`VALIDER_APPAREIL;ip;type;service;marque`", "admin", "Réseau → Enregistrer", "`OK;…;id`"],
        ["`REVEILLER;mac|ip`", "admin, maint.", "Allumer (Wake on LAN)", "`OK;Paquet magique envoyé à …`"],
    ], [5.6, 2.0, 4.6, 4.4])
    doc.h2("8.3 Les messages UDP (envoyés par le serveur)")
    doc.tableau(["Message", "Envoyé à", "Quand ?"], [
        ["`ALERTE;équipement;service;message;urgence`", "maintenance + admin",
         "Panne déclarée, appareil hors ligne (URGENT), appareil revenu (INFO)"],
        ["`NOUVEL_APPAREIL;ip;mac;fabricant;type;nom`", "admin", "Un scan trouve un appareil inconnu"],
        ["Paquet magique Wake on LAN (broadcast)", "tout le réseau", "Bouton « Allumer »"],
        ["`SUPLINK_RECHERCHE` (envoyé par le **client**, broadcast, port 5001)", "tous les serveurs du réseau",
         "Écran de connexion : recherche des serveurs"],
        ["`SUPLINK_SERVEUR;nom;port_tcp;ip`", "le client qui a demandé", "Réponse d'un serveur à la recherche"],
    ], [7, 3.6, 6])
    doc.h2("8.4 Les erreurs possibles")
    doc.puces([
        "`ERREUR;Connectez-vous d'abord (LOGIN)` — commande envoyée avant la connexion ;",
        "`ERREUR;Action non autorisée pour le rôle chef_service` — le rôle n'a pas le droit ;",
        "`ERREUR;Commande inconnue : XYZ` — faute de frappe dans la commande ;",
        "`ERREUR;Paramètres manquants. Usage : …` — il manque une information ;",
        "`ERREUR;Adresse IP invalide : …`, `ERREUR;Service 9 introuvable`… — donnée incorrecte.",
    ])


def chapitre_reseau(doc):
    doc.h1("9. Les protocoles réseau utilisés")
    doc.tableau(["Protocole", "Couche", "Où dans l'application ?", "Pourquoi ce choix ?"], [
        ["**TCP**", "Transport", "Toutes les commandes client ↔ serveur (port 5000)",
         "Fiable, ordonné, connexion permanente : aucune commande ne doit se perdre."],
        ["**UDP**", "Transport", "Alertes serveur → clients (port choisi par chaque client)",
         "Instantané, sans connexion : idéal pour prévenir vite plusieurs postes."],
        ["**ICMP**", "Réseau", "Ping du scan et de la surveillance",
         "Le moyen standard de savoir si un appareil est allumé."],
        ["**ARP**", "Liaison", "Table lue après le scan (`arp -a`)",
         "Seul moyen d'obtenir l'adresse MAC (et donc le fabricant) sur le réseau local."],
        ["**DNS**", "Application (UDP)", "Nom d'un appareil par « DNS inverse » (`gethostbyaddr`)",
         "Le nom enregistré par la box ou le serveur DNS."],
        ["**NetBIOS**", "Application (UDP 137)", "Nom des PC Windows (requête NBSTAT)",
         "Les PC Windows répondent avec leur nom même sans serveur DNS."],
        ["**mDNS**", "Application (UDP 5353)", "Nom des téléphones, imprimantes, Mac (`….local`)",
         "Envoyé en **multicast** (224.0.0.251) : tous les appareils du réseau l'entendent."],
        ["**HTTP**", "Application (TCP 80)", "Titre de la page web d'un appareil (requête `GET` écrite à la main)",
         "Reconnaître une box, une imprimante, une caméra…"],
        ["**Wake on LAN**", "Liaison (UDP broadcast)", "Bouton « Allumer »",
         "Le seul moyen de joindre un PC éteint, qui n'a plus d'IP."],
        ["**IP (IPv4)**", "Réseau", "Partout : adresses des clients, du serveur, des appareils",
         "Adressage de tous les échanges."],
        ["Notre protocole", "Application", "Le texte des messages (`LOGIN;…\\n`)",
         "Simple, lisible, facile à tester et à expliquer."],
    ], [2.6, 2.2, 5.4, 6.4])
    doc.h2("9.1 Les ports utilisés")
    doc.tableau(["Port", "Protocole", "Qui écoute ?", "À quoi il sert"], [
        ["5000", "TCP", "Le serveur", "Recevoir les commandes des clients"],
        ["choisi par le système (ex. 50983)", "UDP", "Chaque client", "Recevoir les alertes"],
        ["80, 443, 445, 139, 22, 3389, 9100", "TCP", "Les appareils surveillés",
         "Test de présence quand le ping est bloqué"],
        ["21, 22, 23, 53, 80, 135, 139, 443, 445, 554, 631, 3389, 8080, 9100", "TCP", "Les appareils scannés",
         "Liste des services d'un appareil"],
        ["5001", "UDP (broadcast)", "Le serveur (thread decouverte)", "Être trouvé par les clients"],
        ["137", "UDP", "Les PC Windows", "Nom NetBIOS"],
        ["5353 (groupe 224.0.0.251)", "UDP multicast", "Téléphones, imprimantes, Mac", "Nom mDNS"],
        ["9 et 7", "UDP broadcast", "La carte réseau d'un PC éteint", "Paquet magique Wake on LAN"],
    ], [5, 2.2, 3.6, 5.8])
    doc.h2("9.2 Les threads (plusieurs choses en même temps)")
    doc.p("Comme plusieurs threads du serveur utilisent la même base de données, un **verrou** "
          "(`threading.Lock`) garantit qu'un seul thread à la fois écrit dedans.")
    doc.tableau(["Thread", "Programme", "Rôle"], [
        ["Principal (accept)", "serveur.py", "Attend les nouveaux clients"],
        ["Un par client connecté", "serveur.py", "Lit les commandes de ce client et répond"],
        ["surveillance", "serveur.py", "Ping des équipements toutes les 30 s"],
        ["scan-auto", "serveur.py", "Scan du réseau toutes les 10 min"],
        ["decouverte", "serveur.py", "Répond aux recherches de serveur (UDP 5001)"],
        ["64 threads temporaires", "serveur.py (reseau.py)", "Les pings d'un scan, en parallèle"],
        ["32 threads + 4 par appareil", "serveur.py (identification.py)",
         "Noms et services de chaque appareil trouvé, en parallèle"],
        ["alertes-udp", "clients", "Attend les datagrammes UDP du serveur"],
        ["Un par commande", "client_graphique.py", "Envoie la commande et attend la réponse sans figer la fenêtre"],
        ["Lecteur de sortie", "interface.py", "Lit le journal du serveur pour l'afficher"],
    ], [4.4, 4.4, 7.8])


def chapitre_base(doc):
    doc.h1("10. La base de données")
    doc.p("Le fichier `allocation.db` (SQLite) contient 5 tables :")
    doc.tableau(["Table", "Contenu", "Colonnes principales"], [
        ["service", "Les services de l'école", "id, nom, localisation"],
        ["utilisateur", "Les comptes", "id, nom, login, mot_de_passe (haché), role, service_id"],
        ["equipement", "Le matériel", "id, type, marque, numero_serie, service_id, date_acquisition, etat, "
                                      "adresse_ip, adresse_mac, fabricant, supervise, derniere_reponse"],
        ["panne", "Les pannes", "id, equipement_id, date, description, urgence, statut, "
                               "declarant_id (vide = « système »)"],
        ["appareil", "Les appareils vus par les scans", "ip, mac, fabricant, nom, noms (DNS / NetBIOS / mDNS), "
                                                        "type, services, en_ligne, ping, premiere_vue, derniere_vue"],
    ], [2.8, 3.8, 10])
    doc.h2("10.1 Sécurité de base")
    doc.puces([
        "Mots de passe **hachés** (PBKDF2-SHA256 avec un sel aléatoire) : même en lisant la base, on ne les voit pas.",
        "Mots de passe **robustes** obligatoires : 8 caractères minimum, une majuscule, un chiffre, un caractère "
        "spécial (vérifié par le serveur à chaque création de compte).",
        "Chaque commande vérifie le **rôle** de l'utilisateur, **côté serveur**.",
        "Toutes les requêtes SQL utilisent des **paramètres** (`?`) : pas d'injection SQL possible.",
        "Le client ignore les datagrammes UDP qui ne viennent **pas** de l'adresse du serveur.",
        "Une ligne de plus de 64 Ko ferme la connexion (protection contre un client malveillant).",
    ])


def chapitre_problemes(doc):
    doc.h1("11. Problèmes fréquents")
    doc.tableau(["Ce que vous voyez", "Pourquoi", "Que faire"], [
        ["« Serveur injoignable »", "Le serveur n'est pas démarré, ou mauvaise IP, ou pare-feu.",
         "Démarrer le serveur ; vérifier l'IP ; autoriser Python dans le pare-feu."],
        ["« En marche (lancé ailleurs) »", "Un serveur tourne déjà (autre fenêtre). Le panneau le "
                                            "détecte car le port 5000 répond.",
         "Utiliser ce serveur, ou fermer l'autre fenêtre puis cliquer sur Démarrer."],
        ["« Le port TCP 5000 est déjà utilisé »", "On lance un 2e serveur alors qu'un autre tourne.",
         "Un seul serveur à la fois : fermer l'autre."],
        ["SupLink_Serveur.exe s'ouvre et se ferme aussitôt (avant la v1.7)", "Un serveur tourne déjà, parfois "
         "caché (sans fenêtre), et occupe le port 5000.", "Panneau de contrôle → ■ Arrêter (il trouve et arrête "
         "le serveur caché), puis relancer."],
        ["« Aucun serveur trouvé » à la connexion", "Serveur arrêté, autre réseau, ou pare-feu qui bloque l'UDP 5001.",
         "Démarrer le serveur ; autoriser le programme dans le pare-feu ; sinon taper l'adresse à la main."],
        ["« Windows a protégé votre ordinateur »", "Les .exe ne sont pas signés numériquement.",
         "« Informations complémentaires » → « Exécuter quand même »."],
        ["Les alertes n'arrivent pas", "Le pare-feu du client bloque l'UDP entrant.",
         "Autoriser Python (UDP) ; les alertes restent visibles dans la page Alertes."],
        ["Le scan trouve peu d'appareils", "Beaucoup d'appareils bloquent le ping.",
         "Relancer le scan (la table ARP se remplit)."],
        ["Fabricant « Inconnu »", "Préfixe absent du fichier manuf.", "Mettre à jour le fichier manuf."],
        ["Fabricant « Adresse aléatoire »", "Téléphone ou machine virtuelle qui invente sa MAC.", "Normal."],
        ["Nom « — » dans la page Réseau", "L'appareil ne répond ni au DNS, ni à NetBIOS, ni à mDNS.",
         "Normal pour certains appareils ; « Analyser à nouveau » plus tard."],
        ["« Allumer » ne fait rien", "Wake on LAN désactivé, PC en Wi-Fi, ou PC sur un autre réseau.",
         "Activer le WoL dans le BIOS et la carte réseau ; brancher le PC par câble."],
    ], [4.4, 5.4, 6.8])


def annexes(doc):
    doc.h1("Annexe A — Les fichiers lancés par chaque bouton (résumé)")
    doc.tableau(["Bouton", "Programme lancé", "Protocoles"], [
        ["▶ Démarrer", "`python serveur.py`", "ouvre TCP 5000 + UDP"],
        ["■ Arrêter", "arrête le processus serveur", "—"],
        ["Ouvrir un client graphique", "`pythonw client_graphique.py <ip>`", "TCP + UDP à la connexion"],
        ["Ouvrir un client terminal", "`python client.py <ip>`", "TCP + UDP à la connexion"],
        ["Lancer les tests réseau", "`python test_clients.py <ip> 10`", "TCP + UDP"],
        ["Charger les données de démo", "`python donnees_demo.py`", "aucun (écrit dans la base)"],
        ["(version .exe) chaque bouton", "`SupLink_Serveur.exe` [--client | --tests | --demo] ou "
                                         "`SupLink_Client.exe`", "identiques"],
        ["Se connecter", "—", "TCP `LOGIN`"],
        ["Déclarer une panne", "—", "TCP `DECLARE_PANNE` → UDP `ALERTE`"],
        ["Lancer le scan", "—", "TCP `SCAN` → ICMP + ARP → DNS, NetBIOS, mDNS, TCP/HTTP → UDP `NOUVEL_APPAREIL`"],
        ["Fiche détaillée", "—", "TCP `DETAIL_APPAREIL` / `ANALYSER_APPAREIL`"],
        ["Allumer", "—", "TCP `REVEILLER` → UDP broadcast (paquet magique)"],
    ], [5, 6, 5.6])
    doc.h1("Annexe B — Historique des modifications", saut=False)
    doc.p("Cette documentation est régénérée à chaque modification de l'application "
          "(`python documentation/generer_documentation.py`).")
    doc.tableau(["Version", "Date", "Modifications"], [list(h) for h in reversed(HISTORIQUE)], [2, 2.6, 12])


# =======================================================================
#  Génération
# =======================================================================

def convertir_en_pdf(docx, pdf):
    """Ouvre le document dans Microsoft Word (sans l'afficher), met à jour le sommaire, exporte en PDF."""
    script = f"""
$ErrorActionPreference = 'Stop'
$w = New-Object -ComObject Word.Application
$w.Visible = $false
$w.DisplayAlerts = 0
try {{
    $d = $w.Documents.Open('{docx}')
    foreach ($t in $d.TablesOfContents) {{ $t.Update() }}
    $d.Fields.Update() | Out-Null
    $d.Save()
    $d.SaveAs2('{pdf}', 17)
    $d.Close()
}} finally {{ $w.Quit() }}
"""
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print("Conversion PDF impossible (Word installé ? document ouvert ?) :\n", r.stderr.strip()[:500])
        return False
    return True


def main():
    images = schemas.generer_tous(os.path.join(ICI, "schemas"))
    doc = Doc()
    page_de_garde(doc, images)
    sommaire(doc)
    chapitre_intro(doc, images)
    chapitre_fichiers(doc)
    chapitre_demarrage(doc)
    chapitre_panneau(doc)
    chapitre_client(doc, images)
    chapitre_automatique(doc, images)
    chapitre_protocole(doc)
    chapitre_reseau(doc)
    chapitre_base(doc)
    chapitre_problemes(doc)
    annexes(doc)
    # Word exige un paragraphe après le dernier tableau : on le rend minuscule pour
    # qu'il ne crée pas une page blanche à la fin.
    dernier = doc.d.paragraphs[-1]
    dernier.paragraph_format.space_before = dernier.paragraph_format.space_after = Pt(0)
    dernier.paragraph_format.line_spacing = Pt(1)
    marque = dernier._p.get_or_add_pPr()
    rpr = OxmlElement("w:rPr")
    taille = OxmlElement("w:sz")
    taille.set(qn("w:val"), "2")
    rpr.append(taille)
    marque.append(rpr)
    try:
        doc.d.save(SORTIE_DOCX)
    except PermissionError:
        sys.exit(f"Impossible d'écrire {SORTIE_DOCX} : fermez-le dans Word puis relancez.")
    print("Word :", SORTIE_DOCX)
    if convertir_en_pdf(SORTIE_DOCX, SORTIE_PDF):
        print("PDF  :", SORTIE_PDF)


if __name__ == "__main__":
    main()
