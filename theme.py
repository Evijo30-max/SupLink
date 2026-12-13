"""Thème visuel commun aux fenêtres (Tkinter pur, rien à installer).

Couleurs, polices et petits composants modernes : boutons plats avec effet
de survol, champs de saisie, cartes, dégradés, notifications.
"""
import ctypes
import os
import tkinter as tk
from tkinter import ttk

# Texte net sur les écrans à 125 % / 150 % : Windows ne doit pas « étirer » la fenêtre.
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except (AttributeError, OSError):
    pass

ECHELLE = 1.0   # 1.0 à 100 %, 1.25 à 125 %… (calculée dans appliquer_style)


def px(valeur):
    """Convertit une taille pensée pour un écran à 100 % en pixels réels."""
    return int(round(valeur * ECHELLE))


C = {
    "fond": "#eef2f7", "carte": "#ffffff", "bord": "#e2e8f0",
    "texte": "#0f172a", "doux": "#64748b", "tres_doux": "#94a3b8", "champ": "#f8fafc",
    "lateral": "#0f172a", "lateral_survol": "#1e293b", "lateral_texte": "#94a3b8",
    # Couleurs de l'identité SupLink (ambre du logo)
    "accent": "#b45309", "accent_fonce": "#92400e", "accent_clair": "#fef3c7",
    "violet": "#d97706", "violet_clair": "#ffedd5", "rose": "#ea580c",
    "marque_sombre": "#451a03", "marque_claire": "#fde68a",
    "succes": "#10b981", "succes_clair": "#d1fae5",
    "danger": "#ef4444", "danger_clair": "#fee2e2",
    "alerte": "#f59e0b", "alerte_clair": "#fef3c7",
    "info": "#0ea5e9", "info_clair": "#e0f2fe",
}
POLICE = "Segoe UI"


def police(taille=10, poids="normal"):
    return (POLICE, taille, poids)


