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

Non sono previste notifiche Telegram per ban ordinari o riepiloghi. Il watchdog invia anche avvisi Telegram per report mancanti, sincronizzazioni fallite o obsolete e pubblicazione non allineata. Per email: nel tuo account GitHub apri **Settings → Notifications**, abilita notifiche email per Actions e, se disponibile, solo workflow falliti; verifica inoltre le impostazioni Watch della repository.

## 8. Errori e audit

In **Actions**, apri un'esecuzione rossa e il passaggio fallito. Non copiare log contenenti dati sensibili. Gli errori RPC salvati non contengono URL autenticati o testo delle eccezioni HTTP.

Sul sito, **Daily Audit Reports** permette di selezionare la data, cercare il wallet, vedere ban/errori e scaricare JSON/CSV/XLSX. Nel JSON, un `currentOnchainRaw: null` significa nessuna osservazione odierna; `effectiveRaw` è il saldo usato. I punti storici dei bannati restano in `pointsRaw`, ma `eligiblePointsRaw` vale zero.

Le prove fondamentali di ban sono saldi e slot. Le transazioni possono essere incomplete e non sono una condizione necessaria del ban. Il loro mancato recupero compare in `evidenceNotes`.

In caso di errore persistente Helius, controlla uso crediti e stato del servizio, poi valuta un provider indipendente. Non cambiare saldi o punti manualmente. Il budget globale può interrompere i tentativi prima di cinque per ogni wallet durante un'interruzione totale: i report mantengono tutti i partecipanti e dichiarano il numero effettivo.

Il watchdog controlla report, sincronizzazione registrazioni e sito pubblico. Con la finestra calendar-day concede la giornata completa più due ore di tolleranza. Un'interruzione completa di Actions blocca anche il watchdog.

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

Il ciclo Loyalty ha due avvii di riserva alle 08:37 e 20:37 UTC: ogni avvio comprende Sync, Daily e Watchdog in sequenza. Nummus.VaultDAO fornisce i richiami orari dopo la configurazione di `LOYALTY_DISPATCH_TOKEN` e la pubblicazione del workflow; lo script pubblica una sola attribuzione per giornata italiana. Gli orari sono richieste a GitHub e non garantiscono l'avvio puntuale.

Le esecuzioni giornaliere programmate attivano automaticamente `--recover`: le giornate mancanti dopo uno snapshot precedente vengono ricostruite con gli ultimi saldi verificati disponibili, come FALLBACK, senza verifiche on-chain inventate o doppie attribuzioni. Il recupero non può ammettere retroattivamente un wallet mai verificato. L'esecuzione manuale conserva l'opzione di recupero esplicita.

Ogni snapshot importa direttamente le registrazioni dal foglio prima delle verifiche: la comparsa nel registro pubblico durante il countdown non è un prerequisito per l'ammissione. Un errore di importazione durante l'inizializzazione impedisce l'avvio e i primi punti; viene segnalato nel report. Un report già pubblicato resta immutabile.

La modifica dei cron permette di osservare nuovamente la pianificazione; non dimostra né risolve da sola la causa di precedenti attivazioni mancanti. Verificare esecuzioni con evento Scheduled, non soltanto successi manuali.

## Tentativi dalla mattina

Il ciclo in preparazione usa `dailySnapshotTimeLocal: "09:00"`. La partenza del 6 dicembre è allineata alle 09:00 italiane (08:00 UTC); la fine rimane invariata. La pianificazione propria richiede due avvii di riserva al giorno, alle 08:37 e 20:37 UTC; i richiami orari aggiuntivi arrivano da Nummus.VaultDAO. Con `dailySnapshotWindow: "calendar-day"`, il primo avvio della giornata italiana può attribuire i punti già da mezzanotte; la data ufficiale di avvio rimane protetta. Dopo un report già pubblicato per oggi esce prima delle dipendenze, delle API e del deployment. GitHub può ancora avviare il breve controllo preliminare: non vengono disattivate le pianificazioni del giorno successivo.

Un report DEGRADED con fallback è una pubblicazione valida e definitiva della giornata. I tentativi non riscrivono i punti per ottenere verifiche successive. Se manca un report, il successivo avvio prova ancora; i giorni saltati vengono recuperati automaticamente nelle esecuzioni programmate. Questo aumenta le opportunità di avvio, ma non garantisce che GitHub esegua il cron.


### Errore Pages: pacchetto github-pages non trovato

Tutti i workflow di pubblicazione usano `.github/actions/publish-pages`: caricano il sito, verificano l'ID del pacchetto nella stessa esecuzione e attendono fino a sei tentativi distanziati di dieci secondi prima del deploy. Il token automatico richiede `actions: read` per questa verifica. Se il caricamento fallisce o il pacchetto rimane indisponibile, il workflow si ferma con un errore esplicito. Controlla il passaggio Upload Pages artifact e ripeti il workflow completo tramite Run workflow. Questo errore di pubblicazione non implica la perdita di report già salvati nella repository. Il workflow Publish dashboard ripubblica i dati esistenti senza assegnare punti.


