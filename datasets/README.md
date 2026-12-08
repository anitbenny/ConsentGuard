# Historical measurement bundle

This archive contains the original synthetic request traces, campaign rows, manifests and signed-status
transport observations needed by the dashboard's historical evidence reader. The manifest records the hash
of every included file. Measurements are preserved byte for byte; no result is edited or pooled.

For a **fresh clone**, restore the archive from the project root before opening Research evidence:

```powershell
.\.venv\Scripts\python.exe -m zipfile -e datasets/historical_evidence.zip .
```

Do not extract over an existing research workspace or rerun tests against the restored original evidence.
Use a separate fresh copy for integration tests and new campaigns. The dashboard checks the original
campaign and probe input hashes before displaying their results.

No private signing keys, bearer tokens, session stores, databases, browser profiles or nonempty service
logs are shipped. Broader private research archives and dissertation working files are not part of this bundle.
