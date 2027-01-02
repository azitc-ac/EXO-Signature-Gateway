"""Festgenagelte Basisabbilder, wie sie in den Dockerfiles stehen (Dockerfile, mta/Dockerfile).

Die Dockerfiles liegen nicht im Abbild; die Werte stehen deshalb hier. tests/test_komponenten.py prüft, dass sie mit
den FROM-Zeilen übereinstimmen — wer ein Basisabbild anhebt, muss beides ändern.
"""
BASIS_TAG = "python:3.11-slim"
BASIS_DIGEST = "sha256:90744cff8f32887f075c47d747a173ff333e9e98801667af93c357fa9f5e28ff"
PYTHON_LINIE = "3.11"
DEBIAN_CODENAME = "trixie"

MTA_TAG = "alpine:3.22"
MTA_DIGEST = "sha256:822614ea121e1d40a33655081af10ef85f0aa2ab9e61f649ceaf0c651822433c"
ALPINE_LINIE = "3.22"