### Snapshot senza orario minimo (giornata italiana)

`dailySnapshotWindow: "calendar-day"` abilita la finestra 00:00–23:59 Europe/Rome. Il primo avvio riuscito crea il report e assegna una sola giornata di punti; gli avvii successivi non cambiano report, punti o ban. Anche un report DEGRADED è definitivo. Prima della data e ora ufficiale di avvio non si assegnano punti. Non si proporzionano i punti alle ore trascorse tra due controlli. `dailySnapshotTimeLocal` rimane per le date di lancio e le impostazioni storiche: non è più una soglia giornaliera in questa modalità. Gli orari UTC e l'istante effettivo di verifica rimangono nel report. I report già pubblicati non vengono modificati. Il watchdog concede tutta la giornata e due ore di tolleranza nel giorno successivo prima di segnalare l'assenza del report.


### Watchdog con controllo Sync e Telegram

Il watchdog viene eseguito come ultimo passaggio del ciclo Loyalty. Il workflow separato `Independent publication watchdog` rimane disponibile solo manualmente. In modalità calendar-day controlla il report del giorno italiano precedente; prima delle due ore di tolleranza controlla quello ancora precedente. Gli avvii restano soggetti alla pianificazione GitHub.

Controlla inoltre l'ultimo esito dell'importazione delle registrazioni, l'appartenenza al ciclo attuale, la presenza di una sincronizzazione riuscita nelle ultime 26 ore e la corrispondenza delle date pubblicate su Pages con quelle nella repository. La tolleranza di 26 ore consente una frequenza minima giornaliera con due ore di margine, anche quando i richiami orari saltano. Verifica gli esiti registrati dell'importazione: non può dimostrare la completezza del foglio Google se l'endpoint avesse restituito dati erroneamente incompleti con esito positivo. Un errore NAV è distinto da un errore d'importazione wallet.

Usa gli stessi `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID` già presenti nei Repository Secrets e rispetta `notifications.telegramEnabled`. Invia un avviso con programma, data UTC, problemi rilevati e link al workflow. Non invia riepiloghi di successo. Registra la prenotazione prima dell'invio in `data/notification-ledger.json`, così una riesecuzione non ripete lo stesso avviso. Quando il controllo torna sano, chiude l'incidente: un problema successivo può generare un nuovo messaggio. Invii incerti rimangono `DELIVERY_UNCERTAIN` senza reinvio automatico; controlla i log e Telegram prima di intervenire sul ledger.

Il watchdog condivide `nummus-writer` con gli aggiornamenti per serializzare i commit del ledger e richiede `contents: write` esclusivamente per quei dati di notifica. Non modifica saldi, punti o ban. Un errore mantiene il workflow rosso anche se Telegram viene inviato correttamente. Se GitHub Actions non parte affatto, il watchdog non può né controllare né notificare.


### Ciclo unico: Sync → Daily → pubblicazione → Watchdog

`Loyalty cycle - Sync, Daily, Watchdog` (`daily-update.yml`) è il workflow operativo principale. VaultDAO richiama soltanto questo file a ogni proprio avvio. Rimangono due avvii programmati di riserva alle 08:37 e 20:37 UTC. Non servono nuove credenziali: VaultDAO usa il precedente `LOYALTY_DISPATCH_TOKEN`.

1. Importa una volta le registrazioni e aggiorna i dati NAV.
2. Se l'importazione è fallita, rinvia il conteggio: conserva saldi, punti, ban e storico. Il richiamo successivo riprova. Un errore solo dei dati NAV non impedisce il conteggio.
3. Se l'importazione è riuscita e manca il report della giornata, esegue il controllo dei saldi e il conteggio, usando le registrazioni appena importate senza una seconda richiesta al foglio. I normali errori RPC dei wallet seguono il fallback concordato. Un report già esistente rimane immutabile.
4. Salva e pubblica i dati.
5. Esegue il watchdog anche dopo un errore, senza attendere intervalli fissi. Gli errori del ciclo corrente (calcolo, commit, pacchetto, pubblicazione o notifiche wallet) sono segnalati subito su Telegram; il controllo dei report giornalieri mancanti rispetta invece la finestra calendar-day più due ore. Il watchdog mantiene il workflow rosso se ci sono problemi.

`Sync registrations - run full Loyalty cycle` è ora un ingresso manuale di compatibilità che richiama lo stesso ciclo; non ha una propria pianificazione. `Independent publication watchdog` è un controllo manuale aggiuntivo; non ha una propria pianificazione. Il ciclo serializza tutte le scritture tramite `nummus-writer`. Non avviare i tre workflow separatamente per il funzionamento ordinario.

