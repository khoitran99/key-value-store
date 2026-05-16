from fastapi import APIRouter

router = APIRouter()

# Implemented incrementally from Phase 5 onward:
#   POST /internal/gossip       — Phase 5
#   POST /internal/replicate    — Phase 6
#   GET  /internal/read         — Phase 6
#   POST /internal/handoff      — Phase 7
#   GET  /internal/merkle-root  — Phase 8
#   POST /internal/sync-range   — Phase 8
