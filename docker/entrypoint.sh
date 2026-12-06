#!/bin/sh
# Container start: fetch what is missing (first start only), then run the demo like fullbaslat.ps1.
# Arguments given to the container (docker compose `command:`) go to scripts.demo.
set -e
flags=$(python -c "from airq.config import load_config; from airq.pipelines.demo import missing_inputs; m = missing_inputs(load_config(), models=True); print(int(any('veri' in x for x in m)), int(any('model' in x for x in m)))")
need_data=${flags%% *}
need_models=${flags##* }
if [ "$need_data" = "1" ]; then
  echo "Downloading the raw data ..."
  python -m scripts.download_data
fi
if [ "$need_models" = "1" ]; then
  echo "Downloading the trained models ..."
  python -m scripts.fetch_release --only models
fi
echo "Dashboard: http://127.0.0.1:8501  (press Devam after the warm-up)"
exec python -m scripts.demo --no-browser "$@"
