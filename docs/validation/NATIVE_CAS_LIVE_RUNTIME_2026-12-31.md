# Native CAS live runtime — wynik uruchomienia

Data: 2026-12-31  
Repozytorium: `mojealterego/Server`  
Źródło: `136f7cc833117511c897a05a4a639dfef679b679`

## Rzeczywiste uruchomienie lokalnego hosta

Uruchomiono `deploy/run_native_cas_live.sh` na checkoutcie dokładnego SHA. Skrypt:

- wygenerował jednorazowy token, klucz Ed25519 receipt oraz certyfikat TLS dla loopback;
- utworzył osobny katalog danych i katalog receiptów;
- uruchomił prawdziwy proces `atlas/native_cas_gateway.py`;
- wykonał HTTPS `/health`;
- wykonał `put-if-absent` i `read` z weryfikacją payloadu;
- uruchomił `tests/test_native_cas_gateway.py`.

Wynik:

```
{"backend":"native-cas","status":"OK"}
{"status":"CREATED"}
{"data":"Z2l0aHViLW5hdGl2ZS1jYXMtbGl2ZS1lMmU=","status":"FOUND"}
Ran 1 test ... OK
```

Status: **PASS-LIVE-LOCAL**.

## Granica produkcyjna

To jest rzeczywiste uruchomienie procesu i transakcji HTTPS, ale na hostowanym runnerze/checkoutcie testowym. Nie jest to jeszcze publiczny VPS z domeną, certyfikatem ACME i dyskami operatora.

Workflow GitHub Actions został dodany pod `.github/workflows/native-cas-live.yml`. Ostatni automatyczny run miał status `failure` po stronie runnera; nie oznaczam go jako PASS bez logu runnera. Produkcyjne wdrożenie wymaga prawdziwego `VPS_HOST`, `VPS_USER`, klucza SSH, domeny, ścieżki danych, ścieżki backupu i emaila ACME.
