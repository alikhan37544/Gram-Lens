# Open Questions

One source of truth. Update status/date; do not duplicate this list elsewhere.

| # | Question | Owner | Status | Date | Decision / next |
|---:|---|---|---|---|---|
| 1 | Rotate exposed provider keys? | Owner | Partially resolved | 2026-12-10 | DeepInfra key rotated; MiMo/OpenCode keys not confirmed rotated |
| 2 | DeepInfra monthly cap? | Owner | Decided | 2026-12-10 | Production $1/month, $0.10/day; local template $10/month |
| 3 | Enable MiMo fallback/A-B? | Owner | Decided | 2026-12-06 | Owner `.env` enables `mimo`; opt-in, consent required |
| 4 | Enable OpenCode Go fallback? | Owner | Decided | 2026-12-06 | Owner `.env` enables it; DeepSeek only; personal low-volume |
| 5 | Keep web search off for MVP? | Owner | Superseded | 2026-12-11 | ADR-022: capped Brave search, candidate-only, `SEARCH_ENABLED=false` by default |
| 5a | Multi-user + Google sign-in? | Owner | Decided | 2026-12-11 | ADR-021: invite-only Google, owner/member/viewer scopes, per-user quotas |
| 6 | Private/personal INDB/IFCT use? | Owner | Open | 2026-12-06 | Private only; no redistribution |
| 7 | Gold set: 10–20 meals Phase 0? | Owner | Open | 2026-12-06 | Weigh where practical; 30–50 for Phase 2 |
| 8 | Kitchenware measurements? | Owner | Open | 2026-12-06 | Plate cm, katori ml, bowl tare |
| 9 | Dietary constraints/allergies? | Owner | Open | 2026-12-06 | Flag/exclude; best-effort only |
| 10 | Hosting/domain? | Owner | Open | 2026-12-06 | Default Fly + Vercel + own domain |
| 11 | Default photo mode? | Owner | Decided | 2026-12-06 | One top-down default; 45° on request/occlusion |
| 12 | Export/deletion before launch? | Owner | Implemented | 2026-12-06 | Phase 1 export/delete endpoints and tests exist |
| 13 | Android client framework? | Owner | Decided | 2026-12-06 | NitroUI by Margelo is a hard dependency; in progress |

**Phase 1 blockers:** 1, 2, 10. **Phase 0 blockers:** 1, 7, 8. **Gold-set blockers:** 1, 6, 7, 8.
