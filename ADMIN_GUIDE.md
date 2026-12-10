# Guida amministrativa NUMMUS Loyalty

La dashboard è in inglese. Questa guida accompagna la configurazione e la gestione dal browser. Non incollare credenziali in chat, nei file del repository o negli screenshot.

## 1. Preparare Google Sheets e Apps Script

1. Apri Google Sheets con il tuo account e crea un foglio chiamato **NUMMUS Loyalty Registrations**. Mantieni **Condividi → Accesso generale → Con limitazioni**.
2. Nell'URL del foglio, copia soltanto l'identificativo tra `/d/` e `/edit`. Ti servirà come `SHEET_ID`; non rende pubblico il foglio.
3. Apri **Estensioni → Apps Script** oppure usa il progetto già aperto.
4. Rinomina il progetto **NUMMUS Loyalty Registration**.
5. Nel file `Code.gs`, sostituisci tutto con il contenuto di `google-apps-script/Code.gs` di questo repository.
6. Accanto a **File**, premi **+ → HTML**, chiamalo **Registration**, poi incolla `google-apps-script/Registration.html`.
7. In **Impostazioni progetto**, abilita la visualizzazione del manifest `appsscript.json`. Sostituiscilo con `google-apps-script/appsscript.json`.
8. In **Impostazioni progetto → Proprietà script**, aggiungi:

| Proprietà | Valore |
| --- | --- |
| `SHEET_ID` | Identificativo del tuo foglio privato |
| `REGISTRATION_SYNC_SECRET` | Una password casuale di almeno 32 caratteri generata dal tuo password manager |

9. Conserva temporaneamente il secondo valore nel password manager. Lo stesso valore va anche in un GitHub Secret, mai nel codice.
10. Salva. Vai su **Esegui il deployment → Nuovo deployment → Applicazione web**.
11. Seleziona **Esegui come: Me** e **Chi ha accesso: Chiunque**. Il pubblico accede al modulo, non al foglio o alle proprietà segrete.
12. Completa personalmente le autorizzazioni Google richieste per il foglio e le richieste esterne. Verifica che il progetto sia quello appena creato. Se un account Workspace impedisce deployment anonimi, serve una decisione dell'amministratore del dominio: non aggirare il blocco.
13. Copia l'URL pubblico che termina con `/exec`, non l'URL dell'editor e non quello `/dev`.
14. In `config.json` su GitHub inserisci quell'URL in `registrationEndpoint`.

La prima richiesta autorizzata crea automaticamente la scheda **Registrations** con le intestazioni corrette. Non rinominare o riordinare le colonne e non cancellare righe per annullare un ban. Non usare “Pubblica sul web” sul Google Sheet.

Dopo modifiche al codice Google: **Esegui il deployment → Gestisci deployment → Modifica → Versione: Nuova versione → Esegui deployment**. Conserva lo stesso URL quando aggiorni il deployment esistente.

## 2. Secrets GitHub

