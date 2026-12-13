"""Dessine le logo SupLink en images : logo_suplink.png (fenêtres, documentation)
et logo_suplink.ico (icône des .exe).

    python creer_logo.py          (nécessite Pillow : python -m pip install pillow)

Le logo : deux maillons reliés (le lien entre les services, la maintenance et le
réseau) sous une onde (les télécoms), avec « SUP » pour Sup'PTIC.
Le même dessin existe en version Tkinter dans theme.dessiner_logo().
"""
import os

from PIL import Image, ImageDraw, ImageFont

ICI = os.path.dirname(os.path.abspath(__file__))
FOND, CLAIR, BLANC = "#b45309", "#fde68a", "#ffffff"


def logo(taille=256, texte=True):
    k = taille * 4 / 64          # dessin 4 fois plus grand, puis réduit : bords lisses
    img = Image.new("RGBA", (int(64 * k), int(64 * k)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = lambda *v: [x * k for x in v]
    d.rounded_rectangle(s(0, 0, 64, 64), radius=15 * k, fill=FOND)
    d.rounded_rectangle(s(10, 25, 36, 40), radius=7.5 * k, outline=BLANC, width=round(3.5 * k))
    d.rounded_rectangle(s(28, 25, 54, 40), radius=7.5 * k, outline=CLAIR, width=round(3.5 * k))
    d.arc(s(24, 12.3, 40, 28.3), start=221, end=319, fill=BLANC, width=round(2.5 * k))
    d.ellipse(s(29.5, 15.5, 34.5, 20.5), fill=BLANC)
    if texte:
        try:
            police = ImageFont.truetype("segoeuib.ttf", int(9.5 * k))
        except OSError:
            police = ImageFont.load_default()
        d.text((32 * k, 52 * k), "S U P", fill=CLAIR, font=police, anchor="mm")
    return img.resize((taille, taille), Image.LANCZOS)


def main():
    logo(256).save(os.path.join(ICI, "logo_suplink.png"))
    grand = logo(256)
    grand.save(os.path.join(ICI, "logo_suplink.ico"),
               sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("logo_suplink.png et logo_suplink.ico créés.")


if __name__ == "__main__":
    main()
