"""Disegna l'icona dell'integrazione (un fulmine e una fiamma), senza librerie."""

import struct
import zlib
from pathlib import Path

BLU, GIALLO, ARANCIO, CHIARO = (22, 42, 74), (255, 196, 37), (255, 118, 56), (255, 214, 102)


def bezier(p0, p1, p2, p3, passi=30):
    return [tuple((1 - t) ** 3 * p0[i] + 3 * (1 - t) ** 2 * t * p1[i]
                  + 3 * (1 - t) * t ** 2 * p2[i] + t ** 3 * p3[i] for i in (0, 1))
            for t in (n / passi for n in range(passi + 1))]


# Coordinate su una tela 256 x 256
FULMINE = [(90, 40), (38, 140), (76, 140), (62, 216), (126, 108), (88, 108), (112, 40)]
FIAMMA = (bezier((174, 46), (176, 88), (226, 108), (222, 160))
          + bezier((222, 160), (220, 194), (198, 214), (172, 214))
          + bezier((172, 214), (144, 214), (124, 192), (126, 162))
          + bezier((126, 162), (128, 134), (146, 122), (150, 100))
          + bezier((150, 100), (160, 112), (164, 122), (164, 134))
          + bezier((164, 134), (182, 112), (184, 80), (174, 46)))
CUORE = (bezier((174, 140), (180, 160), (198, 164), (196, 184))
         + bezier((196, 184), (195, 198), (186, 204), (174, 204))
         + bezier((174, 204), (160, 204), (152, 194), (154, 182))
         + bezier((154, 182), (156, 166), (174, 162), (174, 140)))
STRATI = ((FULMINE, GIALLO), (FIAMMA, ARANCIO), (CUORE, CHIARO))


def dentro(x, y, punti):
    esito = False
    for (x1, y1), (x2, y2) in zip(punti, punti[1:] + punti[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) / (y2 - y1) * (x2 - x1):
            esito = not esito
    return esito


def colore(x, y, raggio=52):
    dx, dy = max(raggio - x, x - (256 - raggio), 0), max(raggio - y, y - (256 - raggio), 0)
    if dx * dx + dy * dy > raggio * raggio:
        return (0, 0, 0, 0)  # fuori dagli angoli arrotondati
    for punti, tinta in reversed(STRATI):
        if dentro(x, y, punti):
            return (*tinta, 255)
    return (*BLU, 255)


def png(lato, campioni=3):
    righe = bytearray()
    scala = 256 / lato
    for py in range(lato):
        righe.append(0)
        for px in range(lato):
            somma = [0, 0, 0, 0]
            for i in range(campioni):
                for j in range(campioni):
                    r, g, b, a = colore((px + (i + 0.5) / campioni) * scala,
                                        (py + (j + 0.5) / campioni) * scala)
                    somma = [somma[0] + r * a, somma[1] + g * a, somma[2] + b * a, somma[3] + a]
            alfa = somma[3]
            righe.extend([round(c / alfa) if alfa else 0 for c in somma[:3]])
            righe.append(round(alfa / campioni ** 2))

    def pezzo(tipo, dati):
        return (struct.pack(">I", len(dati)) + tipo + dati
                + struct.pack(">I", zlib.crc32(tipo + dati)))

    return (b"\x89PNG\r\n\x1a\n" + pezzo(b"IHDR", struct.pack(">IIBBBBB", lato, lato, 8, 6, 0, 0, 0))
            + pezzo(b"IDAT", zlib.compress(bytes(righe), 9)) + pezzo(b"IEND", b""))


if __name__ == "__main__":
    cartella = Path(__file__).parents[1] / "custom_components/arera_tariffe/brand"
    cartella.mkdir(exist_ok=True)
    for nome, lato in (("icon.png", 256), ("icon@2x.png", 512)):
        (cartella / nome).write_bytes(png(lato))