Apri [Settings → Secrets and variables → Actions](https://github.com/Happydao/nummus-loyalty-dashboard/settings/secrets/actions), quindi **New repository secret**.

Già dichiarati configurati:

- `HELIUS_API_KEY`
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

Da aggiungere:

- `REGISTRATION_SYNC_SECRET`: lo stesso valore delle Proprietà script Google.

Non serve inserire la chiave Helius in Google. Non mettere segreti in `config.json`. Il Secret di sincronizzazione serve esclusivamente a leggere le registrazioni dal foglio.

Un futuro provider secondario può usare `SOLANA_RPC_URL_BACKUP` oppure `HELIUS_API_KEY_BACKUP`; poi abilita `rpc.fallbackEnabled`. Un secondo provider indipendente riduce il rischio di guasti comuni. Una seconda chiave Helius non rende indipendenti i dati. Per ora il fallback provider resta disabilitato.

## 3. GitHub Pages e Actions

1. Apri **Settings → Pages → Build and deployment → Source**.
2. Seleziona **GitHub Actions**.
3. In **Settings → Actions → General**, verifica che le azioni ufficiali GitHub siano consentite. I workflow dichiarano `contents: write` soltanto dove devono pubblicare dati; deployment usa anche `pages: write` e `id-token: write`.
4. Se l'organizzazione limita tali permessi, abilita quelli necessari nelle impostazioni della repository/organizzazione. Non è necessario creare un PAT o rendere pubblici i Secrets.
5. Nella scheda **Actions**, controlla **Validate and test** e **Publish dashboard**.
6. I workflow giornalieri e di sincronizzazione effettuano direttamente il deployment: non dipendono da un nuovo evento `push` prodotto dal `GITHUB_TOKEN`.

Il sito previsto è `https://happydao.github.io/nummus-loyalty-dashboard/`. Consideralo pubblicato soltanto quando il deployment è verde e il sito risponde.

## 4. Apertura e countdown solo dopo autorizzazione

La prima pubblicazione deve mantenere `registrationsEnabled: false`, `registrationStart: null` e `programStart: null`. Pubblicare il sito o configurare Google non autorizza l'apertura. Esegui l'azione seguente soltanto dopo l'autorizzazione esplicita dell'amministratore ad aprire le registrazioni e avviare il countdown.

1. Completa prima i controlli dell'ambiente separato in `ACCEPTANCE.md`.
2. Verifica `registrationEndpoint` e tutti i Secrets.
3. Apri **Actions → Program administration → Run workflow**.
4. Seleziona `initial-launch`.
5. In `confirmation` scrivi esattamente **START NEW CYCLE**.
6. Lascia `countdown_days` a **5** oppure imposta il numero voluto.
7. Se desideri una fine, inserisci `end_utc` come timestamp ISO UTC. Lascia vuoto per decidere successivamente.
8. Avvia il workflow. Le registrazioni si aprono; la partenza viene impostata cinque date di calendario dopo, alle 21 italiane. La durata può quindi essere poco diversa da 120 ore.
9. Verifica il countdown sul sito e la possibilità di aprire il modulo. Il countdown non viene impostato con un timestamp di esempio durante lo sviluppo.

L'azione salva le date nel commit prima del deployment. Se il deployment fallisce, chiudi temporaneamente `registrationsEnabled` e risolvi l'errore: il modulo Google legge il repository e potrebbe essere già aperto.

## 5. Modificare le impostazioni dal browser

Apri `config.json` su GitHub → icona matita → modifica → **Commit changes**. Usa timestamp espliciti in UTC, ad esempio un valore reale nel formato `YYYY-MM-DDTHH:MM:SSZ`, non il testo del formato stesso.

| Operazione | Campo |
| --- | --- |
| Aprire/chiudere immediatamente | `registrationsEnabled`: `true` / `false` |
| Apertura futura | `registrationStart` |
| Chiusura futura | `registrationEnd`, oppure `null` senza limite |
| Cambiare countdown prima dell'avvio | `programStart`, allineato alle 21 italiane |
| Consentire ingressi tardivi | `allowLateRegistrations: true` |
| Impostare conclusione | `programEnd` |
| Modificare simulazione predefinita | `defaultDistributionPercentage`, da 0 a 100 |
| Messaggio pubblico | `announcement` |
| Tentativi RPC | `rpc.maxAttemptsPerProvider` |
| Prima attesa | `rpc.initialRetryDelaySeconds`, minimo 30 |
| Massima attesa base | `rpc.maxRetryDelaySeconds` |
| Spegnere messaggi Telegram | `notifications.telegramEnabled: false` |
| Sospensione amministrativa | `paused: true`, preferibilmente con intervalli espliciti |

Non modificare manualmente `programId` per resettare. Non disabilitare `errorPolicy`: i vincoli vengono validati e la configurazione sarebbe rifiutata. I tre report sono obbligatori. Dopo il primo avvio effettivo, data iniziale e orario del ciclo sono protetti. Un commit non valido causa un controllo fallito: correggilo o ripristina il file precedente con un nuovo commit.

Il frontend rilegge i JSON ogni minuto. Il modulo Google verifica la configurazione lato server a ogni invio: una pagina vecchia non consente di superare una chiusura. La CDN GitHub può introdurre un breve ritardo di propagazione; non considerare il click sul commit un controllo transazionale istantaneo su tutti i client.

## 6. Aggiornamenti manuali e recupero

**Aggiornare registrazioni:** Actions → **Sync registrations** → Run workflow. Importa e pubblica PENDING senza punti. Il controllo automatico è ogni ora.

**Controllare saldi:** Actions → **Daily snapshot** → Run workflow. Prima delle 21 italiane termina senza assegnare punti. Se il report della giornata esiste già, non cambia punti o ban.

**Recuperare giorni saltati:** dopo le 21 italiane, avvia **Daily snapshot**, spuntando `recover_missing_days`. Lo script ricrea i giorni mancanti in ordine usando soltanto saldi precedenti e genera report RECOVERED, poi controlla oggi. Esempio: lunedì 10.000 verificati; martedì nessuna esecuzione; mercoledì recupero → martedì 10.000 punti fallback, quindi controllo reale del mercoledì. Un wallet non ancora ammesso martedì non riceve punti per martedì.

Prima del recupero, verifica che eventuali pause siano registrate. Non si può ricostruire una pausa attivata e disattivata tra due osservazioni senza specificarne l'intervallo. Se mancano report, l'esecuzione ordinaria si ferma e chiede il recupero esplicito, evitando di scavalcare giorni silenziosamente.

**Orario:** `dailySnapshotTimeLocal` e `snapshotTimezone` gestiscono le 21 italiane e l'ora legale. Il cron GitHub copre entrambe le conversioni UTC. Per un diverso orario in un nuovo ciclo, aggiorna anche le finestre cron di `daily-update.yml` e quelle del watchdog. Non modificare l'orario a metà ciclo.

## 7. Telegram

Con token e chat ID già salvati non serve reinserirli. Apri **Program administration**, seleziona `telegram-test` e avvia. Il test viene riservato e inviato una volta sola. Controlla il messaggio nel tuo Telegram e `data/notification-ledger.json`.

Se devi recuperare un chat ID in futuro: invia prima un messaggio al bot, poi usa `getUpdates` dall'API Telegram in un ambiente privato. Evita di digitare un URL con il token in un browser sincronizzato o di condividerlo. Puoi usare un terminale locale con variabile d'ambiente inserita senza eco e una richiesta che stampi soltanto `message.chat.id`. Se il bot usa già un webhook, non disattivarlo per recuperare gli aggiornamenti: usa il chat ID della configurazione esistente.

Il bot condiviso usa qui soltanto `sendMessage`: non modifica webhook o ricezione messaggi delle altre dashboard.

- `SENT`: invio confermato.
- `RESERVED`: prenotazione prima dell'invio; potrebbe essersi verificata un'interruzione.
- `DELIVERY_UNCERTAIN`: errore di rete o invio non confermato.

Per evitare duplicati, un messaggio incerto non viene reinviato automaticamente. Controlla Telegram e i log prima di intervenire sulla singola voce del ledger con un commit documentato. Non cancellare l'intero ledger per riprovare.

Non sono previste notifiche Telegram per ban ordinari o riepiloghi. Errori infrastrutturali senza wallet irrisolti sono visibili in Actions/health. Per email: nel tuo account GitHub apri **Settings → Notifications**, abilita notifiche email per Actions e, se disponibile, solo workflow falliti; verifica inoltre le impostazioni Watch della repository.

## 8. Errori e audit

In **Actions**, apri un'esecuzione rossa e il passaggio fallito. Non copiare log contenenti dati sensibili. Gli errori RPC salvati non contengono URL autenticati o testo delle eccezioni HTTP.

Sul sito, **Daily Audit Reports** permette di selezionare la data, cercare il wallet, vedere ban/errori e scaricare JSON/CSV/XLSX. Nel JSON, un `currentOnchainRaw: null` significa nessuna osservazione odierna; `effectiveRaw` è il saldo usato. I punti storici dei bannati restano in `pointsRaw`, ma `eligiblePointsRaw` vale zero.

Le prove fondamentali di ban sono saldi e slot. Le transazioni possono essere incomplete e non sono una condizione necessaria del ban. Il loro mancato recupero compare in `evidenceNotes`.

In caso di errore persistente Helius, controlla uso crediti e stato del servizio, poi valuta un provider indipendente. Non cambiare saldi o punti manualmente. Il budget globale può interrompere i tentativi prima di cinque per ogni wallet durante un'interruzione totale: i report mantengono tutti i partecipanti e dichiarano il numero effettivo.

Il watchdog indipendente controlla repository e sito dopo una tolleranza di due ore. Un'interruzione completa di Actions blocca anche il watchdog.

## 9. Pausa e ripresa

Gli errori RPC non sono pause: il fallback assegna punti normalmente.

Per una sospensione volontaria, preferisci inserire in `pauseIntervals` un intervallo reale:

```json
{"start": "TIMESTAMP_UTC_INIZIO", "end": "TIMESTAMP_UTC_FINE"}
```

Sostituisci entrambi i segnaposto con date reali prima del commit. Gli intervalli non devono sovrapporsi. Puoi anche usare `paused: true` per una sospensione immediata; prima di una successiva ripresa/recupero conserva le date effettive nell'intervallo esplicito.

Durante la pausa nessun punto o ban. Alla ripresa, `paused: false`, confronto con l'ultimo saldo verificato prima della pausa: una diminuzione confermata comporta ban, come concordato. Nessun punto retroattivo per il periodo sospeso.

## 10. Conclusione e nuovo ciclo

Imposta `programEnd`; chiudi le registrazioni se desiderato. I risultati restano pubblici e consultabili, senza distribuzioni reali. Per esportare tutto: repository → **Code → Download ZIP** oppure clone Git con storico.

Per ripartire: **Program administration → new-cycle**. Inserisci un ID nuovo, per esempio il successivo ID scelto da te, `countdown_days`, l'eventuale fine e la conferma **START NEW CYCLE**. L'azione archivia il ciclo precedente, svuota il registro corrente e apre il nuovo countdown. Non importa nel nuovo ciclo gli indirizzi del vecchio foglio: l'esportazione filtra per programma. I partecipanti devono registrarsi di nuovo. I vecchi report e ban restano consultabili nel loro ciclo.

Per una nota correttiva: **Annotate an audit report** → ciclo, data, ID revisione e motivazione pubblica. Questo aggiunge una nota senza alterare saldi, punti o ban. Correzioni economiche richiedono un piano esplicito, revisione e replay coerente dei giorni successivi; non esiste un comando che riscriva silenziosamente gli audit.

Per disattivare: chiudi registrazioni, imposta la conclusione se appropriato, disabilita i workflow schedulati dal menu di Actions e archivia il deployment Apps Script. Puoi lasciare GitHub Pages come archivio consultabile. Revoca solo le credenziali dedicate a questo progetto: il bot e la chiave Helius condivisi potrebbero servire alle altre dashboard.

## Anticipare la partenza del ciclo corrente

Dopo aver aperto la finestra iniziale, usa **Actions → Program administration → Run workflow**:

- `action`: **start-now**
- `confirmation`: **START NOW**
- lascia vuoti `program_id` ed `end_utc`; `countdown_days` viene ignorato.

L'azione termina il countdown e importa i wallet prima di eseguire immediatamente il primo snapshot reale. La precedente data programmata resta in `config.json` sotto `manualStart.previousProgramStart`; `programStart` diventa la data della richiesta e `effectiveStart` registra l'avvio effettivo dopo una inizializzazione valida. La fine del ciclo non cambia. Le registrazioni tardive seguono le impostazioni esistenti: con `allowLateRegistrations: true` rimangono aperte.

Ogni wallet ammesso riceve subito punti pari al saldo verificato. Nessun saldo iniziale viene inventato. Il controllo serale dello stesso giorno non assegna nuovamente punti; il successivo accredito ordinario avviene il giorno seguente alle 21 italiane. Non sono giorni di 24 ore: questo ciclo conta una sola attribuzione per data italiana.

Il comando rifiuta cicli già avviati, sospesi, conclusi o con un report già pubblicato per oggi. Non sovrascrive i report. Se il primo controllo lascia wallet PENDING, il report del giorno rimane immutabile e i controlli riprendono nei giorni successivi. Non usare `new-cycle` per riprovare il primo controllo. Verifica gli errori in Actions e nei report.

## Avvii automatici e recupero

Gli avvii di riserva Loyalty sono due al giorno per workflow: sync alle 08:17 e 20:17 UTC; snapshot alle 08:37 e 20:37 UTC. Nummus.VaultDAO fornisce i richiami orari dopo la configurazione di `LOYALTY_DISPATCH_TOKEN` e la pubblicazione del workflow; lo script ammette il controllo dalla soglia configurata e pubblica una sola attribuzione per data. Gli orari sono richieste a GitHub e non garantiscono l'avvio puntuale.

Le esecuzioni giornaliere programmate attivano automaticamente `--recover`: le giornate mancanti dopo uno snapshot precedente vengono ricostruite con gli ultimi saldi verificati disponibili, come FALLBACK, senza verifiche on-chain inventate o doppie attribuzioni. Il recupero non può ammettere retroattivamente un wallet mai verificato. L'esecuzione manuale conserva l'opzione di recupero esplicita.

Ogni snapshot importa direttamente le registrazioni dal foglio prima delle verifiche: la comparsa nel registro pubblico durante il countdown non è un prerequisito per l'ammissione. Un errore di importazione durante l'inizializzazione impedisce l'avvio e i primi punti; viene segnalato nel report. Un report già pubblicato resta immutabile.

La modifica dei cron permette di osservare nuovamente la pianificazione; non dimostra né risolve da sola la causa di precedenti attivazioni mancanti. Verificare esecuzioni con evento Scheduled, non soltanto successi manuali.

## Tentativi dalla mattina

Il ciclo in preparazione usa `dailySnapshotTimeLocal: "09:00"`. La partenza del 6 dicembre è allineata alle 09:00 italiane (08:00 UTC); la fine rimane invariata. La pianificazione propria richiede due avvii di riserva al giorno, alle 08:37 e 20:37 UTC; i richiami orari aggiuntivi arrivano da Nummus.VaultDAO. Prima delle 09:00 italiane può recuperare giornate precedenti mancanti, ma non attribuisce i punti della giornata corrente. Dopo un report già pubblicato per oggi esce prima delle dipendenze, delle API e del deployment. GitHub può ancora avviare il breve controllo preliminare: non vengono disattivate le pianificazioni del giorno successivo.

Un report DEGRADED con fallback è una pubblicazione valida e definitiva della giornata. I tentativi non riscrivono i punti per ottenere verifiche successive. Se manca un report, il successivo avvio prova ancora; i giorni saltati vengono recuperati automaticamente nelle esecuzioni programmate. Questo aumenta le opportunità di avvio, ma non garantisce che GitHub esegua il cron.


### Errore Pages: pacchetto github-pages non trovato

Tutti i workflow di pubblicazione usano `.github/actions/publish-pages`: caricano il sito, verificano l'ID del pacchetto nella stessa esecuzione e attendono fino a sei tentativi distanziati di dieci secondi prima del deploy. Il token automatico richiede `actions: read` per questa verifica. Se il caricamento fallisce o il pacchetto rimane indisponibile, il workflow si ferma con un errore esplicito. Controlla il passaggio Upload Pages artifact e ripeti il workflow completo tramite Run workflow. Questo errore di pubblicazione non implica la perdita di report già salvati nella repository. Il workflow Publish dashboard ripubblica i dati esistenti senza assegnare punti.
