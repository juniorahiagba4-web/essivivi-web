#!/usr/bin/env sh
# Prépare les données OSRM du Togo (OpenStreetMap, Geofabrik) pour le profil voiture.
# Usage : ./infra/scripts/osrm-prepare.sh   (Docker requis, ~200 Mo de téléchargement)
set -eu

IMAGE="ghcr.io/project-osrm/osrm-backend:v26.4.0"
DATA_DIR="$(cd "$(dirname "$0")/../osrm" && pwd)/data"
PBF_URL="https://download.geofabrik.de/africa/togo-latest.osm.pbf"

mkdir -p "$DATA_DIR"
if [ ! -f "$DATA_DIR/togo-latest.osm.pbf" ]; then
  curl --fail --location --proto '=https' --output "$DATA_DIR/togo-latest.osm.pbf" "$PBF_URL"
fi

docker run --rm -v "$DATA_DIR:/data" "$IMAGE" osrm-extract -p /opt/car.lua /data/togo-latest.osm.pbf
docker run --rm -v "$DATA_DIR:/data" "$IMAGE" osrm-partition /data/togo-latest.osrm
docker run --rm -v "$DATA_DIR:/data" "$IMAGE" osrm-customize /data/togo-latest.osrm
echo "Données OSRM prêtes dans $DATA_DIR"