Nella dashboard si dichiara che registrazioni e punti sono elaborati quotidianamente a orari variabili, senza garantire un orario preciso o aggiornamenti immediati. I ritardi di GitHub possono comunque far saltare un'intera giornata; quando il ciclo riesce a ripartire, recupera le giornate mancanti secondo le regole del fallback.


### Eccezione DAO treasury, dall'11 dicembre 2026

La policy pubblica `treasuryException` riguarda esclusivamente `EKjb5grMX19c3cAZa5LQjqksDpqqVLTGZrswh79WkPdD`. Dal primo nuovo report con data italiana 11 dicembre 2026 o successiva, una riduzione del saldo di questo wallet non causa un ban. Dopo l'ammissione può avere saldo zero: rimane idoneo e riceve zero nuovi punti per quel giorno. Gli incrementi guadagnano punti normalmente; gli errori RPC usano il normale fallback dichiarato. L'ammissione iniziale richiede sempre un saldo positivo verificato. Nessun altro wallet beneficia dell'eccezione.

Se la tesoreria era già bannata, il primo nuovo report attivo dalla data di applicazione registra `DAO_TREASURY_REINSTATEMENT`: riattiva i punti precedenti già conservati e aggiunge i punti delle giornate da bannato sulla base dei saldi effettivi documentati nei report di quel programma. Comprende la giornata del ban. Le giornate sospese o fuori dalla fase attiva non producono recuperi. I saldi storici VERIFIED e FALLBACK mantengono contatori distinti. Nessun saldo viene inventato per giornate prive di dati utilizzabili; queste sono elencate in `unrecoverableDays`.

Gli importi recuperati sono distinti dai punti della nuova giornata: `previousPointsRaw + pointsAdjustmentRaw + dailyPointsRaw = pointsRaw`. I punti precedenti riattivati non vengono aggiunti una seconda volta al totale accumulato. I report storici e le loro ricompense restano invariati. Ogni giornata recuperata include il percorso e l'hash SHA-256 del report di origine. Il vecchio ban viene conservato nel record della rettifica, visibile nei JSON; il nuovo wallet corrente torna ELIGIBLE. CSV ed Excel contengono le colonne della rettifica; l'Excel del giorno di applicazione aggiunge il foglio Adjustments. La dashboard spiega l'eccezione e mostra la rettifica nel nuovo audit report.

La rettifica viene applicata una sola volta per programma. Riesecuzioni, sincronizzazioni e giorni successivi non la duplicano. Se il report della giornata esiste già, rimane immutabile e l'applicazione attende il prossimo nuovo report. Una volta applicata, la policy non può essere rimossa o modificata accidentalmente dalla configurazione del ciclo. Per rivederla serve una nuova decisione amministrativa esplicita e una procedura documentata. I punti della tesoreria partecipano al denominatore delle ricompense simulate e modificano le quote degli altri partecipanti. Non vengono eseguiti trasferimenti reali.


### Scadenza delle registrazioni PENDING dopo cinque giorni

`pendingRegistrationExpiryDays: 5` abilita la scadenza dopo 120 ore dalla registrazione. Si applica soltanto durante un vero controllo giornaliero attivo, quando il wallet è ancora PENDING e viene verificato un saldo NUMMUS pari a zero. Errori RPC, saldi sconosciuti, giornate recuperate senza osservazioni on-chain e periodi senza controlli non causano scadenza. Un saldo positivo ammette normalmente il wallet, anche se la registrazione risale a più di cinque giorni prima. Un wallet già ELIGIBLE o BANNED non viene rimosso da questa regola.

La registrazione diventa EXPIRED: scompare dalle liste correnti, dai conteggi attivi, dal simulatore e dalle sezioni del nuovo report visualizzato nella dashboard. I controlli on-chain successivi di quel wallet si fermano. La registrazione originale nel foglio non lo fa riapparire durante il sync. Lo storico e i file audit conservano stato, data e motivo della scadenza; i report passati non vengono modificati. Eventuali vecchi report consultati continuano a rappresentare la situazione di quella data.

Per ri-registrarsi, il modulo Apps Script legge `data/expired-registrations.json` dalla repository pubblica. Soltanto una scadenza che corrisponde esattamente all'indirizzo, al ciclo e alla vecchia data di registrazione permette di aggiornare la riga del foglio con una nuova data. La scrittura è protetta dal lock contro richieste concorrenti. Un vecchio elenco di scadenze non può riavviare nuovamente una registrazione appena rinnovata. I wallet bannati non possono usare questo percorso per azzerare il ban. Il nuovo periodo riparte da PENDING e non riceve punti precedenti all'ammissione. Le precedenti scadenze restano nello storico del wallet.

Dopo il push, aggiorna tutto `google-apps-script/Code.gs` nell'editor Google e pubblica una nuova versione del deployment esistente, mantenendo lo stesso URL e le proprietà private. Senza questo aggiornamento, la scadenza e la rimozione dalle liste funzionano, ma il vecchio endpoint continua a trattare una richiesta dello stesso address come duplicata.
