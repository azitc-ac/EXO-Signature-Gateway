#!/bin/sh
# Repo-Hooks aktivieren: legt in .git/hooks je Hook einen kleinen Aufrufer an,
# der die versionierte Fassung unter tools/hooks/ ausführt. Änderungen an den
# Hooks wirken damit ohne erneutes Installieren. Einmal je Arbeitskopie:
#
#     sh tools/hooks/installieren.sh
#
# pre-commit: VERSION hochzählen und Changelog-Eintrag verlangen, wenn der
#             Commit das ausgelieferte Produkt ändert (tools/auslieferung.py).
# commit-msg: keine vertraulichen Begriffe in Inhalt und Nachricht
#             (Liste außerhalb des Repositorys, siehe dort).
# pre-push:   neue Versions-Tags nur als x.y.0 (Stable-Regel).
set -e
wurzel=$(git rev-parse --show-toplevel)
ziel="$(git rev-parse --git-common-dir)/hooks"
mkdir -p "$ziel"
for hook in pre-commit commit-msg pre-push; do
    printf '#!/bin/sh\nexec "$(git rev-parse --show-toplevel)/tools/hooks/%s" "$@"\n' "$hook" > "$ziel/$hook"
    chmod +x "$ziel/$hook"
    echo "installiert: $ziel/$hook -> tools/hooks/$hook"
done
