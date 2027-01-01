# Autorski runtime i Mobile HIL

`atlas/owned_runtime.py` dostarcza własny rootless runtime procesowy dla
deterministycznych zadań Server Ultra. `ContainerSpec` wymusza bezshellowe
argv, tryb `OFFLINE` albo `LOOPBACK`, bounded timeout/output, minimalne
środowisko, prywatny katalog roboczy i logiczny SHA artefaktu. Wynik jest
oznaczony `EMULATED`.

To jest autorski odpowiednik kontrolny warstwy uruchomieniowej. Nie jest
Docker Engine i nie tworzy kernel namespaces/cgroups.

`OmegaMobileHIL` emuluje lifecycle Androida `INSTALL → BOOT → GRANT → RUN`,
weryfikuje SHA-256 artefaktu, allowlistę scopes, audyt zdarzeń i globalny
`STOP`. Wynik zawiera `PASS-SIM`, `EMULATED` oraz `physical_hil: NOT_RUN`.

`tests/test_owned_runtime.py` pokrywa runtime offline, blokadę shell/public
network, timeout/output bound oraz Mobile HIL lifecycle, błędny artefakt,
scope denial i global STOP. Pełny `tools/verify.sh`: 1483 testy, 0 failure,
0 error. Docker daemon, kernel isolation i OEM Android nie są przez ten dowód
certyfikowane.
