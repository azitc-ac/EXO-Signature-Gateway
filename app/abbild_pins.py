"""Festgenagelte Basisabbilder, wie sie in den Dockerfiles stehen (Dockerfile, mta/Dockerfile).

Die Dockerfiles liegen nicht im Abbild; die Werte stehen deshalb hier. tests/test_komponenten.py prüft, dass sie mit
den FROM-Zeilen übereinstimmen — wer ein Basisabbild anhebt, muss beides ändern.
"""
BASIS_TAG = "python:3.11-slim"
BASIS_DIGEST = "sha256:460ebf263e489b10d56154d7e3f4380623a3dbbb28c1c71d49a0a9766864801d"
PYTHON_LINIE = "3.11"
DEBIAN_CODENAME = "trixie"

MTA_TAG = "alpine:3.22"
MTA_DIGEST = "sha256:49340b346798875b5592e5d420241f2f9cfba5f47e62ebb1446a1b34734e898f"
ALPINE_LINIE = "3.22"
