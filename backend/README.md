# Current Graph Demo Backend

This backend serves the existing local graph data, saved ToG results, and precomputed Explicit Node Identification outputs. It does not require a live LLM call for the demo endpoints.

## Run

```bash
conda activate tog
cd /home/pengxf/jim/project
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

If port `8000` is already occupied, use another port such as `8002`.

Open API docs:

```text
http://localhost:8000/docs
```

## Main Endpoints

- `GET /api/health`
- `GET /api/graph/overview`
- `GET /api/entities/search?q=Jeffrey`
- `GET /api/entities/detail?entity_id=Jeffrey Epstein`
- `GET /api/graph/subgraph?entity=Jeffrey Epstein&depth=2`
- `GET /api/graph/path?source=...&target=...`
- `GET /api/communities?level=final`
- `GET /api/qa/examples`
- `GET /api/explicit-node-identification/datasets`
- `GET /api/explicit-node-identification/{dataset}/summary`
- `GET /api/explicit-node-identification/{dataset}/rankings?ranking=matrix_pgtspr_top`
- `GET /api/explicit-node-identification/{dataset}/node?entity_id=New%20York`

## Explicit Node Identification CLI

The project scripts under `algorithm/Explicit_Node_Identification/algorithm/` now use paths relative to that feature directory. In the `tog` environment, both algorithm entry points have been smoke-tested:

```bash
conda activate tog
bash algorithm/Explicit_Node_Identification/algorithm/run_ep.sh
bash algorithm/Explicit_Node_Identification/algorithm/run_full_ep.sh
```