def taille_fenetre(racine, largeur, hauteur):
    """Taille adaptée à l'écran, fenêtre centrée."""
    l = min(px(largeur), racine.winfo_screenwidth() - px(40))
    h = min(px(hauteur), racine.winfo_screenheight() - px(90))
    x = (racine.winfo_screenwidth() - l) // 2
    y = max(0, (racine.winfo_screenheight() - h) // 2 - px(20))
    racine.geometry(f"{l}x{h}+{x}+{y}")


def appliquer_style(racine):
    global ECHELLE
    ECHELLE = racine.winfo_fpixels("1i") / 96
    racine.configure(bg=C["fond"])
    icone_fenetre(racine)
    s = ttk.Style(racine)
    s.theme_use("clam")
    s.configure(".", font=police(10), background=C["fond"], foreground=C["texte"])
    # Tableaux
    s.configure("Treeview", background=C["carte"], fieldbackground=C["carte"], foreground=C["texte"],
                rowheight=px(34), borderwidth=0, font=police(10))
    s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    s.configure("Treeview.Heading", background="#f8fafc", foreground=C["doux"], font=police(9, "bold"),
                relief="flat", borderwidth=0, padding=(px(10), px(9)))
    s.map("Treeview.Heading", background=[("active", "#f1f5f9")])
    s.map("Treeview", background=[("selected", C["accent_clair"])], foreground=[("selected", C["texte"])])
    # Barre de défilement fine, sans flèches
    s.layout("Fin.Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
        ("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
    s.configure("Fin.Vertical.TScrollbar", background="#cbd5e1", troughcolor=C["carte"], borderwidth=0,
                bordercolor=C["carte"], lightcolor="#cbd5e1", darkcolor="#cbd5e1", arrowsize=px(8))
    s.map("Fin.Vertical.TScrollbar", background=[("active", C["tres_doux"])])
    # Listes déroulantes
    s.configure("TCombobox", padding=7, fieldbackground=C["champ"], background=C["champ"],
                bordercolor=C["bord"], lightcolor=C["champ"], darkcolor=C["champ"], arrowcolor=C["doux"])
    s.map("TCombobox", fieldbackground=[("readonly", C["champ"])], bordercolor=[("focus", C["accent"])],
          selectbackground=[("readonly", C["champ"])], selectforeground=[("readonly", C["texte"])])
    racine.option_add("*TCombobox*Listbox.font", police(10))
    racine.option_add("*TCombobox*Listbox.selectBackground", C["accent"])
    racine.option_add("*TCombobox*Listbox.selectForeground", "white")
    # Divers
    s.configure("Carte.TCheckbutton", background=C["carte"], font=police(10))
    s.map("Carte.TCheckbutton", background=[("active", C["carte"])])
    s.configure("Accent.Horizontal.TProgressbar", troughcolor=C["accent_clair"], background=C["accent"],
                bordercolor=C["accent_clair"], lightcolor=C["accent"], darkcolor=C["accent"], thickness=px(6))
    # Onglets (fiche d'un appareil)
    s.configure("Fiche.TNotebook", background=C["carte"], borderwidth=0, tabmargins=(px(20), px(8), 0, 0))
    s.configure("Fiche.TNotebook.Tab", font=police(10, "bold"), padding=(px(16), px(7)),
                background=C["fond"], foreground=C["doux"], borderwidth=0)
    s.map("Fiche.TNotebook.Tab", background=[("selected", C["accent_clair"])],
          foreground=[("selected", C["accent_fonce"])])


# =======================================================================
#  Composants
# =======================================================================

VARIANTES = {   # fond, texte, fond au survol
    "primaire": (C["accent"], "white", C["accent_fonce"]),
    "secondaire": (C["carte"], C["texte"], "#f1f5f9"),
    "danger": (C["danger"], "white", "#dc2626"),
    "succes": (C["succes"], "white", "#059669"),
    "alerte": (C["alerte"], "white", "#d97706"),
    "sombre": (C["lateral_survol"], "white", "#334155"),
}


class Bouton(tk.Label):
    """Bouton plat moderne (un Label cliquable, car le bouton Tk classique se colore mal)."""

    def __init__(self, parent, texte, commande=None, variante="primaire", icone="", taille=10, **options):
        fond, couleur, survol = VARIANTES[variante]
        super().__init__(parent, text=f"{icone}  {texte}" if icone else texte, bg=fond, fg=couleur,
                         font=police(taille, "bold"), padx=px(16), pady=px(8), cursor="hand2", **options)
        if variante == "secondaire":
            self.configure(highlightthickness=1, highlightbackground=C["bord"])
        self.fond, self.survol, self.commande, self.actif = fond, survol, commande, True
        self.bind("<Enter>", lambda e: self.actif and self.configure(bg=self.survol))
        self.bind("<Leave>", lambda e: self.configure(bg=self.fond if self.actif else "#cbd5e1"))
        self.bind("<ButtonRelease-1>", lambda e: self.actif and self.commande and self.commande())

    def activer(self, actif=True):
        self.actif = actif
        self.configure(bg=self.fond if actif else "#cbd5e1", cursor="hand2" if actif else "arrow")


class Champ(tk.Entry):
    def __init__(self, parent, variable=None, secret=False, largeur=30, taille=11):
        super().__init__(parent, textvariable=variable, show="•" if secret else "", font=police(taille),
                         relief="flat", bg=C["champ"], fg=C["texte"], insertbackground=C["texte"],
                         highlightthickness=1, highlightbackground=C["bord"], highlightcolor=C["accent"],
                         width=largeur)


class Carte(tk.Frame):
    def __init__(self, parent, padding=16, **options):
        super().__init__(parent, bg=C["carte"], highlightthickness=1, highlightbackground=C["bord"],
                         padx=px(padding), pady=px(padding), **options)


def rendre_cliquable(cadre, commande):
    """Tout le cadre (et ce qu'il contient) devient cliquable : main au survol, bordure colorée."""
    def tous(w):
        yield w
        for enfant in w.winfo_children():
            yield from tous(enfant)

    def survol(actif):
        cadre.configure(highlightbackground=C["accent"] if actif else C["bord"])

    def sortie(e):
        dessous = cadre.winfo_containing(e.x_root, e.y_root)
        if dessous is None or not str(dessous).startswith(str(cadre)):
            survol(False)

    for w in tous(cadre):
        w.configure(cursor="hand2")
        w.bind("<Enter>", lambda e: survol(True), add="+")
        w.bind("<Leave>", sortie, add="+")
        w.bind("<ButtonRelease-1>", lambda e: commande(), add="+")


def etiquette(parent, texte, taille=10, poids="normal", couleur=None, fond=None, **options):
    return tk.Label(parent, text=texte, font=police(taille, poids), fg=couleur or C["texte"],
                    bg=fond or parent["bg"], **options)


def melanger(c1, c2, t):
    """Couleur entre c1 et c2 (t de 0 à 1)."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def degrade(canvas, largeur, hauteur, couleurs):
    """Dégradé diagonal multi-couleurs dessiné ligne par ligne."""
    canvas.delete("degrade")
    etapes = max(1, largeur + hauteur)
    pas = 3
    for i in range(0, etapes, pas):
        t = i / etapes * (len(couleurs) - 1)
        k = min(int(t), len(couleurs) - 2)
        couleur = melanger(couleurs[k], couleurs[k + 1], t - k)
        canvas.create_line(i, 0, i - hauteur, hauteur, fill=couleur, width=pas + 2, tags="degrade")
    canvas.tag_lower("degrade")


def rectangle_arrondi(toile, x1, y1, x2, y2, r, **options):
    """Rectangle aux coins arrondis (Tk n'en a pas : polygone « lissé »)."""
    points = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
              x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return toile.create_polygon(points, smooth=True, **options)


def dessiner_logo(toile, x, y, taille, texte=True, tags=(), contour=""):
    """Le logo SupLink (deux maillons reliés sous une onde) dessiné en vectoriel.
    Même dessin que logo_suplink.png (voir creer_logo.py), sur une grille de 64.
    contour : couleur d'un fin liseré, utile sur un fond de la même couleur que le logo."""
    k = taille / 64
    s = lambda a, b: (x + a * k, y + b * k)
    rectangle_arrondi(toile, *s(0, 0), *s(64, 64), 15 * k, fill=C["accent"], outline=contour,
                      width=2 if contour else 0, tags=tags)
    epaisseur = max(2, round(3.5 * k))
    rectangle_arrondi(toile, *s(10, 25), *s(36, 40), 7.5 * k, fill="", outline="white", width=epaisseur, tags=tags)
    rectangle_arrondi(toile, *s(28, 25), *s(54, 40), 7.5 * k, fill="", outline=C["marque_claire"],
                      width=epaisseur, tags=tags)
    toile.create_arc(*s(24, 12.3), *s(40, 28.3), start=41, extent=98, style="arc", outline="white",
                     width=max(1.5, 2.5 * k), tags=tags)
    toile.create_oval(*s(29.5, 15.5), *s(34.5, 20.5), fill="white", outline="", tags=tags)
    if texte and taille >= 48:
        toile.create_text(*s(32, 52), text="S U P", fill=C["marque_claire"],
                          font=(POLICE, -max(6, int(9.5 * k)), "bold"), tags=tags)


def logo(parent, taille=40, texte=False, fond=None):
    """Le logo SupLink dans un petit Canvas, prêt à placer dans une fenêtre."""
    d = px(taille)
    toile = tk.Canvas(parent, width=d, height=d, bg=fond or parent["bg"], highlightthickness=0)
    dessiner_logo(toile, 0, 0, d, texte)
    return toile


def icone_fenetre(fenetre):
    """Logo SupLink dans la barre de titre et la barre des tâches."""
    import config
    chemin = config.ressource("logo_suplink.png")
    if os.path.exists(chemin):
        try:
            fenetre._icone = tk.PhotoImage(file=chemin)
            fenetre.iconphoto(True, fenetre._icone)
        except tk.TclError:
            pass


def avatar(parent, texte, couleur=C["accent"], taille=40, fond=None):
    """Pastille ronde avec des initiales."""
    police_ = police(int(taille / 3), "bold")
    taille = px(taille)
    toile = tk.Canvas(parent, width=taille, height=taille, bg=fond or parent["bg"], highlightthickness=0)
    toile.create_oval(1, 1, taille - 1, taille - 1, fill=couleur, outline="")
    toile.create_text(taille / 2, taille / 2, text=texte, fill="white", font=police_)
    return toile


def centrer(fenetre, parent):
    fenetre.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - fenetre.winfo_width()) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - fenetre.winfo_height()) // 3
    fenetre.geometry(f"+{max(x, 0)}+{max(y, 0)}")


class Notifications:
    """Petites fenêtres en haut à droite de l'écran (« toasts »), empilées."""

    COULEURS = {"succes": C["succes"], "danger": C["danger"], "info": C["accent"], "alerte": C["alerte"]}
    ICONES = {"succes": "✓", "danger": "⚠", "info": "ℹ", "alerte": "⚡"}

    def __init__(self, racine):
        self.racine = racine
        self.actives = []

    def afficher(self, titre, texte="", genre="info", duree=7000):
        couleur = self.COULEURS[genre]
        f = tk.Toplevel(self.racine)
        f.overrideredirect(True)
        f.attributes("-topmost", True)
        f.configure(bg=C["bord"])
        cadre = tk.Frame(f, bg=C["carte"])
        cadre.pack(padx=1, pady=1)
        tk.Frame(cadre, bg=couleur, width=px(6)).pack(side="left", fill="y")
        d = px(34)
        icone = tk.Canvas(cadre, width=d, height=d, bg=C["carte"], highlightthickness=0)
        icone.create_oval(2, 2, d - 2, d - 2, fill=couleur, outline="")
        icone.create_text(d / 2, d / 2, text=self.ICONES[genre], fill="white", font=police(12, "bold"))
        icone.pack(side="left", padx=(px(12), px(8)), pady=px(12), anchor="n")
        corps = tk.Frame(cadre, bg=C["carte"])
        corps.pack(side="left", padx=(0, px(16)), pady=px(10))
        etiquette(corps, titre, 11, "bold", wraplength=px(340), justify="left").pack(anchor="w")
        if texte:
            etiquette(corps, texte, 9, couleur=C["doux"], justify="left", wraplength=px(340)).pack(anchor="w")
        f.update_idletasks()
        self.actives = [a for a in self.actives if a.winfo_exists()]
        y = px(24) + sum(a.winfo_height() + px(10) for a in self.actives)
        f.geometry(f"+{self.racine.winfo_screenwidth() - f.winfo_width() - px(24)}+{y}")
        self.actives.append(f)

        def fermer(_=None):
            if f.winfo_exists():
                f.destroy()
        for w in [f, cadre, corps, icone] + corps.winfo_children():
            w.bind("<Button-1>", fermer)
        f.after(duree, fermer)
